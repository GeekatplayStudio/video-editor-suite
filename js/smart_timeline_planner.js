import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const HIDDEN_WIDGET_NAMES = [
    "timeline_json",
    "frame_rate",
    "default_width",
    "default_height",
    "default_segment_seconds",
    "strict_validation",
    "selected_segment_id",
];

const MODE_ALIASES = {
    t2v: "t2v",
    text: "t2v",
    prompt: "t2v",
    text_to_video: "t2v",
    "text-to-video": "t2v",
    i2v: "i2v",
    image: "i2v",
    guide_image: "i2v",
    image_to_video: "i2v",
    "image-to-video": "i2v",
    v2v: "v2v",
    video: "v2v",
    guide_video: "v2v",
    video_to_video: "v2v",
    "video-to-video": "v2v",
    fflf: "fflf",
    first_last_frame: "fflf",
    "first-last-frame": "fflf",
};

const MODE_META = {
    t2v: { label: "Text", fill: "#081320", accent: "#6fa8ff", empty: "(no prompt)" },
    i2v: { label: "Image", fill: "#0a1a12", accent: "#74d39a", empty: "image reference" },
    v2v: { label: "Video", fill: "#1a130a", accent: "#f2b56d", empty: "guide video" },
    fflf: { label: "First/Last", fill: "#150d21", accent: "#c99bff", empty: "first + last frame" },
};

const DEFAULT_NODE_WIDTH = 1240;
const DEFAULT_NODE_HEIGHT = 1180;
const DEFAULT_UI_HEIGHT = 1020;
const RULER_HEIGHT = 24;
const TRACK_HEIGHT = 160;
const CANVAS_HEIGHT = RULER_HEIGHT + TRACK_HEIGHT;
const HANDLE_HIT_PX = 14;
const MIN_SEGMENT_FRAMES = 1;

function ensureStyles() {
    if (document.getElementById("gap-smart-timeline-planner-styles")) return;

    const styleEl = document.createElement("style");
    styleEl.id = "gap-smart-timeline-planner-styles";
    styleEl.textContent = `
        .stp-wrapper {
            font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            display: flex;
            flex-direction: column;
            gap: 8px;
            width: 100%;
            height: 100%;
            min-height: ${DEFAULT_UI_HEIGHT}px;
            box-sizing: border-box;
            padding: 0 0 6px;
        }
        .stp-toolbar {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 2px 0;
            flex-wrap: wrap;
            gap: 6px;
        }
        .stp-actions,
        .stp-right-group,
        .stp-player-controls,
        .stp-zoom-controls,
        .stp-editor-actions {
            display: flex;
            align-items: center;
            gap: 6px;
            flex-wrap: wrap;
        }
        .stp-btn {
            background: #222;
            color: #e0e0e0;
            border: 1px solid #111;
            border-radius: 4px;
            padding: 6px 12px;
            font-size: 11px;
            font-weight: 500;
            cursor: pointer;
            transition: all 0.2s ease;
        }
        .stp-btn:hover {
            background: #333;
            border-color: #555;
        }
        .stp-btn-danger:hover {
            background: #4a1515;
            border-color: #cc4444;
            color: #ffaaaa;
        }
        .stp-icon-btn {
            background: #2a2a2a;
            border: 1px solid #444;
            color: #eee;
            cursor: pointer;
            padding: 6px 10px;
            border-radius: 4px;
            display: flex;
            align-items: center;
            justify-content: center;
            transition: all 0.2s;
            min-width: 28px;
            min-height: 28px;
            box-sizing: border-box;
            font-size: 13px;
            font-weight: 700;
        }
        .stp-icon-btn:hover {
            color: #fff;
            background: #3a3a3a;
            border-color: #666;
        }
        .stp-canvas {
            border-radius: 6px;
            border: 1px solid #111;
            background: #2a2a2a;
            cursor: pointer;
            width: 100%;
            outline: none;
            display: block;
        }
        .stp-prop-container {
            display: flex;
            flex-direction: column;
            width: 100%;
            flex-grow: 1;
            min-height: 0;
            gap: 8px;
            overflow-y: auto;
            overflow-x: hidden;
            padding-right: 4px;
            box-sizing: border-box;
        }
        .stp-prompt-area {
            width: 100%;
            min-height: 120px;
            background: #222;
            color: #e0e0e0;
            border: 1px solid #111;
            border-radius: 6px;
            padding: 8px;
            resize: vertical;
            font-size: 12px;
            line-height: 1.4;
            box-sizing: border-box;
            outline: none;
            transition: border-color 0.2s ease;
        }
        .stp-prompt-area:focus {
            border-color: #888;
        }
        .stp-controls-group {
            background: #1e1e1e;
            border: 1px solid #333;
            border-radius: 6px;
            padding: 6px 10px;
            display: flex;
            flex-direction: column;
            gap: 6px;
            box-sizing: border-box;
            width: 100%;
        }
        .stp-player-controls {
            justify-content: center;
            width: 100%;
        }
        .stp-strength-row {
            display: flex;
            align-items: center;
            gap: 12px;
            width: 100%;
            box-sizing: border-box;
            flex-wrap: wrap;
        }
        .stp-strength-label {
            font-size: 11px;
            font-weight: 600;
            color: #fff;
            white-space: nowrap;
            margin-left: auto;
        }
        .stp-strength-input {
            font-size: 12px;
            color: #fff;
            background: #222;
            border: 1px solid #444;
            border-radius: 4px;
            width: 58px;
            text-align: center;
            padding: 3px;
            box-sizing: border-box;
        }
        .stp-strength-input:disabled {
            opacity: 0.35;
            cursor: not-allowed;
        }
        .stp-seek-bar {
            -webkit-appearance: none;
            appearance: none;
            height: 6px;
            background: #444;
            border-radius: 3px;
            outline: none;
            cursor: pointer;
            border: 1px solid #222;
            flex: 1;
        }
        .stp-seek-bar::-webkit-slider-thumb {
            -webkit-appearance: none;
            appearance: none;
            width: 14px;
            height: 14px;
            border-radius: 50%;
            background: #ff4444;
            cursor: pointer;
            border: 2px solid #222;
        }
        .stp-timeline-viewport {
            width: 100%;
            overflow-x: auto;
            overflow-y: hidden;
        }
        .stp-timeline-viewport::-webkit-scrollbar {
            height: 10px;
        }
        .stp-timeline-viewport::-webkit-scrollbar-track {
            background: #151515;
            border-radius: 5px;
        }
        .stp-timeline-viewport::-webkit-scrollbar-thumb {
            background: #444;
            border-radius: 5px;
            border: 1px solid #000;
        }
        .stp-timeline-viewport::-webkit-scrollbar-thumb:hover {
            background: #666;
            border-color: #000;
        }
        .stp-zoom-controls {
            margin-left: 8px;
        }
        .stp-zoom-slider {
            width: 100px;
            -webkit-appearance: none;
            appearance: none;
            height: 4px;
            background: #444;
            border-radius: 2px;
            outline: none;
            cursor: pointer;
        }
        .stp-zoom-slider::-webkit-slider-thumb {
            -webkit-appearance: none;
            appearance: none;
            width: 12px;
            height: 12px;
            border-radius: 50%;
            background: #aaa;
            cursor: pointer;
        }
        .stp-segment-bounds {
            font-size: 12px;
            color: #aaa;
            font-family: monospace;
        }
        .stp-timecode {
            font-size: 14px;
            font-weight: bold;
            color: #e0e0e0;
            font-family: monospace;
        }
        .stp-gap-menu,
        .stp-settings-menu {
            position: fixed;
            background: #1e1e1e;
            border: 1px solid #444;
            border-radius: 6px;
            padding: 6px;
            display: flex;
            flex-direction: column;
            gap: 6px;
            z-index: 9999;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.7);
        }
        .stp-gap-menu-btn,
        .stp-settings-action {
            background: #2a2a2a;
            color: #e0e0e0;
            border: 1px solid #333;
            border-radius: 4px;
            padding: 6px 12px;
            font-size: 11px;
            font-family: inherit;
            cursor: pointer;
            text-align: left;
            white-space: nowrap;
            transition: background 0.15s ease;
        }
        .stp-gap-menu-btn:hover,
        .stp-settings-action:hover {
            background: #3a3a3a;
            border-color: #666;
        }
        .stp-settings-title {
            font-size: 11px;
            font-weight: 600;
            color: #888;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            padding-bottom: 4px;
            border-bottom: 1px solid #333;
            margin-bottom: 2px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 8px;
        }
        .stp-settings-close-btn {
            background: transparent;
            color: #aaa;
            border: 1px solid #333;
            border-radius: 4px;
            width: 22px;
            height: 22px;
            cursor: pointer;
        }
        .stp-settings-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
        }
        .stp-settings-label {
            font-size: 12px;
            color: #bbb;
            flex: 1;
            white-space: nowrap;
        }
        .stp-settings-input {
            background: #222;
            color: #e0e0e0;
            border: 1px solid #444;
            border-radius: 4px;
            padding: 4px 6px;
            font-size: 12px;
            width: 108px;
            box-sizing: border-box;
        }
        .stp-pill {
            padding: 4px 8px;
            font-size: 11px;
            border-radius: 999px;
            background: #161b24;
            color: #9ca3af;
            border: 1px solid #2c3442;
            white-space: nowrap;
        }
        .stp-prop-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 10px;
        }
        .stp-prop-subgrid {
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 10px;
        }
        .stp-header-row {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            flex-wrap: wrap;
        }
        .stp-inline-actions {
            display: flex;
            align-items: center;
            gap: 6px;
            flex-wrap: wrap;
        }
        .stp-full-span {
            grid-column: 1 / -1;
        }
        .stp-editor-row {
            display: flex;
            flex-direction: column;
            gap: 6px;
        }
        .stp-input-row {
            display: flex;
            align-items: stretch;
            gap: 6px;
        }
        .stp-editor-row label {
            font-size: 11px;
            font-weight: 600;
            color: #9ca3af;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }
        .stp-input-row .stp-input {
            flex: 1 1 auto;
            min-width: 0;
        }
        .stp-input,
        .stp-textarea,
        .stp-select {
            box-sizing: border-box;
            width: 100%;
            border: 1px solid #2a2f38;
            border-radius: 6px;
            background: #0f1218;
            color: #f3f4f6;
            padding: 8px 10px;
            font-size: 12px;
            outline: none;
        }
        .stp-input:focus,
        .stp-textarea:focus,
        .stp-select:focus {
            border-color: #4b5563;
        }
        .stp-textarea {
            resize: vertical;
            min-height: 92px;
            line-height: 1.45;
        }
        .stp-upload-btn {
            flex: 0 0 auto;
            white-space: nowrap;
        }
        .stp-upload-btn:disabled {
            opacity: 0.6;
            cursor: wait;
        }
        .stp-helper {
            font-size: 11px;
            color: #9ca3af;
            line-height: 1.5;
        }
        .stp-hidden {
            display: none !important;
        }
        .stp-audio-panel {
            display: flex;
            flex-direction: column;
            gap: 8px;
            padding: 10px;
            border-radius: 6px;
            background: #14181f;
            border: 1px solid #252b35;
        }
        .stp-audio-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            flex-wrap: wrap;
        }
        .stp-audio-title {
            font-size: 11px;
            color: #d1d5db;
            font-weight: 600;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
            max-width: 100%;
        }
        .stp-audio-summary {
            font-size: 11px;
            color: #7dd3fc;
            font-weight: 600;
            background: rgba(14, 165, 233, 0.12);
            border: 1px solid rgba(14, 165, 233, 0.2);
            border-radius: 999px;
            padding: 3px 8px;
            white-space: nowrap;
        }
        .stp-audio-player {
            width: 100%;
            height: 38px;
        }
        .stp-audio-ruler {
            position: relative;
            width: 100%;
            height: 22px;
            font-size: 10px;
            color: #9ca3af;
            pointer-events: none;
            user-select: none;
        }
        .stp-audio-slider {
            position: relative;
            width: 100%;
            height: 24px;
            background: #0b0e13;
            border: 1px solid #20252e;
            border-radius: 6px;
            cursor: pointer;
            user-select: none;
            box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.45);
        }
        .stp-audio-fill {
            position: absolute;
            height: 100%;
            background: rgba(34, 197, 94, 0.28);
            pointer-events: none;
        }
        .stp-audio-handle {
            position: absolute;
            top: 0;
            width: 8px;
            height: 100%;
            background: #22c55e;
            transform: translateX(-50%);
            pointer-events: none;
            border-radius: 3px;
            box-shadow: 0 0 4px rgba(0, 0, 0, 0.8);
        }
        .stp-audio-empty {
            font-size: 11px;
            color: #9ca3af;
            line-height: 1.45;
        }
        .stp-track-selector {
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
        }
        .stp-track-pill {
            border: 1px solid #2c3442;
            background: #161b24;
            color: #d1d5db;
            border-radius: 999px;
            padding: 5px 10px;
            font-size: 11px;
            cursor: pointer;
        }
        .stp-track-pill:hover {
            border-color: #4b5563;
            background: #1c2430;
        }
        .stp-track-pill-active {
            background: #0f2a3b;
            border-color: #38bdf8;
            color: #e0f2fe;
        }
        .stp-music-lane {
            position: relative;
            min-height: 48px;
            border-radius: 6px;
            border: 1px solid #252b35;
            background: #10141b;
            padding: 8px;
            box-sizing: border-box;
            overflow: hidden;
        }
        .stp-music-lane-empty {
            font-size: 11px;
            color: #9ca3af;
            line-height: 1.45;
        }
        .stp-music-block {
            position: absolute;
            height: 28px;
            border-radius: 6px;
            border: 1px solid rgba(14, 165, 233, 0.28);
            background: rgba(14, 165, 233, 0.16);
            color: #e0f2fe;
            font-size: 11px;
            display: flex;
            align-items: center;
            padding: 0 8px;
            box-sizing: border-box;
            overflow: hidden;
            white-space: nowrap;
            text-overflow: ellipsis;
            cursor: pointer;
        }
        .stp-music-block-active {
            background: rgba(34, 197, 94, 0.24);
            border-color: rgba(34, 197, 94, 0.5);
        }
        @media (max-width: 880px) {
            .stp-prop-grid,
            .stp-prop-subgrid {
                grid-template-columns: 1fr;
            }
        }
    `;
    document.head.appendChild(styleEl);
}

function hideWidget(widget) {
    if (!widget) return;
    if (!widget.options) widget.options = {};
    widget.hidden = true;
    widget.options.hidden = true;
    widget.computeSize = () => [0, 0];
    if (widget.element) widget.element.style.display = "none";
}

function clamp(value, min, max) {
    return Math.max(min, Math.min(max, value));
}

function asNumber(value, fallback) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : fallback;
}

function normalizeMode(value) {
    if (value == null) return "t2v";
    const key = String(value).trim().toLowerCase().replace(/\s+/g, "_");
    return MODE_ALIASES[key] || "t2v";
}

function sortSegments(segments) {
    segments.sort((left, right) => {
        const diff = left.start - right.start;
        if (diff !== 0) return diff;
        return String(left.id || "").localeCompare(String(right.id || ""));
    });
}

function secondsToFrames(seconds, frameRate) {
    return Math.max(0, Math.round(Math.max(0, seconds) * Math.max(1, frameRate)));
}

function framesToSeconds(frames, frameRate) {
    return Math.max(0, frames / Math.max(1, frameRate));
}

function getSegmentEnd(segment) {
    return segment.start + segment.length;
}

function getPlannedDurationFrames(segments, fallbackFrames = 1) {
    const furthestEnd = segments.reduce((maxEnd, segment) => Math.max(maxEnd, getSegmentEnd(segment)), 0);
    return Math.max(fallbackFrames, furthestEnd);
}

