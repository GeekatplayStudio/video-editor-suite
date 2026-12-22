// Timeline project rules without any DOM: timing, edits, reference tags, music regions and undo.
// compileTimeline mirrors timeline/project.py; tests/fixtures/timing.json keeps both in step.

export const TREATMENTS = [
    ["cut", "Hard cut"],
    ["bridge", "Generated bridge"],
    ["crossfade", "Crossfade"],
    ["wipe_left", "Wipe left"],
    ["wipe_right", "Wipe right"],
    ["slide_left", "Slide left"],
    ["slide_right", "Slide right"],
];
export const ROLES = [["first_frame", "First frame"], ["last_frame", "Last frame"], ["reference", "General reference"]];
export const MODE_NAMES = { auto: "Auto", t2v: "Text to video", i2v: "First frame", flf2v: "First and last frame", ref2v: "Reference images" };

const TAG = /(?<![\w@\\])@image(\d+)(?!\w)/g;
const REMOVED = /(?<![\w@\\])@removed\([^)]*\)/;

export function newId(prefix) {
    const bytes = crypto.getRandomValues(new Uint8Array(6));
    return `${prefix}-${Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("")}`;
}

export function newShot(number, frames = 72) {
    return {
        id: newId("shot"), name: `Shot ${number}`, enabled: true, mode: "auto", editorial_frames: frames,
        prompt_original: "", prompt_enhanced: null, active_prompt: "original", enhancement: null,
        negative_prompt: "", seed: null, references: [],
    };
}

export function newProject() {
    return {
        schema_version: 1, project_id: newId("project"), name: "Untitled", revision: 0,
        fps: { numerator: 24, denominator: 1 }, output: { width: 1280, height: 704, container: "mp4" },
        model: { profile_id: "", profile_version: 1, components: {}, settings: {} },
        seed: 42, negative_prompt: "",
        options: { chain_end_frames: false, enhance_before_generate: false, include_music_in_segments: false, transition_timing: "preserve", generated_audio: "mix", generated_audio_gain_db: 0 },
        enhancer: { text_encoder: "", seed: 0 },
        assets: [], shots: [newShot(1)], transitions: [], music_tracks: [], markers: [], editor_state: {},
    };
}

// Fill in whatever an older or hand-written document leaves out. Python validates it again before use.
export function openProject(text) {
    if (!text || !text.trim()) return newProject();
    const source = JSON.parse(text);
    if (!source || typeof source !== "object" || Array.isArray(source)) throw new Error("The timeline project must be a JSON object.");
    if ((source.schema_version ?? 1) !== 1) throw new Error(`This project uses schema version ${source.schema_version}; this suite reads version 1. Update the suite to open it.`);
    const base = newProject();
    const project = { ...base, ...source, shots: source.shots ?? [] };
    for (const key of ["fps", "output", "model", "options", "enhancer"]) project[key] = { ...base[key], ...source[key] };
    project.shots = project.shots.map((shot, index) => ({ ...newShot(index + 1), ...shot, references: renumber(shot.references ?? []) }));
    project.transitions = project.transitions.map((transition) => ({ treatment: "cut", frames: 12, prompt: "", seed: null, ...transition }));
    project.music_tracks = project.music_tracks.map((track) => ({ start_frame: 0, trim_in: 0, trim_out: null, gain_db: 0, fade_in: 0, fade_out: 0, mute: false, loop: false, ...track }));
    // Frame counts are whole numbers, truncated as Python's int() does.
    for (const shot of project.shots) shot.editorial_frames = Math.trunc(shot.editorial_frames);
    for (const transition of project.transitions) transition.frames = Math.trunc(transition.frames);
    for (const track of project.music_tracks) track.start_frame = Math.trunc(track.start_frame);
    project.markers = [...new Set(project.markers.map(Math.trunc))].sort((a, b) => a - b);
    return project;
}

export const findById = (items, id) => items.find((item) => item.id === id);
export const findAsset = (project, id) => project.assets.find((asset) => asset.asset_id === id);
export const projectFps = (project) => project.fps.numerator;

// ---- timing ----

