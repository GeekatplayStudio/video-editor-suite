"""Timeline project document: normalization, reference tags and exact frame timing.

Everything here is plain data. The frontend mirrors the timing rules in
js/timeline_editor_core.js; tests/fixtures/timing.json keeps both in step.
"""

import json
import math
import re
import uuid


SCHEMA_VERSION = 1
ROLES = ("first_frame", "last_frame", "reference")
MODES = ("auto", "t2v", "i2v", "flf2v", "ref2v")
EDITORIAL_EFFECTS = ("crossfade", "wipe_left", "wipe_right", "slide_left", "slide_right")
TREATMENTS = ("cut", "bridge") + EDITORIAL_EFFECTS

ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")
# ASCII, like the JavaScript patterns in timeline_editor_core.js.
TAG_PATTERN = re.compile(r"(?<![\w@\\])@image(\d+)(?!\w)", re.ASCII)
REMOVED_PATTERN = re.compile(r"(?<![\w@\\])@removed\([^)]*\)", re.ASCII)
QUOTE_PATTERN = re.compile(r"\"([^\"]+)\"|“([^”]+)”")


class ProjectError(ValueError):
    """The project document cannot be used as it is."""


class NotFound(ProjectError):
    """A run, clip or media file the request names does not exist."""


def new_id(prefix):
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def checked_id(value, label):
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise ProjectError(f"Invalid {label}: {value!r}")
    return value


def _number(value, label, low=None, high=None, default=None):
    if value is None:
        value = default
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or value in (float("inf"), float("-inf")):
        raise ProjectError(f"{label} must be a number.")
    if low is not None:
        value = max(low, value)
    if high is not None:
        value = min(high, value)
    return value


def _text(value):
    return value if isinstance(value, str) else ""


def _records(value, label):
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ProjectError(f"{label} must be a list of objects.")
    return value


def _object(value, label):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ProjectError(f"{label} must be an object.")
    return value


def _unique(records, key, label):
    ids = [record[key] for record in records]
    if len(set(ids)) != len(ids):
        raise ProjectError(f"Duplicate {label} id in the project.")


def _normalize_asset(raw):
    file = raw.get("file")
    if not isinstance(file, dict) or not _text(file.get("name")):
        raise ProjectError("An asset is missing its file descriptor.")
    return {
        "asset_id": checked_id(raw.get("asset_id"), "asset id"),
        "kind": "audio" if raw.get("kind") == "audio" else "image",
        "label": _text(raw.get("label")) or file["name"],
        "file": {"name": file["name"], "subfolder": _text(file.get("subfolder")), "type": _text(file.get("type")) or "input"},
        "duration": float(_number(raw.get("duration"), "Asset duration", 0, default=0)),
    }


def _normalize_shot(raw, index, assets):
    shot_id = checked_id(raw.get("id"), "shot id")
    name = _text(raw.get("name")) or f"Shot {index + 1}"
    frames = int(_number(raw.get("editorial_frames"), f"{name}: duration"))
    if frames < 1:
        raise ProjectError(f"{name}: duration must be at least one frame.")
    mode = raw.get("mode") or "auto"
    if mode not in MODES:
        raise ProjectError(f"{name}: unknown shot mode {mode!r}.")

    references = []
    for number, reference in enumerate(_records(raw.get("references"), f"{name}: references"), 1):
        asset_id = reference.get("asset_id")
        if not isinstance(asset_id, str) or asset_id not in assets:
            raise ProjectError(f"{name}: @image{number} points to an asset that is not in the project.")
        role = reference.get("role")
        references.append({
            "binding_id": _text(reference.get("binding_id")) or new_id("ref"),
            "asset_id": asset_id,
            "tag": f"@image{number}",
            "role": role if role in ROLES else "reference",
        })

    enhanced = raw.get("prompt_enhanced")
    enhanced = enhanced if isinstance(enhanced, str) and enhanced.strip() else None
    return {
        "id": shot_id,
        "name": name,
        "enabled": raw.get("enabled") is not False,
        "mode": mode,
        "editorial_frames": frames,
        "prompt_original": _text(raw.get("prompt_original")),
        "prompt_enhanced": enhanced,
        "active_prompt": "enhanced" if enhanced and raw.get("active_prompt") == "enhanced" else "original",
        "enhancement": raw.get("enhancement") if isinstance(raw.get("enhancement"), dict) else None,
        "negative_prompt": _text(raw.get("negative_prompt")),
        "seed": None if raw.get("seed") is None else int(_number(raw["seed"], f"{name}: seed", 0, 2 ** 53 - 1)),
        "references": references,
    }