function resolveOptionalDurationFrames(segment, frameRate) {
    if (!segment || typeof segment !== "object") return 0;
    if (segment.duration_frames != null) {
        return Math.max(MIN_SEGMENT_FRAMES, Math.round(asNumber(segment.duration_frames, MIN_SEGMENT_FRAMES)));
    }
    if (segment.length != null) {
        return Math.max(MIN_SEGMENT_FRAMES, Math.round(asNumber(segment.length, MIN_SEGMENT_FRAMES)));
    }
    if (segment.duration_seconds != null) {
        return Math.max(MIN_SEGMENT_FRAMES, secondsToFrames(asNumber(segment.duration_seconds, 0), frameRate));
    }
    return 0;
}

function resolveTrimStartFrames(segment, frameRate) {
    if (!segment || typeof segment !== "object") return 0;
    if (segment.trimStart != null) {
        return Math.max(0, Math.round(asNumber(segment.trimStart, 0)));
    }
    if (segment.trim_start != null) {
        return Math.max(0, Math.round(asNumber(segment.trim_start, 0)));
    }
    if (segment.trimStartSeconds != null) {
        return Math.max(0, secondsToFrames(asNumber(segment.trimStartSeconds, 0), frameRate));
    }
    if (segment.trim_start_seconds != null) {
        return Math.max(0, secondsToFrames(asNumber(segment.trim_start_seconds, 0), frameRate));
    }
    // Written by earlier versions of buildPlannerJson
    if (segment.speech_trim_start_seconds != null) {
        return Math.max(0, secondsToFrames(asNumber(segment.speech_trim_start_seconds, 0), frameRate));
    }
    return 0;
}

function isMusicTrackEntry(entry) {
    if (!entry || typeof entry !== "object") return false;
    return String(entry.kind || "music").trim().toLowerCase() !== "speech";
}

function makeMusicTrackId(index) {
    return `music_${Date.now()}_${index}_${Math.random().toString(36).slice(2, 6)}`;
}

function normalizeMusicTrack(rawTrack, frameRate, index) {
    return {
        id: String(rawTrack.id || makeMusicTrackId(index)),
        label: String(rawTrack.label || rawTrack.name || ""),
        audio: String(rawTrack.audio || rawTrack.audioFile || rawTrack.music || rawTrack.musicFile || rawTrack.file || rawTrack.path || ""),
        start: rawTrack.start_frame != null || rawTrack.start != null || rawTrack.start_seconds != null
            ? Math.max(0, rawTrack.start_frame != null
                ? Math.round(asNumber(rawTrack.start_frame, 0))
                : rawTrack.start != null
                    ? Math.round(asNumber(rawTrack.start, 0))
                    : secondsToFrames(asNumber(rawTrack.start_seconds, 0), frameRate))
            : 0,
        length: resolveOptionalDurationFrames(rawTrack, frameRate),
        trim_start: resolveTrimStartFrames(rawTrack, frameRate),
        gain: clamp(asNumber(rawTrack.gain ?? rawTrack.volume, 1.0), 0.0, 4.0),
    };
}

function createEmptyMusicTrack(index = 1) {
    return {
        id: makeMusicTrackId(index),
        label: "",
        audio: "",
        start: 0,
        length: 0,
        trim_start: 0,
        gain: 1.0,
    };
}

function pickMusicTracks(root, frameRate) {
    const candidates = [];
    for (const key of ["music_track", "music_tracks", "audio_tracks"]) {
        const value = root[key];
        if (Array.isArray(value)) {
            for (const entry of value) {
                if (entry && typeof entry === "object") candidates.push(entry);
            }
        } else if (value && typeof value === "object") {
            candidates.push(value);
        }
    }

    const seen = new Set();
    return candidates
        .filter((entry) => isMusicTrackEntry(entry))
        .map((entry, index) => normalizeMusicTrack(entry, frameRate, index + 1))
        .filter((entry) => {
            const fingerprint = [entry.audio, entry.start, entry.length, entry.trim_start, entry.gain].join("|");
            if (seen.has(fingerprint)) return false;
            seen.add(fingerprint);
            return true;
        });
}

function makeSegmentId(index) {
    return `segment_${Date.now()}_${index}_${Math.random().toString(36).slice(2, 6)}`;
}

function getPathLabel(value) {
    const raw = String(value || "").trim();
    if (!raw) return "";
    const parts = raw.split(/[\\/]/).filter(Boolean);
    return parts.length ? parts[parts.length - 1] : raw;
}

function getSegmentPreview(segment) {
    if (segment.mode === "i2v") return getPathLabel(segment.image) || MODE_META.i2v.empty;
    if (segment.mode === "v2v") return getPathLabel(segment.video) || MODE_META.v2v.empty;
    if (segment.mode === "fflf") {
        const first = getPathLabel(segment.first_frame);
        const last = getPathLabel(segment.last_frame);
        if (first || last) return [first || "first", last || "last"].join(" -> ");
        return MODE_META.fflf.empty;
    }
    return String(segment.prompt || "").trim() || MODE_META.t2v.empty;
}

function parsePlannerState(widgetMap) {
    const timelineWidget = widgetMap.timelineJsonWidget;
    const frameRateWidget = widgetMap.frameRateWidget;
    const widthWidget = widgetMap.defaultWidthWidget;
    const heightWidget = widgetMap.defaultHeightWidget;
    const durationWidget = widgetMap.defaultSegmentSecondsWidget;
    const strictWidget = widgetMap.strictValidationWidget;

    let parsed = null;
    try {
        parsed = JSON.parse(timelineWidget?.value || "{}");
    } catch (error) {
        parsed = null;
    }

    const root = Array.isArray(parsed) ? { segments: parsed } : (parsed && typeof parsed === "object" ? parsed : {});
    const defaults = root.defaults && typeof root.defaults === "object" ? root.defaults : {};
    const frameRate = clamp(Math.round(asNumber(root.frame_rate ?? frameRateWidget?.value, 24)), 1, 240);
    const defaultDurationSeconds = clamp(asNumber(defaults.duration_seconds ?? durationWidget?.value, 2.0), 0.05, 120.0);
    const defaultDurationFrames = Math.max(MIN_SEGMENT_FRAMES, secondsToFrames(defaultDurationSeconds, frameRate));
    const musicTracks = pickMusicTracks(root, frameRate);
    if (!musicTracks.length) {
        musicTracks.push(createEmptyMusicTrack(1));
    }

    let cursorFrames = 0;
    const rawSegments = Array.isArray(root.segments) ? [...root.segments] : [];
    const segments = rawSegments.map((segment, index) => {
        let length = defaultDurationFrames;
        if (segment.duration_frames != null) {
            length = Math.max(MIN_SEGMENT_FRAMES, Math.round(asNumber(segment.duration_frames, defaultDurationFrames)));
        } else if (segment.length != null) {
            length = Math.max(MIN_SEGMENT_FRAMES, Math.round(asNumber(segment.length, defaultDurationFrames)));
        } else if (segment.duration_seconds != null) {
            length = Math.max(MIN_SEGMENT_FRAMES, secondsToFrames(asNumber(segment.duration_seconds, defaultDurationSeconds), frameRate));
        }

        let start = cursorFrames;
        if (segment.start_frame != null) {
            start = Math.max(0, Math.round(asNumber(segment.start_frame, cursorFrames)));
        } else if (segment.start != null) {
            start = Math.max(0, Math.round(asNumber(segment.start, cursorFrames)));
        } else if (segment.start_seconds != null) {
            start = Math.max(0, secondsToFrames(asNumber(segment.start_seconds, framesToSeconds(cursorFrames, frameRate)), frameRate));
        }

        cursorFrames = Math.max(cursorFrames, start + length);

        return {
            id: String(segment.id || makeSegmentId(index + 1)),
            mode: normalizeMode(segment.mode ?? segment.segment_mode ?? segment.type),
            prompt: String(segment.prompt || ""),
            negative_prompt: String(segment.negative_prompt || ""),
            start,
            length,
            image: String(segment.image || segment.imageFile || segment.guide_image || ""),
            video: String(segment.video || segment.videoFile || segment.guide_video || ""),
            first_frame: String(segment.first_frame || segment.firstFrame || segment.first_image || ""),
            last_frame: String(segment.last_frame || segment.lastFrame || segment.last_image || ""),
            guide_strength: clamp(asNumber(segment.guide_strength, asNumber(defaults.guide_strength, 0.85)), 0.0, 1.0),
            seed: segment.seed == null ? "" : String(segment.seed),
            speech_audio: String(
                segment.speech_audio || segment.speechAudio || segment.narration_audio || segment.narrationAudio ||
                segment.voice_audio || segment.voiceAudio || segment.lip_sync_audio || segment.lipSyncAudio ||
                segment.audio || segment.audioFile || ""
            ),
            speech_trim_start: resolveTrimStartFrames(segment, frameRate),
            speech_gain: clamp(asNumber(segment.speech_gain ?? segment.speechGain ?? segment.audio_gain ?? segment.audioGain ?? segment.gain, 1.0), 0.0, 4.0),
        };
    });

    sortSegments(segments);

    return {
        frame_rate: frameRate,
        default_width: clamp(asNumber(defaults.width ?? widthWidget?.value, 768), 64, 4096),
        default_height: clamp(asNumber(defaults.height ?? heightWidget?.value, 512), 64, 4096),
        default_duration_seconds: defaultDurationSeconds,
        default_guide_strength: clamp(asNumber(defaults.guide_strength, 0.85), 0.0, 1.0),
        strict_validation: Boolean(strictWidget?.value),
        music_tracks: musicTracks,
        selected_music_track_id: musicTracks[0]?.id || "",
        segments,
    };
}

function buildPlannerJson(state) {
    const orderedSegments = [...state.segments];
    sortSegments(orderedSegments);

    const defaults = {
        width: state.default_width,
        height: state.default_height,
        duration_seconds: Number(state.default_duration_seconds.toFixed(3)),
        guide_strength: Number(state.default_guide_strength.toFixed(2)),
    };

    const segments = orderedSegments.map((segment) => {
        const negativePrompt = String(segment.negative_prompt || "").trim();
        const speechAudio = String(segment.speech_audio || "").trim();
        const imagePath = String(segment.image || "").trim();
        const videoPath = String(segment.video || "").trim();
        const firstFramePath = String(segment.first_frame || "").trim();
        const lastFramePath = String(segment.last_frame || "").trim();
        const output = {
            id: segment.id,
            mode: segment.mode,
            prompt: segment.prompt,
            start_seconds: Number(framesToSeconds(segment.start, state.frame_rate).toFixed(3)),
            duration_seconds: Number(framesToSeconds(segment.length, state.frame_rate).toFixed(3)),
        };

        if (negativePrompt) output.negative_prompt = negativePrompt;
        if (segment.seed !== "") {
            const seedValue = Number(segment.seed);
            if (Number.isFinite(seedValue)) output.seed = seedValue;
        }
        if (speechAudio) output.speech_audio = speechAudio;
        if (segment.speech_trim_start > 0) {
            output.trim_start_seconds = Number(framesToSeconds(segment.speech_trim_start, state.frame_rate).toFixed(3));
        }
        if (Math.abs((segment.speech_gain ?? 1.0) - 1.0) > 0.0001) {
            output.gain = Number(segment.speech_gain.toFixed(2));
        }
        if (segment.mode === "i2v") {
            if (imagePath) output.image = imagePath;
            if (Math.abs(segment.guide_strength - state.default_guide_strength) > 0.0001) {
                output.guide_strength = Number(segment.guide_strength.toFixed(2));
            }
        }
        if (segment.mode === "v2v" && videoPath) output.video = videoPath;
        if (segment.mode === "fflf") {
            if (firstFramePath) output.first_frame = firstFramePath;
            if (lastFramePath) output.last_frame = lastFramePath;
        }
        return output;
    });

    const root = {
        frame_rate: state.frame_rate,
        duration_seconds: Number(framesToSeconds(getPlannedDurationFrames(orderedSegments, Math.max(1, secondsToFrames(state.default_duration_seconds, state.frame_rate))), state.frame_rate).toFixed(3)),
        defaults,
        segments,
    };

    const musicTracks = (state.music_tracks || [])
        .filter((musicTrack) => String(musicTrack.audio || "").trim())
        .map((musicTrack) => {
            const output = {
                id: musicTrack.id,
                audio: String(musicTrack.audio || "").trim(),
            };
            if (musicTrack.label) output.label = musicTrack.label;
            if ((musicTrack.start || 0) > 0) {
                output.start_seconds = Number(framesToSeconds(musicTrack.start, state.frame_rate).toFixed(3));
            }
            if ((musicTrack.length || 0) > 0) {
                output.duration_seconds = Number(framesToSeconds(musicTrack.length, state.frame_rate).toFixed(3));
            }
            if ((musicTrack.trim_start || 0) > 0) {
                output.trim_start_seconds = Number(framesToSeconds(musicTrack.trim_start, state.frame_rate).toFixed(3));
            }
            if (Math.abs((musicTrack.gain ?? 1.0) - 1.0) > 0.0001) {
                output.gain = Number(musicTrack.gain.toFixed(2));
            }
            return output;
        });
    if (musicTracks.length === 1) {
        root.music_track = musicTracks[0];
    } else if (musicTracks.length > 1) {
        root.music_tracks = musicTracks;
    }

    return JSON.stringify(root, null, 2);
}

class SmartTimelinePlannerEditor {
    constructor(node, container, domWidget) {
        ensureStyles();
        this.node = node;
        this.container = container;
        this.domWidget = domWidget;
        this.widgetMap = {
            timelineJsonWidget: this.node.widgets.find((widget) => widget.name === "timeline_json"),
            frameRateWidget: this.node.widgets.find((widget) => widget.name === "frame_rate"),
            defaultWidthWidget: this.node.widgets.find((widget) => widget.name === "default_width"),
            defaultHeightWidget: this.node.widgets.find((widget) => widget.name === "default_height"),
            defaultSegmentSecondsWidget: this.node.widgets.find((widget) => widget.name === "default_segment_seconds"),
            strictValidationWidget: this.node.widgets.find((widget) => widget.name === "strict_validation"),
            selectedSegmentIdWidget: this.node.widgets.find((widget) => widget.name === "selected_segment_id"),
        };

        this.state = parsePlannerState(this.widgetMap);
        const savedSelectedId = this.widgetMap.selectedSegmentIdWidget?.value;
        const savedIndex = this.state.segments.findIndex((segment) => segment.id === savedSelectedId);
        this.selectedIndex = savedIndex >= 0 ? savedIndex : (this.state.segments.length ? 0 : -1);
        this.currentFrame = 0;
        this.rulerHeight = RULER_HEIGHT;
        this.blockHeight = TRACK_HEIGHT;
        this.canvasHeight = CANVAS_HEIGHT;
        this.zoomLevel = 1;
        this._lastWidth = 0;
        this._lastZoom = 1;
        this._lastScale = 1;
        this._isDragging = false;
        this._dragType = null;
        this._dragStartX = 0;
        this._dragInitialTimeline = null;
        this._dragTargetId = null;
        this._dragTargetIdRight = null;
        this._previewSegments = null;
        this._hoveredGapIdx = -1;
        this._gapMenu = null;
        this._gapMenuDismisser = null;
        this._settingsMenu = null;
        this._settingsDismisser = null;
        this.musicSourceDuration = 0;
        this.musicTrimDragging = null;
        this.musicDragOffset = 0;
        this.musicSelectionWidth = 0;

        this.createDOM();
        this.updateUIFromSelection();
        this.commitChanges(true);
        // The viewport size is watched here; graph zoom changes the scale, which onDrawForeground picks up
        this._resizeObserver = new ResizeObserver(() => this.checkResize());
        this._resizeObserver.observe(this.viewport);
    }

    destroy() {
        this._resizeObserver.disconnect();
        this.dismissGapMenu();
        this.dismissSettingsMenu();
        if (this._boundMouseMove) window.removeEventListener("mousemove", this._boundMouseMove);
        if (this._boundMouseUp) window.removeEventListener("mouseup", this._boundMouseUp);
        document.body.style.userSelect = "";
        this.wrapper?.remove();
    }

