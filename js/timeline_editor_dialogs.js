// Dialogs of the timeline editor: shot prompt and references, transitions, image viewer, model picker.

import {
    MODE_NAMES, ROLES, TREATMENTS, changeReferences, compileTimeline, findAsset, findById, hasRemovedTag, newId,
    resolveMode, seconds, setTransition, tagAtCaret, transitionBetween,
} from "./timeline_editor_core.js";
import { Modal, button, field, followPointer, h, select } from "./timeline_editor_dom.js";

const IMAGE_TYPES = "image/png,image/jpeg,image/webp,image/bmp";
export const MODEL_SECTIONS = [
    ["Ready locally", (profile) => profile.status === "ready" && profile.verified.length],
    ["Experimental: files are installed, not render-tested by this suite", (profile) => profile.status === "ready" && !profile.verified.length],
    ["Missing files", (profile) => profile.status === "missing"],
    ["Unavailable: ComfyUI nodes are missing", (profile) => profile.status === "unavailable"],
];

class EditorDialog extends Modal {
    constructor(editor, title, className) {
        super(title, className);
        this.editor = editor;
        editor.dialogs.add(this);
    }

    close() {
        this.editor.dialogs.delete(this);
        super.close();
    }
}

// A dialog that edits a private copy. Apply commits it in one step; nothing else touches the project.
class DraftDialog extends EditorDialog {
    constructor(editor, title, className) {
        super(editor, title, className);
        this.applyButton = button("Apply", () => this.apply(), { className: "gtl-button gtl-primary", title: "Use these changes (Ctrl+Enter)" });
        this.message = h("span.modal-message", { role: "status" });
        this.actions = h("div.row", {}, button("Cancel", () => this.discard(), { title: "Close and keep the version from before" }), this.applyButton);
        this.footer.append(this.message, this.actions);
    }

    get draftKey() {
        return draftKey(this.editor.project, this.itemId);
    }

    get dirty() {
        return JSON.stringify(this.draft) !== this.base;
    }

    onKey(event) {
        if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
            event.preventDefault();
            this.apply();
        } else {
            super.onKey(event);
        }
    }

    touched() {
        clearTimeout(this.saveTimer);
        this.saveTimer = setTimeout(() => this.saveDraft(), 300);
        clearTimeout(this.previewTimer);
        this.previewTimer = setTimeout(() => this.preview(), 500);
    }

    saveDraft() {
        clearTimeout(this.saveTimer);
        // Keep every image the draft shows: an undo can drop one from the project before the draft is reopened.
        if (this.dirty) localStorage.setItem(this.draftKey, JSON.stringify({ draft: this.draft, assets: (this.draft.references ?? []).map((reference) => this.asset(reference.asset_id)) }));
        else localStorage.removeItem(this.draftKey);
        this.editor.drafts = null;
    }

    dropDraft() {
        clearTimeout(this.saveTimer);
        localStorage.removeItem(this.draftKey);
        this.editor.drafts = null;
    }

    restoreDraft() {
        const saved = localStorage.getItem(this.draftKey);
        if (!saved) return false;
        const { draft, assets } = JSON.parse(saved);
        this.draft = draft;
        this.newAssets = assets;
        return this.dirty;
    }

    discard() {
        this.dropDraft();
        this.close();
    }

    apply() {
        this.commit();
        this.discard();
    }

    requestClose() {
        this.resolveDraft(() => this.close());
    }

    // Ask what to do with unapplied changes, then continue.
    resolveDraft(next) {
        if (!this.dirty) {
            this.saveDraft();
            return next();
        }
        const back = () => {
            question.remove();
            this.actions.hidden = false;
        };
        this.footer.querySelector(".gtl-question")?.remove();
        this.actions.hidden = true;
        const question = h("div.row.question", { role: "alertdialog", ariaLabel: "Unapplied changes" }, h("span", {}, "This draft has changes that are not applied."),
            button("Save Draft", () => { this.saveDraft(); next(); }), button("Discard", () => { this.dropDraft(); next(); }), button("Continue Editing", back, { className: "gtl-button gtl-primary" }));
        this.footer.append(question);
        question.lastChild.focus();
    }

    close() {
        clearTimeout(this.previewTimer);
        super.close();
        this.editor.render();
    }
}