def _normalize_transition(raw):
    treatment = raw.get("treatment") or "cut"
    if treatment not in TREATMENTS:
        raise ProjectError(f"Unknown transition treatment {treatment!r}.")
    return {
        "id": checked_id(raw.get("id"), "transition id"),
        "from_shot": checked_id(raw.get("from_shot"), "transition shot id"),
        "to_shot": checked_id(raw.get("to_shot"), "transition shot id"),
        "treatment": treatment,
        "frames": int(_number(raw.get("frames"), "Transition duration", 0, default=12)),
        "prompt": _text(raw.get("prompt")),
        "seed": None if raw.get("seed") is None else int(_number(raw["seed"], "Transition seed", 0, 2 ** 53 - 1)),
    }


def _normalize_music(raw, assets):
    if not isinstance(raw.get("asset_id"), str) or raw["asset_id"] not in assets:
        raise ProjectError("A music track points to an asset that is not in the project.")
    trim_in = float(_number(raw.get("trim_in"), "Music trim", 0, default=0))
    trim_out = raw.get("trim_out")
    trim_out = None if trim_out is None else float(_number(trim_out, "Music trim", 0))
    if trim_out is not None and trim_out <= trim_in:
        raise ProjectError("A music track's trim out must be after its trim in.")
    return {
        "id": checked_id(raw.get("id"), "music track id"),
        "asset_id": raw["asset_id"],
        "start_frame": int(_number(raw.get("start_frame"), "Music start", 0, default=0)),
        "trim_in": trim_in,
        "trim_out": trim_out,
        "gain_db": float(_number(raw.get("gain_db"), "Music gain", -60, 24, default=0)),
        "fade_in": float(_number(raw.get("fade_in"), "Music fade", 0, default=0)),
        "fade_out": float(_number(raw.get("fade_out"), "Music fade", 0, default=0)),
        "mute": bool(raw.get("mute")),
        "loop": bool(raw.get("loop")),
    }


def normalize_project(source):
    """Validate a project (JSON text or dict) and fill in defaults."""
    if isinstance(source, str):
        try:
            source = json.loads(source)
        except json.JSONDecodeError as error:
            raise ProjectError(f"The timeline project is not valid JSON: {error}") from error
    if not isinstance(source, dict):
        raise ProjectError("The timeline project must be a JSON object.")
    version = source.get("schema_version", SCHEMA_VERSION)
    if version != SCHEMA_VERSION:
        raise ProjectError(f"This project uses schema version {version}; this suite reads version {SCHEMA_VERSION}. Update the suite to open it.")

    fps = source.get("fps") if isinstance(source.get("fps"), dict) else {}
    numerator = int(_number(fps.get("numerator"), "Frame rate", 1, 240, default=24))
    if _number(fps.get("denominator"), "Frame rate", default=1) != 1:
        raise ProjectError("Only whole-number frame rates are supported.")

    assets = [_normalize_asset(raw) for raw in _records(source.get("assets"), "assets")]
    _unique(assets, "asset_id", "asset")
    known = {asset["asset_id"] for asset in assets}
    shots = [_normalize_shot(raw, index, known) for index, raw in enumerate(_records(source.get("shots"), "shots"))]
    _unique(shots, "id", "shot")
    transitions = [_normalize_transition(raw) for raw in _records(source.get("transitions"), "transitions")]
    _unique(shots + transitions, "id", "shot or transition")
    pairs = [(transition["from_shot"], transition["to_shot"]) for transition in transitions]
    if len(set(pairs)) != len(pairs):
        raise ProjectError("Two transitions join the same pair of shots. Keep one of them.")
    music = [_normalize_music(raw, known) for raw in _records(source.get("music_tracks"), "music_tracks")]
    _unique(music, "id", "music track")

    output = source.get("output") if isinstance(source.get("output"), dict) else {}
    model = source.get("model") if isinstance(source.get("model"), dict) else {}
    options = source.get("options") if isinstance(source.get("options"), dict) else {}
    enhancer = source.get("enhancer") if isinstance(source.get("enhancer"), dict) else {}
    return {
        "schema_version": SCHEMA_VERSION,
        "project_id": checked_id(source.get("project_id"), "project id"),
        "name": _text(source.get("name")) or "Untitled",
        "revision": int(_number(source.get("revision"), "Revision", 0, default=0)),
        "fps": {"numerator": numerator, "denominator": 1},
        "output": {
            "width": int(_number(output.get("width"), "Width", 64, 8192, default=1280)) // 2 * 2,
            "height": int(_number(output.get("height"), "Height", 64, 8192, default=704)) // 2 * 2,
            "container": "mp4",
        },
        "model": {
            "profile_id": _text(model.get("profile_id")),
            "profile_version": int(_number(model.get("profile_version"), "Profile version", 0, default=1)),
            "components": {str(k): v for k, v in _object(model.get("components"), "Model components").items() if isinstance(v, str) and v},
            "settings": dict(_object(model.get("settings"), "Model settings")),
        },
        "seed": int(_number(source.get("seed"), "Seed", 0, 2 ** 53 - 1, default=42)),
        "negative_prompt": _text(source.get("negative_prompt")),
        "options": {
            "chain_end_frames": bool(options.get("chain_end_frames")),
            "enhance_before_generate": bool(options.get("enhance_before_generate")),
            "include_music_in_segments": bool(options.get("include_music_in_segments")),
            "transition_timing": "overlap" if options.get("transition_timing") == "overlap" else "preserve",
            "generated_audio": "mute" if options.get("generated_audio") == "mute" else "mix",
            "generated_audio_gain_db": float(_number(options.get("generated_audio_gain_db"), "Generated audio gain", -60, 24, default=0)),
        },
        "enhancer": {"text_encoder": _text(enhancer.get("text_encoder")), "seed": int(_number(enhancer.get("seed"), "Enhancer seed", 0, 2 ** 53 - 1, default=0))},
        "assets": assets,
        "shots": shots,
        "transitions": transitions,
        "music_tracks": music,
        "markers": sorted({int(_number(marker, "Marker", 0)) for marker in source.get("markers") or []}),
        "editor_state": source.get("editor_state") if isinstance(source.get("editor_state"), dict) else {},
    }


