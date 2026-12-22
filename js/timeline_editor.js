import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { newId } from "./timeline_editor_core.js";
import { button, h, isolate, select } from "./timeline_editor_dom.js";
import { TimelineEditor } from "./timeline_editor_ui.js";

const NODE = "GAPVideoTimelineEditor";
const FILM_NODE = "GAPTimelineResult";
const DEFAULT_SIZE = [1180, 960];
const MIN_HEIGHT = 640;
const mounted = new Map();  // node -> editor
const films = new Map();  // result node -> its player

function hideWidget(widget) {
    widget.hidden = true;
    widget.options.hidden = true;
    widget.computeSize = () => [0, -4];
    if (widget.element) widget.element.style.display = "none";
}

// Two editors must never drive the same project: a pasted node gets its own id, and so does an example, which ships without one.
function claimProject(node, text) {
    if (!text) return text;
    let project;
    try {
        project = JSON.parse(text);
    } catch {
        return text;
    }
    if (!project?.shots) return text;
    const taken = !project.project_id || Array.from(mounted).some(([other, editor]) => other !== node && other.graph?.rootGraph === node.graph?.rootGraph && editor.project.project_id === project.project_id);
    return taken ? JSON.stringify({ ...project, project_id: newId("project") }) : text;
}

// Expanding moves the one editor into an overlay, so nothing is rebuilt and no edit can be lost.
function setExpanded(node, host, editor, expanded) {
    if (editor.expanded === expanded) return;
    editor.expanded = expanded;
    if (expanded) {
        editor.overlay = h("div.overlay", {}, editor.root);
        isolate(editor.overlay);
        document.body.append(editor.overlay);
        host.append(h("div.parked", {}, h("p", {}, "This timeline is open in the large editor."), button("Bring it back", () => setExpanded(node, host, editor, false))));
        editor.scroller.focus();
    } else {
        host.replaceChildren(editor.root);
        editor.overlay.remove();
    }
    editor.zoom = null;
    editor.render();
}

// Switching or reloading a workflow keeps the old graph and its nodes alive without removing them.
// A parked editor ignores run updates, so it reads its runs again when its graph comes back.
function parkInactive() {
    for (const editor of mounted.values()) {
        if (!editor.onScreen()) {
            if (!editor.parked) editor.park();
        } else if (editor.parked) {
            editor.parked = false;
            editor.loadRuns();
        }
    }
}

function mount(node, host, widget) {
    const save = (text) => {
        if (widget.value === text) return;
        widget.value = text;
        app.graph.setDirtyCanvas(true, true);
        app.extensionManager?.workflow?.activeWorkflow?.changeTracker?.checkState?.();
    };
    widget.value = claimProject(node, widget.value);
    const editor = new TimelineEditor({ api, text: widget.value, save, onRuns: updateFilms });
    editor.expanded = false;
    editor.onScreen = () => node.graph?.rootGraph === app.graph;
    editor.park = () => {
        editor.parked = true;
        editor.suspend();
        setExpanded(node, host, editor, false);
    };
    editor.toggleExpanded = () => setExpanded(node, host, editor, !editor.expanded);
    host.replaceChildren(editor.root);
    mounted.set(node, editor);
    editor.hostObserver = new ResizeObserver(parkInactive);
    editor.hostObserver.observe(host);
}

function filmSource(node) {
    let source = node.getInputNode(0);
    while (source?.type === "Reroute") source = source.getInputNode(0);
    return mounted.get(source);
}

// The result node plays the newest finished film of the timeline connected to it, however the render was started.
function updateFilms() {
    for (const [node, film] of films) {
        const editor = filmSource(node), newest = editor?.runs[0], run = editor?.runs.find((item) => item.status === "complete");
        const items = Object.values(newest?.items ?? {});
        film.status.textContent = !editor ? "Connect this to the project output of a Video Timeline Editor."
            : newest?.status === "running" ? `Rendering: ${items.filter((item) => item.status === "complete").length} of ${items.length} clips finished.`
            : newest && newest !== run ? "The newest render did not finish. Open Results in the timeline editor to see why."
            : run ? "" : "Your finished film and every shot appear here after you press Generate.";
        if (film.runId === run?.run_id) continue;
        film.runId = run?.run_id;
        film.player.replaceChildren(...(run ? filmPlayer(editor, run) : []));
    }
}