export const draftKey = (project, itemId) => `geekatplay.timeline.draft.${project.project_id}.${itemId}`;

export class ShotDialog extends DraftDialog {
    constructor(editor, shotId) {
        super(editor, "Shot", "shot-dialog");
        this.load(shotId);
        this.element.addEventListener("paste", (event) => {
            const files = Array.from(event.clipboardData?.files ?? []).filter((file) => file.type.startsWith("image/"));
            if (!files.length) return;
            event.preventDefault();
            this.addFiles(files);
        });
    }

    load(shotId) {
        this.itemId = shotId;
        this.draft = structuredClone(findById(this.editor.project.shots, shotId));
        this.base = JSON.stringify(this.draft);
        this.newAssets = [];
        this.uploads = [];
        this.tab = this.draft.active_prompt;
        this.result = null;
        const restored = this.restoreDraft();
        this.message.replaceChildren();
        if (restored) {
            this.message.append("Restored your unapplied draft. ", button("Use the applied version", () => { this.dropDraft(); this.load(shotId); }));
        }
        this.build();
        this.preview();
        this.text.focus();
    }

    // The project as it would be after Apply.
    draftProject() {
        const project = structuredClone(this.editor.project);
        project.assets.push(...this.newAssets.filter((asset) => !findAsset(project, asset.asset_id)));
        const index = project.shots.findIndex((shot) => shot.id === this.itemId);
        if (index >= 0) project.shots[index] = structuredClone(this.draft);
        return project;
    }

    commit() {
        this.editor.commit((project) => {
            const index = project.shots.findIndex((shot) => shot.id === this.itemId);
            if (index < 0) return;
            project.assets.push(...this.newAssets.filter((asset) => !findAsset(project, asset.asset_id)));
            project.shots[index] = structuredClone(this.draft);
        });
    }

    asset(id) {
        return this.newAssets.find((asset) => asset.asset_id === id) ?? findAsset(this.editor.project, id);
    }