    getDefaultDurationFrames() {
        return Math.max(MIN_SEGMENT_FRAMES, secondsToFrames(this.state.default_duration_seconds, this.state.frame_rate));
    }

    getPlannedDurationFrames() {
        return getPlannedDurationFrames(this.state.segments, this.getDefaultDurationFrames());
    }

    getVisualDurationFrames() {
        const planned = this.getPlannedDurationFrames();
        const floorFrames = Math.max(this.getDefaultDurationFrames() * 3, this.state.frame_rate * 6);
        if (planned <= 0) return floorFrames;
        return Math.max(floorFrames, Math.ceil(planned * 1.25));
    }

    getMaxZoom() {
        const visualDurationSecs = this.getVisualDurationFrames() / this.state.frame_rate;
        const baseMaxZoom = Math.max(1, visualDurationSecs / 4);
        const viewportWidth = this.viewport ? this.viewport.clientWidth : 1000;
        const limitMaxZoom = 32768 / Math.max(1, viewportWidth);
        return Math.max(1, Math.min(baseMaxZoom, limitMaxZoom));
    }

    updateZoomSliderMax() {
        if (!this.zoomSlider) return;
        const maxZoom = this.getMaxZoom();
        this.zoomSlider.max = maxZoom.toFixed(2);
        if (this.zoomLevel > maxZoom) {
            this.zoomLevel = maxZoom;
            this.zoomSlider.value = String(maxZoom);
        }
    }

    formatTime(frames, dropSuffix = false) {
        const seconds = framesToSeconds(frames, this.state.frame_rate);
        const precision = seconds < 10 ? 2 : 1;
        const output = seconds.toFixed(precision);
        return dropSuffix ? output : `${output}s`;
    }

    formatAudioTime(seconds) {
        const clamped = Math.max(0, Number(seconds) || 0);
        if (clamped < 60) return `${clamped.toFixed(1)}s`;
        const minutes = Math.floor(clamped / 60);
        const remainder = (clamped % 60).toFixed(1).padStart(4, "0");
        return `${minutes}:${remainder}`;
    }

    resolveInputMediaUrl(value) {
        const raw = String(value || "").trim();
        if (!raw || raw === "none") return "";

        let filename = raw;
        let subfolder = "";
        if (filename.includes("/") || filename.includes("\\")) {
            const separator = filename.includes("/") ? "/" : "\\";
            const parts = filename.split(separator);
            filename = parts.pop();
            subfolder = parts.join("/");
        }

        return api.apiURL(`/view?filename=${encodeURIComponent(filename)}&type=input&subfolder=${encodeURIComponent(subfolder)}`);
    }

    getMusicTrimSelection() {
        const duration = Math.max(0, Number(this.musicSourceDuration) || 0);
        const trimStart = clamp(asNumber(this.musicTrimInput?.value, 0), 0, duration || 360000);
        const durationText = String(this.musicDurationInput?.value || "").trim();
        if (!duration) {
            const requestedDuration = durationText === "" ? 0 : Math.max(0.01, asNumber(durationText, 0));
            return {
                trimStart,
                trimEnd: trimStart + requestedDuration,
                selectionDuration: requestedDuration,
                hasExplicitDuration: durationText !== "",
            };
        }

        if (durationText === "") {
            return {
                trimStart,
                trimEnd: duration,
                selectionDuration: Math.max(0, duration - trimStart),
                hasExplicitDuration: false,
            };
        }

        const requestedDuration = Math.max(0.01, asNumber(durationText, duration - trimStart));
        const trimEnd = clamp(trimStart + requestedDuration, trimStart, duration);
        return {
            trimStart,
            trimEnd,
            selectionDuration: Math.max(0.01, trimEnd - trimStart),
            hasExplicitDuration: true,
        };
    }

    updateMusicPreviewRuler() {
        if (!this.musicTrimRuler) return;
        this.musicTrimRuler.innerHTML = "";

        if (!this.musicSourceDuration) return;

        const duration = this.musicSourceDuration;
        const majorTicks = 5;
        const minorTicks = 4;
        const totalTicks = (majorTicks - 1) * minorTicks;

        for (let index = 0; index <= totalTicks; index++) {
            const ratio = index / totalTicks;
            const time = duration * ratio;
            const isMajor = index % minorTicks === 0;
            const tick = document.createElement("div");
            Object.assign(tick.style, {
                position: "absolute",
                left: `${ratio * 100}%`,
                top: "0",
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                transform: "translateX(-50%)",
            });
            if (index === 0) {
                tick.style.transform = "none";
                tick.style.alignItems = "flex-start";
            }
            if (index === totalTicks) {
                tick.style.transform = "translateX(-100%)";
                tick.style.alignItems = "flex-end";
            }

            const line = document.createElement("div");
            Object.assign(line.style, {
                width: isMajor ? "2px" : "1px",
                height: isMajor ? "6px" : "4px",
                background: isMajor ? "#9ca3af" : "#4b5563",
                marginBottom: "2px",
                borderRadius: "1px",
            });
            tick.appendChild(line);

            if (isMajor) {
                const label = document.createElement("div");
                label.textContent = this.formatAudioTime(time);
                tick.appendChild(label);
            }

            this.musicTrimRuler.appendChild(tick);
        }
    }

    updateMusicPreviewUI(syncPlayer = false) {
        if (!this.musicPlayerTitle || !this.musicTrimSummary) return;

        const musicPath = String(this.musicInput?.value || "").trim();
        const hasTrack = Boolean(musicPath);
        const hasDuration = this.musicSourceDuration > 0;
        const selection = this.getMusicTrimSelection();

        this.musicPlayerTitle.textContent = hasTrack ? getPathLabel(musicPath) : "No music selected";

        if (!hasTrack) {
            this.musicTrimSummary.textContent = "Upload music to trim";
            if (this.musicEmptyHint) this.musicEmptyHint.classList.remove("stp-hidden");
            if (this.musicTrimWrapper) this.musicTrimWrapper.classList.add("stp-hidden");
            return;
        }

        if (this.musicEmptyHint) this.musicEmptyHint.classList.toggle("stp-hidden", hasDuration);
        if (this.musicTrimWrapper) this.musicTrimWrapper.classList.toggle("stp-hidden", !hasDuration);

        if (!hasDuration) {
            this.musicTrimSummary.textContent = this.musicAudioEl.error ? "Preview unavailable" : "Loading preview...";
            return;
        }

        const startRatio = selection.trimStart / this.musicSourceDuration;
        const endRatio = selection.trimEnd / this.musicSourceDuration;
        this.musicTrimStartHandle.style.left = `${startRatio * 100}%`;
        this.musicTrimEndHandle.style.left = `${endRatio * 100}%`;
        this.musicTrimFill.style.left = `${startRatio * 100}%`;
        this.musicTrimFill.style.width = `${Math.max(0, endRatio - startRatio) * 100}%`;
        this.musicTrimSummary.textContent = `Trim ${this.formatAudioTime(selection.selectionDuration)} | Start ${this.formatAudioTime(selection.trimStart)}`;

        if (syncPlayer && this.musicAudioEl?.readyState >= 1) {
            this.musicAudioEl.currentTime = selection.trimStart;
        }
    }

    refreshMusicPreviewSource() {
        if (!this.musicAudioEl) return;

        const musicPath = String(this.musicInput?.value || "").trim();
        const nextSrc = this.resolveInputMediaUrl(musicPath);
        if (!musicPath || !nextSrc) {
            this.musicSourceDuration = 0;
            this.musicAudioEl.dataset.currentSrc = "";
            this.musicAudioEl.removeAttribute("src");
            this.musicAudioEl.load();
            this.updateMusicPreviewRuler();
            this.updateMusicPreviewUI();
            return;
        }

        if (this.musicAudioEl.dataset.currentSrc !== nextSrc) {
            this.musicSourceDuration = 0;
            this.musicAudioEl.dataset.currentSrc = nextSrc;
            this.musicAudioEl.src = nextSrc;
            this.musicAudioEl.load();
        }

        this.updateMusicPreviewUI();
    }

    getMusicTracks() {
        if (!Array.isArray(this.state.music_tracks)) {
            this.state.music_tracks = [];
        }
        if (!this.state.music_tracks.length) {
            this.state.music_tracks.push(createEmptyMusicTrack(1));
        }
        return this.state.music_tracks;
    }

    getSelectedMusicTrack() {
        const tracks = this.getMusicTracks();
        let selectedId = String(this.state.selected_music_track_id || "");
        let track = tracks.find((entry) => entry.id === selectedId);
        if (!track) {
            track = tracks[0] || null;
            this.state.selected_music_track_id = track?.id || "";
        }
        return track;
    }

    getMusicTrackDisplayName(track, index) {
        const sourceLabel = getPathLabel(track.audio) || track.label || `Music ${index + 1}`;
        const startLabel = this.formatTime(track.start || 0, true);
        const durationLabel = track.length > 0 ? this.formatTime(track.length, true) : "full";
        return `${index + 1}. ${sourceLabel} | ${startLabel}s | ${durationLabel}`;
    }

    addMusicTrack() {
        const tracks = this.getMusicTracks();
        const nextTrack = createEmptyMusicTrack(tracks.length + 1);
        tracks.push(nextTrack);
        this.state.selected_music_track_id = nextTrack.id;
        this.commitChanges();
    }

    removeSelectedMusicTrack() {
        const tracks = this.getMusicTracks();
        const selectedTrack = this.getSelectedMusicTrack();
        if (!selectedTrack) return;

        const selectedIndex = tracks.findIndex((entry) => entry.id === selectedTrack.id);
        if (selectedIndex === -1) return;

        if (tracks.length === 1) {
            tracks[0] = createEmptyMusicTrack(1);
            this.state.selected_music_track_id = tracks[0].id;
        } else {
            tracks.splice(selectedIndex, 1);
            const fallbackTrack = tracks[Math.max(0, Math.min(selectedIndex, tracks.length - 1))];
            this.state.selected_music_track_id = fallbackTrack?.id || "";
        }
        this.commitChanges();
    }

    selectMusicTrack(trackId) {
        this.state.selected_music_track_id = trackId;
        this.updateMusicUI();
        this.render();
    }

    updateMusicTrackListUI() {
        if (!this.musicTrackList || !this.musicTimelineLane) return;

        const tracks = this.getMusicTracks();
        const selectedTrack = this.getSelectedMusicTrack();

        this.musicTrackList.innerHTML = "";
        tracks.forEach((track, index) => {
            const button = document.createElement("button");
            button.type = "button";
            button.className = `stp-track-pill${selectedTrack?.id === track.id ? " stp-track-pill-active" : ""}`;
            button.textContent = getPathLabel(track.audio) || `Music ${index + 1}`;
            button.addEventListener("click", () => this.selectMusicTrack(track.id));
            this.musicTrackList.appendChild(button);
        });

        this.musicTimelineLane.innerHTML = "";
        const activeTracks = tracks.filter((track) => String(track.audio || "").trim());
        if (!activeTracks.length) {
            this.musicTimelineLane.style.minHeight = "48px";
            const emptyState = document.createElement("div");
            emptyState.className = "stp-music-lane-empty";
            emptyState.textContent = "Add music tracks here. Each track can start later on the timeline and keep its own trim range.";
            this.musicTimelineLane.appendChild(emptyState);
            return;
        }

        const totalFrames = Math.max(
            this.getPlannedDurationFrames(),
            ...activeTracks.map((track) => {
                const trackLength = track.length > 0 ? track.length : Math.max(1, this.getPlannedDurationFrames() - track.start);
                return track.start + trackLength;
            }),
        );
        this.musicTimelineLane.style.minHeight = `${Math.max(48, activeTracks.length * 34 + 16)}px`;

        activeTracks.forEach((track, index) => {
            const block = document.createElement("button");
            block.type = "button";
            block.className = `stp-music-block${selectedTrack?.id === track.id ? " stp-music-block-active" : ""}`;
            const left = (track.start / Math.max(1, totalFrames)) * 100;
            const blockFrames = track.length > 0 ? track.length : Math.max(1, totalFrames - track.start);
            const width = Math.max(6, (blockFrames / Math.max(1, totalFrames)) * 100);
            block.style.left = `${left}%`;
            block.style.top = `${8 + index * 34}px`;
            block.style.width = `${Math.min(100 - left, width)}%`;
            block.textContent = this.getMusicTrackDisplayName(track, index);
            block.addEventListener("click", () => this.selectMusicTrack(track.id));
            this.musicTimelineLane.appendChild(block);
        });
    }

