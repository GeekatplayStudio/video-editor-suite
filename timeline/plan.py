"""Turns an editable project into a checked, frozen render plan."""

import functools
import hashlib
import json
import os
import zlib

import folder_paths

from . import media, profiles
from .project import ROLES, active_prompt, compile_timeline, prompt_tags, reference_issues, replace_tags, resolve_mode


MODE_ROLES = {"t2v": (), "i2v": ("first_frame",), "flf2v": ("first_frame", "last_frame"), "ref2v": ("reference",)}
MODE_NAMES = {"t2v": "text to video", "i2v": "first frame", "flf2v": "first and last frame", "ref2v": "reference images"}
ROLE_NAMES = {"first_frame": "first frame", "last_frame": "last frame", "reference": "general reference"}
ROLE_PHRASES = {"first_frame": "the subject shown in the first frame", "last_frame": "the subject shown in the final frame", "reference": "the reference subject"}


def asset_path(asset):
    """Absolute path of a managed asset, or None when it is missing or outside ComfyUI's folders."""
    file = asset["file"]
    base = folder_paths.get_directory_by_type(file["type"])
    if base is None:
        return None
    path = os.path.abspath(os.path.join(base, file["subfolder"], file["name"]))
    if not folder_paths.is_within_directory(os.path.abspath(base), path) or not os.path.isfile(path):
        return None
    return path


def asset_input_name(asset):
    """The asset as LoadImage names it."""
    file = asset["file"]
    name = f"{file['subfolder']}/{file['name']}" if file["subfolder"] else file["name"]
    return name if file["type"] == "input" else f"{name} [{file['type']}]"


@functools.lru_cache(maxsize=512)
def _sha256(path, size, modified):
    return media.file_sha256(path)


def asset_sha256(asset):
    path = asset_path(asset)
    stat = os.stat(path)
    return _sha256(path, stat.st_size, stat.st_mtime_ns)


@functools.lru_cache(maxsize=512)
def _audio_seconds(path, size, modified):
    return media.audio_seconds(path)


def _model_prompt(text, shot, profile, mode):
    """Rewrite @imageN mentions into what the selected model understands."""
    used = [ref for ref in shot["references"] if ref["role"] in MODE_ROLES[mode]]

    def replace(number):
        reference = shot["references"][number - 1]
        if reference in used and "tag_format" in profile and reference["role"] != "last_frame":
            same = [ref for ref in used if ref["role"] == reference["role"]]
            return profile["tag_format"].format(same.index(reference) + 1)
        return ROLE_PHRASES[reference["role"]]

    return replace_tags(text, replace).strip()


def _check_shot(shot, profile, files, mode, issue):
    """Report everything that would stop this shot, or change what the user asked for."""
    name = shot["name"]
    capability = profile["modes"].get(mode)
    if capability is None:
        supported = ", ".join(MODE_NAMES[key] for key in profile["modes"])
        issue("error", "unsupported_mode", f"{name}: {profile['name']} cannot render {MODE_NAMES[mode]} shots. It supports: {supported}. Change the image roles, the shot mode or the model.")
        return False

    for role in ROLES:
        count = sum(ref["role"] == role for ref in shot["references"])
        if not count:
            continue
        if role not in MODE_ROLES[mode]:
            level = "error" if shot["mode"] == "auto" else "warning"
            issue(level, "unused_role", f"{name}: the {ROLE_NAMES[role]} image is not used by a {MODE_NAMES[mode]} shot. Change its role or remove it.")
        elif count > capability[role]:
            issue("error", "too_many_references", f"{name}: {count} images are set as {ROLE_NAMES[role]}, but {profile['name']} accepts {capability[role]}.")
    for role in ("first_frame",) if mode == "i2v" else ("last_frame",) if mode == "flf2v" else ("reference",) if mode == "ref2v" else ():
        if not any(ref["role"] == role for ref in shot["references"]):
            issue("error", "missing_reference", f"{name}: a {MODE_NAMES[mode]} shot needs a {ROLE_NAMES[role]} image.")

    for missing in profiles.missing_for_mode(profile, files, mode):
        issue("error", "missing_file", f"{name}: {profile['name']} needs {missing['name']} in models/{missing['folder']}.")
    return True