    build() {
        const { draft, editor } = this, profile = editor.profile;
        const position = editor.project.shots.findIndex((shot) => shot.id === this.itemId);
        this.titleElement.textContent = `Shot ${position + 1} of ${editor.project.shots.length}`;
        this.summary = h("span.muted");

        const modes = Object.entries(MODE_NAMES).map(([mode, label]) => [mode, mode === "auto" || !profile || mode in profile.modes ? label : `${label} (not in ${profile.name})`]);
        const number = (key, props) => h("input.input.number", { type: "number", min: 0, value: draft[key] ?? "", ...props, oninput: (event) => {
            const value = event.target.value === "" ? null : Math.round(Number(event.target.value));
            if (key === "editorial_frames" && !(value >= 1)) return;
            draft[key] = value;
            this.updateSummary();
            this.touched();
        } });
        const head = h("div.row.wrap", {},
            field("Name", h("input.input", { value: draft.name, oninput: (event) => { draft.name = event.target.value; this.touched(); } })),
            field("Mode", select(modes, draft.mode, (value) => { draft.mode = value; this.updateSummary(); this.touched(); })),
            field("Frames", number("editorial_frames", { min: 1 })),
            field("Seed", number("seed", { placeholder: "auto" }), "Leave empty to derive a stable seed from the project seed"),
            h("label.check", {}, h("input", { type: "checkbox", checked: draft.enabled, onchange: (event) => { draft.enabled = event.target.checked; this.touched(); } }), "Enabled"),
            h("div.spacer"),
            button("◀ Previous", () => this.step(-1), { disabled: position <= 0 }), button("Next ▶", () => this.step(1), { disabled: position >= editor.project.shots.length - 1 }));

        this.text = h("textarea.prompt", { spellcheck: true, ariaLabel: "Shot prompt", placeholder: "Describe what happens in this shot. Type @ to mention one of its images.", oninput: () => this.typed(), onclick: () => this.caretMoved(), onkeyup: (event) => { if (event.key.startsWith("Arrow") && (this.suggestions.hidden || this.tag.number !== null || !["ArrowUp", "ArrowDown"].includes(event.key))) this.caretMoved(); } });
        this.text.addEventListener("keydown", (event) => this.suggestKey(event));
        this.tabs = h("div.tabs", { role: "tablist" });
        this.suggestions = h("div.suggestions", { hidden: true, role: "listbox" });
        this.enhanceBox = h("div.row.wrap");
        this.negative = h("textarea.input.negative", { value: draft.negative_prompt, rows: 2, oninput: (event) => { draft.negative_prompt = event.target.value; this.touched(); } });
        const usesNegative = profile?.negative;
        this.final = h("div.final");
        const main = h("div.shot-main", {}, this.tabs, this.text, this.suggestions, this.enhanceBox,
            usesNegative || draft.negative_prompt ? field(usesNegative ? "Negative prompt" : `Negative prompt (kept, but ${profile?.name ?? "the model"} does not use it)`, this.negative) : null, this.final);

        this.picker = h("input", { type: "file", accept: IMAGE_TYPES, multiple: true, hidden: true, onchange: () => { this.addFiles(Array.from(this.picker.files)); this.picker.value = ""; } });
        this.list = h("div.reference-list");
        const side = h("div.shot-side", {}, h("div.row", {}, h("h3", {}, "Reference images"), h("div.spacer"), button("Add images", () => this.picker.click()), this.picker),
            h("p.muted", {}, "Drop or paste images here. Mentions in the prompt keep following their image when you reorder."), this.notice = h("div.notice", { hidden: true, role: "status" }), this.list);
        side.addEventListener("dragover", (event) => { event.preventDefault(); side.classList.add("gtl-drop"); });
        side.addEventListener("dragleave", () => side.classList.remove("gtl-drop"));
        side.addEventListener("drop", (event) => {
            event.preventDefault();
            side.classList.remove("gtl-drop");
            this.addFiles(Array.from(event.dataTransfer.files));
        });
        this.body.replaceChildren(head, this.summary, h("div.shot-columns", {}, main, side));
        this.showText();
        this.buildReferences();
        this.updateSummary();
    }

    updateSummary() {
        const { editor, draft } = this;
        this.summary.textContent = `${draft.editorial_frames} frames, ${seconds(draft.editorial_frames, editor.fps)} at ${editor.fps} fps · ${MODE_NAMES[resolveMode(draft)]} · ${editor.profile?.name ?? "no video model selected"}`;
    }

    step(direction) {
        const index = this.editor.project.shots.findIndex((shot) => shot.id === this.itemId);
        const target = this.editor.project.shots[index + direction];
        this.resolveDraft(() => {
            this.footer.querySelector(".gtl-question")?.remove();
            this.actions.hidden = false;
            this.editor.select("shot", target.id);
            this.load(target.id);
        });
    }

    // ---- prompt text ----

    showText() {
        const { draft } = this;
        if (!draft.prompt_enhanced) this.tab = "original";
        this.text.value = this.tab === "enhanced" ? draft.prompt_enhanced : draft.prompt_original;
        const tab = (key, label) => button(label, () => { this.tab = key; this.showText(); this.text.focus(); }, { role: "tab", ariaSelected: String(this.tab === key) });
        this.tabs.replaceChildren(tab("original", "Your prompt"), ...(draft.prompt_enhanced ? [tab("enhanced", "Enhanced prompt")] : []));
        this.buildEnhance();
    }

    typed() {
        const value = this.text.value;
        if (this.tab === "enhanced") this.draft.prompt_enhanced = value;
        else this.draft.prompt_original = value;
        this.caretMoved();
        this.touched();
    }