    createDOM() {
        this.wrapper = document.createElement("div");
        this.wrapper.className = "stp-wrapper";

        const toolbar = document.createElement("div");
        toolbar.className = "stp-toolbar";

        const actionGroup = document.createElement("div");
        actionGroup.className = "stp-actions";
        actionGroup.appendChild(this.makeToolbarButton("Add Image", () => this.addModeSegmentFreeSpace("i2v")));
        actionGroup.appendChild(this.makeToolbarButton("Add Text", () => this.addModeSegmentFreeSpace("t2v")));
        actionGroup.appendChild(this.makeToolbarButton("Add Video", () => this.addModeSegmentFreeSpace("v2v")));
        actionGroup.appendChild(this.makeToolbarButton("Add First/Last", () => this.addModeSegmentFreeSpace("fflf")));
        actionGroup.appendChild(this.makeToolbarButton("Delete", () => this.deleteSelectedSegment(), "stp-btn-danger"));

        const rightGroup = document.createElement("div");
        rightGroup.className = "stp-right-group";
        this.settingsButton = document.createElement("button");
        this.settingsButton.className = "stp-btn";
        this.settingsButton.textContent = "Settings";
        this.settingsButton.addEventListener("click", (event) => {
            event.stopPropagation();
            if (this._settingsMenu) this.dismissSettingsMenu();
            else this.showSettingsMenu(this.settingsButton);
        });
        rightGroup.appendChild(this.settingsButton);

        toolbar.appendChild(actionGroup);
        toolbar.appendChild(rightGroup);
        this.wrapper.appendChild(toolbar);

        this.viewport = document.createElement("div");
        this.viewport.className = "stp-timeline-viewport";
        this.viewport.addEventListener("wheel", (event) => {
            if (!(event.ctrlKey || event.metaKey)) return;
            event.preventDefault();
            event.stopPropagation();

            const delta = event.deltaY > 0 ? -0.5 : 0.5;
            this.zoomLevel = Math.max(1, Math.min(this.getMaxZoom(), this.zoomLevel + delta));
            if (this.zoomSlider) this.zoomSlider.value = this.zoomLevel;

            const oldWidth = this.canvas.offsetWidth;
            const newWidth = this.viewport.clientWidth * this.zoomLevel;
            const mouseX = event.clientX - this.viewport.getBoundingClientRect().left;
            const scrollRatio = (this.viewport.scrollLeft + mouseX) / Math.max(1, oldWidth);

            this.canvas.style.width = `${newWidth}px`;
            this.viewport.scrollLeft = scrollRatio * newWidth - mouseX;
            this.resizeCanvas(newWidth);
        }, { passive: false, capture: true });

        this.canvas = document.createElement("canvas");
        this.canvas.className = "stp-canvas";
        this.canvas.style.width = "100%";
        this.canvas.style.height = `${CANVAS_HEIGHT}px`;
        this.ctx = this.canvas.getContext("2d");
        this.viewport.appendChild(this.canvas);

        this.canvas.addEventListener("mousedown", (event) => this.onMouseDown(event));
        this.wrapper.appendChild(this.viewport);

        const controlsGroup = document.createElement("div");
        controlsGroup.className = "stp-controls-group";

        const infoRow = document.createElement("div");
        infoRow.className = "stp-strength-row";
        this.timeCodeDisplay = document.createElement("div");
        this.timeCodeDisplay.className = "stp-timecode";
        this.segmentBoundsDisplay = document.createElement("div");
        this.segmentBoundsDisplay.className = "stp-segment-bounds";
        this.summaryDisplay = document.createElement("div");
        this.summaryDisplay.className = "stp-segment-bounds";
        this.inlineGuideLabel = document.createElement("span");
        this.inlineGuideLabel.className = "stp-strength-label";
        this.inlineGuideLabel.textContent = "Guide Strength:";
        this.inlineGuideStrengthInput = document.createElement("input");
        this.inlineGuideStrengthInput.type = "number";
        this.inlineGuideStrengthInput.min = "0";
        this.inlineGuideStrengthInput.max = "1";
        this.inlineGuideStrengthInput.step = "0.01";
        this.inlineGuideStrengthInput.className = "stp-strength-input";
        this.trackTyping(this.inlineGuideStrengthInput);
        this.inlineGuideStrengthInput.addEventListener("input", () => {
            const segmentId = this.getSelectedSegmentId();
            if (!segmentId) return;
            const segment = this.state.segments.find((entry) => entry.id === segmentId);
            if (!segment || segment.mode !== "i2v") return;
            segment.guide_strength = clamp(asNumber(this.inlineGuideStrengthInput.value, segment.guide_strength), 0.0, 1.0);
            this.guideStrengthField.value = String(Number(segment.guide_strength.toFixed(2)));
            this.commitChanges();
        });
        infoRow.appendChild(this.timeCodeDisplay);
        infoRow.appendChild(this.segmentBoundsDisplay);
        infoRow.appendChild(this.summaryDisplay);
        infoRow.appendChild(this.inlineGuideLabel);
        infoRow.appendChild(this.inlineGuideStrengthInput);

        const playerControls = document.createElement("div");
        playerControls.className = "stp-player-controls";
        this.seekBar = document.createElement("input");
        this.seekBar.type = "range";
        this.seekBar.className = "stp-seek-bar";
        this.seekBar.min = "0";
        this.seekBar.value = "0";
        this.seekBar.addEventListener("input", (event) => {
            this.currentFrame = clamp(Math.round(asNumber(event.target.value, this.currentFrame)), 0, this.getVisualDurationFrames());
            this.render();
        });

        const zoomControls = document.createElement("div");
        zoomControls.className = "stp-zoom-controls";
        const zoomOutButton = document.createElement("button");
        zoomOutButton.className = "stp-icon-btn";
        zoomOutButton.textContent = "-";
        zoomOutButton.title = "Zoom Out";
        zoomOutButton.addEventListener("click", () => {
            this.zoomLevel = Math.max(1, this.zoomLevel - 0.5);
            this.zoomSlider.value = String(this.zoomLevel);
            this.zoomSlider.dispatchEvent(new Event("input"));
        });

        this.zoomSlider = document.createElement("input");
        this.zoomSlider.type = "range";
        this.zoomSlider.className = "stp-zoom-slider";
        this.zoomSlider.min = "1";
        this.zoomSlider.max = "1";
        this.zoomSlider.step = "0.1";
        this.zoomSlider.value = "1";
        this.zoomSlider.title = "Zoom Level";
        this.zoomSlider.addEventListener("input", (event) => {
            this.zoomLevel = parseFloat(event.target.value);
            const viewportWidth = this.viewport.clientWidth;
            const newCanvasWidth = Math.max(viewportWidth, viewportWidth * this.zoomLevel);
            this.canvas.style.width = `${newCanvasWidth}px`;
            this.resizeCanvas(newCanvasWidth);
            this._lastWidth = viewportWidth;
            this._lastZoom = this.zoomLevel;
            const totalFrames = this.getVisualDurationFrames();
            const playheadRatio = this.currentFrame / Math.max(1, totalFrames);
            const newPlayheadX = playheadRatio * newCanvasWidth;
            this.viewport.scrollLeft = newPlayheadX - (viewportWidth / 2);
        });

        const zoomInButton = document.createElement("button");
        zoomInButton.className = "stp-icon-btn";
        zoomInButton.textContent = "+";
        zoomInButton.title = "Zoom In";
        zoomInButton.addEventListener("click", () => {
            this.zoomLevel = Math.min(this.getMaxZoom(), this.zoomLevel + 0.5);
            this.zoomSlider.value = String(this.zoomLevel);
            this.zoomSlider.dispatchEvent(new Event("input"));
        });

        const zoomFitButton = document.createElement("button");
        zoomFitButton.className = "stp-icon-btn";
        zoomFitButton.textContent = "Fit";
        zoomFitButton.title = "Zoom to Fit";
        zoomFitButton.addEventListener("click", () => {
            this.zoomLevel = 1;
            this.zoomSlider.value = "1";
            const viewportWidth = this.viewport.clientWidth;
            this.canvas.style.width = `${viewportWidth}px`;
            this.resizeCanvas(viewportWidth);
            this.viewport.scrollLeft = 0;
        });

        zoomControls.appendChild(zoomOutButton);
        zoomControls.appendChild(this.zoomSlider);
        zoomControls.appendChild(zoomInButton);
        zoomControls.appendChild(zoomFitButton);

        playerControls.appendChild(this.seekBar);
        playerControls.appendChild(zoomControls);
        controlsGroup.appendChild(infoRow);
        controlsGroup.appendChild(playerControls);
        this.wrapper.appendChild(controlsGroup);

        this.propContainer = document.createElement("div");
        this.propContainer.className = "stp-prop-container";

        const topGrid = document.createElement("div");
        topGrid.className = "stp-prop-grid";
        this.modeSelect = this.makeSelectField(topGrid, "Segment Type", [
            ["t2v", "Text to Video"],
            ["i2v", "Image to Video"],
            ["v2v", "Video to Video"],
            ["fflf", "First / Last Frame"],
        ], () => this.commitSegmentChanges());
        this.startInput = this.makeNumberField(topGrid, "Start Sec", 0, 3600, 0.001, () => this.commitSegmentChanges());
        this.durationInput = this.makeNumberField(topGrid, "Duration Sec", 0.01, 120.0, 0.1, () => this.commitSegmentChanges());
        this.guideStrengthField = this.makeNumberField(topGrid, "Guide Strength", 0.0, 1.0, 0.01, () => this.commitSegmentChanges());
        topGrid.classList.add("stp-hidden");
        this.propContainer.appendChild(topGrid);

        const promptWrapper = document.createElement("div");
        promptWrapper.className = "stp-editor-row";
        const promptLabel = document.createElement("label");
        promptLabel.textContent = "Prompt";
        this.promptInput = document.createElement("textarea");
        this.promptInput.className = "stp-prompt-area";
        this.promptInput.addEventListener("input", () => this.commitSegmentChanges());
        promptWrapper.appendChild(promptLabel);
        promptWrapper.appendChild(this.promptInput);
        this.promptInput._wrapper = promptWrapper;
        this.propContainer.appendChild(promptWrapper);

        const assetGrid = document.createElement("div");
        assetGrid.className = "stp-prop-subgrid";
        this.imageInput = this.makeTextField(assetGrid, "Image Path", () => this.commitSegmentChanges(), {
            uploadAccept: "image/*",
            uploadKind: "image",
            assetKey: "image",
        });
        this.videoInput = this.makeTextField(assetGrid, "Video Path", () => this.commitSegmentChanges(), {
            uploadAccept: "video/*",
            uploadKind: "video",
            assetKey: "video",
        });
        this.firstFrameInput = this.makeTextField(assetGrid, "First Frame Path", () => this.commitSegmentChanges(), {
            uploadAccept: "image/*",
            uploadKind: "image",
            assetKey: "first_frame",
        });
        this.lastFrameInput = this.makeTextField(assetGrid, "Last Frame Path", () => this.commitSegmentChanges(), {
            uploadAccept: "image/*",
            uploadKind: "image",
            assetKey: "last_frame",
        });
        this.propContainer.appendChild(assetGrid);

        const advanced = document.createElement("div");
        advanced.className = "stp-prop-subgrid";
        this.negativePromptInput = this.makeTextField(advanced, "Negative Prompt", () => this.commitSegmentChanges());
        this.seedInput = this.makeTextField(advanced, "Seed", () => this.commitSegmentChanges());
        this.propContainer.appendChild(advanced);

        const speechGrid = document.createElement("div");
        speechGrid.className = "stp-prop-subgrid";
        this.speechAudioInput = this.makeTextField(speechGrid, "Speech Audio", () => this.commitSegmentChanges(), {
            uploadAccept: "audio/*",
            uploadKind: "audio",
            assetKey: "speech_audio",
        });
        this.speechTrimInput = this.makeNumberField(speechGrid, "Speech Trim Sec", 0, 3600, 0.01, () => this.commitSegmentChanges());
        this.speechGainField = this.makeNumberField(speechGrid, "Speech Gain", 0, 4, 0.05, () => this.commitSegmentChanges());
        this.propContainer.appendChild(speechGrid);

        const musicGroup = document.createElement("div");
        musicGroup.className = "stp-controls-group";
        const musicHeader = document.createElement("div");
        musicHeader.className = "stp-header-row";
        const musicTitle = document.createElement("div");
        musicTitle.className = "stp-settings-title";
        musicTitle.textContent = "Music Bed";
        musicHeader.appendChild(musicTitle);
        const musicActions = document.createElement("div");
        musicActions.className = "stp-inline-actions";
        this.addMusicTrackButton = this.makeToolbarButton("Add Music", () => this.addMusicTrack());
        this.removeMusicTrackButton = this.makeToolbarButton("Remove Selected", () => this.removeSelectedMusicTrack(), "stp-btn-danger");
        musicActions.appendChild(this.addMusicTrackButton);
        musicActions.appendChild(this.removeMusicTrackButton);
        musicHeader.appendChild(musicActions);
        musicGroup.appendChild(musicHeader);

        this.musicTrackList = document.createElement("div");
        this.musicTrackList.className = "stp-track-selector";
        musicGroup.appendChild(this.musicTrackList);

        this.musicTimelineLane = document.createElement("div");
        this.musicTimelineLane.className = "stp-music-lane";
        musicGroup.appendChild(this.musicTimelineLane);

        const musicTrackGrid = document.createElement("div");
        musicTrackGrid.className = "stp-prop-grid";
        this.musicInput = this.makeTextField(musicTrackGrid, "Music Track", () => this.commitMusicChanges(), {
            uploadAccept: "audio/*",
            uploadKind: "audio",
            onUploaded: (storedName) => {
                const selectedTrack = this.getSelectedMusicTrack();
                if (!selectedTrack) return;
                selectedTrack.audio = storedName;
                selectedTrack.trim_start = 0;
                selectedTrack.length = 0;
            },
        });
        this.musicInput._wrapper.classList.add("stp-full-span");
        if (this.musicInput._uploadButton) {
            this.musicInput._uploadButton.textContent = "Upload Music";
        }
        musicGroup.appendChild(musicTrackGrid);

        const musicGrid = document.createElement("div");
        musicGrid.className = "stp-prop-grid";
        this.musicStartInput = this.makeNumberField(musicGrid, "Music Start Sec", 0, 3600, 0.01, () => this.commitMusicChanges());
        this.musicDurationInput = this.makeNumberField(musicGrid, "Music Duration Sec", 0, 3600, 0.01, () => this.commitMusicChanges());
        this.musicTrimInput = this.makeNumberField(musicGrid, "Music Trim Sec", 0, 3600, 0.01, () => this.commitMusicChanges());
        this.musicGainField = this.makeNumberField(musicGrid, "Music Gain", 0, 4, 0.05, () => this.commitMusicChanges());
        musicGroup.appendChild(musicGrid);

        const musicPreview = document.createElement("div");
        musicPreview.className = "stp-audio-panel";
        const musicPreviewTop = document.createElement("div");
        musicPreviewTop.className = "stp-audio-top";
        this.musicPlayerTitle = document.createElement("span");
        this.musicPlayerTitle.className = "stp-audio-title";
        this.musicPlayerTitle.textContent = "No music selected";
        this.musicTrimSummary = document.createElement("span");
        this.musicTrimSummary.className = "stp-audio-summary";
        this.musicTrimSummary.textContent = "Upload music to trim";
        musicPreviewTop.appendChild(this.musicPlayerTitle);
        musicPreviewTop.appendChild(this.musicTrimSummary);
        musicPreview.appendChild(musicPreviewTop);

        this.musicAudioEl = document.createElement("audio");
        this.musicAudioEl.className = "stp-audio-player";
        this.musicAudioEl.controls = true;
        this.musicAudioEl.preload = "metadata";
        this.musicAudioEl.dataset.currentSrc = "";
        musicPreview.appendChild(this.musicAudioEl);

        this.musicEmptyHint = document.createElement("div");
        this.musicEmptyHint.className = "stp-audio-empty";
        this.musicEmptyHint.textContent = "Upload a music track to preview it here. Drag the trim handles below to choose the source section, then use Music Start Sec to place that bed on the overall timeline.";
        musicPreview.appendChild(this.musicEmptyHint);

        this.musicTrimWrapper = document.createElement("div");
        this.musicTrimWrapper.className = "stp-hidden";
        this.musicTrimRuler = document.createElement("div");
        this.musicTrimRuler.className = "stp-audio-ruler";
        this.musicTrimSlider = document.createElement("div");
        this.musicTrimSlider.className = "stp-audio-slider";
        this.musicTrimFill = document.createElement("div");
        this.musicTrimFill.className = "stp-audio-fill";
        this.musicTrimStartHandle = document.createElement("div");
        this.musicTrimStartHandle.className = "stp-audio-handle";
        this.musicTrimEndHandle = document.createElement("div");
        this.musicTrimEndHandle.className = "stp-audio-handle";
        this.musicTrimSlider.appendChild(this.musicTrimFill);
        this.musicTrimSlider.appendChild(this.musicTrimStartHandle);
        this.musicTrimSlider.appendChild(this.musicTrimEndHandle);
        this.musicTrimWrapper.appendChild(this.musicTrimRuler);
        this.musicTrimWrapper.appendChild(this.musicTrimSlider);
        musicPreview.appendChild(this.musicTrimWrapper);
        musicGroup.appendChild(musicPreview);

        this.musicAudioEl.onloadedmetadata = () => {
            this.musicSourceDuration = Number.isFinite(this.musicAudioEl.duration) ? this.musicAudioEl.duration : 0;
            this.updateMusicPreviewRuler();
            this.updateMusicPreviewUI();
        };
        this.musicAudioEl.onerror = () => this.updateMusicPreviewUI();
        this.musicAudioEl.onplay = () => {
            const selection = this.getMusicTrimSelection();
            if (this.musicAudioEl.currentTime < selection.trimStart || this.musicAudioEl.currentTime >= selection.trimEnd) {
                this.musicAudioEl.currentTime = selection.trimStart;
            }
        };
        this.musicAudioEl.ontimeupdate = () => {
            const selection = this.getMusicTrimSelection();
            if (this.musicAudioEl.currentTime >= selection.trimEnd) {
                this.musicAudioEl.pause();
                this.musicAudioEl.currentTime = selection.trimStart;
            }
        };
        this.musicTrimSlider.onpointerdown = (event) => {
            if (!this.musicSourceDuration) return;
            const rect = this.musicTrimSlider.getBoundingClientRect();
            const x = clamp(event.clientX - rect.left, 0, rect.width);
            const value = (x / rect.width) * this.musicSourceDuration;
            const selection = this.getMusicTrimSelection();
            const handleTolerance = (10 / rect.width) * this.musicSourceDuration;

            if (value > selection.trimStart + handleTolerance && value < selection.trimEnd - handleTolerance) {
                this.musicTrimDragging = "center";
                this.musicDragOffset = value - selection.trimStart;
                this.musicSelectionWidth = selection.selectionDuration;
            } else if (Math.abs(value - selection.trimStart) <= Math.abs(value - selection.trimEnd)) {
                this.musicTrimDragging = "start";
                this.musicTrimInput.value = String(Number(Math.min(value, selection.trimEnd).toFixed(3)));
            } else {
                this.musicTrimDragging = "end";
                this.musicDurationInput.value = String(Number(Math.max(0.01, value - selection.trimStart).toFixed(3)));
            }

            this.updateMusicPreviewUI(true);
            this.musicTrimSlider.setPointerCapture(event.pointerId);
        };
        this.musicTrimSlider.onpointermove = (event) => {
            if (!this.musicTrimDragging || !this.musicSourceDuration) return;
            const rect = this.musicTrimSlider.getBoundingClientRect();
            const x = clamp(event.clientX - rect.left, 0, rect.width);
            const value = (x / rect.width) * this.musicSourceDuration;
            const selection = this.getMusicTrimSelection();

            if (this.musicTrimDragging === "start") {
                this.musicTrimInput.value = String(Number(Math.min(value, selection.trimEnd).toFixed(3)));
            } else if (this.musicTrimDragging === "end") {
                this.musicDurationInput.value = String(Number(Math.max(0.01, value - selection.trimStart).toFixed(3)));
            } else {
                let nextStart = value - this.musicDragOffset;
                let nextEnd = nextStart + this.musicSelectionWidth;
                if (nextStart < 0) {
                    nextStart = 0;
                    nextEnd = this.musicSelectionWidth;
                } else if (nextEnd > this.musicSourceDuration) {
                    nextEnd = this.musicSourceDuration;
                    nextStart = Math.max(0, this.musicSourceDuration - this.musicSelectionWidth);
                }
                this.musicTrimInput.value = String(Number(nextStart.toFixed(3)));
                this.musicDurationInput.value = String(Number(Math.max(0.01, nextEnd - nextStart).toFixed(3)));
            }

            this.updateMusicPreviewUI(true);
        };
        this.musicTrimSlider.onpointerup = (event) => {
            this.musicTrimDragging = null;
            this.musicTrimSlider.releasePointerCapture(event.pointerId);
            this.commitMusicChanges();
        };

        const musicHelper = document.createElement("div");
        musicHelper.className = "stp-helper";
        musicHelper.textContent = "Music is global to the timeline. Add more than one music track when you need multiple cues, use the preview strip to trim the selected source, leave duration empty to let that cue run from its trim point through the rest of the current plan, and use Music Start Sec to place it on the timeline.";
        musicGroup.appendChild(musicHelper);
        this.propContainer.appendChild(musicGroup);

        this.helperText = document.createElement("div");
        this.helperText.className = "stp-helper";
        this.propContainer.appendChild(this.helperText);
        this.wrapper.appendChild(this.propContainer);

        this.container.appendChild(this.wrapper);

        this._boundMouseMove = (event) => this.onMouseMove(event);
        this._boundMouseUp = () => this.onMouseUp();
        window.addEventListener("mousemove", this._boundMouseMove);
        window.addEventListener("mouseup", this._boundMouseUp);

        this.updateLayoutMetrics();
    }

