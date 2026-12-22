// The timeline editor: tracks, transport, inspector, checks and results.

import {
    History, MODE_NAMES, TREATMENTS, activePrompt, addShot, compileTimeline, deleteShot, dropUnusedAssets, duplicateShot, findAsset, findById, hasRemovedTag,
    moveShot, musicRegion, newId, newProject, openProject, orphanedTransitions, projectFps, resolveMode, rollCut, seconds, setDuration, shotStatus, snapFrame, timecode, transitionBetween,
} from "./timeline_editor_core.js";
import { Transport } from "./timeline_editor_audio.js";
import { ImageViewer, MODEL_SECTIONS, ModelPicker, ShotDialog, TransitionDialog, draftKey } from "./timeline_editor_dialogs.js";
import { button, field, followPointer, h, isolate, select } from "./timeline_editor_dom.js";

const PREFIX = "/geekatplay/timeline";
const MIN_ZOOM = 0.05, MAX_ZOOM = 40;
const SNAP_PIXELS = 8;
const DRAG_START = 5;
const TAIL_PIXELS = 64;
const UNFINISHED = ["failed", "cancelled", "interrupted"];
const PLURAL = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;

export class TimelineEditor {
    constructor({ api, text, save, onRuns }) {
        this.api = api;
        this.saveText = save;
        this.onRuns = onRuns;
        this.history = new History();
        this.profiles = [];
        this.enhancers = [];
        this.peaks = new Map();
        this.selection = { kind: "shot", id: null };
        this.playhead = 0;
        this.zoom = 4;
        this.tool = "ripple";
        this.snap = true;
        this.scrubAudio = true;
        this.tab = "details";
        this.runs = [];
        this.dialogs = new Set();
        this.transport = new Transport((asset) => [this.viewUrl(asset), this.api.apiURL(PREFIX + this.mediaPath("/audio", asset))], (message) => this.notify(message, "error"));
        this.build();
        this.load(text);
        this.loadProfiles();
        this.resizer = new ResizeObserver(() => this.render());
        this.resizer.observe(this.scroller);
    }

    // ---- server ----