function filmPlayer(editor, run) {
    const clips = [["film", "Finished film", run.final.file], ...Object.values(run.items).filter((item) => item.file).map((item, index) => [item.id, `${index + 1}. ${item.name}`, item.file])];
    const video = h("video", { controls: true, preload: "metadata" }), copy = h("a.button", { title: "Download this video" }, "Save a copy…"), path = h("p.path");
    const show = (id) => {
        const [, label, file] = clips.find((clip) => clip[0] === id);
        video.src = copy.href = editor.outputUrl(file);
        video.setAttribute("aria-label", label);
        copy.download = file.filename;
        path.textContent = `Saved in output/${file.subfolder}/${file.filename}`;
    };
    show("film");
    return [video, h("div.row", {}, select(clips.map(([id, label]) => [id, label]), "film", show, { title: "Play the film or one shot", ariaLabel: "Video to play" }), h("div.spacer"), copy), path];
}

// ComfyUI's undo also watches the window. It reads this event again on the next frame, so once the
// editor has handled the shortcut the event must no longer look like one, or the edit is undone twice.
window.addEventListener("keydown", (event) => {
    if (!(event.ctrlKey || event.metaKey) || !["z", "y"].includes(event.key.toLowerCase())) return;
    const target = event.target;
    if (!target.closest?.(".gtl-editor, .gtl-modal") || target.matches("input:not([type=checkbox]), textarea")) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    for (const editor of mounted.values()) if (editor.root.contains(target)) editor.onKey(event);
    Object.defineProperties(event, { ctrlKey: { value: false }, metaKey: { value: false } });
}, true);

function addFilmPlayer(nodeType) {
    const { onNodeCreated, onConnectionsChange, onRemoved } = nodeType.prototype;
    nodeType.prototype.onNodeCreated = function () {
        onNodeCreated?.apply(this, arguments);
        const status = h("p.muted", { role: "status" }), player = h("div.film-player"), host = h("div.film-view", {}, status, player);
        isolate(host);
        this.addDOMWidget("film", "GEEKATPLAY_FILM", host, { serialize: false, hideOnZoom: false, getMinHeight: () => 300, getValue: () => "", setValue: () => {} });
        this.setSize([Math.max(this.size[0], 680), Math.max(this.size[1], 600)]);
        films.set(this, { status, player });
        setTimeout(updateFilms);
    };
    nodeType.prototype.onConnectionsChange = function () {
        onConnectionsChange?.apply(this, arguments);
        setTimeout(updateFilms);
    };
    nodeType.prototype.onRemoved = function () {
        films.delete(this);
        onRemoved?.apply(this, arguments);
    };
}

app.registerExtension({
    name: "Geekatplay.VideoTimelineEditor",

    setup() {
        document.head.append(h("link", { rel: "stylesheet", href: new URL("./timeline_editor.css", import.meta.url).href }));
        api.addEventListener("geekatplay.timeline.run", ({ detail }) => {
            for (const editor of mounted.values()) if (editor.onScreen()) editor.onRun(detail);
        });
        // Runs continue on the server while the page is disconnected.
        api.addEventListener("reconnected", () => {
            for (const editor of mounted.values()) if (editor.onScreen()) editor.loadRuns();
        });
    },

    afterConfigureGraph: parkInactive,

    beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name === FILM_NODE) return addFilmPlayer(nodeType);
        if (nodeData.name !== NODE) return;

        const onNodeCreated = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function () {
            onNodeCreated?.apply(this, arguments);
            const widget = this.widgets.find((item) => item.name === "project_json");
            hideWidget(widget);
            const host = h("div.host");
            this.addDOMWidget("timeline_editor", "GEEKATPLAY_TIMELINE", host, { serialize: false, hideOnZoom: false, getMinHeight: () => MIN_HEIGHT, getValue: () => "", setValue: () => {} });
            this.setSize([Math.max(this.size[0], DEFAULT_SIZE[0]), Math.max(this.size[1], DEFAULT_SIZE[1])]);
            // Copying a node builds a clone that never joins a graph, so wait until this one has.
            setTimeout(() => {
                hideWidget(widget);
                if (this.graph && !mounted.has(this)) mount(this, host, widget);
                updateFilms();
            });
        };

        // Loading a workflow and ComfyUI's own undo both replace the stored project.
        const onConfigure = nodeType.prototype.onConfigure;
        nodeType.prototype.onConfigure = function () {
            onConfigure?.apply(this, arguments);
            const editor = mounted.get(this);
            const widget = this.widgets.find((item) => item.name === "project_json");
            if (!editor) return;
            widget.value = claimProject(this, widget.value);
            editor.load(widget.value);
        };

        const onRemoved = nodeType.prototype.onRemoved;
        nodeType.prototype.onRemoved = function () {
            const editor = mounted.get(this);
            mounted.delete(this);
            updateFilms();
            editor?.hostObserver.disconnect();
            editor?.overlay?.remove();
            editor?.dispose();
            onRemoved?.apply(this, arguments);
        };
    },
});