    updateLayoutMetrics() {
        const widgetElement = this.domWidget?.element;
        if (!widgetElement) return;

        widgetElement.style.width = "100%";
        widgetElement.style.margin = "0";

        let yOffset = this.domWidget.last_y;
        if (!yOffset) {
            yOffset = 30;
            if (this.node.widgets) {
                for (const widget of this.node.widgets) {
                    if (widget === this.domWidget) break;
                    yOffset += (widget.computeSize ? widget.computeSize(this.node.size[0])[1] : 20) + 4;
                }
            }
        }

        const remainingHeight = Math.max(DEFAULT_UI_HEIGHT, this.node.size[1] - yOffset - 18);
        widgetElement.style.height = `${remainingHeight}px`;
        this.wrapper.style.minHeight = `${Math.max(DEFAULT_UI_HEIGHT, remainingHeight - 8)}px`;
    }

    checkResize() {
        const viewportWidth = this.viewport ? this.viewport.clientWidth : 0;
        const currentScale = this.getRenderScale();

        if (viewportWidth > 0 && (this._lastWidth !== viewportWidth || this._lastZoom !== this.zoomLevel || this._lastScale !== currentScale)) {
            this._lastWidth = viewportWidth;
            this._lastZoom = this.zoomLevel;
            this._lastScale = currentScale;

            const newCanvasWidth = Math.max(viewportWidth, viewportWidth * this.zoomLevel);
            this.canvas.style.width = `${newCanvasWidth}px`;
            this.resizeCanvas(newCanvasWidth);
        }
    }

    getRenderScale() {
        const dpr = window.devicePixelRatio || 1;
        let graphScale = 1;
        try {
            if (window.app && window.app.canvas && window.app.canvas.ds && window.app.canvas.ds.scale) {
                graphScale = window.app.canvas.ds.scale;
            }
        } catch (error) {
        }
        return dpr * Math.max(1, graphScale);
    }

    resizeCanvas(widthPx) {
        const scale = this.getRenderScale();
        const targetWidth = Math.round(widthPx * scale);
        const targetHeight = Math.round(this.canvasHeight * scale);
        this.canvas.width = targetWidth;
        this.canvas.height = targetHeight;
        this.ctx.setTransform(scale, 0, 0, scale, 0, 0);
        this.render();
    }

    getMousePos(event) {
        const rect = this.canvas.getBoundingClientRect();
        const scaleX = this.canvas.offsetWidth / Math.max(1, rect.width);
        const scaleY = this.canvas.offsetHeight / Math.max(1, rect.height);
        return {
            x: (event.clientX - rect.left) * scaleX,
            y: (event.clientY - rect.top) * scaleY,
        };
    }

    getSelectedSegmentId() {
        return this.state.segments[this.selectedIndex]?.id || null;
    }

    getSelectedSegment(sourceSegments = null) {
        const selectedId = this.getSelectedSegmentId();
        if (!selectedId) return null;
        const list = sourceSegments || this._previewSegments || this.state.segments;
        return list.find((segment) => segment.id === selectedId) || null;
    }

    setSelectedById(segmentId) {
        sortSegments(this.state.segments);
        this.selectedIndex = this.state.segments.findIndex((segment) => segment.id === segmentId);
    }

    updatePlayerUI() {
        if (this.seekBar) {
            this.seekBar.max = String(this.getVisualDurationFrames());
            this.seekBar.value = String(Math.round(clamp(this.currentFrame, 0, this.getVisualDurationFrames())));
        }
        if (this.timeCodeDisplay) {
            this.timeCodeDisplay.textContent = this.formatTime(this.currentFrame);
        }
        if (this.summaryDisplay) {
            const activeMusicTracks = (this.state.music_tracks || []).filter((track) => String(track.audio || "").trim()).length;
            const musicSuffix = activeMusicTracks ? ` | Music: ${activeMusicTracks}` : "";
            this.summaryDisplay.textContent = `${this.state.segments.length} clip${this.state.segments.length === 1 ? "" : "s"} | Timeline: ${this.formatTime(this.getPlannedDurationFrames())}${musicSuffix}`;
        }

        const segment = this.getSelectedSegment();
        if (segment) {
            this.segmentBoundsDisplay.textContent = `Start: ${this.formatTime(segment.start, true)} | End: ${this.formatTime(getSegmentEnd(segment), true)}`;
            if (this.inlineGuideStrengthInput) {
                this.setNumberField(this.inlineGuideStrengthInput, String(Number(segment.guide_strength.toFixed(2))));
                this.inlineGuideStrengthInput.disabled = segment.mode !== "i2v";
            }
            if (this.inlineGuideLabel) {
                this.inlineGuideLabel.style.opacity = segment.mode === "i2v" ? "1" : "0.45";
            }
        } else {
            this.segmentBoundsDisplay.textContent = "Start: - | End: -";
            if (this.inlineGuideStrengthInput) {
                this.inlineGuideStrengthInput.value = String(Number(this.state.default_guide_strength.toFixed(2)));
                this.inlineGuideStrengthInput.disabled = true;
            }
            if (this.inlineGuideLabel) {
                this.inlineGuideLabel.style.opacity = "0.45";
            }
        }
    }

    getDefaultPromptForNewSegment() {
        const selected = this.getSelectedSegment(this.state.segments);
        return selected?.prompt?.trim() || "";
    }

    createSegment(mode, start, length) {
        return {
            id: makeSegmentId(this.state.segments.length + 1),
            mode,
            prompt: this.getDefaultPromptForNewSegment(),
            negative_prompt: "",
            start,
            length: Math.max(MIN_SEGMENT_FRAMES, length),
            image: "",
            video: "",
            first_frame: "",
            last_frame: "",
            guide_strength: this.state.default_guide_strength,
            seed: "",
            speech_audio: "",
            speech_trim_start: 0,
            speech_gain: 1.0,
        };
    }

    addModeSegmentFreeSpace(mode) {
        this.dismissGapMenu();
        const newLength = this.getDefaultDurationFrames();
        const sortedSegments = [...this.state.segments].sort((left, right) => left.start - right.start);
        let newStart = 0;
        for (const segment of sortedSegments) {
            if (newStart + newLength <= segment.start) break;
            newStart = Math.max(newStart, getSegmentEnd(segment));
        }

        const segment = this.createSegment(mode, newStart, newLength);
        this.state.segments.push(segment);
        sortSegments(this.state.segments);
        this.setSelectedById(segment.id);
        this.currentFrame = segment.start;
        this.commitChanges();
    }

    addSegmentInGap(frameStart, frameEnd, mode) {
        this.dismissGapMenu();
        const segment = this.createSegment(mode, frameStart, Math.max(MIN_SEGMENT_FRAMES, frameEnd - frameStart));
        this.state.segments.push(segment);
        sortSegments(this.state.segments);
        this.setSelectedById(segment.id);
        this.currentFrame = segment.start;
        this.commitChanges();
    }

    deleteSelectedSegment() {
        if (this.selectedIndex < 0 || this.selectedIndex >= this.state.segments.length) return;
        this.dismissGapMenu();
        this.state.segments.splice(this.selectedIndex, 1);
        this.selectedIndex = Math.min(this.selectedIndex, this.state.segments.length - 1);
        this.commitChanges();
    }

    applyDirectTiming(segmentId, proposedStart, proposedLength) {
        sortSegments(this.state.segments);
        const index = this.state.segments.findIndex((segment) => segment.id === segmentId);
        if (index < 0) return;

        const previousEnd = index > 0 ? getSegmentEnd(this.state.segments[index - 1]) : 0;
        const nextStart = index < this.state.segments.length - 1 ? this.state.segments[index + 1].start : Number.POSITIVE_INFINITY;

        const segment = this.state.segments[index];
        let length = Math.max(MIN_SEGMENT_FRAMES, Math.round(proposedLength));
        let start = Math.max(0, Math.round(proposedStart));

        if (Number.isFinite(nextStart)) {
            length = Math.min(length, Math.max(MIN_SEGMENT_FRAMES, nextStart - previousEnd));
            start = clamp(start, previousEnd, nextStart - length);
        } else {
            start = Math.max(previousEnd, start);
        }

        segment.start = start;
        segment.length = length;
        sortSegments(this.state.segments);
        this.setSelectedById(segmentId);
    }

    commitSegmentChanges() {
        const segmentId = this.getSelectedSegmentId();
        if (!segmentId) return;

        const segment = this.state.segments.find((entry) => entry.id === segmentId);
        if (!segment) return;

        segment.mode = this.modeSelect.value;
        segment.prompt = this.promptInput.value;
        segment.negative_prompt = this.negativePromptInput.value;
        segment.image = this.imageInput.value;
        segment.video = this.videoInput.value;
        segment.first_frame = this.firstFrameInput.value;
        segment.last_frame = this.lastFrameInput.value;
        segment.guide_strength = clamp(asNumber(this.guideStrengthField.value, segment.guide_strength), 0.0, 1.0);
        segment.seed = this.seedInput.value.trim();
        segment.speech_audio = this.speechAudioInput.value;
        segment.speech_trim_start = secondsToFrames(asNumber(this.speechTrimInput.value, framesToSeconds(segment.speech_trim_start || 0, this.state.frame_rate)), this.state.frame_rate);
        segment.speech_gain = clamp(asNumber(this.speechGainField.value, segment.speech_gain ?? 1.0), 0.0, 4.0);

        const proposedStart = secondsToFrames(asNumber(this.startInput.value, framesToSeconds(segment.start, this.state.frame_rate)), this.state.frame_rate);
        const proposedLength = Math.max(MIN_SEGMENT_FRAMES, secondsToFrames(asNumber(this.durationInput.value, framesToSeconds(segment.length, this.state.frame_rate)), this.state.frame_rate));
        this.applyDirectTiming(segmentId, proposedStart, proposedLength);
        this.commitChanges();
    }

    commitMusicChanges() {
        const musicTrack = this.getSelectedMusicTrack();
        if (!musicTrack) return;
        const previous = musicTrack || { audio: "", start: 0, length: 0, trim_start: 0, gain: 1.0 };
        const durationText = String(this.musicDurationInput.value || "").trim();
        musicTrack.audio = this.musicInput.value;
        musicTrack.start = secondsToFrames(asNumber(this.musicStartInput.value, framesToSeconds(previous.start || 0, this.state.frame_rate)), this.state.frame_rate);
        musicTrack.length = durationText === ""
            ? 0
            : Math.max(MIN_SEGMENT_FRAMES, secondsToFrames(asNumber(durationText, framesToSeconds(previous.length || 0, this.state.frame_rate)), this.state.frame_rate));
        musicTrack.trim_start = secondsToFrames(asNumber(this.musicTrimInput.value, framesToSeconds(previous.trim_start || 0, this.state.frame_rate)), this.state.frame_rate);
        musicTrack.gain = clamp(asNumber(this.musicGainField.value, previous.gain ?? 1.0), 0.0, 4.0);
        this.commitChanges();
    }

    commitGlobalChanges(patch = {}) {
        this.state.frame_rate = clamp(Math.round(asNumber(patch.frame_rate ?? this.state.frame_rate, this.state.frame_rate)), 1, 240);
        this.state.default_width = clamp(asNumber(patch.default_width ?? this.state.default_width, this.state.default_width), 64, 4096);
        this.state.default_height = clamp(asNumber(patch.default_height ?? this.state.default_height, this.state.default_height), 64, 4096);
        this.state.default_duration_seconds = clamp(asNumber(patch.default_duration_seconds ?? this.state.default_duration_seconds, this.state.default_duration_seconds), 0.05, 120.0);
        this.state.default_guide_strength = clamp(asNumber(patch.default_guide_strength ?? this.state.default_guide_strength, this.state.default_guide_strength), 0.0, 1.0);
        this.state.strict_validation = Boolean(patch.strict_validation ?? this.state.strict_validation);
        this.commitChanges();
    }

    syncWidgetValue(widget, value) {
        if (!widget) return;
        widget.value = value;
        if (widget.callback) {
            try {
                widget.callback(value, app.canvas, this.node, null, null);
            } catch (error) {
            }
        }
    }

    commitChanges(skipRender = false) {
        const selectedId = this.getSelectedSegmentId();
        sortSegments(this.state.segments);
        if (selectedId) this.setSelectedById(selectedId);
        else this.selectedIndex = this.state.segments.length ? 0 : -1;

        this.syncWidgetValue(this.widgetMap.timelineJsonWidget, buildPlannerJson(this.state));
        this.syncWidgetValue(this.widgetMap.frameRateWidget, this.state.frame_rate);
        this.syncWidgetValue(this.widgetMap.defaultWidthWidget, this.state.default_width);
        this.syncWidgetValue(this.widgetMap.defaultHeightWidget, this.state.default_height);
        this.syncWidgetValue(this.widgetMap.defaultSegmentSecondsWidget, this.state.default_duration_seconds);
        this.syncWidgetValue(this.widgetMap.strictValidationWidget, this.state.strict_validation);
        this.syncWidgetValue(this.widgetMap.selectedSegmentIdWidget, this.getSelectedSegmentId() || "");

        this.currentFrame = clamp(this.currentFrame, 0, this.getVisualDurationFrames());
        this.updateZoomSliderMax();
        this.updateUIFromSelection();
        this.node.setDirtyCanvas?.(true, true);
        app.graph.setDirtyCanvas(true, true);

        if (!skipRender) this.render();
    }