    caretMoved() {
        const tag = this.text.selectionStart === this.text.selectionEnd ? tagAtCaret(this.text.value, this.text.selectionStart) : null;
        this.tag = tag;
        const matches = tag ? this.draft.references.filter((reference, index) => (tag.number === null ? `image${index + 1}`.startsWith(tag.query) : index + 1 === tag.number)) : [];
        this.suggestions.hidden = !tag;
        this.choice = 0;
        if (!tag) return;
        this.suggestions.replaceChildren(...(matches.length ? matches.map((reference, index) => h("button.suggestion", {
            type: "button", role: "option", ariaSelected: String(index === 0 && tag.number === null), title: this.asset(reference.asset_id).label,
            onclick: () => this.insertTag(reference.tag),
        }, h("img", { src: this.editor.viewUrl(this.asset(reference.asset_id)), alt: "" }), h("span", {}, reference.tag))) : [h("span.muted", {}, tag.number === null ? "This shot has no matching images." : `@image${tag.number} does not match any of this shot's images.`)]));
    }

    suggestKey(event) {
        const items = Array.from(this.suggestions.querySelectorAll("button"));
        if (this.suggestions.hidden || !items.length || this.tag.number !== null) return;
        if (["ArrowDown", "ArrowUp"].includes(event.key)) {
            this.choice = (this.choice + (event.key === "ArrowDown" ? 1 : items.length - 1)) % items.length;
            items.forEach((item, index) => item.setAttribute("aria-selected", String(index === this.choice)));
        } else if (event.key === "Escape") {
            this.suggestions.hidden = true;
        } else if (["Enter", "Tab"].includes(event.key) && !event.ctrlKey) {
            items[this.choice].click();
        } else {
            return;
        }
        event.preventDefault();
        event.stopPropagation();
    }

    insertTag(tag) {
        const start = this.tag?.start ?? this.text.selectionStart, end = this.tag?.end ?? this.text.selectionEnd;
        const before = this.text.value.slice(0, start);
        this.text.focus();
        this.text.setRangeText(`${/[\w@\\]$/.test(before) ? " " : ""}${tag}${/^\s|^$/.test(this.text.value.slice(end)) ? "" : " "}`, start, end, "end");
        this.suggestions.hidden = true;
        this.typed();
        this.suggestions.hidden = true;
    }

    // ---- enhancement ----

    buildEnhance() {
        const { draft, editor } = this;
        const use = (value) => { draft.active_prompt = value; this.buildEnhance(); this.touched(); };
        const choice = draft.prompt_enhanced ? [
            h("span", {}, "Generate with:"),
            ...[["original", "Your prompt"], ["enhanced", "Enhanced prompt"]].map(([value, label]) => h("label.check", {}, h("input", { type: "radio", name: "gtl-active", checked: draft.active_prompt === value, onchange: () => use(value) }), label)),
            button("Remove enhanced", () => { Object.assign(draft, { prompt_enhanced: null, enhancement: null, active_prompt: "original" }); this.showText(); this.touched(); }),
        ] : [];
        this.enhanceButton = button(this.enhancing ? "Enhancing…" : draft.prompt_enhanced ? "Enhance again" : "Enhance prompt", () => this.enhance(), { disabled: !!this.enhancing || !editor.enhancers.length, title: editor.enhancers.length ? "Rewrite this prompt with a local text model. Your prompt is kept." : "Needs a Gemma 4 text encoder in models/text_encoders" });
        this.enhanceStatus = h("span.muted", {}, this.enhanceMessage ?? "");
        this.enhanceBox.replaceChildren(this.enhanceButton, ...choice, this.enhanceStatus);
    }