def build_plan(project):
    """Validate a normalized project against its model. Returns the plan and every issue found."""
    issues = []

    def issue(level, code, message, scope="project", item_id=None):
        issues.append({"level": level, "scope": scope, "id": item_id, "code": code, "message": message})

    timeline = compile_timeline(project)
    issues.extend(timeline["issues"])
    fps = project["fps"]["numerator"]
    assets = {asset["asset_id"]: asset for asset in project["assets"]}
    shots = {shot["id"]: shot for shot in project["shots"]}
    if not timeline["shots"]:
        issue("error", "no_shots", "Add at least one enabled shot before generating.")

    for track in project["music_tracks"]:
        if track["mute"]:
            continue
        asset = assets[track["asset_id"]]
        path = asset_path(asset)
        if path is None:
            issue("error", "missing_music", f"The music file {asset['label']} was not found. Relink, mute or remove the track.", "music", track["id"])
            continue
        stat = os.stat(path)
        seconds = _audio_seconds(path, stat.st_size, stat.st_mtime_ns)
        if seconds is None:
            issue("error", "unreadable_music", f"{asset['label']} could not be read as audio. Replace, mute or remove the track.", "music", track["id"])
        elif track["trim_in"] >= seconds:
            issue("error", "trim_past_end", f"{asset['label']} is {seconds:.3f} s long, but its track starts {track['trim_in']:.3f} s into it. Move the trim in, mute or remove the track.", "music", track["id"])

    plan = {"fps": fps, "timeline": timeline, "shots": [], "bridges": [], "changes": []}
    profile = profiles.PROFILES_BY_ID.get(project["model"]["profile_id"])
    if profile is None:
        issue("error", "no_model", "Choose a video model." if not project["model"]["profile_id"] else f"This suite has no video model profile named {project['model']['profile_id']}.")
        return plan, issues

    absent = profiles.missing_nodes(profile)
    if absent:
        issue("error", "missing_nodes", f"{profile['name']} needs ComfyUI nodes that are not installed: {', '.join(absent)}.")
    files = profiles.resolve_files(profile, project["model"]["components"])
    settings = profiles.effective_settings(profile, project["model"]["settings"])
    width, height = profiles.native_size(profile, project["output"]["width"], project["output"]["height"])
    plan["model"] = {"profile_id": profile["id"], "version": profile["version"], "name": profile["name"], "files": files, "settings": settings, "width": width, "height": height}
    if (width, height) != (project["output"]["width"], project["output"]["height"]):
        plan["changes"].append(f"{profile['name']} renders at {width}x{height}; clips are scaled and center-cropped to {project['output']['width']}x{project['output']['height']}.")
    if profile["fps"] and profile["fps"] != fps:
        plan["changes"].append(f"{profile['name']} renders at {profile['fps']} fps; frames are repeated or skipped to play at {fps} fps without changing speed.")
    if not profile["negative"] and (project["negative_prompt"] or any(shot["negative_prompt"] for shot in project["shots"])):
        issue("warning", "negative_unused", f"{profile['name']} does not use a negative prompt. Yours is kept but has no effect.")

    for span in timeline["shots"]:
        shot = shots[span["shot_id"]]
        shot_issue = functools.partial(issue, scope="shot", item_id=shot["id"])
        mode = resolve_mode(shot)
        chained = False
        if project["options"]["chain_end_frames"] and span["index"] and mode in ("t2v", "flf2v") and not any(ref["role"] == "first_frame" for ref in shot["references"]):
            chained = "i2v" in profile["modes"]
            mode = "i2v" if chained and mode == "t2v" else mode
        for reference in shot["references"]:
            if asset_path(assets[reference["asset_id"]]) is None:
                shot_issue("error", "missing_asset", f"{shot['name']}: {reference['tag']} ({assets[reference['asset_id']]['label']}) was not found. Relink it in the shot editor.")
        broken = reference_issues(shot)
        issues.extend(broken)
        # A chained shot receives its first frame from the previous clip, so the usual role checks see it as assigned.
        checked = {**shot, "references": shot["references"] + [{"role": "first_frame"}]} if chained else shot
        if not _check_shot(checked, profile, files, mode, shot_issue) or broken:
            continue

        text = active_prompt(shot)
        unused = sorted({n for n in prompt_tags(text) if shot["references"][n - 1]["role"] not in MODE_ROLES[mode]})
        if unused:
            shot_issue("error", "mention_unused", f"{shot['name']}: the prompt mentions {', '.join(f'@image{n}' for n in unused)}, which this shot mode does not send to the model.")
        prompt = _model_prompt(text, shot, profile, mode)
        if profile.get("ignores_prompt"):
            if prompt:
                shot_issue("warning", "prompt_unused", f"{shot['name']}: {profile['name']} animates the first frame and does not read text prompts.")
        elif not prompt:
            shot_issue("error" if mode == "t2v" else "warning", "empty_prompt", f"{shot['name']}: write a prompt{'' if mode == 't2v' else ' to direct the motion'}.")

        roles = {role: [ref["asset_id"] for ref in shot["references"] if ref["role"] == role and role in MODE_ROLES[mode]] for role in ROLES}
        frames = shot["editorial_frames"]
        timing = profiles.native_timing(profile, frames, fps, bool(roles["last_frame"]))
        if timing["beyond_range"]:
            shot_issue("warning", "beyond_range", f"{shot['name']}: {timing['native_frames']} frames is longer than {profile['name']} was made for ({profile['frames'][1]}). Quality may drop.")
        plan["shots"].append({
            "id": shot["id"], "name": shot["name"], "index": span["index"], "start": span["start"], "end": span["end"], "frames": frames, "mode": mode, "chained": chained,
            "prompt": prompt, "negative": _negative(profile, shot, project), "seed": _seed(shot["seed"], project, shot["id"]), "roles": roles, "timing": timing,
            "audio": profile["audio"],
        })

    for transition in timeline["transitions"]:
        bridge_issue = functools.partial(issue, scope="transition", item_id=transition["id"])
        if transition["treatment"] != "bridge":
            if transition["prompt"].strip():
                bridge_issue("warning", "prompt_unused", f"The {transition['treatment'].replace('_', ' ')} effect does not read its transition text. Choose Generated bridge to use it.")
            continue
        if not profile["bridge"]:
            bridge_issue("error", "bridge_unsupported", f"{profile['name']} cannot generate a transition between two frames. Choose an effect, a hard cut or another model.")
            continue
        for missing in profiles.missing_for_mode(profile, files, "flf2v"):
            bridge_issue("error", "missing_file", f"The generated transition needs {missing['name']} in models/{missing['folder']}.")
        if not transition["prompt"].strip():
            bridge_issue("error", "empty_prompt", "Describe the generated transition, or choose an effect or hard cut.")
        frames = transition["end"] - transition["start"]
        plan["bridges"].append({
            "id": transition["id"], "name": "Transition", "start": transition["start"], "end": transition["end"], "frames": frames, "mode": "flf2v",
            "from_shot": transition["from_shot"], "to_shot": transition["to_shot"], "prompt": transition["prompt"].strip(), "negative": _negative(profile, None, project),
            "seed": _seed(transition["seed"], project, transition["id"]), "timing": profiles.native_timing(profile, frames, fps, True), "audio": False,
        })
    return plan, issues


