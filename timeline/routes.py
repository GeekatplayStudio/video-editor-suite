"""HTTP routes used by the timeline editor."""

import asyncio
import functools
import hashlib
import io
import json
import os
import re
import shutil
import time
import zipfile

import folder_paths
from aiohttp import web
from PIL import Image
from server import PromptServer

from . import enhance, media, plan as planning, profiles, runs
from .project import NotFound, ProjectError, checked_id, new_id, normalize_project, project_from_plan


PREFIX = "/geekatplay/timeline"
# Everything the editor can add: images it accepts or pastes, and audio files the browser reports as audio/*.
MEDIA_TYPES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff",
               ".mp3", ".wav", ".flac", ".m4a", ".ogg", ".oga", ".opus", ".aac", ".aif", ".aiff", ".wma", ".weba")
IMPORT_LIMIT = 4 * 1024 ** 3
routes = PromptServer.instance.routes


def _json_errors(handler):
    @functools.wraps(handler)
    async def wrapped(request):
        try:
            result = await handler(request)
            return result if isinstance(result, web.StreamResponse) else web.json_response(result)
        except (ProjectError, json.JSONDecodeError) as error:
            return web.json_response({"error": str(error)}, status=404 if isinstance(error, NotFound) else 400)
    return wrapped


def _media_file(query):
    path = planning.asset_path({"file": {"name": query.get("filename", ""), "subfolder": query.get("subfolder", ""), "type": query.get("type", "input")}})
    if path is None:
        raise NotFound("That media file was not found.")
    return path


@routes.get(f"{PREFIX}/profiles")
@_json_errors
async def get_profiles(request):
    return {"profiles": await asyncio.to_thread(profiles.describe_profiles), "enhancers": enhance.installed_text_encoders()}


@routes.post(f"{PREFIX}/preflight")
@_json_errors
async def post_preflight(request):
    project = normalize_project(await request.json())
    return await asyncio.to_thread(_preflight, project)


def _preflight(project):
    plan, issues = planning.build_plan(project)
    return {**planning.report(project, plan, issues), "clips": runs.clip_states(project, plan, issues)}


@routes.post(f"{PREFIX}/runs")
@_json_errors
async def post_run(request):
    return await asyncio.to_thread(runs.start, await request.json())


@routes.get(f"{PREFIX}/runs/{{project_id}}")
@_json_errors
async def get_runs(request):
    return {"runs": await asyncio.to_thread(runs.list_runs, request.match_info["project_id"], 50)}


@routes.post(f"{PREFIX}/runs/{{project_id}}/{{run_id}}/{{action}}")
@_json_errors
async def post_run_action(request):
    project_id, run_id, action = (request.match_info[key] for key in ("project_id", "run_id", "action"))
    if action == "resume":
        return await asyncio.to_thread(runs.resume, project_id, run_id)
    if action == "cancel":
        runs.cancel(project_id, run_id)
        return {"cancelling": run_id}
    raise ProjectError(f"Unknown action {action!r}.")