    async enhance() {
        const shotId = this.itemId, original = this.draft.prompt_original;
        this.enhancing = true;
        this.enhanceMessage = "";
        this.buildEnhance();
        const result = await this.editor.request("/enhance", { project: this.draftProject(), shot_id: shotId });
        this.enhancing = false;
        if (this.itemId !== shotId || !this.element.isConnected) return;
        if (result.error) {
            this.enhanceMessage = result.error;
        } else if (this.draft.prompt_original !== original) {
            this.enhanceMessage = "Your prompt changed while it was being enhanced, so the result was not used. Try again.";
        } else {
            Object.assign(this.draft, { prompt_enhanced: result.text || null, enhancement: result.settings, active_prompt: "original" });
            this.enhanceMessage = result.problems.length ? `Check it before use: ${result.problems.join("; ")}.` : "Compare it, then choose which prompt to generate with.";
            this.tab = "enhanced";
            this.touched();
        }
        this.showText();
    }

    // ---- references ----

    buildReferences() {
        const cards = this.draft.references.map((reference, index) => {
            const asset = this.asset(reference.asset_id);
            const image = h("img", { src: this.editor.viewUrl(asset), alt: asset.label, onerror: () => card.classList.add("gtl-missing") });
            const card = h("div.reference", {},
                h("button.thumb", { type: "button", title: "Enlarge", onclick: () => new ImageViewer(this.editor, this.draft.references.map((item) => ({ url: this.editor.viewUrl(this.asset(item.asset_id)), label: `${item.tag} · ${this.asset(item.asset_id).label}` })), index) }, image),
                h("div.reference-info", {},
                    h("div.row", {}, h("strong", {}, reference.tag), h("span.muted.clip", { title: asset.label }, asset.label)),
                    h("span.missing-text", {}, "This file is missing. Replace it to relink."),
                    select(this.roleOptions(), reference.role, (role) => { reference.role = role; this.updateSummary(); this.touched(); }, { ariaLabel: `Role of ${reference.tag}` }),
                    h("div.row.wrap", {}, button("Insert", () => { this.tag = null; this.insertTag(reference.tag); }, { title: `Insert ${reference.tag} at the cursor` }),
                        button("↑", () => this.moveReference(index, -1), { disabled: index === 0, title: "Move up", ariaLabel: "Move up" }),
                        button("↓", () => this.moveReference(index, 1), { disabled: index === this.draft.references.length - 1, title: "Move down", ariaLabel: "Move down" }),
                        button("Replace", () => this.replaceReference(index)), button("Remove", () => this.removeReference(index)))));
            return card;
        });
        const uploads = this.uploads.map((upload) => h("div.reference", {}, h("div.reference-info", {}, h("strong", {}, upload.file.name), h("span", {}, upload.error ?? "Uploading…"),
            upload.error ? h("div.row", {}, button("Retry", () => { this.dropUpload(upload); this.addFiles([upload.file]); }), button("Dismiss", () => { this.dropUpload(upload); this.buildReferences(); })) : null)));
        this.list.replaceChildren(...cards, ...uploads, ...(cards.length + uploads.length ? [] : [h("div.empty", {}, "No images. This shot renders from its prompt alone.")]));
    }

    roleOptions() {
        const modes = this.editor.profile?.modes;
        return ROLES.map(([role, label]) => {
            const supported = !modes || Object.values(modes).some((mode) => mode.roles[role]);
            return [role, supported ? label : `${label} (not in this model)`];
        });
    }

    dropUpload(upload) {
        this.uploads = this.uploads.filter((item) => item !== upload);
    }

    async addFiles(files) {
        const shotId = this.itemId;
        await Promise.all(files.map(async (file) => {
            const upload = { file };
            this.uploads.push(upload);
            this.buildReferences();
            const result = file.type.startsWith("image/") ? await this.editor.upload(file, "image") : { error: "This is not an image." };
            if (this.itemId !== shotId || !this.element.isConnected) return;
            if (result.error) {
                upload.error = result.error;
            } else {
                this.dropUpload(upload);
                this.newAssets.push(result.asset);
                this.setReferences([...this.draft.references, { binding_id: newId("ref"), asset_id: result.asset.asset_id, role: this.nextRole() }]);
            }
            this.buildReferences();
        }));
    }