    makeToolbarButton(label, onClick, extraClass = "") {
        const button = document.createElement("button");
        button.className = `stp-btn ${extraClass}`.trim();
        button.textContent = label;
        button.addEventListener("click", onClick);
        return button;
    }

    makeSelectField(parent, label, options, onChange) {
        const wrapper = document.createElement("div");
        wrapper.className = "stp-editor-row";
        const labelEl = document.createElement("label");
        labelEl.textContent = label;
        const select = document.createElement("select");
        select.className = "stp-select";
        for (const [value, text] of options) {
            const option = document.createElement("option");
            option.value = value;
            option.textContent = text;
            select.appendChild(option);
        }
        select.addEventListener("change", onChange);
        wrapper.appendChild(labelEl);
        wrapper.appendChild(select);
        parent.appendChild(wrapper);
        select._wrapper = wrapper;
        return select;
    }

    makeNumberField(parent, label, min, max, step, onChange) {
        const wrapper = document.createElement("div");
        wrapper.className = "stp-editor-row";
        const labelEl = document.createElement("label");
        labelEl.textContent = label;
        const input = document.createElement("input");
        input.className = "stp-input";
        input.type = "number";
        input.min = String(min);
        input.max = String(max);
        input.step = String(step);
        this.trackTyping(input);
        input.addEventListener("input", onChange);
        wrapper.appendChild(labelEl);
        wrapper.appendChild(input);
        parent.appendChild(wrapper);
        input._wrapper = wrapper;
        return input;
    }

    // Every commit and render refreshes the fields. Rewriting the one being typed in drops the trailing dot, so "0.5" becomes "50".
    trackTyping(input) {
        input.addEventListener("input", () => { this._typingField = input; });
        input.addEventListener("blur", () => {
            this._typingField = null;
            this.updateUIFromSelection();
        });
    }

    setNumberField(input, value) {
        if (input !== this._typingField) input.value = value;
    }

    makeTextField(parent, label, onChange, options = {}) {
        const wrapper = document.createElement("div");
        wrapper.className = "stp-editor-row";
        const labelEl = document.createElement("label");
        labelEl.textContent = label;
        const inputRow = document.createElement("div");
        inputRow.className = "stp-input-row";
        const input = document.createElement("input");
        input.className = "stp-input";
        input.type = "text";
        input.addEventListener("input", onChange);
        wrapper.appendChild(labelEl);
        inputRow.appendChild(input);

        if (options.uploadAccept && options.uploadKind && (options.assetKey || typeof options.onUploaded === "function")) {
            const uploadButton = document.createElement("button");
            uploadButton.type = "button";
            uploadButton.className = "stp-btn stp-upload-btn";
            uploadButton.textContent = "Upload";
            uploadButton.addEventListener("click", () => this.promptAssetUpload(input, label, options));
            inputRow.appendChild(uploadButton);
            input._uploadButton = uploadButton;
        }

        wrapper.appendChild(inputRow);
        parent.appendChild(wrapper);
        input._wrapper = wrapper;
        return input;
    }

    makeTextAreaField(parent, label, onChange) {
        const wrapper = document.createElement("div");
        wrapper.className = "stp-editor-row";
        const labelEl = document.createElement("label");
        labelEl.textContent = label;
        const input = document.createElement("textarea");
        input.className = "stp-textarea";
        input.addEventListener("input", onChange);
        wrapper.appendChild(labelEl);
        wrapper.appendChild(input);
        parent.appendChild(wrapper);
        input._wrapper = wrapper;
        return input;
    }

    async uploadAssetFile(file, uploadKind) {
        const CHUNK_SIZE = 10 * 1024 * 1024;

        if ((uploadKind === "video" || uploadKind === "audio") && file.size > CHUNK_SIZE) {
            const totalChunks = Math.ceil(file.size / CHUNK_SIZE);
            const safeFileName = file.name.replace(/[^a-zA-Z0-9.\-_]/g, "_");
            const safeName = `${Date.now()}_${safeFileName}`;

            for (let index = 0; index < totalChunks; index++) {
                const chunk = file.slice(index * CHUNK_SIZE, (index + 1) * CHUNK_SIZE);
                const formData = new FormData();
                formData.append("file", chunk);
                formData.append("filename", safeName);
                formData.append("chunk_index", index);
                formData.append("total_chunks", totalChunks);

                const response = await api.fetchApi("/gap_video_suite/upload_chunk", {
                    method: "POST",
                    body: formData,
                });

                if (response.status !== 200) {
                    throw new Error(`Chunk upload failed with status ${response.status}`);
                }

                if (index === totalChunks - 1) {
                    const data = await response.json();
                    return data.name || safeName;
                }
            }
        }

        if (uploadKind === "video") {
            const body = new FormData();
            body.append("file", file);

            const response = await api.fetchApi("/gap_video_suite/upload_asset", {
                method: "POST",
                body,
            });

            if (response.status === 413) {
                throw new Error("File too large for direct upload");
            }
            if (response.status !== 200) {
                throw new Error(`Upload failed with status ${response.status}`);
            }

            const data = await response.json();
            return data.name || file.name;
        }

        if (uploadKind === "audio") {
            const body = new FormData();
            body.append("file", file);

            const response = await api.fetchApi("/gap_video_suite/upload_asset", {
                method: "POST",
                body,
            });

            if (response.status === 413) {
                throw new Error("File too large for direct upload");
            }
            if (response.status !== 200) {
                throw new Error(`Upload failed with status ${response.status}`);
            }

            const data = await response.json();
            return data.name || file.name;
        }

        const body = new FormData();
        body.append("image", file);

        const response = await api.fetchApi("/upload/image", {
            method: "POST",
            body,
        });

        if (response.status === 413) {
            throw new Error("File too large for direct upload");
        }
        if (response.status !== 200) {
            throw new Error(`Upload failed with status ${response.status}`);
        }

        const data = await response.json();
        return data.name || file.name;
    }

    async promptAssetUpload(targetInput, label, options) {
        const segmentId = typeof options.onUploaded === "function" ? "" : this.getSelectedSegmentId();
        if (!segmentId && typeof options.onUploaded !== "function") return;

        const uploadButton = targetInput._uploadButton;
        const originalButtonText = uploadButton?.textContent || "Upload";
        const picker = document.createElement("input");
        picker.type = "file";
        picker.accept = options.uploadAccept;
        picker.style.display = "none";
        document.body.appendChild(picker);

        const cleanup = () => {
            picker.value = "";
            picker.remove();
        };
        picker.addEventListener("cancel", cleanup);

        picker.addEventListener("change", async (event) => {
            const file = event.target.files?.[0];
            if (!file) {
                cleanup();
                return;
            }

            try {
                if (uploadButton) {
                    uploadButton.disabled = true;
                    uploadButton.textContent = "Uploading...";
                }

                const storedName = await this.uploadAssetFile(file, options.uploadKind);
                if (typeof options.onUploaded === "function") {
                    options.onUploaded(storedName);
                    targetInput.value = storedName;
                } else {
                    const segment = this.state.segments.find((entry) => entry.id === segmentId);
                    if (!segment) return;

                    segment[options.assetKey] = storedName;
                    if (this.getSelectedSegmentId() === segmentId) {
                        targetInput.value = storedName;
                    }
                }
                this.commitChanges();
            } catch (error) {
                console.error(`Smart timeline ${label} upload failed`, error);
                if (this.helperText) {
                    this.helperText.textContent = `${label} upload failed. Check console.`;
                }
            } finally {
                if (uploadButton) {
                    uploadButton.disabled = Boolean(targetInput.disabled);
                    uploadButton.textContent = originalButtonText;
                }
                cleanup();
            }
        });

        picker.click();
    }

    updateUIFromSelection() {
        const segment = this.getSelectedSegment();
        const step = Math.max(0.001, Number((1 / Math.max(1, this.state.frame_rate)).toFixed(4)));
        this.startInput.step = String(step);
        this.durationInput.step = String(step);
        this.speechTrimInput.step = String(step);
        this.musicStartInput.step = String(step);
        this.musicDurationInput.step = String(step);
        this.musicTrimInput.step = String(step);
        this.updateMusicUI();

        if (!segment) {
            [
                this.modeSelect,
                this.startInput,
                this.durationInput,
                this.promptInput,
                this.imageInput,
                this.videoInput,
                this.firstFrameInput,
                this.lastFrameInput,
                this.guideStrengthField,
                this.negativePromptInput,
                this.seedInput,
                this.speechAudioInput,
                this.speechTrimInput,
                this.speechGainField,
            ].forEach((field) => {
                field.disabled = true;
            });
            this.promptInput.value = "";
            this.negativePromptInput.value = "";
            this.seedInput.value = "";
            this.speechAudioInput.value = "";
            this.speechTrimInput.value = "0";
            this.speechGainField.value = "1";
            this.helperText.textContent = "Add clips in the gaps or from the toolbar, then adjust them directly on the main timeline just like the full editor.";
            this.imageInput._wrapper.classList.add("stp-hidden");
            this.videoInput._wrapper.classList.add("stp-hidden");
            this.firstFrameInput._wrapper.classList.add("stp-hidden");
            this.lastFrameInput._wrapper.classList.add("stp-hidden");
            this.guideStrengthField._wrapper.classList.add("stp-hidden");
            this.inlineGuideStrengthInput.disabled = true;
            this.inlineGuideLabel.style.opacity = "0.45";
            [this.imageInput, this.videoInput, this.firstFrameInput, this.lastFrameInput, this.speechAudioInput].forEach((field) => {
                if (field._uploadButton) field._uploadButton.disabled = true;
            });
            this.updatePlayerUI();
            return;
        }

        [
            this.modeSelect,
            this.startInput,
            this.durationInput,
            this.promptInput,
            this.imageInput,
            this.videoInput,
            this.firstFrameInput,
            this.lastFrameInput,
            this.guideStrengthField,
            this.negativePromptInput,
            this.seedInput,
            this.speechAudioInput,
            this.speechTrimInput,
            this.speechGainField,
        ].forEach((field) => {
            field.disabled = false;
        });

        this.modeSelect.value = segment.mode;
        this.startInput.value = String(Number(framesToSeconds(segment.start, this.state.frame_rate).toFixed(3)));
        this.durationInput.value = String(Number(framesToSeconds(segment.length, this.state.frame_rate).toFixed(3)));
        this.promptInput.value = segment.prompt;
        this.imageInput.value = segment.image;
        this.videoInput.value = segment.video;
        this.firstFrameInput.value = segment.first_frame;
        this.lastFrameInput.value = segment.last_frame;
        this.guideStrengthField.value = String(Number(segment.guide_strength.toFixed(2)));
        this.negativePromptInput.value = segment.negative_prompt;
        this.seedInput.value = segment.seed;
        this.speechAudioInput.value = segment.speech_audio || "";
        this.setNumberField(this.speechTrimInput, String(Number(framesToSeconds(segment.speech_trim_start || 0, this.state.frame_rate).toFixed(3))));
        this.setNumberField(this.speechGainField, String(Number((segment.speech_gain ?? 1.0).toFixed(2))));
        this.setNumberField(this.inlineGuideStrengthInput, String(Number(segment.guide_strength.toFixed(2))));
        this.inlineGuideStrengthInput.disabled = segment.mode !== "i2v";
        this.inlineGuideLabel.style.opacity = segment.mode === "i2v" ? "1" : "0.45";

        this.imageInput._wrapper.classList.toggle("stp-hidden", segment.mode !== "i2v");
        this.videoInput._wrapper.classList.toggle("stp-hidden", segment.mode !== "v2v");
        this.firstFrameInput._wrapper.classList.toggle("stp-hidden", segment.mode !== "fflf");
        this.lastFrameInput._wrapper.classList.toggle("stp-hidden", segment.mode !== "fflf");
        this.guideStrengthField._wrapper.classList.toggle("stp-hidden", segment.mode !== "i2v");
        if (this.imageInput._uploadButton) this.imageInput._uploadButton.disabled = segment.mode !== "i2v";
        if (this.videoInput._uploadButton) this.videoInput._uploadButton.disabled = segment.mode !== "v2v";
        if (this.firstFrameInput._uploadButton) this.firstFrameInput._uploadButton.disabled = segment.mode !== "fflf";
        if (this.lastFrameInput._uploadButton) this.lastFrameInput._uploadButton.disabled = segment.mode !== "fflf";
        if (this.speechAudioInput._uploadButton) this.speechAudioInput._uploadButton.disabled = false;

        if (segment.mode === "t2v") {
            this.helperText.textContent = "Text shots live on the same timeline surface as everything else. Add speech audio when you want narration-driven timing or a later LipSync GAP post-pass.";
        } else if (segment.mode === "i2v") {
            this.helperText.textContent = "Image shots use the same clip behavior as the full editor timeline, then route into the Director-safe lane when that branch is used. Speech audio can also ride with the shot.";
        } else if (segment.mode === "v2v") {
            this.helperText.textContent = "Video shots are planned here on the same main track, then handed off into the guide-video lane when you render them. Add speech audio if this shot also needs a later lipsync pass.";
        } else {
            this.helperText.textContent = "First/last-frame shots are placed on this same main timeline, then handed off into the first/last-frame lane when you render them. Speech audio stays attached for downstream lipsync handoff.";
        }

        this.updatePlayerUI();
    }

    updateMusicUI() {
        const musicTrack = this.getSelectedMusicTrack() || createEmptyMusicTrack(1);
        this.musicInput.value = musicTrack.audio || "";
        this.setNumberField(this.musicStartInput, String(Number(framesToSeconds(musicTrack.start || 0, this.state.frame_rate).toFixed(3))));
        this.setNumberField(this.musicDurationInput, musicTrack.length > 0
            ? String(Number(framesToSeconds(musicTrack.length, this.state.frame_rate).toFixed(3)))
            : "");
        this.setNumberField(this.musicTrimInput, String(Number(framesToSeconds(musicTrack.trim_start || 0, this.state.frame_rate).toFixed(3))));
        this.setNumberField(this.musicGainField, String(Number((musicTrack.gain ?? 1.0).toFixed(2))));
        if (this.musicInput._uploadButton) this.musicInput._uploadButton.disabled = false;
        if (this.removeMusicTrackButton) {
            const activeTracks = this.getMusicTracks().filter((track) => String(track.audio || "").trim()).length;
            this.removeMusicTrackButton.disabled = activeTracks === 0 && this.getMusicTracks().length <= 1;
        }
        this.updateMusicTrackListUI();
        this.refreshMusicPreviewSource();
        this.updateMusicPreviewUI();
    }

    renderWrappedText(text, x, y, width, height, lineHeight, color) {
        const words = String(text || "").split(/\s+/).filter(Boolean);
        if (!words.length) return;
        this.ctx.save();
        this.ctx.beginPath();
        this.ctx.rect(x, y, width, height);
        this.ctx.clip();
        this.ctx.fillStyle = color;
        this.ctx.font = "11px sans-serif";
        this.ctx.textAlign = "center";
        this.ctx.textBaseline = "top";

        let line = "";
        const lines = [];
        for (const word of words) {
            const test = line ? `${line} ${word}` : word;
            if (this.ctx.measureText(test).width > width && line) {
                lines.push(line);
                line = word;
            } else {
                line = test;
            }
        }
        if (line) lines.push(line);

        const maxLines = Math.max(1, Math.floor(height / lineHeight));
        const visibleLines = lines.slice(0, maxLines).map((entry, index) => {
            if (index === maxLines - 1 && lines.length > maxLines) return `${entry}…`;
            return entry;
        });

        const totalTextHeight = visibleLines.length * lineHeight;
        let textY = y + (height - totalTextHeight) / 2 + 1;
        for (const entry of visibleLines) {
            this.ctx.fillText(entry, x + width / 2, textY);
            textY += lineHeight;
        }
        this.ctx.restore();
    }