export function compileTimeline(project) {
    const overlap = project.options.transition_timing === "overlap";
    const shots = project.shots.filter((shot) => shot.enabled !== false);
    const spans = [], transitions = [], issues = [];
    let position = 0, previousReach = 0;
    shots.forEach((shot, index) => {
        let start = position;
        const before = shots[index - 1];
        const transition = before && project.transitions.find((item) => item.from_shot === before.id && item.to_shot === shot.id);
        if (transition && transition.treatment !== "cut" && transition.frames > 0) {
            const frames = transition.frames;
            let range;
            if (overlap && transition.treatment !== "bridge") {
                range = [position - frames, position];
                if (frames >= shot.editorial_frames || range[0] < Math.max(spans[index - 1].start + 1, previousReach)) range = null;
                else start = range[0];
            } else {
                const half = Math.floor(frames / 2);
                range = [position - half, position + frames - half];
                if (range[0] < Math.max(spans[index - 1].start, previousReach) || range[1] > position + shot.editorial_frames) range = null;
            }
            if (range) {
                transitions.push({ id: transition.id, treatment: transition.treatment, start: range[0], end: range[1], cut: position });
                previousReach = range[1];
            } else {
                issues.push({ code: "transition_too_long", id: transition.id });
            }
        }
        const end = start + shot.editorial_frames;
        spans.push({ shot_id: shot.id, index, start, end });
        position = end;
    });
    for (const transition of orphanedTransitions(project)) issues.push({ code: "transition_orphaned", id: transition.id });
    return { shots: spans, transitions, total_frames: position, issues };
}

export function orphanedTransitions(project) {
    const shots = project.shots.filter((shot) => shot.enabled !== false);
    const adjacent = new Set(shots.slice(1).map((shot, index) => `${shots[index].id}>${shot.id}`));
    return project.transitions.filter((item) => item.treatment !== "cut" && !adjacent.has(`${item.from_shot}>${item.to_shot}`));
}

export function timecode(frame, fps) {
    const seconds = Math.floor(frame / fps);
    const pad = (value) => String(value).padStart(2, "0");
    return `${pad(Math.floor(seconds / 60))}:${pad(seconds % 60)}:${pad(Math.floor(frame % fps))}`;
}

export const seconds = (frames, fps) => `${(frames / fps).toFixed(3)} s`;

// Nearest target within reach, or the frame itself.
export function snapFrame(frame, targets, reach) {
    let best = Math.round(frame), distance = reach;
    for (const target of targets) {
        if (Math.abs(target - frame) <= distance) {
            distance = Math.abs(target - frame);
            best = target;
        }
    }
    return Math.max(0, best);
}

// ---- edits: each one changes the project it is given; callers pass a copy ----

export function setDuration(project, shotId, frames) {
    findById(project.shots, shotId).editorial_frames = Math.max(1, Math.round(frames));
}

// Move the cut after a shot without changing the project length.
export function rollCut(project, shotId, delta) {
    const shots = project.shots.filter((shot) => shot.enabled !== false);
    const index = shots.findIndex((shot) => shot.id === shotId);
    const left = shots[index], right = shots[index + 1];
    if (!left || !right) return 0;
    const moved = Math.max(1 - left.editorial_frames, Math.min(right.editorial_frames - 1, Math.round(delta)));
    left.editorial_frames += moved;
    right.editorial_frames -= moved;
    return moved;
}

export function moveShot(project, shotId, beforeId) {
    if (shotId === beforeId) return;
    const [shot] = project.shots.splice(project.shots.findIndex((item) => item.id === shotId), 1);
    const index = beforeId ? project.shots.findIndex((item) => item.id === beforeId) : project.shots.length;
    project.shots.splice(index, 0, shot);
}

export function addShot(project, index, frames) {
    const numbers = project.shots.map((shot) => Number(/^Shot (\d+)$/.exec(shot.name)?.[1] ?? 0));
    const shot = newShot(Math.max(0, ...numbers) + 1, frames);
    project.shots.splice(index, 0, shot);
    return shot;
}

export function duplicateShot(project, shotId) {
    const index = project.shots.findIndex((shot) => shot.id === shotId);
    const copy = structuredClone(project.shots[index]);
    copy.id = newId("shot");
    copy.name = `${copy.name} copy`;
    for (const reference of copy.references) reference.binding_id = newId("ref");
    project.shots.splice(index + 1, 0, copy);
    return copy;
}

export function deleteShot(project, shotId) {
    project.shots = project.shots.filter((shot) => shot.id !== shotId);
}

export function transitionBetween(project, fromId, toId) {
    return project.transitions.find((item) => item.from_shot === fromId && item.to_shot === toId);
}

export function setTransition(project, fromId, toId, values) {
    const existing = transitionBetween(project, fromId, toId);
    if (existing) return Object.assign(existing, values);
    const created = { id: newId("transition"), from_shot: fromId, to_shot: toId, treatment: "cut", frames: 12, prompt: "", seed: null, ...values };
    project.transitions.push(created);
    return created;
}