    nextRole() {
        const taken = new Set(this.draft.references.map((reference) => reference.role)), modes = this.editor.profile?.modes ?? { i2v: 1, flf2v: 1 };
        if (taken.has("reference")) return "reference";
        if (!taken.has("first_frame") && modes.i2v) return "first_frame";
        return !taken.has("last_frame") && modes.flf2v ? "last_frame" : "reference";
    }

    setReferences(references) {
        const { shot, changes } = changeReferences(this.draft, references, (reference) => this.asset(reference.asset_id).label);
        this.draft = shot;
        if (changes.length) this.showNotice(`Updated the prompt: ${changes.map(({ from, to }) => `${from} → ${to}`).join(", ")}`);
        this.showText();
        this.buildReferences();
        this.updateSummary();
        this.touched();
    }

    showNotice(text, ...actions) {
        this.notice.hidden = false;
        this.notice.replaceChildren(h("span", {}, text), ...actions);
    }

    moveReference(index, direction) {
        const references = [...this.draft.references];
        references.splice(index + direction, 0, ...references.splice(index, 1));
        this.setReferences(references);
    }

    removeReference(index) {
        const references = this.draft.references.filter((_, position) => position !== index);
        const { changes } = changeReferences(this.draft, references, (reference) => this.asset(reference.asset_id).label);
        const mentioned = changes.some((change) => hasRemovedTag(change.to));
        const remove = () => { this.notice.hidden = true; this.setReferences(references); };
        if (!mentioned) return remove();
        this.showNotice(`The prompt mentions this image. Removing it changes: ${changes.map(({ from, to }) => `${from} → ${to}`).join(", ")}. You will need to edit that mention before generating.`,
            button("Remove image", remove), button("Keep it", () => { this.notice.hidden = true; }));
    }

    replaceReference(index) {
        const input = h("input", { type: "file", accept: IMAGE_TYPES, onchange: async () => {
            const shotId = this.itemId, binding = this.draft.references[index].binding_id, file = input.files[0];
            this.showNotice(`Uploading ${file.name}…`);
            const result = await this.editor.upload(file, "image");
            if (this.itemId !== shotId || !this.element.isConnected) return;
            if (result.error) return this.showNotice(result.error);
            this.notice.hidden = true;
            this.newAssets.push(result.asset);
            this.setReferences(this.draft.references.map((reference) => (reference.binding_id === binding ? { ...reference, asset_id: result.asset.asset_id } : reference)));
        } });
        input.click();
    }

    // ---- what the model will receive ----

    async preview() {
        const shotId = this.itemId, request = (this.previewRequest = {});
        const report = await this.editor.request("/preflight", this.draftProject());
        if (this.itemId !== shotId || this.previewRequest !== request || !this.element.isConnected) return;
        const planned = report.shots?.find((shot) => shot.id === shotId);
        const issues = report.error ? [{ level: "error", message: report.error }] : report.issues.filter((issue) => issue.id === shotId);
        this.final.replaceChildren(...[h("h3", {}, "Sent to the model"),
            planned ? h("p.final-text", {}, planned.prompt || "(no text)") : h("p.muted", {}, this.draft.enabled ? "Resolve the points below to see the final input." : "This shot is disabled and will not be rendered."),
            planned?.negative ? h("p.muted", {}, `Negative: ${planned.negative}`) : null,
            planned ? h("p.muted", {}, `${MODE_NAMES[planned.mode]}, ${planned.native_frames} frames at ${planned.native_fps} fps for ${planned.frames} timeline frames, seed ${planned.seed}`) : null,
            ...issues.map((issue) => h(`p.issue.${issue.level}`, {}, issue.message))].filter(Boolean));
    }
}

export class TransitionDialog extends DraftDialog {
    constructor(editor, fromId, toId) {
        super(editor, "Transition", "transition-dialog");
        this.fromId = fromId;
        this.toId = toId;
        const { project } = editor, existing = transitionBetween(project, fromId, toId);
        this.itemId = existing?.id ?? `${fromId}.${toId}`;
        const { treatment = "cut", frames = 12, prompt = "", seed = null } = existing ?? {};
        this.draft = { treatment, frames, prompt, seed };
        this.base = JSON.stringify(this.draft);
        this.chosen = !!existing;
        if (this.restoreDraft()) this.message.textContent = "Restored your unapplied draft.";
        this.titleElement.textContent = `Transition: ${findById(project.shots, fromId).name} → ${findById(project.shots, toId).name}`;
        this.build();
    }

