"""
catalog_routes.py — PromptServer HTTP routes for the Geekatplay Master Workflow Browser and Live Resource Monitor.

Routes:
- GET  /geekatplay/video_catalog                     -> catalog/catalog.json + file availability, preview URLs, filter tags
- GET  /geekatplay/video_catalog/workflow/{id}       -> the workflow JSON file of a catalog entry
- GET  /geekatplay/video_catalog/preview/{filename}  -> preview thumbnails strictly from catalog/previews/
- GET  /geekatplay/system_stats                      -> device memory / RAM / CPU snapshot + queue size
- POST /geekatplay/system_stats/reset_peak           -> reset the monitor's own peak counters
"""

from __future__ import annotations

import asyncio
import os

from aiohttp import web
from server import PromptServer

from .v2_nodes import (
    catalog_entry_in_category,
    collect_system_telemetry,
    load_catalog_data,
    reset_peak_telemetry,
    resolve_catalog_preview_path,
    resolve_catalog_workflow_path,
)


CATALOG_PREFIX = "/geekatplay/video_catalog"
routes = PromptServer.instance.routes


def build_catalog_response() -> dict:
    """Return catalog payload enriched with file availability, preview URLs and the filter pills each entry matches."""
    data = load_catalog_data()
    categories = data["categories"]
    enriched = []
    for raw_entry in data["workflows"]:
        entry = dict(raw_entry)
        entry["available"] = resolve_catalog_workflow_path(entry) is not None
        thumb_name = os.path.basename(str(entry.get("thumbnail") or "").strip())
        entry["preview_url"] = f"{CATALOG_PREFIX}/preview/{thumb_name}" if resolve_catalog_preview_path(thumb_name) else ""
        entry["filters"] = [category for category in categories if catalog_entry_in_category(entry, category)]
        enriched.append(entry)
    return {
        "suite": data.get("suite", "ComfyUI-Geekatplay-VideoEditorSuite"),
        "version": data.get("version", ""),
        "license_notice": data.get("license_notice", ""),
        "categories": categories,
        "workflows": enriched,
    }


def find_workflow_path(workflow_id: str) -> str | None:
    """Return the workflow file of the catalog entry with this id, or None."""
    target_id = str(workflow_id or "").strip()
    entry = next((item for item in load_catalog_data()["workflows"] if item.get("id") == target_id), None)
    if entry is None:
        return None
    return resolve_catalog_workflow_path(entry)


@routes.get(CATALOG_PREFIX)
async def get_video_catalog(request):
    return web.json_response(await asyncio.to_thread(build_catalog_response))


@routes.get(f"{CATALOG_PREFIX}/workflow/{{workflow_id}}")
async def get_catalog_workflow(request):
    workflow_id = request.match_info.get("workflow_id", "")
    wf_path = find_workflow_path(workflow_id)
    if wf_path is None:
        return web.json_response({"error": f"Workflow '{workflow_id}' is not in catalog.json or its file is missing."}, status=404)
    return web.FileResponse(wf_path, headers={"Content-Type": "application/json", "Cache-Control": "no-store"})


@routes.get(f"{CATALOG_PREFIX}/preview/{{filename}}")
async def get_catalog_preview(request):
    preview_path = resolve_catalog_preview_path(request.match_info.get("filename", ""))
    if preview_path is None:
        return web.json_response({"error": "Preview image not found."}, status=404)
    return web.FileResponse(preview_path, headers={"Cache-Control": "public, max-age=300"})


@routes.get("/geekatplay/system_stats")
async def get_system_stats(request):
    stats = await asyncio.to_thread(collect_system_telemetry, request.query.get("fresh") != "1")
    stats["queue_remaining"] = PromptServer.instance.prompt_queue.get_tasks_remaining()
    return web.json_response(stats)


@routes.post("/geekatplay/system_stats/reset_peak")
async def post_reset_peak(request):
    reset_peak_telemetry()
    return web.json_response({"ok": True})