    async request(path, data) {
        try {
            const response = await this.api.fetchApi(PREFIX + path, data === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
            const result = await response.json().catch(() => null);
            return result ?? { error: `ComfyUI answered with status ${response.status}. Check its console.` };
        } catch {
            return { error: "ComfyUI is not reachable." };
        }
    }

    viewUrl(asset) {
        const { name, subfolder, type } = asset.file;
        return this.api.apiURL(`/view?${new URLSearchParams({ filename: name, subfolder, type })}`);
    }

    mediaPath(path, asset) {
        const { name, subfolder, type } = asset.file;
        return `${path}?${new URLSearchParams({ filename: name, subfolder, type })}`;
    }

    outputUrl(file) {
        return this.api.apiURL(`/view?${new URLSearchParams(file)}`);
    }

    stillUrl(runId, itemId, frame) {
        return this.api.apiURL(`${PREFIX}/still/${this.project.project_id}/${runId}/${itemId}?frame=${frame}`);
    }

    async upload(file, kind) {
        const body = new FormData();
        body.append("image", file, file.name.replace(/[^\p{L}\p{N}._ -]+/gu, "_"));
        body.append("type", "input");
        body.append("subfolder", `geekatplay_timeline/${this.project.project_id}`);
        try {
            const response = await this.api.fetchApi("/upload/image", { method: "POST", body });
            if (!response.ok) return { error: response.status === 413 ? `${file.name} is larger than ComfyUI's upload limit.` : `${file.name} could not be uploaded (${response.status}).` };
            const { name, subfolder, type } = await response.json();
            return { asset: { asset_id: newId("asset"), kind, label: file.name, file: { name, subfolder, type }, duration: 0 } };
        } catch {
            return { error: "ComfyUI is not reachable." };
        }
    }

    async loadProfiles() {
        const result = await this.request("/profiles");
        if (this.disposed) return;
        if (result.error) return this.notify(result.error, "error");
        this.profiles = result.profiles;
        this.enhancers = result.enhancers;
        this.check();
        this.render();
    }

    get profile() {
        return this.profiles.find((profile) => profile.id === this.project.model.profile_id);
    }

    // ---- project ----

    get fps() {
        return projectFps(this.project);
    }

    load(text) {
        this.stop();
        this.locked = null;
        try {
            this.project = openProject(text);
        } catch (error) {
            // Keep the document exactly as it is: only an explicit replacement may overwrite it.
            this.locked = error.message;
            this.project = newProject();
        }
        this.history.clear();
        const view = this.project.editor_state;
        this.selection = { kind: "shot", id: findById(this.project.shots, view.selected_shot_id)?.id ?? this.project.shots[0]?.id ?? null };
        this.zoom = view.zoom > 0 ? view.zoom : null;
        this.report = null;
        this.forget();
        this.refresh();
        this.setPlayhead(Number.isFinite(view.playhead_frame) ? view.playhead_frame : 0);
        if (!text?.trim()) this.save();
        this.loadRuns();
    }

    save() {
        if (this.locked) return;
        this.project.editor_state = { selected_shot_id: this.selection.kind === "shot" ? this.selection.id : null, playhead_frame: Math.floor(this.playhead), zoom: this.zoom };
        this.saveText(JSON.stringify(this.project));
    }

    // State that belongs to the project shown, not to the next one.
    forget() {
        this.run = null;
        this.runs = [];
        this.changedFrom = null;
        this.batchReport = null;
        this.cancelling = false;
        this.preview = null;
        this.musicPreview = null;
        this.insertion = null;
    }

    // One undoable change. The callback edits a copy, so a failed edit leaves nothing half done.
    commit(change, keepPlaying = false) {
        if (this.locked) return this.notify(this.locked, "error");
        const before = JSON.stringify(this.project), next = JSON.parse(before);
        const result = change(next);
        dropUnusedAssets(next);
        if (JSON.stringify(next) === before) return result;
        next.revision = this.project.revision + 1;
        this.history.push(before);
        this.adopt(next, keepPlaying);
        return result;
    }

    adopt(project, keepPlaying = false) {
        if (!keepPlaying) this.stop();
        this.project = project;
        this.refresh();
        this.setPlayhead(Math.min(this.playhead, this.timeline.total_frames));
        this.save();
    }

    undo() { this.travel("undo"); }
    redo() { this.travel("redo"); }

    travel(direction) {
        const text = this.history[direction](JSON.stringify(this.project));
        if (!text) return;
        const project = JSON.parse(text), switched = project.project_id !== this.project.project_id;
        project.revision = this.project.revision + 1;
        if (switched) this.forget();
        this.adopt(project);
        if (switched) this.loadRuns();
    }

    replaceProject(project) {
        this.locked = null;
        this.history.push(JSON.stringify(this.project));
        this.forget();
        this.selection = { kind: "shot", id: project.shots[0]?.id ?? null };
        this.zoom = null;
        this.adopt(openProject(JSON.stringify(project)));
        this.loadRuns();
    }

    refresh() {
        this.drafts = null;
        this.timeline = compileTimeline(this.project);
        this.spans = new Map(this.timeline.shots.map((span) => [span.shot_id, span]));
        const { kind, id } = this.selection;
        if (kind === "shot" && !findById(this.project.shots, id) || kind === "music" && !findById(this.project.music_tracks, id)) this.selection = { kind: "shot", id: this.project.shots[0]?.id ?? null };
        this.check();
        this.render();
    }

    select(kind, id) {
        this.selection = { kind, id };
        this.tab = "details";
        this.render();
    }

    get selectedShot() {
        return this.selection.kind === "shot" ? findById(this.project.shots, this.selection.id) : undefined;
    }

    chooseModel(id) {
        const before = this.profile, next = this.profiles.find((profile) => profile.id === id);
        this.commit((project) => {
            // Settings with the same meaning carry over; file choices belong to the old model.
            const settings = Object.fromEntries(Object.entries(project.model.settings).filter(([key]) => key in next.settings && before && before.settings[key] !== project.model.settings[key]));
            project.model = { profile_id: id, profile_version: next.version, components: {}, settings };
        });
        this.tab = "checks";
        this.changedFrom = before && before.id !== id ? before.name : null;
        this.render();
    }

    // Ask the server what would render now, shortly after the last edit.
    check() {
        clearTimeout(this.checkTimer);
        this.checkTimer = setTimeout(async () => {
            const asked = (this.checkRequest = {}), report = await this.request("/preflight", this.project);
            if (this.checkRequest !== asked || this.disposed) return;
            this.report = report.error ? { issues: [{ level: "error", message: report.error }], shots: [], changes: [], clips: {}, ready: false } : report;
            this.render();
        }, 350);
    }

    notify(message, level = "info") {
        this.notice.hidden = !message;
        this.notice.className = `gtl-notice gtl-${level}`;
        this.notice.replaceChildren(h("span", {}, message), button("Dismiss", () => { this.notice.hidden = true; }));
    }

    // ---- layout ----

    build() {
        // The model list stays in place, so redrawing the header never closes it while it is open.
        this.modelSelect = h("select.input.model-select", { dataset: { key: "model" }, onchange: () => this.chooseModel(this.modelSelect.value) });
        this.headerRest = h("div.header-rest");
        this.header = h("div.header", {}, field("Video model", this.modelSelect), this.headerRest);
        this.notice = h("div.notice", { hidden: true, role: "status" });
        this.video = h("video", { playsInline: true, preload: "auto", hidden: true });
        this.still = h("img", { alt: "", hidden: true });
        this.monitorText = h("div.monitor-text");
        this.monitorLabel = h("div.monitor-label");
        this.monitor = h("div.monitor", {}, this.video, this.still, this.monitorText, this.monitorLabel);
        this.inspector = h("div.inspector");
        this.transportBar = h("div.transport");
        this.clock = h("output.clock", { ariaLabel: "Playhead position" });
        this.playButton = button("▶ Play", () => this.toggle(), { title: "Play or pause (Space)", className: "gtl-button gtl-play" });
        this.labels = h("div.labels");
        this.ruler = h("canvas.ruler", { title: "Click or drag to move the playhead" });
        this.lanes = h("div.lanes");
        this.head = h("div.playhead");
        this.surface = h("div.surface", {}, this.lanes, this.head);
        this.scroller = h("div.scroller", { tabIndex: 0, ariaLabel: "Timeline. Space plays, arrow keys step frames." }, this.surface);
        this.tracks = h("div.tracks", {}, this.labels, this.scroller);
        // The message line sits below the tracks, so it never moves them during a drag.
        this.root = h("div.editor", {}, this.header, this.tracks, this.transportBar, this.notice, h("div.lower", {}, this.monitor, this.inspector));
        isolate(this.root);
        this.root.addEventListener("keydown", (event) => this.onKey(event));
        // Fields commit on change; until then the typed text lives only in the field.
        this.root.addEventListener("input", (event) => { this.pending = event.target; });
        this.root.addEventListener("change", () => { this.pending = null; });
        this.ruler.addEventListener("pointerdown", (event) => this.scrubFrom(event));
        this.scroller.addEventListener("scroll", () => this.drawCanvases());
        this.scroller.addEventListener("wheel", (event) => this.onWheel(event), { passive: false });
        this.root.addEventListener("dragover", (event) => event.preventDefault());
        this.root.addEventListener("drop", (event) => {
            event.preventDefault();
            const audio = Array.from(event.dataTransfer.files).filter((file) => file.type.startsWith("audio/"));
            if (audio.length) this.addMusic(audio, event);
            else if (event.dataTransfer.files.length) this.notify("Drop images inside a shot's prompt editor. Music files can be dropped here.");
        });
    }

    // A run update redraws only what shows runs, so fields being edited stay as they are.
    render(full = true) {
        this.fullRender ||= full;
        if (this.drawing || this.disposed) return;
        this.drawing = requestAnimationFrame(() => {
            this.drawing = null;
            const active = this.root.contains(document.activeElement) ? document.activeElement : null, key = active?.dataset.key;
            this.zoom ??= this.fitZoom();
            if (this.fullRender) {
                this.renderHeader();
                this.renderInspector();
                this.renderTransport();
            } else {
                this.headerRest.querySelector('[data-key="generate"]').replaceWith(this.generateButton());
                if (this.tab === "results" || this.tab === "details" && this.shownRun !== this.runKey()) this.renderInspector();
            }
            this.fullRender = false;
            this.renderTracks();
            this.syncPlayhead();
            const next = key && this.root.querySelector(`[data-key="${CSS.escape(key)}"]`);
            // A field with uncommitted text keeps its own element, so the text and caret survive.
            if (next && next !== active && active === this.pending) next.replaceWith(active);
            (active === this.pending ? active : next)?.focus({ preventScroll: true });
        });
    }

    renderHeader() {
        const { project } = this;
        this.renderModels();
        this.headerRest.replaceChildren(
            button("Model files…", () => new ModelPicker(this), { dataset: { key: "models" }, title: "Search the models and see which files each one needs" }),
            field("Project", h("input.input", { value: project.name, dataset: { key: "name" }, onchange: (event) => this.commit((next) => { next.name = event.target.value.trim() || "Untitled"; }) })),
            this.input("width", "Width", project.output.width, (next, value) => { next.output.width = Math.max(64, Math.floor(value / 2) * 2); }, { step: 2 }),
            this.input("height", "Height", project.output.height, (next, value) => { next.output.height = Math.max(64, Math.floor(value / 2) * 2); }, { step: 2 }),
            this.input("fps", "FPS", this.fps, (next, value) => this.changeFps(next, value), { min: 1, max: 240, title: "Keeps every shot's length in seconds, rounded to whole frames" }),
            this.input("seed", "Seed", project.seed, (next, value) => { next.seed = Math.max(0, Math.round(value)); }, { min: 0 }),
            h("div.spacer"),
            button("↶", () => this.undo(), { title: "Undo (Ctrl+Z)", ariaLabel: "Undo", disabled: !this.history.past.length, dataset: { key: "undo" } }),
            button("↷", () => this.redo(), { title: "Redo (Ctrl+Shift+Z)", ariaLabel: "Redo", disabled: !this.history.future.length, dataset: { key: "redo" } }),
            button("Import", () => this.importProject(), { title: "Open a project archive (.zip), a project or an older Smart Timeline plan (.json)" }),
            button("Export", () => this.exportProject(), { title: "Save the project with copies of its images and music" }),
            button(this.expanded ? "Close Editor" : "Expand Editor", () => this.toggleExpanded?.(), { dataset: { key: "expand" } }),
            this.generateButton());
    }

    generateButton() {
        return this.run?.status === "running" ? button(this.cancelling ? "Cancelling…" : "Cancel", () => this.cancelRun(), { disabled: !!this.cancelling, dataset: { key: "generate" } })
            : button("Generate", () => this.generate(), { className: "gtl-button gtl-primary", disabled: !!this.starting, dataset: { key: "generate" }, title: "Render every shot, save each one, then build the film" });
    }

    renderModels() {
        const { profile_id: id } = this.project.model, { profile, profiles } = this, shown = JSON.stringify([id, profiles.map((item) => [item.id, item.status])]);
        this.modelSelect.className = `gtl-input gtl-model-select gtl-${profile?.status ?? "missing"}`;
        this.modelSelect.title = profile ? { ready: "Ready locally", missing: "Files are missing. See Model files.", unavailable: "ComfyUI nodes are missing. See Model files." }[profile.status] : "Choose a local video model";
        if (this.shownModels === shown) return;
        this.shownModels = shown;
        this.modelSelect.replaceChildren(...(profile ? [] : [h("option", { value: id, disabled: true }, id || "Choose a model…")]), ...MODEL_SECTIONS.flatMap(([label, test]) => {
            const entries = profiles.filter(test);
            return entries.length ? [h("optgroup", { label }, entries.map((item) => h("option", { value: item.id }, item.name)))] : [];
        }));
        this.modelSelect.value = id;
    }

    changeFps(project, fps) {
        const before = projectFps(project), next = Math.max(1, Math.min(240, Math.round(fps))), convert = (frames) => Math.round(frames * next / before);
        project.fps.numerator = next;
        for (const shot of project.shots) shot.editorial_frames = Math.max(1, convert(shot.editorial_frames));
        for (const transition of project.transitions) if (transition.frames) transition.frames = Math.max(1, convert(transition.frames));
        for (const track of project.music_tracks) track.start_frame = convert(track.start_frame);
        project.markers = [...new Set(project.markers.map(convert))];
    }

    renderTransport() {
        const toggle = (key, label, title) => h("label.check", { title }, h("input", { type: "checkbox", checked: this[key], dataset: { key }, onchange: (event) => { this[key] = event.target.checked; } }), label);
        const tool = (key, label, title) => button(label, () => { this.tool = key; this.render(); }, { title, ariaPressed: String(this.tool === key), dataset: { key: `tool-${key}` } });
        this.transportBar.replaceChildren(this.playButton, button("■ Stop", () => { this.stop(); this.setPlayhead(0); }, { title: "Stop and return to the start", dataset: { key: "stop" } }),
            button("◀|", () => this.stepFrames(-1), { title: "Back one frame (Left)", ariaLabel: "Back one frame", dataset: { key: "back" } }), button("|▶", () => this.stepFrames(1), { title: "Forward one frame (Right)", ariaLabel: "Forward one frame", dataset: { key: "forward" } }),
            this.clock, h("div.group", { role: "group", ariaLabel: "Trim tool" }, tool("ripple", "Ripple", "Edge drags change a shot's length and move later shots"), tool("roll", "Roll", "Edge drags move the cut between two shots; the project length stays")),
            toggle("snap", "Snap", "Snap to cuts, markers and the playhead"), toggle("scrubAudio", "Scrub audio", "Hear the music while dragging the playhead"),
            button("Marker", () => this.toggleMarker(), { title: "Add or remove a marker at the playhead (M)", dataset: { key: "marker" } }), h("div.spacer"),
            button("−", () => this.setZoom(this.zoom / 1.4), { title: "Zoom out", ariaLabel: "Zoom out", dataset: { key: "zoom-out" } }), button("+", () => this.setZoom(this.zoom * 1.4), { title: "Zoom in (Ctrl+wheel)", ariaLabel: "Zoom in", dataset: { key: "zoom-in" } }), button("Fit", () => this.setZoom(this.fitZoom()), { title: "Show the whole project", dataset: { key: "fit" } }));
    }

    fitZoom() {
        const width = this.scroller.clientWidth;
        return width ? Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, (width - TAIL_PIXELS) / Math.max(24, this.timeline.total_frames))) : null;
    }

    setZoom(zoom, anchor = this.playhead) {
        if (!zoom) return;
        const offset = anchor * this.zoom - this.scroller.scrollLeft;
        this.zoom = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, zoom));
        this.surface.style.width = `${this.surfaceWidth()}px`;
        this.scroller.scrollLeft = anchor * this.zoom - offset;
        this.render();
    }

    surfaceWidth() {
        return Math.max(this.scroller.clientWidth, this.timeline.total_frames * this.zoom + TAIL_PIXELS);
    }

    // ---- tracks ----

    renderTracks() {
        const { project } = this, shown = this.preview ?? { project, timeline: this.timeline };
        const spans = shown.timeline.shots;
        const at = (frame) => `${frame * this.zoom}px`;
        this.surface.style.width = `${this.surfaceWidth()}px`;
        const music = project.music_tracks;
        this.labels.replaceChildren(h("div.label.shots-row", {}, "Shots", button("+ Add", () => this.addShotAfter(), { title: "Add a shot after the selected one", dataset: { key: "add-shot" } })), h("div.label.ruler-label", {}, "Time"), h("div.label.transitions-row", {}, "Transitions"), h("div.label.prompts-row", {}, "Prompts", h("span.muted", {}, "References")),
            ...music.map((track) => h("button.label.music-row", { type: "button", onclick: () => this.select("music", track.id), title: findAsset(project, track.asset_id).label, dataset: { key: `music-label-${track.id}` } }, h("span.clip", {}, `♪ ${findAsset(project, track.asset_id).label}`), track.mute ? h("span.muted", {}, "muted") : h("span.muted", {}, `${track.gain_db} dB`))),
            h("div.label.add-music-row", {}, button("+ Music", () => this.pickMusic(), { title: "Add a music file", dataset: { key: "add-music" } })));

        this.drafts ??= new Set(project.shots.filter((shot) => localStorage.getItem(draftKey(project, shot.id)) !== null).map((shot) => shot.id));
        const blocks = [], prompts = [], cells = [];
        for (const span of spans) {
            const shot = findById(shown.project.shots, span.shot_id);
            const shift = this.preview?.shift?.id === shot.id ? this.preview.shift.frames : 0;
            const left = at(span.start + shift), width = `${Math.max(2, shot.editorial_frames * this.zoom)}px`;
            blocks.push(this.shotBlock(shot, span, left, width));
            prompts.push(this.promptCard(shot, left, width));
        }
        spans.slice(1).forEach((span, index) => cells.push(this.transitionCell(findById(shown.project.shots, spans[index].shot_id), findById(shown.project.shots, span.shot_id), span, shown)));
        const marker = this.insertion === undefined || this.insertion === null ? null : h("div.insertion", { style: { left: at(this.insertion) } });
        const disabled = project.shots.filter((shot) => shot.enabled === false);
        this.lanes.replaceChildren(
            h("div.lane.shots-row", {}, blocks, marker, spans.length ? h("button.append", { type: "button", style: { left: at(shown.timeline.total_frames) }, title: "Add a shot at the end", ariaLabel: "Add a shot at the end", onclick: () => this.insertShot(project.shots.length), dataset: { key: "append-shot" } }, "+") : h("div.empty", {}, project.shots.length ? "Every shot is disabled. Enable one in the inspector." : "No shots yet. Use + Add to create one.")),
            this.ruler, h("div.lane.transitions-row", {}, cells), h("div.lane.prompts-row", {}, prompts), ...music.map((track) => this.musicLane(track, shown.timeline.total_frames)),
            h("div.lane.add-music-row", {}, disabled.length ? h("div.off-shots", {}, h("span.muted", {}, "Disabled:"), disabled.map((shot) => button(shot.name, () => this.select("shot", shot.id), { dataset: { key: `off-${shot.id}` } }))) : null));
        this.drawCanvases();
    }

    references(shot) {
        return shot.references.map((reference) => ({ url: this.viewUrl(findAsset(this.project, reference.asset_id)), label: `${reference.tag} · ${{ first_frame: "First frame", last_frame: "Last frame", reference: "Reference" }[reference.role]}` }));
    }

    view(shot, index) {
        new ImageViewer(this, this.references(shot), index, () => this.openShot(shot.id));
    }

    endpoint(shot, role, label) {
        const index = shot.references.findIndex((reference) => reference.role === role);
        if (index < 0) return h("span.endpoint.none", { title: `No ${label.toLowerCase()} assigned. Double-click to open the shot editor.` }, label);
        return h("button.endpoint", { type: "button", title: `Assigned ${label.toLowerCase()}. Click to enlarge.`, onclick: (event) => { event.stopPropagation(); this.view(shot, index); }, dataset: { key: `${role}-${shot.id}` } },
            h("img", { src: this.references(shot)[index].url, alt: label, draggable: false }), h("span", {}, label));
    }

    shotBlock(shot, span, left, width) {
        const status = shotStatus(shot, this), selected = this.selection.kind === "shot" && this.selection.id === shot.id;
        const length = `${shot.editorial_frames} f · ${seconds(shot.editorial_frames, this.fps)}`;
        const pixels = shot.editorial_frames * this.zoom;
        const grip = Math.max(3, Math.min(18, pixels / 5));
        const handle = (side, arrow) => h(`div.handle.${side}`, { style: { width: `${grip}px` }, title: this.tool === "roll" ? "Roll this cut" : "Drag to change the length", onpointerdown: (event) => this.trimFrom(event, shot.id, side) }, grip > 8 ? arrow : null);
        return h(`div.shot${selected ? ".selected" : ""}${this.tool === "roll" ? ".roll" : ""}`, {
            style: { left, width }, tabIndex: 0, role: "button", ariaPressed: String(selected), dataset: { key: `shot-${shot.id}`, shot: shot.id, status },
            ariaLabel: `${shot.name}, ${length}, starts at frame ${span.start}, ${status}`, title: `${shot.name}\n${length}\nFrames ${span.start} to ${span.end}\n${status}`,
            onpointerdown: (event) => this.moveFrom(event, shot.id), onclick: () => this.select("shot", shot.id), ondblclick: () => this.openShot(shot.id),
        }, handle("left", "‹"), h("div.shot-body", { style: { left: `${grip}px`, right: `${grip}px` } },
            h("div.shot-line", {}, pixels > 34 ? h("strong.clip", {}, shot.name) : null, h("div.spacer"), pixels > 110 ? h("button.remove", { type: "button", title: "Delete this shot. Its media files are kept.", ariaLabel: `Delete ${shot.name}`, onpointerdown: (event) => event.stopPropagation(), onclick: (event) => { event.stopPropagation(); this.removeShot(shot.id); }, dataset: { key: `remove-${shot.id}` } }, "✕") : null),
            h("div.shot-line", {}, pixels > 80 ? h("span.length.clip", {}, length) : null, h("div.spacer"), pixels > 190 ? h("span.status", { dataset: { status } }, status) : h("span.status.dot", { dataset: { status } })),
            pixels > 80 ? h("div.frames", {}, this.endpoint(shot, "first_frame", "First frame"), this.endpoint(shot, "last_frame", "Last frame")) : null), handle("right", "›"));
    }

    promptCard(shot, left, width) {
        const text = activePrompt(shot), broken = hasRemovedTag(text);
        return h("div.card", { style: { left, width } },
            h(`button.card-text${broken ? ".broken" : ""}`, { type: "button", title: "Open the shot editor", onclick: () => this.openShot(shot.id), dataset: { key: `prompt-${shot.id}` } },
                h("span.card-lines", {}, this.drafts.has(shot.id) ? h("em", {}, "Unapplied draft. ") : null, text.trim() || "Click to write a prompt")),
            h("div.strip", {}, shot.references.length > 2 ? h("span.muted", {}, String(shot.references.length)) : null, this.references(shot).map((item, index) => h("button.strip-item", { type: "button", title: `${item.label}. Click to enlarge.`, onclick: () => this.view(shot, index), dataset: { key: `ref-${shot.references[index].binding_id}` } },
                h("img", { src: item.url, alt: item.label, draggable: false, loading: "lazy" }), h("span", {}, shot.references[index].tag.replace("@image", "@"))))));
    }

    transitionCell(from, to, span, shown) {
        const transition = transitionBetween(shown.project, from.id, to.id), active = transition && transition.treatment !== "cut";
        const range = active && shown.timeline.transitions.find((item) => item.id === transition.id);
        const room = Math.min(130, from.editorial_frames * this.zoom, to.editorial_frames * this.zoom) - 6;
        const width = Math.max(22, room, range ? (range.end - range.start) * this.zoom : 0), center = range ? (range.start + range.end) / 2 : span.start;
        const name = TREATMENTS.find(([key]) => key === (transition?.treatment ?? "cut"))[1];
        return h(`button.transition${active ? ".active" : ""}${active && !range ? ".broken" : ""}`, { type: "button", style: { left: `${center * this.zoom - width / 2}px`, width: `${width}px` }, dataset: { key: `transition-${from.id}-${to.id}` },
            title: `${from.name} → ${to.name}: ${name}${active ? `, ${transition.frames} frames` : ""}${active && !range ? ". It does not fit its shots." : ""}\n${transition?.prompt ?? ""}`, ariaLabel: `Transition from ${from.name} to ${to.name}: ${name}`,
            onclick: () => new TransitionDialog(this, from.id, to.id) }, ...(width < 90 ? [active ? "◆" : "+"] : active ? [h("strong.clip", {}, name), h("span.clip", {}, transition.treatment === "bridge" ? transition.prompt || "Click to write a prompt" : `${transition.frames} frames`)]
                : [h("span.clip", {}, "+ Transition"), transition?.prompt ? h("span.clip", {}, "text not used") : null]));
    }

    musicLane(track, totalFrames) {
        const region = this.musicRange(track, totalFrames), selected = this.selection.kind === "music" && this.selection.id === track.id;
        const peaks = this.peaks.get(track.asset_id);
        const handle = (side) => h(`div.handle.${side}`, { title: "Drag to trim the music", onpointerdown: (event) => this.musicFrom(event, track.id, side) });
        return h("div.lane.music-row", {}, h("canvas.wave", { dataset: { track: track.id } }), region ? h(`div.region${selected ? ".selected" : ""}${track.mute ? ".muted-region" : ""}`, {
            style: { left: `${region.start * this.fps * this.zoom}px`, width: `${Math.max(4, region.length * this.fps * this.zoom)}px` }, tabIndex: 0, role: "button", dataset: { key: `music-${track.id}` }, title: `${findAsset(this.project, track.asset_id).label}\nDrag to move. Shot edits do not move music.`, ariaLabel: `Music ${findAsset(this.project, track.asset_id).label}`,
            onpointerdown: (event) => this.musicFrom(event, track.id, "move"), onclick: () => this.select("music", track.id),
        }, handle("left"), handle("right")) : h("div.empty", {}, peaks?.error ?? (peaks ? "Outside the project" : "Reading the waveform…")));
    }

    // Show muted tracks too, so they can still be edited.
    musicRange(track, totalFrames) {
        const peaks = this.loadPeaks(track), moved = this.musicPreview?.id === track.id ? this.musicPreview : track;
        return peaks?.duration ? musicRegion(moved, peaks.duration, this.fps, totalFrames) : null;
    }

    loadPeaks(track) {
        const id = track.asset_id;
        if (!this.peaks.has(id)) {
            this.peaks.set(id, null);
            this.request(this.mediaPath("/peaks", findAsset(this.project, id))).then((result) => {
                this.peaks.set(id, result);
                this.render();
            });
        }
        return this.peaks.get(id);
    }

    drawCanvases() {
        const left = this.scroller.scrollLeft, width = this.scroller.clientWidth, ratio = window.devicePixelRatio || 1;
        const prepare = (canvas, height) => {
            canvas.width = Math.max(1, Math.round(width * ratio));
            canvas.height = Math.round(height * ratio);
            canvas.style.width = `${width}px`;
            const context = canvas.getContext("2d");
            context.scale(ratio, ratio);
            return context;
        };
        this.drawRuler(prepare(this.ruler, 28), left, width);
        const totalFrames = (this.preview ?? this).timeline.total_frames;
        for (const canvas of this.lanes.querySelectorAll(".gtl-wave")) {
            const track = findById(this.project.music_tracks, canvas.dataset.track), region = this.musicRange(track, totalFrames);
            const context = prepare(canvas, 54);
            if (region) this.drawWave(context, this.musicPreview?.id === track.id ? this.musicPreview : track, region, left, width);
        }
    }

    drawRuler(context, left, width) {
        const { fps, zoom } = this;
        const steps = [...[1, 2, 3, 5, 6, 10, 12, 15, 30].filter((step) => step < fps && fps % step === 0), ...[1, 2, 5, 10, 15, 30, 60, 120, 300, 600].map((value) => value * fps)];
        const major = steps.find((step) => step * zoom >= 84) ?? steps.at(-1), minor = steps.find((step) => step * zoom >= 9 && major % step === 0) ?? major;
        context.font = "11px sans-serif";
        context.textBaseline = "top";
        for (let frame = Math.floor(left / zoom / minor) * minor; frame * zoom < left + width; frame += minor) {
            const x = Math.round(frame * zoom - left) + 0.5, labelled = frame % major === 0;
            context.fillStyle = labelled ? "#8b93a1" : "#4c535f";
            context.fillRect(x, labelled ? 14 : 21, 1, 14);
            if (labelled) {
                context.fillStyle = "#c9ced6";
                context.fillText(`${(frame / fps).toFixed(major < fps ? 2 : 0)}s · ${frame}`, x + 3, 2);
            }
        }
        const end = this.timeline.total_frames * zoom - left;
        context.fillStyle = "rgba(255,255,255,.06)";
        context.fillRect(end, 0, Math.max(0, width - end), 28);
        context.fillStyle = "#f2b84b";
        for (const marker of this.project.markers) {
            const x = marker * zoom - left;
            context.beginPath();
            context.moveTo(x - 5, 15);
            context.lineTo(x + 5, 15);
            context.lineTo(x, 27);
            context.fill();
        }
    }

    // Draws the measured peaks of the part that will be heard, scaled by its gain.
    drawWave(context, track, region, left, width) {
        const { peaks, per_second: rate } = this.peaks.get(track.asset_id), pixels = this.zoom * this.fps;
        const gain = track.mute ? 0.35 : Math.min(2, 10 ** (track.gain_db / 20)), first = Math.max(0, Math.floor(region.start * pixels - left)), last = Math.min(width, (region.start + region.length) * pixels - left);
        context.fillStyle = track.mute ? "#5b6270" : "#58b6a6";
        for (let x = first; x < last; x++) {
            const position = (x + left) / pixels - region.start;
            if (position < 0) continue;
            const source = region.offset + (position % region.source), from = Math.floor(source * rate), to = Math.max(from + 1, Math.floor((source + 1 / pixels) * rate));
            let low = 0, high = 0;
            for (let index = from; index < to && index < peaks.length; index++) {
                low = Math.min(low, peaks[index][0]);
                high = Math.max(high, peaks[index][1]);
            }
            const top = 27 - Math.min(1, high * gain) * 25, bottom = 27 - Math.max(-1, low * gain) * 25;
            context.fillRect(x, top, 1, Math.max(1, bottom - top));
        }
    }

    // ---- dragging ----

    // Pointer position as a timeline frame. The node graph can scale this element, so measure it.
    frameAt(event) {
        const box = this.surface.getBoundingClientRect();
        return (event.clientX - box.left) * (this.surface.offsetWidth / box.width) / this.zoom;
    }

    snapTargets() {
        return this.snap ? [...this.project.markers, Math.round(this.playhead)] : [];
    }

    snapped(frame, targets) {
        return snapFrame(frame, targets, this.snap ? SNAP_PIXELS / this.zoom : 0);
    }

    showEdit(change, shift) {
        const project = structuredClone(this.project);
        change(project);
        this.preview = { project, timeline: compileTimeline(project), shift };
        this.render();
    }

    endEdit(change) {
        this.preview = null;
        this.insertion = null;
        this.musicPreview = null;
        if (change) this.commit(change);
        this.notify("");
        this.render();
    }

    trimFrom(event, shotId, side) {
        if (event.button !== 0) return;
        event.stopPropagation();
        this.select("shot", shotId);
        const span = this.spans.get(shotId), grab = this.frameAt(event), edge = side === "left" ? span.start : span.end;
        const enabled = this.timeline.shots, index = enabled.findIndex((item) => item.shot_id === shotId);
        const rollId = this.tool === "roll" ? enabled[side === "left" ? index - 1 : index]?.shot_id : null;
        if (this.tool === "roll" && (!rollId || (side === "right" && index === enabled.length - 1))) return this.notify("Roll moves a cut between two shots, and there is no shot on that side.");
        let change = null;
        const move = (next) => {
            const target = this.snapped(edge + this.frameAt(next) - grab, this.snapTargets()), delta = target - edge, frames = span.end - span.start;
            if (rollId) {
                change = (project) => rollCut(project, rollId, delta);
                this.showEdit(change);
                const cut = this.preview.timeline.shots.find((item) => item.shot_id === rollId);
                this.notify(`Cut at frame ${cut.end} · ${seconds(cut.end, this.fps)} · ${cut.end - cut.start} f | ${this.preview.timeline.total_frames - cut.end} f to the end`);
                return;
            }
            const length = Math.max(1, side === "left" ? frames - delta : frames + delta);
            change = (project) => setDuration(project, shotId, length);
            // A left edge keeps the shot's end still while dragging; the sequence closes up on release.
            this.showEdit(change, side === "left" ? { id: shotId, frames: frames - length } : null);
            this.notify(`${length} f · ${seconds(length, this.fps)} · project ${this.preview.timeline.total_frames} f · ${seconds(this.preview.timeline.total_frames, this.fps)}`);
        };
        followPointer(event, { move, end: () => this.endEdit(change), cancel: () => this.endEdit() });
    }

    moveFrom(event, shotId) {
        if (event.button !== 0) return;
        const startX = event.clientX;
        let before;
        const move = (next) => {
            if (before === undefined && Math.abs(next.clientX - startX) < DRAG_START) return;
            const frame = this.frameAt(next), target = this.timeline.shots.find((span) => frame < (span.start + span.end) / 2);
            before = target?.shot_id ?? null;
            this.insertion = target ? target.start : this.timeline.total_frames;
            this.render();
        };
        followPointer(event, { move, cancel: () => this.endEdit(), end: () => {
            if (before === undefined) return this.focusShot(shotId);
            this.selection = { kind: "shot", id: shotId };
            this.endEdit((project) => moveShot(project, shotId, before));
        } });
    }

    focusShot(shotId) {
        this.root.querySelector(`[data-key="shot-${shotId}"]`)?.focus({ preventScroll: true });
        this.select("shot", shotId);
    }

    musicFrom(event, trackId, part) {
        if (event.button !== 0) return;
        event.stopPropagation();
        this.select("music", trackId);
        const track = findById(this.project.music_tracks, trackId), { duration } = this.peaks.get(track.asset_id), { fps } = this;
        const grab = this.frameAt(event), out = track.trim_out ?? duration, region = this.musicRange(track, this.timeline.total_frames);
        const cuts = [0, ...this.timeline.shots.map((span) => span.end), ...this.snapTargets()];
        let values = null;
        const move = (next) => {
            const delta = this.frameAt(next) - grab;
            if (values === null && Math.abs(delta * this.zoom) < DRAG_START) return;
            if (part === "move") {
                values = { start_frame: this.snapped(track.start_frame + delta, cuts) };
            } else if (part === "left") {
                // The audio under the pointer stays where it is; only the region's start moves.
                const start = Math.max(track.start_frame - Math.floor(track.trim_in * fps), Math.min(track.start_frame + Math.ceil((out - track.trim_in) * fps) - 1, this.snapped(track.start_frame + delta, cuts)));
                values = { start_frame: start, trim_in: Math.max(0, track.trim_in + (start - track.start_frame) / fps) };
            } else {
                const end = this.snapped((region.start + region.length) * fps + delta, cuts), length = Math.max(1, end - track.start_frame) / fps;
                values = { trim_out: track.trim_in + length >= duration ? null : track.trim_in + length };
            }
            this.musicPreview = { ...track, ...values };
            this.notify(`Music from ${seconds(this.musicPreview.start_frame, fps)} · source ${this.musicPreview.trim_in.toFixed(3)} s to ${(this.musicPreview.trim_out ?? duration).toFixed(3)} s`);
            this.render();
        };
        followPointer(event, { move, cancel: () => this.endEdit(), end: () => (values ? this.endEdit((project) => Object.assign(findById(project.music_tracks, trackId), values)) : this.render()) });
    }

    onWheel(event) {
        event.preventDefault();
        if (event.ctrlKey || event.metaKey) this.setZoom(this.zoom * (event.deltaY < 0 ? 1.15 : 1 / 1.15), this.frameAt(event));
        else if (event.shiftKey || Math.abs(event.deltaX) > Math.abs(event.deltaY)) this.scroller.scrollLeft += event.deltaX || event.deltaY;
        else this.tracks.scrollTop += event.deltaY;
    }

    // ---- playback ----

    get score() {
        return { project: this.project, totalFrames: this.timeline.total_frames, fps: this.fps };
    }

    toggle() {
        if (this.transport.playing) this.pause();
        else this.play();
    }

    async play() {
        const from = this.playhead >= this.timeline.total_frames ? 0 : Math.floor(this.playhead);
        this.playButton.textContent = "… Loading";
        let started;
        try {
            started = await this.transport.play(this.score, from);
        } catch (error) {
            this.stop();
            return this.notify(`Sound could not start: ${error.message}`, "error");
        }
        if (!started || this.disposed) return;
        this.playButton.textContent = "❚❚ Pause";
        const follow = () => {
            const frame = this.transport.position();
            if (frame === null) return;
            if (frame >= this.timeline.total_frames) {
                this.stop();
                return this.setPlayhead(this.timeline.total_frames);
            }
            this.setPlayhead(frame, true);
            this.animation = requestAnimationFrame(follow);
        };
        follow();
    }

    pause() {
        const frame = this.transport.position();
        this.stop();
        if (frame !== null) this.setPlayhead(Math.floor(Math.min(frame, this.timeline.total_frames)));
    }

    stop() {
        cancelAnimationFrame(this.animation);
        this.transport.stop();
        this.video.pause();
        this.playButton.textContent = "▶ Play";
    }

    stepFrames(count) {
        if (this.transport.playing) this.pause();
        this.seek(Math.max(0, Math.min(this.timeline.total_frames, Math.floor(this.playhead) + count)));
    }

    seek(frame) {
        this.setPlayhead(frame);
        if (this.scrubAudio) this.transport.scrub(this.score, frame).catch((error) => this.notify(`Sound could not start: ${error.message}`, "error"));
    }

    scrubFrom(event) {
        if (event.button !== 0) return;
        const resume = this.transport.playing;
        this.stop();
        this.scroller.focus({ preventScroll: true });
        const move = (next) => {
            const frame = Math.max(0, Math.min(this.timeline.total_frames, Math.round(this.frameAt(next))));
            if (frame !== this.playhead || next === event) this.seek(frame);
        };
        const end = () => {
            this.transport.silenceGrains();
            if (resume) this.play();
        };
        move(event);
        followPointer(event, { move, end, cancel: end });
    }

    setPlayhead(frame, playing = false) {
        this.playhead = frame;
        this.syncPlayhead(playing);
    }

    syncPlayhead(playing = this.transport.playing) {
        const frame = Math.floor(this.playhead), { total_frames: total } = this.timeline;
        const x = this.playhead * (this.zoom ?? 0);
        this.head.style.transform = `translateX(${x}px)`;
        this.clock.textContent = `${timecode(frame, this.fps)} · ${seconds(frame, this.fps)} · frame ${frame} of ${total} · project ${seconds(total, this.fps)}`;
        if (playing) {
            const { scrollLeft, clientWidth } = this.scroller;
            if (x > scrollLeft + clientWidth - 30 || x < scrollLeft) this.scroller.scrollLeft = x - 60;
        }
        this.syncMonitor(Math.min(frame, total - 1), playing);
    }

    // Finished clips that still match the project play here; everything else is a labelled storyboard.
    syncMonitor(frame, playing) {
        const span = this.timeline.shots.findLast((item) => item.start <= frame), shot = span && findById(this.project.shots, span.shot_id);
        const clip = shot && this.report?.clips?.[shot.id], { options } = this.project;
        const show = (element) => { for (const item of [this.video, this.still, this.monitorText]) item.hidden = item !== element; };
        if (!shot) {
            show(this.monitorText);
            this.monitorText.textContent = "";
            this.monitorLabel.textContent = "No shot here";
            this.video.pause();
            return;
        }
        if (clip?.state === "complete") {
            const url = this.outputUrl(clip.file), time = (frame - span.start + 0.5) / this.fps;
            if (this.videoUrl !== url) {
                this.videoUrl = url;
                this.video.src = url;
                this.video.currentTime = time;
            }
            this.video.muted = options.generated_audio === "mute" || options.include_music_in_segments;
            this.video.volume = Math.min(1, 10 ** (options.generated_audio_gain_db / 20));
            if (Math.abs(this.video.currentTime - time) > (playing ? 0.12 : 0.4 / this.fps)) this.video.currentTime = time;
            if (playing && this.video.paused && time < this.video.duration) this.video.play().catch(() => {});
            if (!playing) this.video.pause();
            show(this.video);
            this.monitorLabel.textContent = `${shot.name} · rendered clip`;
            return;
        }
        this.video.pause();
        const image = shot.references[0];
        if (image) {
            const url = this.viewUrl(findAsset(this.project, image.asset_id));
            if (this.still.src !== new URL(url, location.href).href) this.still.src = url;
            show(this.still);
        } else {
            this.monitorText.textContent = activePrompt(shot) || "No prompt yet";
            show(this.monitorText);
        }
        this.monitorLabel.textContent = `${shot.name} · storyboard${clip?.state === "stale" ? ", the rendered clip is out of date" : ", not rendered yet"}`;
    }

    // Markers can be placed while listening, so this edit must not stop the music.
    toggleMarker() {
        const frame = Math.floor(this.playhead);
        this.commit((project) => {
            project.markers = project.markers.includes(frame) ? project.markers.filter((marker) => marker !== frame) : [...project.markers, frame].sort((a, b) => a - b);
        }, true);
    }

    // ---- shots ----

    addShotAfter(offset = 1) {
        const index = this.project.shots.findIndex((shot) => shot.id === this.selection.id);
        this.insertShot(index < 0 ? this.project.shots.length : index + offset);
    }

    // A new shot is as long as the selected one.
    insertShot(index) {
        const shot = this.commit((project) => addShot(project, index, this.selectedShot?.editorial_frames ?? 3 * this.fps));
        if (shot) this.select("shot", shot.id);
    }

    removeShot(id) {
        const index = this.project.shots.findIndex((shot) => shot.id === id);
        this.commit((project) => deleteShot(project, id));
        localStorage.removeItem(draftKey(this.project, id));
        this.select("shot", (this.project.shots[index] ?? this.project.shots.at(-1))?.id ?? null);
    }

    shiftShot(id, direction) {
        const index = this.project.shots.findIndex((shot) => shot.id === id), target = index + direction;
        if (target < 0 || target >= this.project.shots.length) return;
        const before = this.project.shots[direction < 0 ? target : target + 1]?.id ?? null;
        this.commit((project) => moveShot(project, id, before));
    }

    openShot(id) {
        this.stop();
        this.select("shot", id);
        new ShotDialog(this, id);
    }

    onKey(event) {
        const typing = event.target.matches("input:not([type=checkbox]), select, textarea");
        const command = event.ctrlKey || event.metaKey;
        const shot = this.selectedShot;
        const run = (action) => {
            event.preventDefault();
            action();
        };
        if (typing) return;
        if (command && event.key.toLowerCase() === "z") run(() => (event.shiftKey ? this.redo() : this.undo()));
        else if (command && event.key.toLowerCase() === "y") run(() => this.redo());
        else if (command) return;
        else if (event.key === " " && !event.target.matches("button, input")) run(() => this.toggle());
        else if (!this.tracks.contains(event.target) && !this.transportBar.contains(event.target)) return;
        else if (event.altKey && shot && event.key === "ArrowLeft") run(() => this.shiftShot(shot.id, -1));
        else if (event.altKey && shot && event.key === "ArrowRight") run(() => this.shiftShot(shot.id, 1));
        else if (event.key === "ArrowLeft") run(() => this.stepFrames(event.shiftKey ? -this.fps : -1));
        else if (event.key === "ArrowRight") run(() => this.stepFrames(event.shiftKey ? this.fps : 1));
        else if (event.key === "Home") run(() => this.seek(0));
        else if (event.key === "End") run(() => this.seek(this.timeline.total_frames));
        else if (event.key.toLowerCase() === "m") run(() => this.toggleMarker());
        else if (event.key === "Enter" && event.target.dataset.shot) run(() => this.openShot(event.target.dataset.shot));
        else if (event.key === "Delete" && shot) run(() => this.removeShot(shot.id));
        else if (event.key === "Delete" && this.selection.kind === "music") run(() => this.removeMusic(this.selection.id));
    }

    // ---- music ----

    pickMusic(replace) {
        const input = h("input", { type: "file", accept: "audio/*,.mp3,.wav,.flac,.m4a,.ogg", multiple: !replace, onchange: () => (replace ? this.replaceMusic(replace, input.files[0]) : this.addMusic(Array.from(input.files))) });
        input.click();
    }

    async addMusic(files, event) {
        const start = event && this.scroller.contains(event.target) ? Math.max(0, Math.round(this.frameAt(event))) : 0, projectId = this.project.project_id;
        for (const file of files) {
            this.notify(`Uploading ${file.name}…`);
            const result = await this.measured(await this.upload(file, "audio"));
            if (this.disposed || this.project.project_id !== projectId) return;
            if (result.error) return this.notify(result.error, "error");
            const track = { id: newId("music"), asset_id: result.asset.asset_id, start_frame: start, trim_in: 0, trim_out: null, gain_db: 0, fade_in: 0, fade_out: 0, mute: false, loop: false };
            this.commit((project) => {
                project.assets.push(result.asset);
                project.music_tracks.push(track);
            });
            this.select("music", track.id);
        }
        this.notify("");
    }

    async replaceMusic(trackId, file) {
        const projectId = this.project.project_id;
        const result = await this.measured(await this.upload(file, "audio"));
        if (this.disposed || this.project.project_id !== projectId) return;
        if (result.error) return this.notify(result.error, "error");
        if (!findById(this.project.music_tracks, trackId)) return this.notify("The music track was removed while its new file was uploading.", "error");
        this.commit((project) => {
            const track = findById(project.music_tracks, trackId);
            project.assets.push(result.asset);
            track.asset_id = result.asset.asset_id;
            if (track.trim_in >= result.asset.duration) track.trim_in = 0;
            if (track.trim_out > result.asset.duration) track.trim_out = null;
        });
    }

    // Read the real waveform before accepting a file, so unreadable audio never enters the project.
    async measured(result) {
        if (result.error) return result;
        const peaks = await this.request(this.mediaPath("/peaks", result.asset));
        if (peaks.error) return peaks;
        result.asset.duration = peaks.duration;
        this.peaks.set(result.asset.asset_id, peaks);
        return result;
    }

    removeMusic(id) {
        this.commit((project) => { project.music_tracks = project.music_tracks.filter((track) => track.id !== id); });
        this.select("shot", this.project.shots[0]?.id ?? null);
    }

    // ---- inspector ----

    renderInspector() {
        const issues = this.report?.issues ?? [], errors = issues.filter((issue) => issue.level === "error").length;
        const tab = (key, label) => button(label, () => { this.tab = key; this.render(); }, { role: "tab", ariaSelected: String(this.tab === key), dataset: { key: `tab-${key}` } });
        const tabs = h("div.tabs", { role: "tablist" }, tab("details", "Details"), tab("project", "Project"), tab("checks", errors ? `Checks (${errors})` : issues.length ? "Checks •" : "Checks"), tab("results", "Results"));
        const shown = this.inspector.querySelector(".gtl-panel"), runKey = this.runKey();
        // Progress alone redraws only the status block, so result videos keep their place and a playing one is never restarted.
        if (this.tab === "results" && this.shownTab === "results" && (this.shownRun === runKey || Array.from(shown.querySelectorAll("video")).some((video) => !video.paused))) {
            shown.querySelector(".gtl-run-status")?.replaceWith(this.runStatus());
            this.inspector.firstChild.replaceWith(tabs);
            return;
        }
        this.shownTab = this.tab;
        this.shownRun = runKey;
        const panel = h("div.panel", { role: "tabpanel" }, { details: () => this.detailsPanel(), project: () => this.projectPanel(), checks: () => this.checksPanel(), results: () => this.resultsPanel() }[this.tab]());
        this.inspector.replaceChildren(tabs, panel);
        panel.scrollTop = shown?.scrollTop ?? 0;
    }

    // Everything the Results list shows apart from the progress of the clip being rendered.
    runKey() {
        const { run } = this;
        return JSON.stringify([this.runs.map((item) => [item.run_id, item.status]), run?.run_id, run?.final, Object.values(run?.items ?? {}).map(({ status, file, error }) => [status, file, error])]);
    }

    input(key, label, value, change, props = {}) {
        return field(label, h("input.input.number", { type: "number", value, dataset: { key }, ...props, onchange: (event) => {
            const number = Number(event.target.value);
            if (event.target.value !== "" && Number.isFinite(number)) this.commit((project) => change(project, number));
            this.render();
        } }), props.title);
    }

    detailsPanel() {
        if (this.locked) return [h("p.issue.error", {}, this.locked), h("p", {}, "The stored project was left untouched. Import another project, or start a new one."), button("Start a new project", () => this.replaceProject(newProject()))];
        if (this.selection.kind === "music") return this.musicPanel(findById(this.project.music_tracks, this.selection.id));
        const shot = this.selectedShot;
        if (!shot) return [h("p", {}, "This project has no shots."), button("Add Shot", () => this.addShotAfter())];
        const { fps } = this, span = this.spans.get(shot.id), index = this.project.shots.indexOf(shot), status = shotStatus(shot, this), order = this.timeline.shots.findIndex((item) => item.shot_id === shot.id);
        const edit = (change) => (project, value) => change(findById(project.shots, shot.id), value, project);
        const planned = this.report?.shots.find((item) => item.id === shot.id), clip = this.report?.clips?.[shot.id];
        const rendered = this.runs.find((run) => run.run_id === clip?.run_id)?.items[shot.id], problems = this.report?.issues.filter((issue) => issue.id === shot.id) ?? [];
        const error = this.run?.items?.[shot.id]?.error;
        const roll = (delta) => this.commit((project) => rollCut(project, shot.id, delta));
        return [
            h("div.row.wrap", {}, field("Shot name", h("input.input", { value: shot.name, dataset: { key: "shot-name" }, onchange: (event) => this.commit((project) => { findById(project.shots, shot.id).name = event.target.value.trim() || shot.name; }) })),
                this.input("frames", "Frames", shot.editorial_frames, edit((item, value) => { item.editorial_frames = Math.max(1, Math.round(value)); }), { min: 1 }),
                this.input("seconds", "Seconds", Number((shot.editorial_frames / fps).toFixed(3)), edit((item, value) => { item.editorial_frames = Math.max(1, Math.round(value * fps)); }), { min: 0, step: "any" }),
                span ? this.input("start", "Start frame", span.start, (project, value) => rollCut(project, this.timeline.shots[order - 1].shot_id, value - span.start), { min: 0, disabled: order < 1, title: "Moves the cut with the previous shot" }) : null,
                span ? this.input("end", "End frame", span.end, edit((item, value) => { item.editorial_frames = Math.max(1, Math.round(value) - span.start); }), { min: 1, title: "Changes this shot's length; later shots follow" }) : null),
            h("div.row", {}, h("span.status", { dataset: { status } }, status), span ? h("p.muted", {}, `${MODE_NAMES[resolveMode(shot)]} · ${seconds(span.start, fps)} to ${seconds(span.end, fps)} · ${seconds(shot.editorial_frames, fps)} long${planned ? ` · model renders ${planned.native_frames} frames at ${planned.native_fps} fps` : ""}`) : h("p.muted", {}, "Disabled: not rendered and not in the film.")),
            h("div.row.wrap", {}, button("Edit prompt and images…", () => this.openShot(shot.id), { className: "gtl-button gtl-primary", dataset: { key: "edit-shot" } }),
                button("◀ Move", () => this.shiftShot(shot.id, -1), { disabled: index === 0, title: "Move left (Alt+Left)", dataset: { key: "move-left" } }), button("Move ▶", () => this.shiftShot(shot.id, 1), { disabled: index === this.project.shots.length - 1, title: "Move right (Alt+Right)", dataset: { key: "move-right" } }),
                button("Cut −1", () => roll(-1), { disabled: !span || order === this.timeline.shots.length - 1, title: "Roll the cut after this shot one frame earlier", dataset: { key: "roll-back" } }), button("Cut +1", () => roll(1), { disabled: !span || order === this.timeline.shots.length - 1, title: "Roll the cut after this shot one frame later", dataset: { key: "roll-on" } })),
            h("div.row.wrap", {}, button("Add before", () => this.addShotAfter(0), { dataset: { key: "add-before" } }), button("Add after", () => this.addShotAfter(1), { dataset: { key: "add-after" } }), button("Duplicate", () => { const copy = this.commit((project) => duplicateShot(project, shot.id)); if (copy) this.select("shot", copy.id); }, { dataset: { key: "duplicate" } }),
                button(shot.enabled ? "Disable" : "Enable", () => this.commit((project) => { const item = findById(project.shots, shot.id); item.enabled = !item.enabled; }), { dataset: { key: "enable" } }), button("Delete", () => this.removeShot(shot.id), { dataset: { key: "delete" }, title: "Delete this shot. Its media files are kept." })),
            rendered?.master_frames ? h("div.row", {}, ...[["First rendered frame", 0], ["Last rendered frame", Math.min(rendered.master_frames, rendered.frames) - 1]].map(([label, frame]) => h("figure.rendered", {}, h("img", { src: this.stillUrl(clip.run_id, shot.id, frame), alt: label }), h("figcaption", {}, clip.state === "stale" ? `${label} (out of date)` : label)))) : null,
            ...problems.map((issue) => h(`p.issue.${issue.level}`, {}, issue.message)), status === "failed" && error ? h("p.issue.error", {}, error) : null,
        ];
    }

    musicPanel(track) {
        const asset = findAsset(this.project, track.asset_id), peaks = this.peaks.get(track.asset_id), duration = peaks?.duration ?? asset.duration;
        const edit = (change) => (project, value) => change(findById(project.music_tracks, track.id), value);
        const check = (key, label, title) => h("label.check", { title }, h("input", { type: "checkbox", checked: track[key], dataset: { key: `music-${key}` }, onchange: (event) => this.commit((project) => { findById(project.music_tracks, track.id)[key] = event.target.checked; }) }), label);
        return [
            h("div.row", {}, h("strong.clip", { title: asset.label }, asset.label), h("span.muted", {}, `${duration.toFixed(3)} s`)), peaks?.error ? h("p.issue.error", {}, peaks.error) : null,
            h("div.row.wrap", {}, this.input("music-start", "Start frame", track.start_frame, edit((item, value) => { item.start_frame = Math.max(0, Math.round(value)); }), { min: 0 }),
                this.input("music-in", "Trim in (s)", Number(track.trim_in.toFixed(3)), edit((item, value) => { item.trim_in = Math.max(0, Math.min(value, (item.trim_out ?? duration) - 0.01)); }), { min: 0, step: "any" }),
                this.input("music-out", "Trim out (s)", Number((track.trim_out ?? duration).toFixed(3)), edit((item, value) => { item.trim_out = value >= duration ? null : Math.max(item.trim_in + 0.01, value); }), { min: 0, step: "any" }),
                this.input("music-gain", "Gain (dB)", track.gain_db, edit((item, value) => { item.gain_db = Math.max(-60, Math.min(24, value)); }), { min: -60, max: 24, step: "any" }),
                this.input("music-rise", "Fade in (s)", track.fade_in, edit((item, value) => { item.fade_in = Math.max(0, value); }), { min: 0, step: "any" }), this.input("music-fall", "Fade out (s)", track.fade_out, edit((item, value) => { item.fade_out = Math.max(0, value); }), { min: 0, step: "any" })),
            h("div.row.wrap", {}, check("mute", "Mute", "Left out of playback and the film"), check("loop", "Loop", "Repeat until the film ends"), button("Replace file…", () => this.pickMusic(track.id), { dataset: { key: "music-replace" } }), button("Remove", () => this.removeMusic(track.id), { dataset: { key: "music-remove" } })),
            h("p.muted", {}, "Music is laid under the finished film once. It is not sent to the video model, and moving cuts does not move it."),
        ];
    }

    projectPanel() {
        const { project, profile } = this, { options } = project;
        const set = (key, value) => this.commit((next) => { next.options[key] = value; });
        const check = (key, label) => h("label.check", {}, h("input", { type: "checkbox", checked: options[key], dataset: { key: `option-${key}` }, onchange: (event) => set(key, event.target.checked) }), label);
        const names = { steps: "Steps", reference_steps: "Steps with references", cfg: "Guidance (CFG)", shift: "Shift", guidance: "Guidance", motion_bucket: "Motion amount" };
        const prompted = project.shots.filter((shot) => shot.enabled && shot.prompt_original.trim()), enhanced = project.shots.filter((shot) => shot.prompt_enhanced);
        return [
            h("h3", {}, "Rendering"), check("chain_end_frames", "Start each text shot from the previous shot's last frame"), check("enhance_before_generate", "Enhance prompts before generating (uses a local text model)"),
            h("h3", {}, "Film"),
            h("div.row.wrap", {}, field("Transition timing", select([["preserve", "Keep project length"], ["overlap", "Overlap shots (shortens project)"]], options.transition_timing, (value) => set("transition_timing", value), { dataset: { key: "timing" } })),
                field("Generated sound", select([["mix", "Mix with music"], ["mute", "Mute"]], options.generated_audio, (value) => set("generated_audio", value), { dataset: { key: "sound" } })), this.input("sound-gain", "Sound gain (dB)", options.generated_audio_gain_db, (next, value) => { next.options.generated_audio_gain_db = Math.max(-60, Math.min(24, value)); }, { min: -60, max: 24, step: "any" })),
            check("include_music_in_segments", "Include the matching music slice in each shot's own file"),
            h("h3", {}, "Prompt enhancement"),
            this.enhancers.length ? h("div.row.wrap", {}, field("Text model", select([["", "Automatic"], ...this.enhancers.map((name) => [name, name])], project.enhancer.text_encoder, (value) => this.commit((next) => { next.enhancer.text_encoder = value; }), { dataset: { key: "enhancer" } })), this.input("enhancer-seed", "Seed", project.enhancer.seed, (next, value) => { next.enhancer.seed = Math.max(0, Math.round(value)); }, { min: 0 }),
                button(this.batch ? this.batch : "Enhance all shots", () => this.enhanceAll(), { disabled: !!this.batch || !prompted.length, dataset: { key: "enhance-all" } }), enhanced.length ? button("Use all enhanced", () => this.useEnhanced("enhanced"), { dataset: { key: "use-enhanced" } }) : null, enhanced.length ? button("Use all originals", () => this.useEnhanced("original"), { dataset: { key: "use-original" } }) : null) : h("p.muted", {}, "Needs a Gemma 4 text encoder in models/text_encoders. Generating works without it."),
            ...(this.batchReport ?? []).map((line) => h("p.muted", {}, line)),
            ...(profile ? [h("h3", {}, profile.name), profile.negative ? field("Negative prompt for all shots", h("textarea.input", { value: project.negative_prompt, rows: 2, dataset: { key: "negative" }, onchange: (event) => this.commit((next) => { next.negative_prompt = event.target.value; }) })) : null,
                h("div.row.wrap", {}, ...Object.entries(profile.settings).map(([key, value]) => this.input(`setting-${key}`, names[key] ?? key, project.model.settings[key] ?? value, (next, number) => { next.model.settings[key] = number; }, { step: "any", title: `Default ${value}` }))),
                h("details", {}, h("summary", {}, "Model files"), ...Object.entries(profile.files).map(([role, file]) => field(role.replaceAll("_", " "), select([["", file ? `Automatic: ${file}` : "Automatic: not found"], ...profile.choices[role].map((name) => [name, name])], project.model.components[role] ?? "", (value) => this.commit((next) => { if (value) next.model.components[role] = value; else delete next.model.components[role]; }), { dataset: { key: `file-${role}` } }))))] : []),
        ];
    }

    async enhanceAll() {
        const shots = this.project.shots.filter((shot) => shot.enabled && shot.prompt_original.trim()), projectId = this.project.project_id;
        this.batchReport = [];
        for (const [index, shot] of shots.entries()) {
            this.batch = `Enhancing ${index + 1} of ${shots.length}…`;
            this.render();
            const result = await this.request("/enhance", { project: this.project, shot_id: shot.id });
            if (this.disposed || this.project.project_id !== projectId) break;
            const current = findById(this.project.shots, shot.id);
            if (result.error || !result.text) this.batchReport.push(`${shot.name}: ${result.error ?? "nothing usable came back"}`);
            else if (current?.prompt_original !== shot.prompt_original) this.batchReport.push(`${shot.name}: the prompt changed meanwhile, so the result was not used.`);
            else {
                this.commit((project) => Object.assign(findById(project.shots, shot.id), { prompt_enhanced: result.text, enhancement: result.settings, active_prompt: "original" }));
                this.batchReport.push(`${shot.name}: ${result.problems.length ? `check it, ${result.problems.join("; ")}` : "ready to compare"}`);
            }
        }
        this.batch = null;
        this.render();
    }

    useEnhanced(value) {
        this.commit((project) => { for (const shot of project.shots) if (shot.prompt_enhanced) shot.active_prompt = value; });
    }

    checksPanel() {
        const { report } = this;
        if (!report) return [h("p.muted", {}, "Checking…")];
        const open = (issue) => {
            if (issue.scope === "shot") this.openShot(issue.id);
            else if (issue.scope === "music") this.select("music", issue.id);
            else if (issue.scope === "transition") {
                const transition = findById(this.project.transitions, issue.id);
                if (findById(this.project.shots, transition.from_shot) && findById(this.project.shots, transition.to_shot) && !orphanedTransitions(this.project).includes(transition)) new TransitionDialog(this, transition.from_shot, transition.to_shot);
            }
        };
        const orphans = orphanedTransitions(this.project);
        return [
            this.changedFrom ? h("p", {}, `Switched from ${this.changedFrom}. Prompts, images, timing and music are unchanged.`) : null,
            h("p", {}, report.ready ? `Ready to render ${PLURAL(report.shots.length, "shot")}, ${report.total_frames} frames.` : "These points need attention before rendering:"),
            ...[...report.issues].sort((a, b) => (a.level === "error" ? 0 : 1) - (b.level === "error" ? 0 : 1)).map((issue) => h("div.row", {}, h(`p.issue.${issue.level}`, {}, issue.message), h("div.spacer"), issue.id ? button("Open", () => open(issue)) : issue.code === "no_model" ? button("Choose…", () => new ModelPicker(this)) : null)),
            ...report.changes.map((change) => h("p.muted", {}, change)),
            ...(orphans.length ? [h("h3", {}, "Saved transitions without a place"), ...orphans.map((item) => h("div.row", {}, h("span", {}, `${findById(this.project.shots, item.from_shot)?.name ?? "deleted shot"} → ${findById(this.project.shots, item.to_shot)?.name ?? "deleted shot"}: ${item.prompt || item.treatment}`), h("div.spacer"), button("Discard", () => this.commit((project) => { project.transitions = project.transitions.filter((other) => other.id !== item.id); }))))] : []),
        ];
    }

    // ---- runs ----

    async loadRuns() {
        const id = this.project.project_id, result = await this.request(`/runs/${id}`);
        if (this.disposed || this.project.project_id !== id) return;
        if (result.error) return this.notify(result.error, "error");
        this.runs = result.runs;
        this.run = this.runs.find((run) => run.run_id === this.run?.run_id) ?? this.runs[0] ?? null;
        this.onRuns();
        this.render();
    }

    async generate() {
        this.starting = true;
        this.render();
        const result = await this.request("/runs", this.project);
        this.starting = false;
        if (result.error) {
            this.tab = "checks";
            this.notify(result.error, "error");
            this.check();
        } else {
            this.tab = "results";
            this.notify("");
            this.onRun(result);
        }
        this.render();
    }

    async cancelRun() {
        this.cancelling = true;
        this.render();
        const result = await this.request(`/runs/${this.project.project_id}/${this.run.run_id}/cancel`, {});
        if (result.error) {
            this.cancelling = false;
            this.notify(result.error, "error");
            this.loadRuns();
        }
    }

    async resumeRun() {
        const result = await this.request(`/runs/${this.project.project_id}/${this.run.run_id}/resume`, {});
        if (result.error) this.notify(result.error, "error");
        else this.onRun(result);
    }

    onRun(run) {
        if (run.project_id !== this.project.project_id) return;
        const index = this.runs.findIndex((item) => item.run_id === run.run_id), before = this.runs[index];
        if (index < 0) this.runs.unshift(run);
        else this.runs[index] = run;
        if (index < 0 || run.status === "running" || this.run?.run_id === run.run_id) this.run = run;
        const finished = (value) => Object.values(value?.items ?? {}).filter((item) => item.status === "complete").length;
        if (run.status !== "running") this.cancelling = false;
        if (finished(before) !== finished(run) || before?.status !== run.status) this.check();
        this.onRuns();
        this.render(false);
    }

    runStatus() {
        const { run } = this, items = Object.values(run.items), done = items.filter((item) => item.status === "complete").length, { progress } = run;
        const current = progress?.item && run.items[progress.item];
        const where = current ? `${current.name}, frames ${current.start} to ${current.end}: ` : "";
        return h("div.run-status", { role: "status" },
            h("p", {}, h("strong", {}, { running: "Rendering", complete: "Complete", failed: "Failed", cancelled: "Cancelled", interrupted: "Interrupted" }[run.status] ?? run.status), ` · ${done} of ${PLURAL(items.length, "clip")}${run.status === "running" && progress ? ` · ${where}${progress.phase}${progress.max ? ` ${progress.value}/${progress.max}` : ""}` : ""}`),
            progress?.max ? h("progress", { max: progress.max, value: progress.value }) : null,
            run.revision !== this.project.revision ? h("p.muted", {}, `This run uses revision ${run.revision}. You are editing revision ${this.project.revision}; your edits apply to the next run.`) : null,
            run.error ? h("p.issue.error", {}, run.error) : null, ...run.warnings.map((warning) => h("p.muted", {}, warning)));
    }

    resultsPanel() {
        const { run, runs } = this;
        if (!run) return [h("p.muted", {}, "Nothing rendered yet. Generate saves every shot and the finished film.")];
        const place = (file) => `output/${file.subfolder}/${file.filename}`;
        const media = (file, label) => h("video", { src: this.outputUrl(file), controls: true, preload: "metadata", ariaLabel: label });
        return [
            h("div.row.wrap", {}, field("Run", select(runs.map((item) => [item.run_id, `${new Date(item.created * 1000).toLocaleString()} · ${item.status}`]), run.run_id, (id) => { this.run = runs.find((item) => item.run_id === id); this.render(); }, { dataset: { key: "run" } })),
                UNFINISHED.includes(run.status) ? button("Resume", () => this.resumeRun(), { className: "gtl-button gtl-primary", title: "Continue this run's own revision. Finished clips are kept.", dataset: { key: "resume" } }) : null),
            this.runStatus(),
            run.final ? h("div.result.film", {}, media(run.final.file, "Finished film"), h("div", {}, h("strong", {}, "Finished film"), h("p.muted", {}, `${run.final.frames} frames · ${run.output.width}x${run.output.height}`), h("p.path", {}, place(run.final.file)))) : null,
            ...Object.values(run.items).map((item, index) => h("div.result", {}, item.file ? media(item.file, item.name) : h("div.no-video", {}, item.status),
                h("div", {}, h("div.row", {}, h("strong", {}, item.kind === "shot" ? `${index + 1}. ${item.name}` : item.name), h("span.status", { dataset: { status: item.status } }, item.status)), h("p.muted", {}, `Frames ${item.start} to ${item.end} · ${MODE_NAMES[item.mode]} · seed ${item.seed}${item.reused_from && item.reused_from !== run.run_id ? " · reused" : item.seconds ? ` · ${item.seconds} s` : ""}`),
                    item.file ? h("p.path", {}, place(item.file)) : null, item.error ? h("p.issue.error", {}, item.error) : null))),
        ];
    }

    // ---- files ----

    importProject() {
        const input = h("input", { type: "file", accept: ".zip,.json", onchange: async () => {
            const file = input.files[0];
            this.notify(`Opening ${file.name}…`);
            let result;
            if (file.name.toLowerCase().endsWith(".zip")) {
                const body = new FormData();
                body.append("archive", file);
                try {
                    result = await (await this.api.fetchApi(`${PREFIX}/import`, { method: "POST", body })).json();
                } catch {
                    result = { error: "ComfyUI could not open that archive." };
                }
            } else {
                result = await this.openJson(await file.text());
            }
            if (result.error) return this.notify(result.error, "error");
            this.replaceProject(result.project);
            const notes = [...(result.notes ?? []), ...(result.missing?.length ? [`Missing media: ${result.missing.join(", ")}. Replace it in the shot editor or the music track.`] : [])];
            this.notify(notes.join(" ") || `Opened ${result.project.name}.`);
        } });
        input.click();
    }

    async openJson(text) {
        try {
            const data = JSON.parse(text);
            if (Array.isArray(data?.segments)) return await this.request("/import_plan", data);
            if (!Array.isArray(data?.shots)) return { error: "That file is neither a timeline project nor a Smart Timeline plan." };
            return { project: { ...openProject(text), project_id: newId("project") } };
        } catch (error) {
            return { error: error.message };
        }
    }

    async exportProject() {
        this.notify("Collecting media…");
        const result = await this.request("/export", this.project);
        if (result.error) return this.notify(result.error, "error");
        h("a", { href: this.outputUrl(result.file), download: `${this.project.name}.zip` }).click();
        this.notify(result.missing.length ? `Exported without missing media: ${result.missing.join(", ")}.` : `Exported to output/${result.file.subfolder}/${result.file.filename}.`);
    }

    // Release sound and dialogs, but stay ready to be shown again.
    suspend() {
        this.stop();
        this.transport.dispose();
        for (const dialog of this.dialogs) {
            dialog.saveDraft?.();
            dialog.close();
        }
    }

    dispose() {
        this.suspend();
        this.disposed = true;
        clearTimeout(this.checkTimer);
        cancelAnimationFrame(this.drawing);
        cancelAnimationFrame(this.animation);
        this.resizer.disconnect();
        this.video.removeAttribute("src");
        this.video.load();
        this.root.remove();
    }
}