    commit() {
        this.editor.commit((project) => setTransition(project, this.fromId, this.toId, this.draft));
    }

    preview() {}

    build() {
        const { draft, editor } = this, canBridge = !editor.profile || editor.profile.bridge;
        const change = (key, value) => { draft[key] = value; this.explain(); this.touched(); };
        const treatments = TREATMENTS.map(([key, label]) => [key, key === "bridge" && !canBridge ? `${label} (not available with ${editor.profile.name})` : label, key === "bridge" && !canBridge && draft.treatment !== "bridge"]);
        this.hint = h("div.notice");
        const treatment = select(treatments, draft.treatment, (value) => { this.chosen = true; change("treatment", value); });
        // Writing a prompt for a new transition asks for one that uses it.
        const write = (value) => {
            if (!this.chosen && canBridge && value.trim()) treatment.value = draft.treatment = "bridge";
            change("prompt", value);
        };
        this.body.replaceChildren(
            h("div.row.wrap", {}, field("Treatment", treatment),
                field("Frames", h("input.input.number", { type: "number", min: 1, value: draft.frames, oninput: (event) => { if (Number(event.target.value) >= 1) change("frames", Math.round(Number(event.target.value))); } })),
                field("Seed", h("input.input.number", { type: "number", min: 0, value: draft.seed ?? "", placeholder: "auto", oninput: (event) => change("seed", event.target.value === "" ? null : Math.round(Number(event.target.value))) }))),
            this.hint, h("textarea.prompt", { value: draft.prompt, ariaLabel: "Transition prompt", placeholder: "Describe how the first shot becomes the second.", oninput: (event) => write(event.target.value) }));
        this.explain();
    }

    explain() {
        const project = structuredClone(this.editor.project), { draft } = this;
        const { id } = setTransition(project, this.fromId, this.toId, draft);
        const timeline = compileTimeline(project), range = timeline.transitions.find((item) => item.id === id);
        const lines = [];
        if (draft.treatment === "cut") lines.push(`A hard cut. Any text below is kept as a draft and not used.${this.editor.profile && !this.editor.profile.bridge ? ` ${this.editor.profile.name} cannot render a transition from text.` : ""}`);
        else if (!range) lines.push("This is too long for the neighboring shots. Shorten it or lengthen a shot.");
        else lines.push(`Covers frames ${range.start} to ${range.end} around the cut at ${range.cut}. The project stays ${timeline.total_frames} frames long.`);
        if (draft.treatment === "bridge") lines.push("The video model renders this window from your text, starting and ending on real frames of the two clips.");
        else if (draft.treatment !== "cut") {
            lines.push("This is an editing effect. It does not read the text below.");
            if (project.options.transition_timing === "overlap") lines[0] = range ? `The shots overlap by ${draft.frames} frames, so the project becomes ${timeline.total_frames} frames long. Music does not move.` : lines[0];
        }
        this.hint.textContent = lines.join(" ");
    }
}

// Read-only: zoom with the wheel, drag to pan, arrows to move through the collection.
export class ImageViewer extends EditorDialog {
    constructor(editor, items, index, onEdit) {
        super(editor, "Preview", "viewer");
        this.items = items;
        this.image = h("img.viewer-image", { draggable: false, alt: "" });
        this.stage = h("div.viewer-stage", {}, this.image);
        this.counter = h("span.muted");
        this.body.append(this.stage);
        this.footer.append(this.counter, h("div.row", {}, button("◀", () => this.show(this.index - 1), { ariaLabel: "Previous image", disabled: items.length < 2 }), button("▶", () => this.show(this.index + 1), { ariaLabel: "Next image", disabled: items.length < 2 }),
            button("Reset zoom", () => this.place(1, 0, 0)), onEdit ? button("Edit in shot…", () => { this.close(); onEdit(); }) : null));
        this.stage.addEventListener("wheel", (event) => {
            event.preventDefault();
            this.place(Math.max(1, Math.min(12, this.zoom * (event.deltaY < 0 ? 1.2 : 1 / 1.2))), this.x, this.y);
        }, { passive: false });
        this.stage.addEventListener("pointerdown", (event) => {
            const { x, y } = this;
            followPointer(event, { move: (next) => this.place(this.zoom, x + next.clientX - event.clientX, y + next.clientY - event.clientY) });
        });
        this.show(index);
    }