    renderSegment(segment, totalFrames, width, isSelected) {
        const meta = MODE_META[segment.mode] || MODE_META.t2v;
        const startX = (segment.start / totalFrames) * width;
        const pxWidth = (segment.length / totalFrames) * width;
        const trackY = RULER_HEIGHT;
        const descriptor = getSegmentPreview(segment);

        this.ctx.fillStyle = "#000";
        this.ctx.fillRect(startX, trackY + 1, pxWidth, this.blockHeight - 2);

        this.ctx.fillStyle = meta.fill;
        this.ctx.fillRect(startX, trackY + 1, pxWidth, this.blockHeight - 2);

        this.ctx.fillStyle = meta.accent;
        this.ctx.fillRect(startX, trackY + 1, pxWidth, 18);

        this.ctx.fillStyle = "#f6f8fb";
        this.ctx.textAlign = "left";
        this.ctx.textBaseline = "middle";
        this.ctx.font = "bold 10px sans-serif";
        this.ctx.fillText(meta.label.toUpperCase(), startX + 8, trackY + 10);

        if (pxWidth > 72) {
            this.ctx.textAlign = "right";
            this.ctx.fillText(this.formatTime(segment.length, true), startX + pxWidth - 8, trackY + 10);
        }

        this.ctx.textAlign = "left";

        if (segment.mode === "t2v") {
            const label = segment.prompt || MODE_META.t2v.empty;
            this.renderWrappedText(label, startX + 10, trackY + 28, Math.max(10, pxWidth - 20), this.blockHeight - 48, 15, "#dde6f3");
        } else {
            this.ctx.fillStyle = "rgba(255,255,255,0.08)";
            this.ctx.fillRect(startX + 8, trackY + 30, Math.max(0, pxWidth - 16), 28);
            this.ctx.fillStyle = "#eef2ff";
            this.ctx.font = "11px sans-serif";
            this.ctx.textBaseline = "middle";
            const descriptorText = descriptor || meta.empty;
            let displayText = descriptorText;
            const maxDescriptorWidth = Math.max(0, pxWidth - 24);
            while (displayText.length > 0 && this.ctx.measureText(displayText).width > maxDescriptorWidth) {
                displayText = displayText.slice(0, -1);
            }
            if (displayText !== descriptorText) displayText += "…";
            this.ctx.fillText(displayText, startX + 12, trackY + 44);

            if (segment.prompt && pxWidth > 64) {
                this.renderWrappedText(segment.prompt, startX + 10, trackY + 66, Math.max(10, pxWidth - 20), this.blockHeight - 84, 14, "#cfd8e7");
            }
        }

        if (isSelected) {
            this.ctx.strokeStyle = "#fff";
            this.ctx.lineWidth = 2;
            this.ctx.strokeRect(startX, trackY + 1, pxWidth, this.blockHeight - 2);
            this.ctx.fillStyle = "#fff";
            this.ctx.beginPath();
            this.ctx.roundRect(startX, trackY + this.blockHeight / 2 - 12, 4, 24, 2);
            this.ctx.fill();
            this.ctx.beginPath();
            this.ctx.roundRect(startX + pxWidth - 4, trackY + this.blockHeight / 2 - 12, 4, 24, 2);
            this.ctx.fill();
        } else {
            this.ctx.strokeStyle = "#000";
            this.ctx.lineWidth = 1.5;
            this.ctx.strokeRect(startX, trackY + 1, pxWidth, this.blockHeight - 2);
        }
    }

    renderRuler(totalFrames, width) {
        this.ctx.fillStyle = "#1e1e1e";
        this.ctx.fillRect(0, 0, width, RULER_HEIGHT);
        this.ctx.fillStyle = "#aaa";
        this.ctx.textAlign = "center";
        this.ctx.textBaseline = "middle";
        this.ctx.font = "10px sans-serif";

        const frameRate = this.state.frame_rate;
        const steps = [0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600];
        const minSpacingPx = 60;
        let majorStep = steps[steps.length - 1];
        for (const step of steps) {
            const stepFrames = step * frameRate;
            const spacingPx = (stepFrames / totalFrames) * width;
            if (spacingPx >= minSpacingPx) {
                majorStep = step;
                break;
            }
        }

        const majorStepFrames = majorStep * frameRate;
        let minorStep;
        if (majorStep <= 0.2) minorStep = majorStep / 2;
        else if (majorStep <= 1) minorStep = majorStep / 5;
        else if (majorStep <= 5) minorStep = 1;
        else if (majorStep <= 15) minorStep = 5;
        else if (majorStep <= 30) minorStep = 10;
        else if (majorStep <= 60) minorStep = 10;
        else minorStep = majorStep / 5;
        const minorStepFrames = minorStep * frameRate;

        this.ctx.fillStyle = "#444";
        const totalMinorTicks = Math.floor(totalFrames / Math.max(1, minorStepFrames));
        for (let index = 0; index <= totalMinorTicks; index++) {
            const frameValue = index * minorStepFrames;
            if (Math.abs(frameValue % majorStepFrames) < 0.1) continue;
            const x = (frameValue / totalFrames) * width;
            this.ctx.fillRect(Math.floor(x), RULER_HEIGHT - 3, 1, 3);
        }

        this.ctx.fillStyle = "#aaa";
        const totalMajorTicks = Math.floor(totalFrames / Math.max(1, majorStepFrames));
        for (let index = 0; index <= totalMajorTicks; index++) {
            const frameValue = index * majorStepFrames;
            const x = (frameValue / totalFrames) * width;
            this.ctx.fillRect(Math.floor(x), RULER_HEIGHT - 6, 1, 6);
            if (frameValue > 0 && frameValue < totalFrames) {
                this.ctx.fillText(this.formatTime(frameValue, true), x, RULER_HEIGHT / 2);
            }
        }

        this.ctx.textAlign = "left";
        this.ctx.fillText("0", 4, RULER_HEIGHT / 2);
    }

    getGapRegions() {
        const totalFrames = this.getVisualDurationFrames();
        const width = this.canvas.offsetWidth || this._lastWidth || 0;
        const gaps = [];
        if (!width) return gaps;

        let cursor = 0;
        const sortedSegments = [...this.state.segments].sort((left, right) => left.start - right.start);
        for (const segment of sortedSegments) {
            if (segment.start > cursor) {
                const x0 = (cursor / totalFrames) * width;
                const x1 = (segment.start / totalFrames) * width;
                gaps.push({
                    frameStart: cursor,
                    frameEnd: segment.start,
                    centerX: (x0 + x1) / 2,
                    centerY: RULER_HEIGHT + this.blockHeight / 2,
                    widthPx: x1 - x0,
                });
            }
            cursor = getSegmentEnd(segment);
        }

        if (cursor < totalFrames) {
            const x0 = (cursor / totalFrames) * width;
            const x1 = width;
            gaps.push({
                frameStart: cursor,
                frameEnd: totalFrames,
                centerX: (x0 + x1) / 2,
                centerY: RULER_HEIGHT + this.blockHeight / 2,
                widthPx: x1 - x0,
            });
        }

        return gaps;
    }

    showGapMenu(clientX, clientY, gap) {
        this.dismissGapMenu();
        const menu = document.createElement("div");
        menu.className = "stp-gap-menu";
        menu.style.left = `${clientX + 6}px`;
        menu.style.top = `${clientY - 10}px`;

        const options = [
            ["Add Text Shot", "t2v"],
            ["Add Image Shot", "i2v"],
            ["Add Video Shot", "v2v"],
            ["Add First/Last Shot", "fflf"],
        ];

        for (const [label, mode] of options) {
            const button = document.createElement("button");
            button.className = "stp-gap-menu-btn";
            button.textContent = label;
            button.addEventListener("click", () => {
                this.addSegmentInGap(gap.frameStart, gap.frameEnd, mode);
                this.dismissGapMenu();
            });
            menu.appendChild(button);
        }

        document.body.appendChild(menu);
        this._gapMenu = menu;
        setTimeout(() => {
            this._gapMenuDismisser = (event) => {
                if (!menu.contains(event.target)) this.dismissGapMenu();
            };
            document.addEventListener("pointerdown", this._gapMenuDismisser, true);
        }, 0);
    }

    dismissGapMenu() {
        if (this._gapMenu) {
            this._gapMenu.remove();
            this._gapMenu = null;
        }
        if (this._gapMenuDismisser) {
            document.removeEventListener("pointerdown", this._gapMenuDismisser, true);
            this._gapMenuDismisser = null;
        }
    }

    makeSettingsRow(label, input) {
        const row = document.createElement("div");
        row.className = "stp-settings-row";
        const labelEl = document.createElement("span");
        labelEl.className = "stp-settings-label";
        labelEl.textContent = label;
        row.appendChild(labelEl);
        row.appendChild(input);
        return row;
    }

    makeSettingsNumberInput(value, step, min, max, onCommit) {
        const input = document.createElement("input");
        input.className = "stp-settings-input";
        input.type = "number";
        input.value = String(value);
        input.step = String(step);
        input.min = String(min);
        input.max = String(max);
        input.addEventListener("change", () => onCommit(asNumber(input.value, value)));
        return input;
    }

    showSettingsMenu(anchorEl) {
        this.dismissSettingsMenu();
        const menu = document.createElement("div");
        menu.className = "stp-settings-menu";

        const title = document.createElement("div");
        title.className = "stp-settings-title";
        const titleLabel = document.createElement("span");
        titleLabel.textContent = "Planner Settings";
        const closeButton = document.createElement("button");
        closeButton.className = "stp-settings-close-btn";
        closeButton.textContent = "x";
        closeButton.addEventListener("click", () => this.dismissSettingsMenu());
        title.appendChild(titleLabel);
        title.appendChild(closeButton);
        menu.appendChild(title);

        menu.appendChild(this.makeSettingsRow(
            "FPS",
            this.makeSettingsNumberInput(this.state.frame_rate, 1, 1, 240, (value) => this.commitGlobalChanges({ frame_rate: clamp(value, 1, 240) }))
        ));
        menu.appendChild(this.makeSettingsRow(
            "Width",
            this.makeSettingsNumberInput(this.state.default_width, 32, 64, 4096, (value) => this.commitGlobalChanges({ default_width: clamp(value, 64, 4096) }))
        ));
        menu.appendChild(this.makeSettingsRow(
            "Height",
            this.makeSettingsNumberInput(this.state.default_height, 32, 64, 4096, (value) => this.commitGlobalChanges({ default_height: clamp(value, 64, 4096) }))
        ));
        menu.appendChild(this.makeSettingsRow(
            "Default Sec",
            this.makeSettingsNumberInput(this.state.default_duration_seconds, 0.1, 0.05, 120, (value) => this.commitGlobalChanges({ default_duration_seconds: clamp(value, 0.05, 120) }))
        ));
        menu.appendChild(this.makeSettingsRow(
            "Guide",
            this.makeSettingsNumberInput(this.state.default_guide_strength, 0.01, 0, 1, (value) => this.commitGlobalChanges({ default_guide_strength: clamp(value, 0, 1) }))
        ));

        const strictInput = document.createElement("input");
        strictInput.type = "checkbox";
        strictInput.checked = Boolean(this.state.strict_validation);
        strictInput.addEventListener("change", () => this.commitGlobalChanges({ strict_validation: strictInput.checked }));
        menu.appendChild(this.makeSettingsRow("Strict", strictInput));

        const note = document.createElement("div");
        note.className = "stp-helper";
        note.textContent = "These values change planner defaults and manifest output. The timeline interaction stays on the main canvas like the full editor.";
        menu.appendChild(note);

        document.body.appendChild(menu);
        const rect = anchorEl.getBoundingClientRect();
        const menuW = menu.offsetWidth || 230;
        const menuH = menu.offsetHeight || 280;
        let left = rect.right - menuW;
        let top = rect.bottom + 6;
        if (left < 4) left = 4;
        if (top + menuH > window.innerHeight - 4) top = rect.top - menuH - 6;
        menu.style.left = `${left}px`;
        menu.style.top = `${top}px`;

        this._settingsMenu = menu;
        setTimeout(() => {
            this._settingsDismisser = (event) => {
                if (!menu.contains(event.target) && !anchorEl.contains(event.target)) this.dismissSettingsMenu();
            };
            document.addEventListener("mousedown", this._settingsDismisser);
        }, 0);
    }

    dismissSettingsMenu() {
        if (this._settingsMenu) {
            this._settingsMenu.remove();
            this._settingsMenu = null;
        }
        if (this._settingsDismisser) {
            document.removeEventListener("mousedown", this._settingsDismisser);
            this._settingsDismisser = null;
        }
    }

    getHitTest(mouseX, mouseY) {
        const width = this.canvas.offsetWidth;
        const totalFrames = this.getVisualDurationFrames();

        const playheadX = (this.currentFrame / totalFrames) * width;
        if (mouseY <= RULER_HEIGHT && Math.abs(mouseX - playheadX) <= 12) {
            return { type: "playhead" };
        }

        if (mouseY <= RULER_HEIGHT) {
            return { type: "ruler" };
        }

        if (mouseY < RULER_HEIGHT || mouseY > this.canvasHeight) return null;
        if (!this.state.segments.length) return null;

        const sortedSegments = [...this.state.segments]
            .map((segment, index) => ({ ...segment, originalIndex: index }))
            .sort((left, right) => left.start - right.start);

        const HANDLE_CORE = 4;
        for (let index = 0; index < sortedSegments.length; index++) {
            const segment = sortedSegments[index];
            const startX = (segment.start / totalFrames) * width;
            const pxWidth = (segment.length / totalFrames) * width;
            const endX = startX + pxWidth;
            const previousSegment = sortedSegments[index - 1];
            const nextSegment = sortedSegments[index + 1];

            const isLeftJoint = previousSegment && getSegmentEnd(previousSegment) === segment.start;
            if (!isLeftJoint && Math.abs(mouseX - startX) <= HANDLE_HIT_PX) {
                return { type: "edge", index: segment.originalIndex, dir: "left" };
            }

            const isRightJoint = nextSegment && nextSegment.start === getSegmentEnd(segment);
            if (isRightJoint) {
                const deltaX = mouseX - endX;
                if (Math.abs(deltaX) <= HANDLE_HIT_PX) {
                    if (deltaX < -HANDLE_CORE) {
                        return { type: "edge", index: segment.originalIndex, dir: "right" };
                    }
                    if (deltaX > HANDLE_CORE) {
                        return { type: "edge", index: nextSegment.originalIndex, dir: "left" };
                    }
                    return { type: "joint", leftIndex: segment.originalIndex, rightIndex: nextSegment.originalIndex };
                }
            } else if (Math.abs(mouseX - endX) <= HANDLE_HIT_PX) {
                return { type: "edge", index: segment.originalIndex, dir: "right" };
            }
        }

        for (let index = 0; index < sortedSegments.length; index++) {
            const segment = sortedSegments[index];
            const startX = (segment.start / totalFrames) * width;
            const pxWidth = (segment.length / totalFrames) * width;
            const endX = startX + pxWidth;
            if (mouseX >= startX && mouseX < endX) {
                return { type: "center", index: segment.originalIndex };
            }
        }

        return null;
    }

