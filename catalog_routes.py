"""
catalog_routes.py — PromptServer HTTP routes for the Geekatplay Master Workflow Browser.

Routes:
- GET /geekatplay/video_catalog                      -> returns catalog/catalog.json + live file availability
- GET /geekatplay/video_catalog/workflow/{id}        -> returns the raw ComfyUI workflow JSON for a catalog entry
- GET /geekatplay/video_catalog/preview/{filename}   -> serves preview thumbnails strictly from catalog/previews/
"""

from __future__ import annotations

import asyncio
import json
import logging
import os

from aiohttp import web

from .v2_nodes import (
    collect_system_telemetry,
    load_catalog_data,
    reset_peak_telemetry,
    resolve_catalog_preview_path,
    resolve_catalog_workflow_path,
)

try:
    from server import PromptServer
except Exception:  # pragma: no cover - unit tests outside ComfyUI server
    PromptServer = None


LOGGER = logging.getLogger("Geekatplay.VideoCatalog")
CATALOG_PREFIX = "/geekatplay/video_catalog"


def build_catalog_response() -> dict:
    """Return catalog payload enriched with live existence & preview URLs."""
    data = load_catalog_data()
    enriched = []
    for raw_entry in data.get("workflows", []):
        if not isinstance(raw_entry, dict):
            continue
        entry = dict(raw_entry)
        wf_path = resolve_catalog_workflow_path(entry)
        entry["available"] = wf_path is not None
        thumb_name = os.path.basename(str(entry.get("thumbnail") or "").strip())
        if thumb_name and resolve_catalog_preview_path(thumb_name):
            entry["preview_url"] = f"{CATALOG_PREFIX}/preview/{thumb_name}"
        else:
            entry["preview_url"] = ""
        enriched.append(entry)
    return {
        "suite": data.get("suite", "ComfyUI-Geekatplay-VideoEditorSuite"),
        "version": data.get("version", "2.0.0"),
        "license_notice": data.get("license_notice", ""),
        "categories": data.get(
            "categories",
            ["All", "8GB Low VRAM", "MiniMax H3", "LTX-2.5 / Kling", "Tools & Existing"],
        ),
        "workflows": enriched,
    }


def load_workflow_by_id(workflow_id: str) -> tuple[dict | None, str | None]:
    """Look up a catalog entry by ID and return (workflow_json, error_message)."""
    target_id = str(workflow_id or "").strip()
    if not target_id:
        return None, "Missing workflow id."
    data = load_catalog_data()
    entry = next((item for item in data.get("workflows", []) if item.get("id") == target_id), None)
    if entry is None:
        return None, f"Workflow '{target_id}' is not registered in catalog.json."
    wf_path = resolve_catalog_workflow_path(entry)
    if wf_path is None:
        return None, f"Workflow file for '{target_id}' was not found on disk."
    with open(wf_path, "r", encoding="utf-8") as handle:
        return json.load(handle), None


def register_catalog_routes() -> bool:
    """Attach /geekatplay/video_catalog routes to PromptServer when running inside ComfyUI."""
    if PromptServer is None or getattr(PromptServer, "instance", None) is None:
        return False

    routes = PromptServer.instance.routes

    @routes.get(CATALOG_PREFIX)
    async def get_video_catalog(request):
        try:
            return web.json_response(build_catalog_response())
        except Exception as exc:
            LOGGER.exception("Failed to read Geekatplay video catalog")
            return web.json_response({"error": str(exc)}, status=500)

    @routes.get(f"{CATALOG_PREFIX}/workflow/{{workflow_id}}")
    async def get_catalog_workflow(request):
        workflow_id = request.match_info.get("workflow_id", "")
        graph, error = load_workflow_by_id(workflow_id)
        if error is not None:
            return web.json_response({"error": error}, status=404)
        return web.json_response(graph)

    @routes.get(f"{CATALOG_PREFIX}/preview/{{filename}}")
    async def get_catalog_preview(request):
        filename = request.match_info.get("filename", "")
        preview_path = resolve_catalog_preview_path(filename)
        if preview_path is None:
            return web.json_response({"error": "Preview image not found."}, status=404)
        return web.FileResponse(preview_path, headers={"Cache-Control": "public, max-age=300"})

    @routes.get("/geekatplay/system_stats")
    async def get_system_stats(request):
        try:
            fresh = request.query.get("fresh") == "1"
            stats = await asyncio.to_thread(collect_system_telemetry, not fresh)
            return web.json_response(stats)
        except Exception as exc:
            LOGGER.warning("Failed to collect system telemetry: %s", exc)
            return web.json_response({"error": str(exc)}, status=500)

    @routes.post("/geekatplay/system_stats/reset_peak")
    async def post_reset_peak(request):
        reset_peak_telemetry()
        return web.json_response({"ok": True})

    return True


register_catalog_routes()
