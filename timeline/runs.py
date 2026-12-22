"""Run controller: renders a frozen project shot by shot through ComfyUI's own queue.

Each shot is one small queued prompt that writes its clip to disk, so memory is
released between shots and other queued work can interleave. The controller is an
asyncio task on the server loop; it only ever touches prompts it submitted.
"""

import asyncio
import json
import logging
import math
import os
import platform
import re
import shutil
import threading
import time
import uuid

import execution
import folder_paths
from comfy_execution.graph_utils import GraphBuilder
from comfy_execution.progress import NodeState, progress_registries
from comfyui_version import __version__ as COMFYUI_VERSION
from server import PromptServer

from . import assembly, enhance, media, plan as planning, profiles
from .adapters import ADAPTERS
from .project import NotFound, ProjectError, checked_id, normalize_project


EVENT = "geekatplay.timeline.run"
ACTIVE = {}  # project id -> Run
ACTIVE_LOCK = threading.Lock()  # runs start from the prompt worker and from the server loop
PHASES = (("Loader", "loading model"), ("Save", "saving"), ("Decode", "decoding"), ("Sampl", "sampling"), ("TextGenerate", "writing prompt"), ("Encode", "reading prompt"), ("MiniMaxH3", "reading prompt"))


class Cancelled(Exception):
    pass


class StepFailed(Exception):
    pass


def project_dir(project_id):
    return os.path.join(folder_paths.get_output_directory(), "Geekatplay", "VideoEditorSuite", checked_id(project_id, "project id"))