    onMouseDown(event) {
        if (event.button !== 0) return;
        this.dismissSettingsMenu();

        const { x, y } = this.getMousePos(event);
        const gapRegions = this.getGapRegions();
        const buttonRadius = 12;
        for (let index = 0; index < gapRegions.length; index++) {
            const gap = gapRegions[index];
            if (gap.widthPx < buttonRadius * 2 + 8) continue;
            const dx = x - gap.centerX;
            const dy = y - gap.centerY;
            if (dx * dx + dy * dy <= buttonRadius * buttonRadius) {
                this.showGapMenu(event.clientX, event.clientY, gap);
                return;
            }
        }

        const hit = this.getHitTest(x, y);
        if (!hit) {
            if (y >= RULER_HEIGHT && y <= this.canvasHeight) {
                this.selectedIndex = -1;
                this.updateUIFromSelection();
                this.render();
            }
            return;
        }

        this.dismissGapMenu();

        if (hit.type === "playhead" || hit.type === "ruler") {
            this._isDragging = true;
            this._dragType = "playhead";
            const logicalWidth = this.canvas.offsetWidth;
            const totalFrames = this.getVisualDurationFrames();
            const frameAtPointer = x * (totalFrames / logicalWidth);
            this.currentFrame = clamp(frameAtPointer, 0, totalFrames);
            this.render();
            return;
        }

        if (hit.type === "joint") {
            this.selectedIndex = hit.leftIndex;
            this._dragType = "joint";
            this._dragTargetId = this.state.segments[hit.leftIndex].id;
            this._dragTargetIdRight = this.state.segments[hit.rightIndex].id;
        } else if (hit.type === "center") {
            this.selectedIndex = hit.index;
            this._dragType = "center";
            this._dragTargetId = this.state.segments[hit.index].id;
        } else {
            this.selectedIndex = hit.index;
            this._dragType = hit.dir;
            this._dragTargetId = this.state.segments[hit.index].id;
        }

        this._isDragging = true;
        this._previewSegments = null;
        this._dragStartX = x;
        this._dragInitialTimeline = JSON.parse(JSON.stringify(this.state.segments));
        this.updateUIFromSelection();
        this.render();
    }

    onMouseMove(event) {
        const { x: mouseX, y: mouseY } = this.getMousePos(event);

        if (!this._isDragging) {
            let nextHoveredGapIdx = -1;
            const buttonRadius = 12;
            const gapRegions = this.getGapRegions();
            for (let index = 0; index < gapRegions.length; index++) {
                const gap = gapRegions[index];
                if (gap.widthPx < buttonRadius * 2 + 8) continue;
                const dx = mouseX - gap.centerX;
                const dy = mouseY - gap.centerY;
                if (dx * dx + dy * dy <= buttonRadius * buttonRadius) {
                    nextHoveredGapIdx = index;
                    break;
                }
            }

            if (this._hoveredGapIdx !== nextHoveredGapIdx) {
                this._hoveredGapIdx = nextHoveredGapIdx;
                this.render();
            }

            const hit = this.getHitTest(mouseX, mouseY);
            if (nextHoveredGapIdx >= 0) this.canvas.style.cursor = "pointer";
            else if (hit?.type === "edge") this.canvas.style.cursor = "ew-resize";
            else if (hit?.type === "joint") this.canvas.style.cursor = "col-resize";
            else if (hit?.type === "center") this.canvas.style.cursor = "grab";
            else if (hit?.type === "playhead" || hit?.type === "ruler") this.canvas.style.cursor = "ew-resize";
            else this.canvas.style.cursor = "default";
            return;
        }

        if (this._dragType === "playhead") {
            this.canvas.style.cursor = "ew-resize";
            const logicalWidth = this.canvas.offsetWidth;
            const totalFrames = this.getVisualDurationFrames();
            const frameAtPointer = mouseX * (totalFrames / logicalWidth);
            this.currentFrame = clamp(frameAtPointer, 0, totalFrames);
            this.render();
            return;
        }

        this.canvas.style.cursor = this._dragType === "center"
            ? "grabbing"
            : this._dragType === "joint"
                ? "col-resize"
                : "ew-resize";

        const logicalWidth = this.canvas.offsetWidth;
        const totalFrames = this.getVisualDurationFrames();
        const dragDelta = Math.round((mouseX - this._dragStartX) * (totalFrames / logicalWidth));
        let preview = JSON.parse(JSON.stringify(this._dragInitialTimeline));

        if (this._dragType === "joint") {
            const leftIndex = preview.findIndex((segment) => segment.id === this._dragTargetId);
            const rightIndex = preview.findIndex((segment) => segment.id === this._dragTargetIdRight);
            if (leftIndex >= 0 && rightIndex >= 0) {
                const originalLeft = this._dragInitialTimeline.find((segment) => segment.id === this._dragTargetId);
                const originalRight = this._dragInitialTimeline.find((segment) => segment.id === this._dragTargetIdRight);
                const maxDeltaRight = originalRight.length - MIN_SEGMENT_FRAMES;
                const maxDeltaLeft = originalLeft.length - MIN_SEGMENT_FRAMES;
                const safeDelta = clamp(dragDelta, -maxDeltaLeft, maxDeltaRight);
                preview[leftIndex].length = originalLeft.length + safeDelta;
                preview[rightIndex].start = originalRight.start + safeDelta;
                preview[rightIndex].length = originalRight.length - safeDelta;
            }
        } else {
            const targetIndex = preview.findIndex((segment) => segment.id === this._dragTargetId);
            if (targetIndex < 0) return;

            if (this._dragType === "right") {
                let nextStart = totalFrames;
                const nextSegment = preview.find((segment) => segment.start >= getSegmentEnd(preview[targetIndex]) && segment.id !== preview[targetIndex].id);
                if (nextSegment) nextStart = nextSegment.start;
                const proposedLength = preview[targetIndex].length + dragDelta;
                preview[targetIndex].length = clamp(proposedLength, MIN_SEGMENT_FRAMES, Math.max(MIN_SEGMENT_FRAMES, nextStart - preview[targetIndex].start));
            } else if (this._dragType === "left") {
                const previousSegment = [...preview].reverse().find((segment) => getSegmentEnd(segment) <= preview[targetIndex].start && segment.id !== preview[targetIndex].id);
                const minStart = previousSegment ? getSegmentEnd(previousSegment) : 0;
                const maxStart = preview[targetIndex].start + preview[targetIndex].length - MIN_SEGMENT_FRAMES;
                const nextStart = clamp(preview[targetIndex].start + dragDelta, minStart, maxStart);
                const diff = nextStart - preview[targetIndex].start;
                preview[targetIndex].start = nextStart;
                preview[targetIndex].length -= diff;
            } else if (this._dragType === "center") {
                const initialSegments = this._dragInitialTimeline;
                const draggingIndex = initialSegments.findIndex((segment) => segment.id === this._dragTargetId);
                if (draggingIndex < 0) return;
                const draggingSegment = JSON.parse(JSON.stringify(initialSegments[draggingIndex]));
                const proposedStart = draggingSegment.start + dragDelta;
                const frameAtPointer = mouseX * (totalFrames / logicalWidth);
                preview = this.applyCenterDragPhysics(initialSegments, draggingSegment.id, proposedStart, frameAtPointer, totalFrames);
            }
        }

        this._previewSegments = preview;
        this.updateUIFromSelection();
        this.render();
    }

    applyCenterDragPhysics(initialSegments, draggingId, proposedStart, pointerFrame, durationFrames) {
        const workingSegments = JSON.parse(JSON.stringify(initialSegments));
        const draggingIndex = workingSegments.findIndex((segment) => segment.id === draggingId);
        if (draggingIndex < 0) return workingSegments;

        const draggingSegment = workingSegments[draggingIndex];
        let clampedStart = clamp(proposedStart, 0, durationFrames - draggingSegment.length);
        const baseSegments = workingSegments.filter((segment) => segment.id !== draggingSegment.id);

        let insertIndex = baseSegments.length;
        for (let index = 0; index < baseSegments.length; index++) {
            const center = baseSegments[index].start + baseSegments[index].length / 2;
            if (pointerFrame < center) {
                insertIndex = index;
                break;
            }
        }

        const leftBound = insertIndex > 0 ? getSegmentEnd(baseSegments[insertIndex - 1]) : 0;
        const rightBound = insertIndex < baseSegments.length ? baseSegments[insertIndex].start : durationFrames;
        if (rightBound - leftBound >= draggingSegment.length) {
            clampedStart = clamp(clampedStart, leftBound, rightBound - draggingSegment.length);
        } else {
            clampedStart = Math.round((leftBound + rightBound) / 2 - draggingSegment.length / 2);
        }

        const testing = [];
        for (let index = 0; index < insertIndex; index++) {
            testing.push({ ...baseSegments[index], original_start: baseSegments[index].start });
        }
        testing.push({ ...draggingSegment, start: clampedStart, original_start: clampedStart });
        const draggingInsertIndex = insertIndex;
        for (let index = insertIndex; index < baseSegments.length; index++) {
            testing.push({ ...baseSegments[index], original_start: baseSegments[index].start });
        }

        for (let index = draggingInsertIndex + 1; index < testing.length; index++) {
            const previous = testing[index - 1];
            testing[index].start = Math.max(testing[index].original_start, getSegmentEnd(previous));
        }
        for (let index = draggingInsertIndex - 1; index >= 0; index--) {
            const next = testing[index + 1];
            testing[index].start = Math.min(testing[index].original_start, next.start - testing[index].length);
        }

        let rightCursor = durationFrames;
        for (let index = testing.length - 1; index >= 0; index--) {
            if (getSegmentEnd(testing[index]) > rightCursor) testing[index].start = rightCursor - testing[index].length;
            rightCursor = testing[index].start;
        }

        let leftCursor = 0;
        for (let index = 0; index < testing.length; index++) {
            if (testing[index].start < leftCursor) testing[index].start = leftCursor;
            leftCursor = getSegmentEnd(testing[index]);
        }

        return testing.map((segment) => {
            const output = { ...segment };
            delete output.original_start;
            if (output.id === draggingSegment.id) output.resolvedStart = output.start;
            return output;
        });
    }

    onMouseUp() {
        document.body.style.userSelect = "";
        if (!this._isDragging) return;

        if (this._previewSegments) {
            this.state.segments = this._previewSegments.map((segment) => {
                const output = { ...segment };
                output.start = segment.resolvedStart !== undefined ? segment.resolvedStart : segment.start;
                delete output.resolvedStart;
                return output;
            });
            if (this._dragTargetId) this.setSelectedById(this._dragTargetId);
        }

        this._isDragging = false;
        this._dragType = null;
        this._previewSegments = null;
        this._dragTargetId = null;
        this._dragTargetIdRight = null;
        this.canvas.style.cursor = "default";
        this.commitChanges();
    }

    render() {
        const width = this.canvas.offsetWidth || this._lastWidth;
        const totalFrames = this.getVisualDurationFrames();
        if (!width || width <= 0) return;

        this.ctx.clearRect(0, 0, width, this.canvasHeight);
        this.ctx.fillStyle = "#111";
        this.ctx.fillRect(0, RULER_HEIGHT, width, this.blockHeight);

        const renderSegments = this._previewSegments || this.state.segments;
        const selectedSegmentId = this.getSelectedSegmentId();
        const sortedSegments = [...renderSegments].sort((left, right) => {
            const leftSelected = left.id === selectedSegmentId;
            const rightSelected = right.id === selectedSegmentId;
            return leftSelected - rightSelected;
        });

        for (const segment of sortedSegments) {
            this.renderSegment(segment, totalFrames, width, segment.id === selectedSegmentId);
        }

        this.renderRuler(totalFrames, width);

        const playheadX = (this.currentFrame / totalFrames) * width;
        this.ctx.fillStyle = "rgba(255, 90, 90, 0.95)";
        this.ctx.fillRect(playheadX, 0, 2, this.canvasHeight);

        if (!this._isDragging) {
            const gapRegions = this.getGapRegions();
            const buttonWidth = 18;
            const buttonHeight = 18;
            for (let index = 0; index < gapRegions.length; index++) {
                const gap = gapRegions[index];
                if (gap.widthPx < 32) continue;
                const hovered = this._hoveredGapIdx === index;
                this.ctx.beginPath();
                this.ctx.roundRect(gap.centerX - buttonWidth / 2, gap.centerY - buttonHeight / 2, buttonWidth, buttonHeight, 4);
                this.ctx.fillStyle = hovered ? "rgba(255,255,255,0.15)" : "rgba(255,255,255,0.05)";
                this.ctx.fill();
                this.ctx.fillStyle = hovered ? "#fff" : "#888";
                this.ctx.font = "14px sans-serif";
                this.ctx.textAlign = "center";
                this.ctx.textBaseline = "middle";
                this.ctx.fillText("+", gap.centerX, gap.centerY + 1);
            }
        }

        this.updatePlayerUI();
    }

    reloadFromWidgets() {
        this.state = parsePlannerState(this.widgetMap);
        this.selectedIndex = clamp(this.selectedIndex, this.state.segments.length ? 0 : -1, this.state.segments.length - 1);
        this.updateZoomSliderMax();
        this.updateUIFromSelection();
        this.render();
    }
}

app.registerExtension({
    name: "Comfy.GAPSmartTimelinePlannerUI",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== "GAPSmartTimelinePlanner") return;

        const onNodeCreated = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function () {
            const result = onNodeCreated ? onNodeCreated.apply(this, arguments) : undefined;

            for (const widget of this.widgets || []) {
                if (HIDDEN_WIDGET_NAMES.includes(widget.name)) hideWidget(widget);
            }

            this.size[0] = Math.max(this.size[0], DEFAULT_NODE_WIDTH);
            this.size[1] = Math.max(this.size[1], DEFAULT_NODE_HEIGHT);

            const container = document.createElement("div");
            const widget = this.addDOMWidget("smart_timeline_ui", "smart_timeline_ui", container, {
                getValue: () => "",
                setValue: () => {},
            });

            widget.computeSize = (width) => [
                Math.max(width, DEFAULT_NODE_WIDTH - 40),
                Math.max(DEFAULT_UI_HEIGHT, widget.element?.offsetHeight || DEFAULT_UI_HEIGHT),
            ];

            setTimeout(() => {
                // Clones made by Ctrl+C never join a graph, so destroy() would never run for them
                if (!this.graph) return;
                try {
                    this._smartTimelinePlannerEditor = new SmartTimelinePlannerEditor(this, container, widget);
                } catch (error) {
                    console.error("[GAPSmartTimelinePlannerUI] failed to initialize", error);
                }
            }, 0);

            return result;
        };

        const onResize = nodeType.prototype.onResize;
        nodeType.prototype.onResize = function () {
            const result = onResize ? onResize.apply(this, arguments) : undefined;
            this._smartTimelinePlannerEditor?.updateLayoutMetrics();
            return result;
        };

        const onDrawForeground = nodeType.prototype.onDrawForeground;
        nodeType.prototype.onDrawForeground = function (ctx) {
            const result = onDrawForeground ? onDrawForeground.apply(this, arguments) : undefined;
            this._smartTimelinePlannerEditor?.updateLayoutMetrics();
            this._smartTimelinePlannerEditor?.checkResize();
            return result;
        };

        const onConfigure = nodeType.prototype.onConfigure;
        nodeType.prototype.onConfigure = function () {
            const result = onConfigure ? onConfigure.apply(this, arguments) : undefined;
            for (const widget of this.widgets || []) {
                if (HIDDEN_WIDGET_NAMES.includes(widget.name)) hideWidget(widget);
            }
            this.size[0] = Math.max(this.size[0], DEFAULT_NODE_WIDTH);
            this.size[1] = Math.max(this.size[1], DEFAULT_NODE_HEIGHT);
            setTimeout(() => this._smartTimelinePlannerEditor?.reloadFromWidgets(), 0);
            return result;
        };

        const onRemoved = nodeType.prototype.onRemoved;
        nodeType.prototype.onRemoved = function () {
            this._smartTimelinePlannerEditor?.destroy();
            this._smartTimelinePlannerEditor = null;
            return onRemoved ? onRemoved.apply(this, arguments) : undefined;
        };
    },
});