def resolve_mode(shot):
    """The generation mode a shot asks for, derived from its references when set to auto."""
    if shot["mode"] != "auto":
        return shot["mode"]
    roles = {reference["role"] for reference in shot["references"]}
    if "reference" in roles:
        return "ref2v"
    if "last_frame" in roles:
        return "flf2v"
    if "first_frame" in roles:
        return "i2v"
    return "t2v"


def active_prompt(shot):
    return shot["prompt_enhanced"] if shot["active_prompt"] == "enhanced" else shot["prompt_original"]


def prompt_tags(text):
    return [int(number) for number in TAG_PATTERN.findall(text)]


def replace_tags(text, replace):
    """Rewrite complete @imageN tokens; an escaped \\@image1 stays literal text."""
    text = TAG_PATTERN.sub(lambda match: replace(int(match.group(1))), text)
    return re.sub(r"\\(@image\d+)", r"\1", text, flags=re.ASCII)


def quoted_phrases(text):
    return [a or b for a, b in QUOTE_PATTERN.findall(text)]


def compile_timeline(project):
    """Exact half-open frame ranges for shots and transitions, plus timing problems."""
    overlap = project["options"]["transition_timing"] == "overlap"
    shots = [shot for shot in project["shots"] if shot["enabled"]]
    by_pair = {(t["from_shot"], t["to_shot"]): t for t in project["transitions"]}
    issues, spans, transitions = [], [], []
    position = 0
    previous_reach = 0  # last frame used by the previous transition window
    for index, shot in enumerate(shots):
        start = position
        transition = by_pair.get((shots[index - 1]["id"], shot["id"])) if index else None
        if transition and transition["treatment"] != "cut" and transition["frames"] > 0:
            frames, treatment = transition["frames"], transition["treatment"]
            before, after = shots[index - 1]["editorial_frames"], shot["editorial_frames"]
            if overlap and treatment != "bridge":
                start = position - frames
                window = (start, position)
                if frames >= after or start < max(spans[-1]["start"] + 1, previous_reach):
                    issues.append(_issue("transition", transition["id"], "transition_too_long", f"The {frames}-frame transition does not fit between its {before}- and {after}-frame shots. Shorten it or lengthen a shot."))
                    start, window = position, None
            else:
                window = (position - frames // 2, position + frames - frames // 2)
                if window[0] < max(spans[-1]["start"], previous_reach) or window[1] > position + after:
                    issues.append(_issue("transition", transition["id"], "transition_too_long", f"The {frames}-frame transition does not fit between its {before}- and {after}-frame shots. Shorten it or lengthen a shot."))
                    window = None
            if window:
                transitions.append({"id": transition["id"], "from_shot": transition["from_shot"], "to_shot": transition["to_shot"], "treatment": treatment, "start": window[0], "end": window[1], "cut": position, "prompt": transition["prompt"], "seed": transition["seed"]})
                previous_reach = window[1]
        end = start + shot["editorial_frames"]
        spans.append({"shot_id": shot["id"], "index": index, "start": start, "end": end})
        position = end

    adjacent = {(a["id"], b["id"]) for a, b in zip(shots, shots[1:])}
    for transition in project["transitions"]:
        if (transition["from_shot"], transition["to_shot"]) not in adjacent and transition["treatment"] != "cut":
            issues.append(_issue("transition", transition["id"], "transition_orphaned", "This transition's shots are no longer next to each other, so it is kept as a draft and not rendered.", "warning"))
    return {"shots": spans, "transitions": transitions, "total_frames": position, "issues": issues}


def _issue(scope, item_id, code, message, level="error"):
    return {"level": level, "scope": scope, "id": item_id, "code": code, "message": message}


def reference_issues(shot):
    """Broken or unresolved image mentions in the prompt that would be generated."""
    text, count = active_prompt(shot), len(shot["references"])
    issues = []
    if REMOVED_PATTERN.search(text):
        issues.append(_issue("shot", shot["id"], "removed_reference", f"{shot['name']}: the prompt still mentions an image that was removed. Edit or replace that mention."))
    for number in sorted({n for n in prompt_tags(text) if not 1 <= n <= count}):
        issues.append(_issue("shot", shot["id"], "unknown_reference", f"{shot['name']}: @image{number} does not match any of this shot's {count} reference images."))
    return issues


def project_from_plan(source):
    """Import an existing Smart Timeline Planner / Director document as a new project."""
    plan = json.loads(source) if isinstance(source, str) else source
    if not isinstance(plan, dict) or not isinstance(plan.get("segments"), list):
        raise ProjectError("This does not look like a Smart Timeline plan: it has no segments list.")
    defaults = plan.get("defaults") if isinstance(plan.get("defaults"), dict) else {}
    fps = int(_number(plan.get("frame_rate", defaults.get("frame_rate")), "Frame rate", 1, 240, default=24))
    assets, notes, shots = {}, [], []

    def asset(name, kind):
        if name not in assets:
            folder, _, leaf = name.replace("\\", "/").rpartition("/")
            assets[name] = {"asset_id": new_id("asset"), "kind": kind, "label": leaf, "file": {"name": leaf, "subfolder": folder, "type": "input"}}
        return assets[name]["asset_id"]

    for index, segment in enumerate(plan["segments"]):
        if not isinstance(segment, dict):
            raise ProjectError(f"Segment {index + 1} of the plan is not an object.")
        frames = segment.get("duration_frames", segment.get("length"))
        if frames is None:
            frames = round(_number(segment.get("duration_seconds", defaults.get("duration_seconds")), "Segment duration", default=2.0) * fps)
        frames = _number(frames, f"Segment {index + 1} duration")
        references = []
        for keys, role in ((("first_frame", "image", "imageFile"), "first_frame"), (("last_frame",), "last_frame")):
            name = next((segment[key] for key in keys if isinstance(segment.get(key), str) and segment[key].strip()), None)
            if name and name.startswith(("data:", "/view?")):
                notes.append(f"Segment {index + 1}: an embedded image was not imported. Add it again in the shot editor.")
            elif name:
                references.append({"asset_id": asset(name, "image"), "role": role})
        if segment.get("video"):
            notes.append(f"Segment {index + 1}: the guide video {segment['video']!r} is not used by this editor. Keep the V2V lane workflow for it.")
        shots.append({"id": new_id("shot"), "name": _text(segment.get("label")) or f"Shot {index + 1}", "editorial_frames": max(1, int(frames)), "prompt_original": _text(segment.get("prompt")), "references": references})

    tracks = []
    for raw in _records(plan.get("audio_tracks") or plan.get("audioSegments"), "audio_tracks"):
        name = next((raw[key] for key in ("asset", "audio", "audioFile", "file") if isinstance(raw.get(key), str) and raw[key].strip()), None)
        if not name or name.startswith(("data:", "/view?")):
            notes.append("An audio track without a file was not imported.")
            continue
        trim = _number(raw.get("trim_start", raw.get("trimStart")), "Audio trim", 0, default=0) / fps
        length = raw.get("length", raw.get("duration_frames"))
        length = None if length is None else _number(length, "Audio length", 0)
        gain = _number(raw.get("gain"), "Audio gain", 0, default=1.0)
        tracks.append({"id": new_id("music"), "asset_id": asset(name, "audio"), "start_frame": int(_number(raw.get("start", raw.get("start_frame")), "Audio start", 0, default=0)), "trim_in": trim, "trim_out": None if length is None else trim + length / fps,
                       "gain_db": max(-60.0, min(24.0, 20 * math.log10(gain))) if gain else 0, "mute": not gain})

    project = normalize_project({
        "schema_version": SCHEMA_VERSION, "project_id": new_id("project"), "name": "Imported timeline", "fps": {"numerator": fps, "denominator": 1},
        "output": {"width": defaults.get("width", 768), "height": defaults.get("height", 512)},
        "assets": list(assets.values()), "shots": shots, "music_tracks": tracks,
    })
    return project, notes