// Files stay on disk; only entries nothing points at any more are dropped.
export function dropUnusedAssets(project) {
    const used = new Set(project.music_tracks.map((track) => track.asset_id));
    for (const shot of project.shots) for (const reference of shot.references) used.add(reference.asset_id);
    project.assets = project.assets.filter((asset) => used.has(asset.asset_id));
}

// ---- reference tags ----

export function renumber(references) {
    return references.map((reference, index) => ({ ...reference, binding_id: reference.binding_id || newId("ref"), tag: `@image${index + 1}` }));
}

export function promptTags(text) {
    return Array.from(text.matchAll(TAG), (match) => Number(match[1]));
}

export const hasRemovedTag = (text) => REMOVED.test(text);

// Change a shot's reference list and rewrite every mention so it keeps naming the same image.
export function changeReferences(shot, references, labelOf) {
    const next = renumber(references);
    const changes = [];
    const targets = shot.references.map((reference, index) => {
        const position = next.findIndex((item) => item.binding_id === reference.binding_id);
        return position < 0 ? `@removed(${labelOf(reference).replace(/[()]/g, "")})` : `@image${position + 1}`;
    });
    const rewrite = (text) => text?.replace(TAG, (tag, number) => {
        const target = targets[number - 1] ?? tag;
        if (target !== tag && !changes.some((change) => change.from === tag)) changes.push({ from: tag, to: target });
        return target;
    }) ?? text;
    return { shot: { ...shot, references: next, prompt_original: rewrite(shot.prompt_original), prompt_enhanced: rewrite(shot.prompt_enhanced) }, changes };
}

// The @word being typed at the caret, or the complete tag the caret touches.
export function tagAtCaret(text, caret) {
    for (const match of text.matchAll(TAG)) {
        if (caret > match.index && caret <= match.index + match[0].length) return { start: match.index, end: match.index + match[0].length, number: Number(match[1]) };
    }
    const typed = /(?<![\w@\\])@\w*$/.exec(text.slice(0, caret));
    return typed && { start: typed.index, end: caret, number: null, query: typed[0].slice(1).toLowerCase() };
}

// Same rule as project.resolve_mode in Python.
export function resolveMode(shot) {
    if (shot.mode !== "auto") return shot.mode;
    const roles = new Set(shot.references.map((reference) => reference.role));
    return roles.has("reference") ? "ref2v" : roles.has("last_frame") ? "flf2v" : roles.has("first_frame") ? "i2v" : "t2v";
}

export const activePrompt = (shot) => (shot.active_prompt === "enhanced" && shot.prompt_enhanced) || shot.prompt_original;

// ---- music ----

// Where a track sounds, in seconds. Matches media.mix_music, so preview and export agree.
export function musicRegion(track, sourceDuration, fps, totalFrames) {
    const start = track.start_frame / fps, room = totalFrames / fps - start;
    const source = Math.min(track.trim_out ?? sourceDuration, sourceDuration) - track.trim_in;
    if (room <= 0 || source <= 0) return null;
    return { start, length: track.loop ? room : Math.min(room, source), source, offset: track.trim_in };
}

export function envelopeAt(track, region, position) {
    const rise = track.fade_in > 0 ? Math.min(1, position / Math.min(track.fade_in, region.length)) : 1;
    const fall = track.fade_out > 0 ? Math.min(1, (region.length - position) / Math.min(track.fade_out, region.length)) : 1;
    return Math.max(0, rise) * Math.max(0, fall) * 10 ** (track.gain_db / 20);
}

// ---- shot status ----

export function shotStatus(shot, { report, run }) {
    if (shot.enabled === false) return "off";
    const item = run?.items?.[shot.id];
    if (run?.status === "running" && ["queued", "rendering"].includes(item?.status)) return item.status;
    const clip = report?.clips?.[shot.id];
    if (clip?.state === "complete") return "complete";
    if (report?.issues.some((issue) => issue.level === "error" && issue.id === shot.id)) {
        return activePrompt(shot).trim() || shot.references.length ? "needs input" : "draft";
    }
    if (["failed", "cancelled"].includes(item?.status)) return item.status;
    if (clip?.state === "stale") return "stale";
    return report?.shots.some((entry) => entry.id === shot.id) ? "ready" : "draft";
}

// ---- undo ----

export class History {
    constructor(limit = 200) {
        this.limit = limit;
        this.clear();
    }

    clear() {
        this.past = [];
        this.future = [];
    }

    push(snapshot) {
        this.past.push(snapshot);
        if (this.past.length > this.limit) this.past.shift();
        this.future = [];
    }

    undo(current) {
        if (!this.past.length) return null;
        this.future.push(current);
        return this.past.pop();
    }

    redo(current) {
        if (!this.future.length) return null;
        this.past.push(current);
        return this.future.pop();
    }
}