def _negative(profile, shot, project):
    if not profile["negative"]:
        return ""
    return (shot and shot["negative_prompt"]) or project["negative_prompt"] or profile.get("default_negative", "")


def _seed(seed, project, item_id):
    """An explicit seed, or one derived from the stable id so reordering never changes it."""
    return seed if seed is not None else (project["seed"] + zlib.crc32(item_id.encode())) % 2 ** 53


def _file_identity(folder, name):
    stat = os.stat(folder_paths.get_full_path_or_raise(folder, name))
    return [name, stat.st_size, stat.st_mtime_ns]


def fingerprint(plan, item, project, inputs):
    """Identity of a generated clip: everything that can change its pixels or sound.

    The editorial length is only part of it when an image is pinned to the visible last
    frame; otherwise a shorter cut can reuse a longer render.
    """
    model = plan["model"]
    profile = profiles.PROFILES_BY_ID[model["profile_id"]]
    files = {role: _file_identity(spec["folder"], model["files"][role]) for role, spec in profile["files"].items() if spec["modes"] is None or item["mode"] in spec["modes"]}
    identity = {
        "model": [model["profile_id"], model["version"], model["width"], model["height"], model["settings"], files],
        "output": [project["output"]["width"], project["output"]["height"], plan["fps"]],
        "item": [item["mode"], item["prompt"], item["negative"], item["seed"]],
        "inputs": inputs,
        "pinned": [item["frames"], item["timing"]["native_frames"]] if item["mode"] == "flf2v" else None,
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def report(project, plan, issues):
    """What the editor shows before Generate."""
    return {
        "ready": not any(entry["level"] == "error" for entry in issues), "issues": issues, "changes": plan["changes"], "model": plan.get("model"), "total_frames": plan["timeline"]["total_frames"],
        "shots": [{"id": item["id"], "mode": item["mode"], "prompt": item["prompt"], "negative": item["negative"], "seed": item["seed"], "frames": item["frames"], **item["timing"]} for item in plan["shots"]],
    }