def run_dir(project_id, run_id):
    return os.path.join(project_dir(project_id), checked_id(run_id, "run id"))


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    partial = f"{path}.partial"
    with open(partial, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    for attempt in range(20):
        try:
            return os.replace(partial, path)
        except PermissionError:  # Windows refuses to replace a file while another thread is reading it
            if attempt == 19:
                raise
            time.sleep(0.02)


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def descriptor(path):
    """How the browser asks ComfyUI's /view for a finished output file."""
    relative = os.path.relpath(path, folder_paths.get_output_directory()).replace(os.sep, "/")
    subfolder, _, name = relative.rpartition("/")
    return {"filename": name, "subfolder": subfolder, "type": "output"}


def load_manifest(project_id, run_id):
    active = ACTIVE.get(project_id)
    if active is not None and active.id == run_id:
        return active.manifest
    path = os.path.join(run_dir(project_id, run_id), "run.manifest.json")
    if not os.path.isfile(path):
        raise NotFound("That run was not found.")
    manifest = read_json(path)
    if manifest["status"] == "running":
        manifest["status"] = "interrupted"
    return manifest


def list_runs(project_id, limit=None):
    """Newest first."""
    folder = project_dir(project_id)
    if not os.path.isdir(folder):
        return []
    names = sorted((name for name in os.listdir(folder) if os.path.isfile(os.path.join(folder, name, "run.manifest.json"))), reverse=True)
    return [load_manifest(project_id, name) for name in names[:limit]]


def latest_complete(project_id):
    return next((manifest for manifest in list_runs(project_id) if manifest["status"] == "complete"), None)


def _file_name(text):
    return re.sub(r"[^\w\- ]+", "_", text).strip(" _")[:80] or "timeline"


class Run:
    def __init__(self, project, manifest):
        self.project = project
        self.manifest = manifest
        self.id = manifest["run_id"]
        self.dir = run_dir(project["project_id"], self.id)
        self.plan = None
        self.music_mix = None
        self.cancelled = False
        self.prompt_id = None

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def save(self):
        self.manifest["updated"] = time.time()
        write_json(self.path("run.manifest.json"), self.manifest)
        self.publish()

    def publish(self):
        PromptServer.instance.send_sync(EVENT, self.manifest)

    def progress(self, phase, item_id=None, value=0, total=0):
        state = {"phase": phase, "item": item_id, "value": value, "max": total}
        if state != self.manifest["progress"]:
            self.manifest["progress"] = state
            self.publish()

    def check_cancelled(self):
        if self.cancelled:
            raise Cancelled

    def cancel(self):
        self.cancelled = True
        prompt_id = self.prompt_id
        if prompt_id is not None:
            # Delete first: a queued prompt can only move on to running, where the interrupt still finds it.
            queue = PromptServer.instance.prompt_queue
            if not queue.delete_queue_item(lambda item: item[1] == prompt_id):
                queue.interrupt_if_running(prompt_id)


def start(source):
    """Freeze a project and start rendering it. Returns the new run's manifest."""
    project = normalize_project(source)
    if project["project_id"] in ACTIVE:
        raise ProjectError("This project is already rendering. Cancel that run or wait for it to finish.")
    plan, issues = _checked_plan(project)
    run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    manifest = {
        "manifest_version": 1, "project_id": project["project_id"], "project_name": project["name"], "revision": project["revision"], "run_id": run_id,
        "created": time.time(), "status": "running", "error": None, "progress": None, "prompt_ids": [],
        "runtime": {"comfyui": COMFYUI_VERSION, "python": platform.python_version()},
        "warnings": [entry["message"] for entry in issues] + plan["changes"], "items": {}, "final": None,
    }
    run = Run(project, manifest)
    write_json(run.path("project.snapshot.json"), project)
    _launch(run, plan)
    return run.manifest


def resume(project_id, run_id):
    """Continue an interrupted, failed or cancelled run from its frozen snapshot."""
    manifest = load_manifest(project_id, run_id)
    if project_id in ACTIVE:
        raise ProjectError("This project is already rendering.")
    if manifest["status"] == "complete":
        raise ProjectError("That run is already complete.")
    project = normalize_project(read_json(os.path.join(run_dir(project_id, run_id), "project.snapshot.json")))
    plan, _ = _checked_plan(project)
    manifest.update(status="running", error=None, progress=None)
    run = Run(project, manifest)
    _launch(run, plan)
    return run.manifest


def _checked_plan(project):
    plan, issues = planning.build_plan(project)
    errors = [entry["message"] for entry in issues if entry["level"] == "error"]
    if errors:
        raise ProjectError("\n".join(errors))
    return plan, issues


def cancel(project_id, run_id):
    run = ACTIVE.get(project_id)
    if run is None or run.id != run_id:
        raise ProjectError("That run is not active.")
    run.cancel()


def _launch(run, plan):
    _adopt_plan(run, plan)
    with ACTIVE_LOCK:
        if run.project["project_id"] in ACTIVE:
            raise ProjectError("This project is already rendering. Cancel that run or wait for it to finish.")
        ACTIVE[run.project["project_id"]] = run
    run.save()
    # Graph runs arrive on the prompt worker and button runs on the server loop; both schedule the same way.
    asyncio.run_coroutine_threadsafe(_drive(run), PromptServer.instance.loop)


def _adopt_plan(run, plan):
    run.plan = plan
    run.manifest["model"], run.manifest["fps"], run.manifest["timeline"] = plan["model"], plan["fps"], plan["timeline"]
    run.manifest["output"] = run.project["output"]
    previous = run.manifest["items"]
    run.manifest["items"] = {}
    for kind, entries in (("shot", plan["shots"]), ("bridge", plan["bridges"])):
        for entry in entries:
            kept = previous.get(entry["id"], {})
            run.manifest["items"][entry["id"]] = {**{key: entry[key] for key in ("id", "name", "start", "end", "frames", "mode", "prompt", "seed")}, "kind": kind, "native": entry["timing"], "status": "queued", "error": None,
                                                  **{key: kept[key] for key in ("enhancement",) if key in kept}}


async def _drive(run):
    manifest = run.manifest
    try:
        if run.project["options"]["enhance_before_generate"]:
            await _enhance_prompts(run)
        await _render_shots(run)
        for bridge in run.plan["bridges"]:
            await _render_bridge(run, bridge)
        await _finish(run)
        manifest["status"] = "complete"
    except Cancelled:
        manifest["status"] = "cancelled"
    except StepFailed as error:
        manifest.update(status="failed", error=str(error))
    except Exception as error:
        logging.exception("Timeline run %s failed", run.id)
        manifest.update(status="failed", error=f"{type(error).__name__}: {error}")
    finally:
        for item in manifest["items"].values():
            if item["status"] in ("queued", "rendering") and manifest["status"] != "complete":
                item["status"] = "cancelled" if manifest["status"] == "cancelled" else "queued"
        manifest["progress"] = None
        ACTIVE.pop(run.project["project_id"], None)
        run.save()


async def _enhance_prompts(run):
    """Write enhanced prompts into the frozen snapshot once, so a retry reuses the same text."""
    changed = False
    for shot in run.project["shots"]:
        if not shot["enabled"] or shot["prompt_enhanced"] or not shot["prompt_original"].strip():
            continue
        run.check_cancelled()
        try:
            result = await enhance.enhance_shot(run.project, shot, lambda graph: submit_and_wait(run, graph, shot["id"], "enhancing prompt"))
        except (StepFailed, ProjectError) as error:
            result = {"text": "", "problems": [str(error)]}
        if result["problems"]:
            run.manifest["warnings"].append(f"{shot['name']}: prompt enhancement was not used ({'; '.join(result['problems'])}). The original prompt was rendered.")
        else:
            shot.update(prompt_enhanced=result["text"], active_prompt="enhanced", enhancement=result["settings"])
            changed = True
    if changed:
        write_json(run.path("project.snapshot.json"), run.project)
        plan, _ = await asyncio.to_thread(planning.build_plan, run.project)
        _adopt_plan(run, plan)
        run.save()


async def _render_shots(run):
    previous, failures = None, 0
    for item in run.plan["shots"]:
        run.check_cancelled()
        record = run.manifest["items"][item["id"]]
        if item["chained"] and previous is None:
            record.update(status="queued", error="Waiting for the previous shot's last frame.")
            continue
        try:
            inputs = await asyncio.to_thread(_shot_inputs, run.project, item, previous)
            await _render(run, item, record, inputs, lambda graph, request: _connect_shot_images(run, graph, request, item, previous))
            await asyncio.to_thread(_cut, run, item, record)
        except StepFailed as error:
            record.update(status="failed", error=str(error))
            failures += 1
            previous = None
            run.save()
            # Two failures in a row point at the model or machine rather than one shot.
            if failures == 2:
                break
            continue
        failures = 0
        record["status"] = "complete"
        previous = record
        run.save()
    unfinished = [item["name"] for item in run.plan["shots"] if run.manifest["items"][item["id"]]["status"] != "complete"]
    if unfinished:
        first = next((record["error"] for record in run.manifest["items"].values() if record["status"] == "failed"), None)
        raise StepFailed(f"Not finished: {', '.join(unfinished)}. {first or ''}".strip())


async def _render_bridge(run, item):
    run.check_cancelled()
    record = run.manifest["items"][item["id"]]
    before, after = run.manifest["items"][item["from_shot"]], run.manifest["items"][item["to_shot"]]
    ends = _bridge_ends(item, before, after)

    def connect(graph, request):
        request["first"], request["last"] = (_frame_node(run, graph, f"{label}_image", source, index) for label, (source, index) in zip(("first", "last"), ends))

    try:
        await _render(run, item, record, _bridge_inputs(ends), connect)
    except StepFailed as error:
        record.update(status="failed", error=str(error))
        raise StepFailed(f"The generated transition failed. {error}") from error
    path = run.path("transitions", f"{item['id']}.mp4")
    await asyncio.to_thread(assembly.cut_segment, run.path(record["master"]), path, item["frames"], run.project["output"]["width"], run.project["output"]["height"], run.plan["fps"], None)
    record.update(status="complete", file=descriptor(path))
    run.save()


def _asset(project, asset_id):
    return next(asset for asset in project["assets"] if asset["asset_id"] == asset_id)


def _shot_inputs(project, item, previous):
    inputs = {role: [planning.asset_sha256(_asset(project, asset_id)) for asset_id in ids] for role, ids in item["roles"].items()}
    if item["chained"]:
        inputs["chain"] = [previous["master_sha256"], previous["frames"] - 1]
    return inputs


def _bridge_ends(item, before, after):
    return (before, item["start"] - before["start"]), (after, item["end"] - 1 - after["start"])


def _bridge_inputs(ends):
    return {"window": [[source["master_sha256"], index] for source, index in ends]}


def clip_states(project, plan, issues):
    """For every planned clip: the newest finished one that still matches the project, or the newest one that no longer does."""
    blocked = {entry["id"] for entry in issues if entry["level"] == "error"}
    history = [(manifest["run_id"], manifest["items"]) for manifest in list_runs(project["project_id"])]
    states, current, previous = {}, {}, None

    def find(item, inputs):
        finished = [(run_id, items[item["id"]]) for run_id, items in history if items.get(item["id"], {}).get("file") and items[item["id"]].get("fingerprint")]
        if inputs is not None:
            identity = planning.fingerprint(plan, item, project, inputs)
            for run_id, record in finished:
                if record["fingerprint"] == identity and record["master_frames"] >= item["frames"]:
                    states[item["id"]] = {"state": "complete", "run_id": run_id, "file": record["file"]}
                    current[item["id"]] = {**record, "start": item["start"], "frames": item["frames"]}
                    return current[item["id"]]
        if finished:
            states[item["id"]] = {"state": "stale", "run_id": finished[0][0], "file": finished[0][1]["file"]}
        return None

    for item in plan["shots"]:
        usable = item["id"] not in blocked and (previous is not None or not item["chained"])
        previous = find(item, _shot_inputs(project, item, previous) if usable else None)
    for item in plan["bridges"]:
        sides = [current.get(item[key]) for key in ("from_shot", "to_shot")]
        find(item, _bridge_inputs(_bridge_ends(item, *sides)) if all(sides) and item["id"] not in blocked else None)
    return states


def _frame_node(run, graph, label, record, index):
    return graph.node("GAPTimelineFrame", label, project_id=run.project["project_id"], run_id=run.id, item_id=record["id"], frame_index=index, content=record["master_sha256"]).out(0)


def _connect_shot_images(run, graph, request, item, previous):
    def load(label, asset_id):
        image = graph.node("LoadImage", label, image=planning.asset_input_name(_asset(run.project, asset_id))).out(0)
        if label.startswith("reference"):
            return image
        return graph.node("ImageScale", f"{label}_scaled", image=image, upscale_method="lanczos", width=request["width"], height=request["height"], crop="center").out(0)

    first, last = item["roles"]["first_frame"], item["roles"]["last_frame"]
    if item["chained"]:
        request["first"] = _frame_node(run, graph, "first_image", previous, previous["frames"] - 1)
    elif first:
        request["first"] = load("first_image", first[0])
    if last:
        request["last"] = load("last_image", last[0])
    request["references"] = [load(f"reference_image_{index}", asset_id) for index, asset_id in enumerate(item["roles"]["reference"])]


async def _render(run, item, record, inputs, connect_images):
    """Produce an item's master clip, reusing a verified identical render when one exists."""
    identity = planning.fingerprint(run.plan, item, run.project, inputs)
    reused = await asyncio.to_thread(_reuse, run, item, identity)
    if reused:
        record.update(reused)
        return
    model, timing = run.plan["model"], item["timing"]
    graph = GraphBuilder("")
    request = {
        "mode": item["mode"], "prompt": item["prompt"], "negative": item["negative"], "seed": item["seed"], "width": model["width"], "height": model["height"],
        "frames": timing["native_frames"], "fps": timing["native_fps"], "endpoint_index": timing["endpoint_index"], "settings": model["settings"], "first": None, "last": None, "references": [],
    }
    connect_images(graph, request)
    images, audio = ADAPTERS[profiles.PROFILES_BY_ID[model["profile_id"]]["adapter"]](graph, request, model["files"])
    sound = {"audio": audio} if audio is not None and item["audio"] else {}
    job = {"frames": item["frames"], "pinned": item["mode"] == "flf2v", "timing": timing, "fps": run.plan["fps"], "width": run.project["output"]["width"], "height": run.project["output"]["height"]}
    graph.node("GAPTimelineSaveShot", "save", images=images, project_id=run.project["project_id"], run_id=run.id, item_id=item["id"], fingerprint=identity, job=json.dumps(job), **sound)
    record["status"] = "rendering"
    started = time.time()
    await submit_and_wait(run, graph.finalize(), item["id"], "waiting in queue")
    record.update(read_json(run.path("raw", f"{item['id']}.json")), seconds=round(time.time() - started, 1), reused_from=None)


def _reuse(run, item, identity):
    """Find a finished master with the same fingerprint and enough frames, in this run or an earlier one."""
    folder = project_dir(run.project["project_id"])
    for run_id in sorted(os.listdir(folder), reverse=True):
        receipt = os.path.join(folder, run_id, "raw", f"{item['id']}.json")
        if not os.path.isfile(receipt):
            continue
        source = read_json(receipt)
        if source["fingerprint"] != identity or source["master_frames"] < item["frames"]:
            continue
        files = [(source[key], source[f"{key}_sha256"]) for key in ("master", "audio") if source[key]]
        if not all(os.path.isfile(os.path.join(folder, run_id, name)) and media.file_sha256(os.path.join(folder, run_id, name)) == digest for name, digest in files):
            continue
        if run_id != run.id:
            os.makedirs(run.path("raw"), exist_ok=True)
            for name, _ in files:
                shutil.copy2(os.path.join(folder, run_id, name), run.path(name))
            write_json(run.path("raw", f"{item['id']}.json"), source)
        return {**source, "reused_from": run_id}
    return None


def _cut(run, item, record):
    """Derive the shot's own video file at its exact editorial length."""
    project, output = run.project, run.project["output"]
    name = f"{item['index'] + 1:03d}_{item['id']}.mp4"
    music = None
    if project["options"]["include_music_in_segments"]:
        if run.music_mix is None:
            run.music_mix = media.mix_music(_music(run), run.plan["timeline"]["total_frames"], run.plan["fps"])
        music = run.music_mix
    generated = run.path(record["audio"]) if record.get("audio") else None
    sound = assembly.segment_soundtrack(project, item, item["frames"], generated, music)
    assembly.cut_segment(run.path(record["master"]), run.path("segments", name), item["frames"], output["width"], output["height"], run.plan["fps"], sound)
    # A resumed or reordered run must not leave a clip behind under its old number.
    for other in os.listdir(run.path("segments")):
        if other != name and other.partition("_")[2] == f"{item['id']}.mp4":
            os.remove(run.path("segments", other))
    record["file"] = descriptor(run.path("segments", name))


def _music(run):
    tracks = []
    for track in run.project["music_tracks"]:
        asset = _asset(run.project, track["asset_id"])
        path = planning.asset_path(asset)
        if path is None and not track["mute"]:
            raise StepFailed(f"The music file {asset['label']} was moved or deleted after the run started. Put it back, then resume.")
        tracks.append((track, path))
    return tracks


async def _finish(run):
    """Mix, assemble and verify the film, then write the readable summary."""
    run.check_cancelled()
    manifest, timeline = run.manifest, run.plan["timeline"]
    items, output, total = manifest["items"], run.project["output"], timeline["total_frames"]
    shots = [span["shot_id"] for span in timeline["shots"]]
    loop = asyncio.get_running_loop()

    def on_frame(done):
        run.check_cancelled()
        if done % 24 == 0 or done == total:
            loop.call_soon_threadsafe(run.progress, "assembling film", None, done, total)

    def work():
        generated = {shot: run.path(items[shot]["audio"]) if items[shot].get("audio") else None for shot in shots}
        mix, peak = assembly.soundtrack(run.project, timeline, _music(run), generated)
        path = run.path("final", f"{_file_name(run.project['name'])}.mp4")
        info = assembly.assemble(path, timeline, {shot: run.path(items[shot]["master"]) for shot in shots}, {bridge["id"]: run.path(items[bridge["id"]]["master"]) for bridge in run.plan["bridges"]},
                                 output["width"], output["height"], run.plan["fps"], mix, on_frame)
        return path, info, peak

    run.progress("mixing audio")
    path, info, peak = await asyncio.to_thread(work)
    if peak > 1.0:
        manifest["warnings"].append(f"The mixed soundtrack peaked {20 * math.log10(peak):.1f} dB over full scale and was clipped. Lower a gain.")
    spans = {span["shot_id"]: span for span in timeline["shots"]}
    for transition in timeline["transitions"]:
        if transition["treatment"] != "bridge":
            held = assembly.held_frames(transition, spans, {shot: items[shot]["master_frames"] for shot in shots})
            if any(held.values()):
                manifest["warnings"].append(f"The {transition['treatment'].replace('_', ' ')} at frame {transition['cut']} repeats {held['outgoing']} outgoing and {held['incoming']} incoming frames, because the clips have no footage past the cut.")
    manifest["final"] = {"file": descriptor(path), "sha256": await asyncio.to_thread(media.file_sha256, path), **info}
    with open(run.path("summary.txt"), "w", encoding="utf-8") as handle:
        handle.write(summary(manifest))


def summary(manifest):
    fps = manifest["fps"]
    lines = [f"{manifest['project_name']} - run {manifest['run_id']}", f"Model: {manifest['model']['name']}", f"Length: {manifest['timeline']['total_frames']} frames, {manifest['timeline']['total_frames'] / fps:.3f} s at {fps} fps", ""]
    for item in manifest["items"].values():
        source = f"reused from {item['reused_from']}" if item.get("reused_from") else f"rendered in {item.get('seconds', 0)} s"
        lines.append(f"{item['start']:>6}-{item['end']:<6} {item['name']} [{item['id']}] {item['mode']}, seed {item['seed']}, {source}\n              {item['prompt']}")
    if manifest["warnings"]:
        lines += ["", "Notes:"] + [f"- {warning}" for warning in manifest["warnings"]]
    return "\n".join(lines) + "\n"


async def submit_and_wait(run, graph, item_id, label):
    """Queue one prompt and follow it to the end. run may be None for work outside a run."""
    server = PromptServer.instance
    prompt_id = str(uuid.uuid4())
    valid, error, outputs, node_errors = await execution.validate_prompt(prompt_id, graph, None)
    if not valid:
        details = [f"{entry['class_type']}: {problem['message']} {problem['details']}" for entry in node_errors.values() for problem in entry["errors"]]
        raise StepFailed("; ".join(details) or error["message"])
    number = server.number
    server.number += 1
    if run:
        run.check_cancelled()
        run.prompt_id = prompt_id
        run.manifest["prompt_ids"].append(prompt_id)
        run.save()
        run.progress(label, item_id)
    server.prompt_queue.put((number, prompt_id, graph, {"create_time": int(time.time() * 1000)}, outputs, {}))
    try:
        while not (history := server.prompt_queue.get_history(prompt_id=prompt_id, map_function=lambda entry: entry)):
            if run:
                run.check_cancelled()
                _report(run, prompt_id, graph, item_id)
            running, pending = server.prompt_queue.get_current_queue_volatile()
            if not any(entry[1] == prompt_id for entry in running + pending) and not server.prompt_queue.get_history(prompt_id=prompt_id, map_function=lambda entry: entry):
                raise StepFailed("The queued work disappeared before it finished. Resume to try again.")
            await asyncio.sleep(0.25)
    finally:
        if run:
            run.prompt_id = None
    entry = history[prompt_id]
    for event, data in entry["status"]["messages"]:
        if event == "execution_interrupted":
            raise Cancelled
        if event == "execution_error":
            raise StepFailed(f"{data['node_type']}: {data['exception_message'].strip()}")
    return entry["outputs"]


def _report(run, prompt_id, graph, item_id):
    registry = progress_registries.get(prompt_id)
    if registry is None:
        return
    for node_id, state in list(registry.nodes.items()):
        if state["state"] is NodeState.Running and node_id in graph:
            kind = graph[node_id]["class_type"]
            phase = next((phase for key, phase in PHASES if key in kind), "preparing")
            steps = (int(state["value"]), int(state["max"])) if state["max"] > 1 else (0, 0)
            run.progress(phase, item_id, *steps)
            return