@routes.get(f"{PREFIX}/still/{{project_id}}/{{run_id}}/{{item_id}}")
@_json_errors
async def get_still(request):
    """One exact frame of a finished clip, so the editor can show real endpoints."""
    manifest = runs.load_manifest(request.match_info["project_id"], request.match_info["run_id"])
    item = manifest["items"].get(request.match_info["item_id"])
    index = request.query.get("frame", "0")
    if item is None or not item.get("master") or not index.isdecimal() or int(index) >= item["master_frames"]:
        raise NotFound("That frame was not found.")
    frame = await asyncio.to_thread(media.read_frame, os.path.join(runs.run_dir(manifest["project_id"], manifest["run_id"]), item["master"]), int(index))
    image = Image.fromarray(frame)
    image.thumbnail((320, 320))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=85)
    return web.Response(body=buffer.getvalue(), content_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@routes.post(f"{PREFIX}/enhance")
@_json_errors
async def post_enhance(request):
    data = await request.json()
    project = normalize_project(data.get("project"))
    shot = next((shot for shot in project["shots"] if shot["id"] == data.get("shot_id")), None)
    if shot is None or not shot["prompt_original"].strip():
        raise ProjectError("Write a prompt for this shot before enhancing it.")
    try:
        return await enhance.enhance_shot(project, shot, lambda graph: runs.submit_and_wait(None, graph, shot["id"], "enhancing prompt"))
    except runs.StepFailed as error:
        raise ProjectError(f"Enhancement failed, and your prompt was not changed. {error}") from error
    except runs.Cancelled as error:
        raise ProjectError("Enhancement was cancelled, and your prompt was not changed.") from error


@functools.lru_cache(maxsize=32)
def _peaks(path, modified):
    return media.waveform_peaks(path)


def _undecodable(path, error):
    # PyAV's message repeats the full server path; the reason alone is enough.
    reason = error.strerror if isinstance(error, media.av.error.FFmpegError) else error
    return ProjectError(f"{os.path.basename(path)} could not be decoded as audio: {reason}")


@routes.get(f"{PREFIX}/peaks")
@_json_errors
async def get_peaks(request):
    path = _media_file(request.query)
    try:
        return await asyncio.to_thread(_peaks, path, os.stat(path).st_mtime_ns)
    except (media.av.error.FFmpegError, ValueError) as error:
        raise _undecodable(path, error) from error


@routes.get(f"{PREFIX}/audio")
@_json_errors
async def get_audio(request):
    """A WAV copy for browsers that cannot decode the original format."""
    path = _media_file(request.query)
    stat = os.stat(path)
    name = hashlib.sha256(f"{path}:{stat.st_size}:{stat.st_mtime_ns}".encode()).hexdigest()[:24]
    target = os.path.join(folder_paths.get_temp_directory(), "geekatplay_timeline", f"{name}.wav")
    if not os.path.isfile(target):
        try:
            await asyncio.to_thread(lambda: media.write_wav(target, media.decode_audio(path)))
        except (media.av.error.FFmpegError, ValueError) as error:
            raise _undecodable(path, error) from error
        except PermissionError:
            # Windows refuses the replace while a request that converted the same file first is serving it.
            if not os.path.isfile(target):
                raise
    return web.FileResponse(target, headers={"Content-Type": "audio/wav"})


@routes.post(f"{PREFIX}/import_plan")
@_json_errors
async def post_import_plan(request):
    project, notes = project_from_plan(await request.json())
    return {"project": project, "notes": notes}


def _export(project):
    """A zip with the project and a copy of every media file it uses."""
    used = {reference["asset_id"] for shot in project["shots"] for reference in shot["references"]} | {track["asset_id"] for track in project["music_tracks"]}
    folder = os.path.join(runs.project_dir(project["project_id"]), "exports")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{time.strftime('%Y%m%d-%H%M%S')}.zip")
    manifest, missing = [], []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
        for asset in project["assets"]:
            source = planning.asset_path(asset)
            if asset["asset_id"] not in used:
                continue
            extension = os.path.splitext(asset["file"]["name"])[1].lower()
            if source is None or extension not in MEDIA_TYPES:
                missing.append(asset["label"])
                continue
            name = f"media/{asset['asset_id']}{extension}"
            archive.write(source, name)
            manifest.append({"asset_id": asset["asset_id"], "name": name, "original": asset["file"]["name"], "sha256": planning.asset_sha256(asset)})
        archive.writestr("project.json", json.dumps(project, indent=2))
        archive.writestr("media.json", json.dumps(manifest, indent=2))
    return {"file": runs.descriptor(path), "missing": missing}


@routes.post(f"{PREFIX}/export")
@_json_errors
async def post_export(request):
    return await asyncio.to_thread(_export, normalize_project(await request.json()))


def _import(path):
    """Unpack an exported project next to existing media. The copy gets its own project id."""
    with zipfile.ZipFile(path) as archive:
        if sum(entry.file_size for entry in archive.infolist()) > IMPORT_LIMIT:
            raise ProjectError("That project archive is larger than 4 GB.")
        project = normalize_project(archive.read("project.json").decode("utf-8"))
        assets = {asset["asset_id"]: asset for asset in project["assets"]}
        project["project_id"] = new_id("project")
        subfolder = f"geekatplay_timeline/{project['project_id']}"
        target = os.path.join(folder_paths.get_input_directory(), "geekatplay_timeline", project["project_id"])
        os.makedirs(target)
        try:
            for entry in json.loads(archive.read("media.json")):
                asset = assets.get(entry["asset_id"])
                extension = os.path.splitext(entry["name"])[1].lower()
                if asset is None or extension not in MEDIA_TYPES or extension != os.path.splitext(asset["file"]["name"])[1].lower():
                    raise ProjectError(f"The archive contains an unexpected file: {entry['name']}")
                name = re.sub(r"[^\w\-. ]+", "_", os.path.splitext(os.path.basename(entry["original"]))[0]) + f"_{checked_id(entry['asset_id'], 'asset id')}{extension}"
                digest = hashlib.sha256()
                with archive.open(entry["name"]) as source, open(os.path.join(target, name), "xb") as handle:
                    while chunk := source.read(1024 * 1024):
                        digest.update(chunk)
                        handle.write(chunk)
                if digest.hexdigest() != entry["sha256"]:
                    raise ProjectError(f"{entry['original']} is damaged in this archive.")
                asset["file"] = {"name": name, "subfolder": subfolder, "type": "input"}
        except BaseException:
            shutil.rmtree(target)
            raise
    return {"project": project, "missing": [asset["label"] for asset in project["assets"] if planning.asset_path(asset) is None]}


@routes.post(f"{PREFIX}/import")
@_json_errors
async def post_import(request):
    reader = await request.multipart()
    field = await reader.next()
    if field is None or field.name != "archive":
        raise ProjectError("Choose a timeline project archive.")
    folder = os.path.join(folder_paths.get_temp_directory(), "geekatplay_timeline")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{new_id('import')}.zip")
    try:
        size = 0
        with open(path, "wb") as handle:
            while chunk := await field.read_chunk(1024 * 1024):
                size += len(chunk)
                if size > IMPORT_LIMIT:
                    raise ProjectError("That project archive is larger than 4 GB.")
                handle.write(chunk)
        return await asyncio.to_thread(_import, path)
    except (zipfile.BadZipFile, KeyError) as error:
        raise ProjectError("That file is not a timeline project archive.") from error
    finally:
        os.remove(path)