    show(index) {
        this.index = (index + this.items.length) % this.items.length;
        const item = this.items[this.index];
        this.image.src = item.url;
        this.titleElement.textContent = item.label;
        this.counter.textContent = `${this.index + 1} of ${this.items.length} · preview only`;
        this.place(1, 0, 0);
    }

    place(zoom, x, y) {
        Object.assign(this, { zoom, x: zoom === 1 ? 0 : x, y: zoom === 1 ? 0 : y });
        this.image.style.transform = `translate(${this.x}px, ${this.y}px) scale(${zoom})`;
    }

    onKey(event) {
        if (event.key === "ArrowLeft") this.show(this.index - 1);
        else if (event.key === "ArrowRight") this.show(this.index + 1);
        else super.onKey(event);
    }
}

export class ModelPicker extends EditorDialog {
    constructor(editor) {
        super(editor, "Video model", "model-dialog");
        this.search = h("input.input", { type: "search", placeholder: "Search models", ariaLabel: "Search models", oninput: () => this.build() });
        this.list = h("div.model-list", { role: "listbox" });
        this.body.append(this.search, this.list);
        this.footer.append(h("span.muted", {}, "Local models only. Nothing is downloaded when you choose one."), button("Check files again", async () => { await editor.loadProfiles(); this.build(); }));
        this.build();
        this.search.focus();
    }

    build() {
        const words = this.search.value.toLowerCase().split(/\s+/).filter(Boolean);
        const matches = this.editor.profiles.filter((profile) => words.every((word) => `${profile.group} ${profile.name} ${profile.id}`.toLowerCase().includes(word)));
        this.list.replaceChildren(...MODEL_SECTIONS.flatMap(([title, test]) => {
            const entries = matches.filter(test);
            return entries.length ? [h("h3", {}, title), ...entries.map((profile) => this.entry(profile))] : [];
        }), ...(matches.length ? [] : [h("p.muted", {}, "No model matches.")]));
    }

    entry(profile) {
        const note = (mode, missing) => profile.status !== "ready" ? "" : missing.length ? " (missing files)" : profile.verified.length && !profile.verified.includes(mode) ? " (not render-tested)" : "";
        const modes = Object.entries(profile.modes).map(([mode, { missing }]) => MODE_NAMES[mode] + note(mode, missing));
        const missing = new Map(Object.values(profile.modes).flatMap((mode) => mode.missing).map((file) => [file.name, file]));
        const choose = () => {
            this.close();
            this.editor.chooseModel(profile.id);
        };
        return h("div.model", {}, h("button.model-choice", { type: "button", role: "option", ariaSelected: String(this.editor.project.model.profile_id === profile.id), onclick: choose },
            h("strong", {}, profile.name), h("span.muted", {}, `${profile.group} · ${modes.join(", ")}${profile.bridge ? ", generated transitions" : ""}${profile.audio ? " · with sound" : ""}`),
            ...Array.from(missing.values(), (file) => h("span.issue.warning", {}, `Needs models/${file.folder}/${file.name}`)),
            profile.missing_nodes.length ? h("span.issue.error", {}, `Needs nodes: ${profile.missing_nodes.join(", ")}`) : null),
        h("a.link", { href: profile.source, target: "_blank", rel: "noopener noreferrer" }, "Model card"));
    }
}
