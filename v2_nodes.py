"""
v2_nodes.py - Geekatplay Video Editor Suite v2 nodes.
Geekatplay Studio - Vladimir Chopine | https://www.geekatplay.com

Nodes (category Geekatplay/VideoSuite):
- GeekatplayH3AcceleratorConfig: MiniMax H3 size / length / steps presets and the matching video/audio flow shift.
- GeekatplayLowVRAMOptimizer: resolution / frame caps, VAEDecodeTiled sizes and an optional cache purge point.
- GeekatplayLocalDirectorBridge: one shot of a scene-manifest JSON as prompts, sizes, seed and reference image.
- GeekatplayCatalogLauncher: lists the workflows registered in catalog/catalog.json.
- GeekatplayResourceMonitor: device memory / RAM / CPU snapshot (the live view is js/geekatplay_resource_monitor.js).
- GeekatplayVideoCompareGrid: two clips side by side, stacked, or as an animated split wipe.
- GeekatplayIdeaToScreenplayBrief: one movie idea -> local-LLM screenplay prompt.
- GeekatplayScreenplayTimelineCompiler: screenplay JSON -> shot prompts, music cues and a timeline project.
"""

from __future__ import annotations

import gc
import json
import logging
import os
import re
import shutil
import subprocess
import time
from typing import Any

import numpy as np
import psutil
from PIL import Image, ImageDraw, ImageFont, ImageOps
import torch
import torch.nn.functional as F

import comfy.model_management as mm
import folder_paths
from comfy_extras.nodes_minimax_h3 import MiniMaxH3SigmaShift

from .media_utils import media_fingerprint, resolve_media_path


LOGGER = logging.getLogger("Geekatplay.VideoSuite")
SUITE_ROOT = os.path.dirname(os.path.abspath(__file__))
WORKFLOWS_DIR = os.path.join(SUITE_ROOT, "workflows")
CATALOG_DIR = os.path.join(SUITE_ROOT, "catalog")
PREVIEWS_DIR = os.path.join(CATALOG_DIR, "previews")
CATALOG_PATH = os.path.join(CATALOG_DIR, "catalog.json")
CATEGORY_V2 = "Geekatplay/VideoSuite"
NVIDIA_SMI = shutil.which("nvidia-smi")
GB = 1024**3


def align_h3_frames(frame_count: int) -> int:
    """Snap a frame count up to MiniMax H3's 17k + 5 temporal grid (min 5)."""
    n = max(5, int(frame_count))
    while n % 17 != 5:
        n += 1
    return n


def round_multiple(value: int, multiple: int = 32) -> int:
    """Round a dimension to the nearest positive multiple."""
    return max(multiple, int(round(int(value) / float(multiple))) * multiple)


def memory_stats_line() -> str:
    """Return a concise RAM / torch-device memory usage line."""
    ram = psutil.virtual_memory()
    device = mm.get_torch_device()
    total = mm.get_total_memory(device)
    used = total - mm.get_free_memory(device)
    return f"RAM {ram.used / GB:.1f}/{ram.total / GB:.1f} GB | {device} {used / GB:.1f}/{total / GB:.1f} GB"


def purge_vram_and_ram(unload_models: bool = False) -> str:
    """Optionally unload all models, then run Python GC and empty the torch device cache."""
    before = memory_stats_line()
    if unload_models:
        mm.unload_all_models()
    gc.collect()
    mm.soft_empty_cache()
    after = memory_stats_line()
    mode_label = "unload+purge" if unload_models else "cache-only"
    report = f"Memory Purge ({mode_label}) | before: {before} -> after: {after}"
    LOGGER.info("[Geekatplay VideoSuite] %s", report)
    return report


def load_catalog_data() -> dict[str, Any]:
    """Read catalog/catalog.json; non-object workflow entries are dropped."""
    with open(CATALOG_PATH, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    data["workflows"] = [entry for entry in data.get("workflows", []) if isinstance(entry, dict)]
    return data


def catalog_entry_in_category(entry: dict[str, Any], category: str) -> bool:
    """The one filter rule shared by the catalog browser and GeekatplayCatalogLauncher."""
    if category == "All":
        return True
    if category == "8GB Low VRAM":
        return bool(entry.get("low_vram_friendly"))
    return entry.get("category") == category


def resolve_catalog_workflow_path(entry: dict[str, Any]) -> str | None:
    """Resolve a catalog entry's workflow file strictly inside workflows/."""
    filename = os.path.basename(str(entry.get("filename") or "").strip())
    if not filename.lower().endswith(".json"):
        return None
    candidate = os.path.join(WORKFLOWS_DIR, filename)
    if folder_paths.is_within_directory(WORKFLOWS_DIR, candidate) and os.path.isfile(candidate):
        return os.path.abspath(candidate)
    return None


def resolve_catalog_preview_path(filename: str) -> str | None:
    """Resolve a preview image strictly inside catalog/previews/."""
    clean = os.path.basename(str(filename or "").strip())
    if os.path.splitext(clean)[1].lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        return None
    candidate = os.path.join(PREVIEWS_DIR, clean)
    if folder_paths.is_within_directory(PREVIEWS_DIR, candidate) and os.path.isfile(candidate):
        return os.path.abspath(candidate)
    return None


H3_CHECKPOINTS = {
    "pruned_int8_convrot": "minimax_h3_fl2va_pruned_int8_convrot.safetensors",
    "fasth3_8step_v2_pruned_int8_convrot": "fastvideo_fasth3_8step_v2_pruned_int8_convrot.safetensors",
    "ref2va_pruned_int8_convrot": "minimax_h3_ref2va_pruned_int8_convrot.safetensors",
}


def _preferred_h3_checkpoint(preference: str) -> str:
    if preference in H3_CHECKPOINTS:
        return H3_CHECKPOINTS[preference]
    installed = {os.path.basename(name.replace("\\", "/")).lower() for name in folder_paths.get_filename_list("diffusion_models")}
    for candidate in H3_CHECKPOINTS.values():
        if candidate.lower() in installed:
            return candidate
    return H3_CHECKPOINTS["pruned_int8_convrot"]


H3_VRAM_PRESETS = {
    "24GB Fast": {"width": 1344, "height": 768, "length": 124, "tiled_vae": False},
    "12-16GB Balanced": {"width": 1024, "height": 576, "length": 124, "tiled_vae": True},
    "8GB Ultra-Low": {"width": 832, "height": 480, "length": 73, "tiled_vae": True},
}

H3_ACCELERATOR_MODES = {
    "h3_accelerator_turbo_8step": {"steps": 8, "shift_video": 12.0, "shift_audio": 3.0},
    "h3_accelerator_turbo_4step": {"steps": 4, "shift_video": 12.0, "shift_audio": 3.0},
    "temporal_upscaler_4x_v2": {"steps": 6, "shift_video": 7.0, "shift_audio": 3.0},
    "standard_20step": {"steps": 20, "shift_video": 12.0, "shift_audio": 3.0},
}

H3_DURATION_MAP = {
    "Preset Default": None,
    "8GB Safe (~3s / 73f)": 73,
    "5s (~124f)": 124,
    "8s (~192f)": 192,
    "10s (~243f)": 243,
    "15s (~362f)": 362,
}


class GeekatplayH3AcceleratorConfig:
    """MiniMax H3 size / length / steps presets plus the accelerator mode's flow shift."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "vram_preset": (list(H3_VRAM_PRESETS.keys()), {"default": "24GB Fast"}),
                "checkpoint_preference": (
                    [*H3_CHECKPOINTS.keys(), "auto_best_installed"],
                    {
                        "default": "pruned_int8_convrot",
                        "tooltip": "Only reported in the summary as the recommended diffusion model file; load it with your model loader.",
                    },
                ),
                "accelerator_mode": (list(H3_ACCELERATOR_MODES.keys()), {"default": "h3_accelerator_turbo_8step"}),
                "aspect_ratio": (["16:9 Landscape", "9:16 Portrait", "1:1 Square"], {"default": "16:9 Landscape"}),
                "duration_preset": (list(H3_DURATION_MAP.keys()), {"default": "Preset Default"}),
                "snap_to_h3_grid": ("BOOLEAN", {"default": True}),
            },
            "optional": {
                "model": ("MODEL", {"tooltip": "MiniMax H3 model; gets the mode's video/audio flow shift, same as ModelSamplingMiniMaxH3."}),
            },
        }

    RETURN_TYPES = ("MODEL", "INT", "INT", "INT", "INT", "FLOAT", "FLOAT", "STRING", "STRING")
    RETURN_NAMES = (
        "model",
        "width",
        "height",
        "length",
        "steps",
        "shift_video",
        "shift_audio",
        "config_json",
        "summary",
    )
    FUNCTION = "configure"
    CATEGORY = CATEGORY_V2
    DESCRIPTION = (
        "Picks MiniMax H3 width / height / length / steps for a VRAM tier and accelerator mode. A connected model gets the "
        "mode's video/audio flow shift exactly like ModelSamplingMiniMaxH3. Attention kernels and memory are managed by "
        "ComfyUI (--use-sage-attention, --lowvram, --reserve-vram)."
    )

    def configure(
        self,
        vram_preset: str,
        checkpoint_preference: str,
        accelerator_mode: str,
        aspect_ratio: str,
        duration_preset: str,
        snap_to_h3_grid: bool,
        model=None,
    ):
        preset = H3_VRAM_PRESETS[vram_preset]
        accel = H3_ACCELERATOR_MODES[accelerator_mode]

        base_w, base_h = preset["width"], preset["height"]
        if aspect_ratio == "9:16 Portrait":
            width, height = base_h, base_w
        elif aspect_ratio == "1:1 Square":
            side = round_multiple(int(round((base_w * base_h) ** 0.5)), 32)
            width, height = side, side
        else:
            width, height = base_w, base_h

        raw_length = H3_DURATION_MAP[duration_preset]
        if raw_length is None:
            raw_length = preset["length"]
        length = align_h3_frames(raw_length) if snap_to_h3_grid else int(raw_length)

        steps = int(accel["steps"])
        shift_video = float(accel["shift_video"])
        shift_audio = float(accel["shift_audio"])
        recommended_checkpoint = _preferred_h3_checkpoint(checkpoint_preference)

        config_payload = {
            "vram_preset": vram_preset,
            "checkpoint_preference": checkpoint_preference,
            "recommended_checkpoint": recommended_checkpoint,
            "accelerator_mode": accelerator_mode,
            "width": width,
            "height": height,
            "length": length,
            "steps": steps,
            "shift_video": shift_video,
            "shift_audio": shift_audio,
            "recommended_tiled_vae": preset["tiled_vae"],
        }

        out_model = model
        if model is not None:
            out_model = MiniMaxH3SigmaShift.execute(model, shift_video, shift_audio).result[0]

        summary = (
            f"MiniMax H3 Accelerator Config [{vram_preset}]\n"
            f"Checkpoint: {recommended_checkpoint} ({checkpoint_preference})\n"
            f"Resolution: {width}x{height} | Frames: {length} @ 24fps | Steps: {steps}\n"
            f"Mode: {accelerator_mode} | Shifts: video={shift_video}, audio={shift_audio}"
        )
        return (
            out_model,
            int(width),
            int(height),
            int(length),
            int(steps),
            float(shift_video),
            float(shift_audio),
            json.dumps(config_payload, indent=2),
            summary,
        )


LOW_VRAM_CAPS = {
    "8GB Ultra-Low": {"max_pixels": 832 * 480, "max_frames": 73, "vae_tile_size": 256, "vae_temporal_size": 32},
    "12GB Balanced": {"max_pixels": 1024 * 576, "max_frames": 124, "vae_tile_size": 384, "vae_temporal_size": 48},
    "16GB Comfort": {"max_pixels": 1280 * 704, "max_frames": 192, "vae_tile_size": 512, "vae_temporal_size": 64},
    "24GB Workstation": {"max_pixels": 1344 * 768, "max_frames": 362, "vae_tile_size": 768, "vae_temporal_size": 96},
}

PURGE_NONE = "None"
PURGE_CACHE = "Cache Only (Fast)"
PURGE_UNLOAD = "Unload Models + Full Purge (8GB Stage Boundary)"


class GeekatplayLowVRAMOptimizer:
    """Resolution / frame caps per VRAM tier, VAEDecodeTiled sizes, and an optional purge point in the graph."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "vram_profile": (list(LOW_VRAM_CAPS.keys()), {"default": "8GB Ultra-Low"}),
                "enforce_resolution_cap": (
                    "BOOLEAN",
                    {"default": True, "tooltip": "Scale the requested size down to the profile's pixel budget and clamp the frame count."},
                ),
                "requested_width": ("INT", {"default": 832, "min": 64, "max": 4096, "step": 32}),
                "requested_height": ("INT", {"default": 480, "min": 64, "max": 4096, "step": 32}),
                "requested_frames": ("INT", {"default": 73, "min": 5, "max": 362, "step": 1}),
                "purge_stage": (
                    [PURGE_NONE, PURGE_CACHE, PURGE_UNLOAD],
                    {
                        "default": PURGE_NONE,
                        "tooltip": "Runs only when this node executes (its inputs changed). Unloading forces every model to load "
                        "again; ComfyUI already offloads models on its own when the next one needs the memory.",
                    },
                ),
            },
            "optional": {
                "passthrough": ("*", {"tooltip": "Value that must be computed before the purge runs; returned unchanged."}),
            },
        }

    RETURN_TYPES = ("*", "INT", "INT", "INT", "INT", "INT", "STRING")
    RETURN_NAMES = (
        "passthrough",
        "safe_width",
        "safe_height",
        "safe_frames",
        "vae_tile_size",
        "vae_temporal_size",
        "memory_report",
    )
    OUTPUT_NODE = True
    FUNCTION = "optimize"
    CATEGORY = CATEGORY_V2
    DESCRIPTION = (
        "Caps width / height / frames to a VRAM tier, outputs matching VAEDecodeTiled tile sizes, and can empty the cache or "
        "unload models at this point of the graph. It does not limit how much VRAM ComfyUI uses; memory is managed by "
        "ComfyUI (start it with --lowvram or --reserve-vram for that)."
    )

    def optimize(
        self,
        vram_profile: str,
        enforce_resolution_cap: bool,
        requested_width: int,
        requested_height: int,
        requested_frames: int,
        purge_stage: str,
        passthrough=None,
    ):
        cap = LOW_VRAM_CAPS[vram_profile]
        safe_w = round_multiple(requested_width, 32)
        safe_h = round_multiple(requested_height, 32)
        safe_frames = max(5, int(requested_frames))
        capped_notes = []

        if enforce_resolution_cap:
            if safe_w * safe_h > cap["max_pixels"]:
                scale = (cap["max_pixels"] / float(safe_w * safe_h)) ** 0.5
                new_w = round_multiple(int(safe_w * scale), 32)
                new_h = round_multiple(int(safe_h * scale), 32)
                capped_notes.append(f"res capped {safe_w}x{safe_h}->{new_w}x{new_h}")
                safe_w, safe_h = new_w, new_h
            if safe_frames > cap["max_frames"]:
                capped_notes.append(f"frames capped {safe_frames}->{cap['max_frames']}")
                safe_frames = int(cap["max_frames"])

        purge_report = "Memory Purge (disabled)"
        if purge_stage == PURGE_UNLOAD:
            purge_report = purge_vram_and_ram(unload_models=True)
        elif purge_stage == PURGE_CACHE:
            purge_report = purge_vram_and_ram(unload_models=False)

        cap_summary = ", ".join(capped_notes) if capped_notes else "within profile limits"
        report = (
            f"Low-VRAM Optimizer [{vram_profile}] | Safe={safe_w}x{safe_h}x{safe_frames}f ({cap_summary}) | "
            f"VAE tile={cap['vae_tile_size']}, temporal={cap['vae_temporal_size']}\n"
            f"{purge_report}"
        )
        return {
            "ui": {"text": [report]},
            "result": (
                passthrough,
                int(safe_w),
                int(safe_h),
                int(safe_frames),
                int(cap["vae_tile_size"]),
                int(cap["vae_temporal_size"]),
                report,
            ),
        }


DEFAULT_LOCAL_DIRECTOR_MANIFEST = json.dumps(
    {
        "project": "Demo_LocalDirector_Short",
        "fps": 24,
        "width": 1344,
        "height": 768,
        "shots": [
            {
                "id": "shot_001",
                "title": "Opening Establishing",
                "prompt": "Wide cinematic dolly shot across a misty pine valley at sunrise, golden volumetric light, crisp natural ambience.",
                "dialogue": "Every frame begins with light and rhythm.",
                "duration": 5.0,
                "seed": 1001,
                "reference_image": "",
            },
            {
                "id": "shot_002",
                "title": "Close-Up Reaction",
                "prompt": "Medium close-up of a filmmaker adjusting a cinema lens in warm studio tungsten light, shallow depth of field, subtle camera breath.",
                "dialogue": "Roll camera. Let's capture this in one clean local pass.",
                "duration": 5.0,
                "seed": 1002,
                "reference_image": "",
            },
        ],
    },
    indent=2,
)


def _slugify(value: str, fallback: str = "shot") -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(value or "").strip()).strip("_")
    return slug[:48] or fallback


def _load_manifest(scene_manifest_json: str, manifest_file_path: str) -> Any:
    raw_text = scene_manifest_json
    if str(manifest_file_path or "").strip():
        resolved = resolve_media_path(manifest_file_path)
        if resolved is None:
            raise ValueError(
                "GeekatplayLocalDirectorBridge: manifest_file_path must point to an existing file inside "
                "ComfyUI's input, output, or temp directory."
            )
        with open(resolved, "r", encoding="utf-8") as handle:
            raw_text = handle.read()
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"GeekatplayLocalDirectorBridge: invalid JSON manifest - {exc}") from exc


def _manifest_shots(parsed: Any) -> list:
    if isinstance(parsed, list):
        return parsed
    if isinstance(parsed, dict):
        return parsed.get("shots") or parsed.get("scenes") or parsed.get("segments") or []
    raise ValueError("GeekatplayLocalDirectorBridge expects a JSON object with a 'shots'/'scenes' array or a list.")


def _shot_reference(shot: dict) -> str:
    return str(shot.get("reference_image") or shot.get("first_frame") or "").strip()


def _load_reference_image(image_ref: str, width: int, height: int) -> torch.Tensor:
    """Load a shot's reference image from ComfyUI's input/output/temp folders; black frame when the shot names none."""
    if not image_ref:
        return torch.zeros((1, max(64, int(height)), max(64, int(width)), 3), dtype=torch.float32)
    resolved = resolve_media_path(image_ref)
    if resolved is None:
        raise FileNotFoundError(
            f"GeekatplayLocalDirectorBridge: reference image '{image_ref}' was not found in ComfyUI's input, output, or temp directory."
        )
    with Image.open(resolved) as img:
        arr = np.asarray(ImageOps.exif_transpose(img).convert("RGB"), dtype=np.float32) / 255.0
    return torch.from_numpy(arr).unsqueeze(0)


class GeekatplayLocalDirectorBridge:
    """JSON scene-list loader & batch naming helper for Local Director (MIT) -> MiniMax H3 / LTX-2.5 pipelines."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "scene_manifest_json": ("STRING", {"multiline": True, "default": DEFAULT_LOCAL_DIRECTOR_MANIFEST}),
                "manifest_file_path": (
                    "STRING",
                    {
                        "default": "",
                        "tooltip": "Optional JSON manifest path inside ComfyUI input/output/temp. Overrides inline JSON when provided.",
                    },
                ),
                "shot_index": ("INT", {"default": 0, "min": 0, "max": 999, "step": 1}),
                "project_prefix": ("STRING", {"default": "Geekatplay/LocalDirector"}),
                "fps": ("INT", {"default": 24, "min": 1, "max": 120, "step": 1}),
                "fallback_width": ("INT", {"default": 1344, "min": 64, "max": 4096, "step": 32}),
                "fallback_height": ("INT", {"default": 768, "min": 64, "max": 4096, "step": 32}),
                "snap_h3_grid": ("BOOLEAN", {"default": True}),
            },
            "optional": {
                "reference_image_override": ("IMAGE",),
            },
        }

    RETURN_TYPES = ("STRING", "STRING", "STRING", "INT", "INT", "INT", "INT", "IMAGE", "STRING", "INT", "STRING")
    RETURN_NAMES = (
        "combined_prompt",
        "visual_prompt",
        "dialogue",
        "frames",
        "seed",
        "width",
        "height",
        "reference_image",
        "clip_filename_prefix",
        "total_shots",
        "shot_manifest_json",
    )
    FUNCTION = "load_shot"
    CATEGORY = CATEGORY_V2
    DESCRIPTION = (
        "Reads a Local Director (MIT) scene manifest JSON (prompt, dialogue, duration, seed, reference_image), "
        "pipes one shot into MiniMax H3 or LTX-2.5, and emits stitch-ready clip filename prefixes."
    )

    @classmethod
    def IS_CHANGED(cls, scene_manifest_json=None, manifest_file_path=None, **kwargs):
        # A linked manifest is not passed here; its value is already part of the cache key.
        if scene_manifest_json is None or manifest_file_path is None:
            return ""
        shots = _manifest_shots(_load_manifest(scene_manifest_json, manifest_file_path))
        refs = [_shot_reference(shot) for shot in shots if isinstance(shot, dict)]
        return [media_fingerprint(manifest_file_path), *[media_fingerprint(ref) for ref in refs if ref]]

    def load_shot(
        self,
        scene_manifest_json: str,
        manifest_file_path: str,
        shot_index: int,
        project_prefix: str,
        fps: int,
        fallback_width: int,
        fallback_height: int,
        snap_h3_grid: bool,
        reference_image_override=None,
    ):
        parsed = _load_manifest(scene_manifest_json, manifest_file_path)
        shots = _manifest_shots(parsed)
        if isinstance(parsed, dict):
            project_name = str(parsed.get("project") or parsed.get("name") or "LocalDirector")
            root_fps = int(parsed.get("fps") or fps)
            root_w = int(parsed.get("width") or fallback_width)
            root_h = int(parsed.get("height") or fallback_height)
        else:
            project_name = "LocalDirector"
            root_fps = fps
            root_w, root_h = fallback_width, fallback_height

        if not isinstance(shots, list) or not shots:
            raise ValueError("GeekatplayLocalDirectorBridge: manifest contains no shots.")

        total_shots = len(shots)
        clamped_idx = max(0, min(int(shot_index), total_shots - 1))
        shot = shots[clamped_idx]
        if not isinstance(shot, dict):
            raise ValueError(f"GeekatplayLocalDirectorBridge: shot #{clamped_idx} must be a JSON object.")

        visual_prompt = str(shot.get("prompt") or shot.get("visual_prompt") or "").strip()
        dialogue = str(shot.get("dialogue") or shot.get("speech") or "").strip()
        combined_prompt = visual_prompt
        if dialogue:
            quoted = dialogue if (dialogue.startswith('"') and dialogue.endswith('"')) else f'"{dialogue}"'
            combined_prompt = f"{visual_prompt} Spoken dialogue: {quoted}".strip()

        if shot.get("frames"):
            raw_frames = int(shot["frames"])
        else:
            duration_sec = float(shot.get("duration") or shot.get("duration_seconds") or 5.0)
            raw_frames = max(5, int(round(duration_sec * max(1, root_fps))))
        frames = align_h3_frames(raw_frames) if snap_h3_grid else raw_frames

        seed = int(shot.get("seed") if shot.get("seed") is not None else (1000 + clamped_idx))
        width = round_multiple(int(shot.get("width") or root_w), 32)
        height = round_multiple(int(shot.get("height") or root_h), 32)

        if reference_image_override is not None:
            ref_image = reference_image_override
        else:
            ref_image = _load_reference_image(_shot_reference(shot), width, height)

        shot_slug = _slugify(shot.get("id") or shot.get("title") or f"shot_{clamped_idx + 1:03d}")
        clean_prefix = str(project_prefix or "Geekatplay/LocalDirector").strip().strip("/\\")
        clip_filename_prefix = f"{clean_prefix}/{_slugify(project_name, 'project')}/{clamped_idx + 1:03d}_{shot_slug}"

        normalized_shot = {
            "project": project_name,
            "shot_index": clamped_idx,
            "total_shots": total_shots,
            "id": shot.get("id") or f"shot_{clamped_idx + 1:03d}",
            "title": shot.get("title") or shot_slug,
            "visual_prompt": visual_prompt,
            "dialogue": dialogue,
            "combined_prompt": combined_prompt,
            "frames": frames,
            "fps": root_fps,
            "seed": seed,
            "width": width,
            "height": height,
            "clip_filename_prefix": clip_filename_prefix,
        }

        return (
            combined_prompt,
            visual_prompt,
            dialogue,
            int(frames),
            int(seed),
            int(width),
            int(height),
            ref_image,
            clip_filename_prefix,
            int(total_shots),
            json.dumps(normalized_shot, indent=2),
        )


class GeekatplayCatalogLauncher:
    """Companion node for the Geekatplay Master Workflow Browser modal and /geekatplay/video_catalog API."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "filter_category": (load_catalog_data()["categories"], {"default": "All"}),
            }
        }

    RETURN_TYPES = ("STRING", "STRING", "INT")
    RETURN_NAMES = ("catalog_summary", "catalog_json", "workflow_count")
    OUTPUT_NODE = True
    FUNCTION = "inspect_catalog"
    CATEGORY = CATEGORY_V2
    DESCRIPTION = (
        "Companion node for the Geekatplay Master Workflow Browser (also in the top bar and canvas menu). "
        "Reads catalog/catalog.json and reports the available workflows and VRAM tiers."
    )

    def inspect_catalog(self, filter_category: str = "All"):
        entries = [e for e in load_catalog_data()["workflows"] if catalog_entry_in_category(e, filter_category)]
        lines = [f"Geekatplay Video Editor Suite Catalog ({filter_category}: {len(entries)} workflows)"]
        for entry in entries:
            title = entry.get("title", entry.get("id", "Untitled"))
            lines.append(f"- [{entry.get('vram_min', 'N/A')}] ({entry.get('category', 'General')}) {title} -> {entry.get('filename', '')}")

        summary = "\n".join(lines)
        return {
            "ui": {"text": [summary]},
            "result": (summary, json.dumps({"workflows": entries}, indent=2), len(entries)),
        }


_TELEMETRY_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_PEAKS: dict[str, float] = {"vram_used_gb": 0.0, "comfy_vram_gb": 0.0}


def reset_peak_telemetry() -> None:
    """Reset the monitor's own peak counters (torch's global peak stats are left alone)."""
    for key in _PEAKS:
        _PEAKS[key] = 0.0


def _smi_number(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def _nvidia_smi_stats(device: torch.device) -> dict[str, float | None]:
    """Utilization / temperature / power of `device`, matched to nvidia-smi by PCI address."""
    if NVIDIA_SMI is None or device.type != "cuda" or torch.version.hip is not None:
        return {}
    props = torch.cuda.get_device_properties(device)
    try:
        out = subprocess.run(
            [NVIDIA_SMI, "--query-gpu=pci.bus_id,utilization.gpu,temperature.gpu,power.draw", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    for line in out.splitlines():
        bus_id, util, temp, power = (part.strip() for part in line.split(","))
        domain, bus, dev_fn = bus_id.split(":")
        if (int(domain, 16), int(bus, 16), int(dev_fn.split(".")[0], 16)) == (props.pci_domain_id, props.pci_bus_id, props.pci_device_id):
            return {"gpu_util_pct": _smi_number(util), "gpu_temp_c": _smi_number(temp), "gpu_power_w": _smi_number(power)}
    return {}


def collect_system_telemetry(use_cache: bool = True) -> dict[str, Any]:
    """Memory / CPU snapshot of ComfyUI's torch device, cached for 0.6 s."""
    now = time.monotonic()
    if use_cache and _TELEMETRY_CACHE["data"] is not None and (now - _TELEMETRY_CACHE["ts"]) < 0.6:
        return dict(_TELEMETRY_CACHE["data"])

    device = mm.get_torch_device()
    total, torch_reserved = mm.get_total_memory(device, torch_total_too=True)
    free, torch_free = mm.get_free_memory(device, torch_free_too=True)
    if device.type in ("cpu", "mps"):
        torch_reserved = torch_free = 0
        gpu_name = f"{device.type.upper()} (system memory)"
    elif device.type == "cuda":
        gpu_name = torch.cuda.get_device_name(device)
    else:
        gpu_name = mm.get_torch_device_name(device)

    vram_total_gb = round(total / GB, 2)
    vram_used_gb = round((total - free) / GB, 2)
    comfy_vram_gb = round(torch_reserved / GB, 2)
    _PEAKS["vram_used_gb"] = max(_PEAKS["vram_used_gb"], vram_used_gb)
    _PEAKS["comfy_vram_gb"] = max(_PEAKS["comfy_vram_gb"], comfy_vram_gb)

    ram = psutil.virtual_memory()
    smi = _nvidia_smi_stats(device)
    snapshot = {
        "gpu_name": gpu_name,
        "vram_used_gb": vram_used_gb,
        "vram_total_gb": vram_total_gb,
        "vram_pct": round(vram_used_gb / vram_total_gb * 100.0, 1) if vram_total_gb > 0 else 0.0,
        "comfy_vram_gb": comfy_vram_gb,
        "comfy_active_gb": round((torch_reserved - torch_free) / GB, 2),
        "comfy_peak_gb": round(_PEAKS["comfy_vram_gb"], 2),
        "peak_vram_gb": round(_PEAKS["vram_used_gb"], 2),
        "ram_used_gb": round(ram.used / GB, 2),
        "ram_total_gb": round(ram.total / GB, 2),
        "ram_pct": round(float(ram.percent), 1),
        "cpu_pct": round(float(psutil.cpu_percent(interval=None)), 1),
        "gpu_util_pct": smi.get("gpu_util_pct"),
        "gpu_temp_c": smi.get("gpu_temp_c"),
        "gpu_power_w": smi.get("gpu_power_w"),
    }
    _TELEMETRY_CACHE["ts"] = now
    _TELEMETRY_CACHE["data"] = snapshot
    return dict(snapshot)


class GeekatplayResourceMonitor:
    """Device memory / RAM / CPU snapshot node with an optional passthrough; the canvas widget shows live values."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "label": ("STRING", {"default": "Live Render Resource Monitor"}),
                "reset_peak_on_run": ("BOOLEAN", {"default": True, "tooltip": "Reset the monitor's peak values when this node runs."}),
            },
            "optional": {
                "passthrough": ("*", {"tooltip": "Optional value to snapshot telemetry after; returned unchanged."}),
            },
        }

    RETURN_TYPES = ("*", "STRING", "FLOAT", "FLOAT")
    RETURN_NAMES = ("passthrough", "telemetry_report", "vram_used_gb", "ram_used_gb")
    OUTPUT_NODE = True
    FUNCTION = "snapshot"
    CATEGORY = CATEGORY_V2
    DESCRIPTION = (
        "Snapshots device memory, system RAM and CPU when it runs (only when its inputs change, so it never forces "
        "downstream nodes to re-run). The node's canvas panel shows live values and a 60-second history."
    )

    def snapshot(self, label: str, reset_peak_on_run: bool, passthrough=None):
        if reset_peak_on_run:
            reset_peak_telemetry()
        stats = collect_system_telemetry(use_cache=False)
        gpu_bits = f"VRAM {stats['vram_used_gb']:.2f}/{stats['vram_total_gb']:.2f} GB ({stats['vram_pct']:.1f}%)"
        if stats["gpu_util_pct"] is not None:
            gpu_bits += f" | GPU {stats['gpu_util_pct']:.0f}%"
        if stats["gpu_temp_c"] is not None:
            gpu_bits += f" | {stats['gpu_temp_c']:.0f}°C"
        if stats["gpu_power_w"] is not None:
            gpu_bits += f" | {stats['gpu_power_w']:.0f}W"
        report = (
            f"[{label}] {stats['gpu_name']}\n"
            f"{gpu_bits} | Peak VRAM {stats['peak_vram_gb']:.2f} GB\n"
            f"RAM {stats['ram_used_gb']:.2f}/{stats['ram_total_gb']:.2f} GB ({stats['ram_pct']:.1f}%) | CPU {stats['cpu_pct']:.1f}%"
        )
        return {
            "ui": {"text": [report]},
            "result": (passthrough, report, float(stats["vram_used_gb"]), float(stats["ram_used_gb"])),
        }


def _load_banner_font(size: int):
    for cand in ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.isfile(cand):
            return ImageFont.truetype(cand, size)
    return ImageFont.load_default()


def _render_label_banner(width: int, height: int, text: str, accent_rgb: tuple[int, int, int]) -> torch.Tensor:
    img = Image.new("RGB", (width, height), (14, 19, 27))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, height - 3, width, height], fill=accent_rgb)
    font = _load_banner_font(max(12, int(height * 0.48)))
    label = str(text or "").strip() or "Model"
    draw.text((14, max(4, (height - int(height * 0.56)) // 2)), label, fill=(242, 246, 252), font=font)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    return torch.from_numpy(arr)  # [H, W, 3]


def _match_video_frames(frames: torch.Tensor, target_count: int) -> torch.Tensor:
    cur = int(frames.shape[0])
    if cur == target_count:
        return frames
    if cur > target_count:
        return frames[:target_count]
    pad = frames[-1:].repeat(target_count - cur, 1, 1, 1)
    return torch.cat([frames, pad], dim=0)


class GeekatplayVideoCompareGrid:
    """Stitch two video batches side-by-side, stacked, or animated split-wipe with crisp model banners."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "video_a": ("IMAGE",),
                "video_b": ("IMAGE",),
                "label_a": ("STRING", {"default": "MiniMax H3 (INT8)"}),
                "label_b": ("STRING", {"default": "LTX-2.5 22B Distilled"}),
                "layout": (["Side-by-Side (Horizontal)", "Stacked (Vertical)", "Split Wipe (Animated)"], {"default": "Side-by-Side (Horizontal)"}),
                "match_frames": (["Trim to Shortest", "Pad Last Frame to Longest"], {"default": "Trim to Shortest"}),
                "show_labels": ("BOOLEAN", {"default": True}),
                "banner_height": ("INT", {"default": 44, "min": 24, "max": 96, "step": 4}),
                "divider_px": ("INT", {"default": 4, "min": 0, "max": 24, "step": 2}),
            }
        }

    RETURN_TYPES = ("IMAGE", "STRING")
    RETURN_NAMES = ("compared_images", "comparison_summary")
    FUNCTION = "compose"
    CATEGORY = CATEGORY_V2
    DESCRIPTION = (
        "Combines two generated videos into a crisp labeled side-by-side, stacked, or animated split-wipe "
        "comparison clip — ideal for MiniMax H3 vs LTX-2.5 vs Wan 2.2 showdowns."
    )

    def compose(
        self,
        video_a: torch.Tensor,
        video_b: torch.Tensor,
        label_a: str,
        label_b: str,
        layout: str,
        match_frames: str,
        show_labels: bool,
        banner_height: int,
        divider_px: int,
    ):
        a = video_a[..., :3].float().cpu()
        b = video_b[..., :3].float().cpu()
        fa, ha, wa, _ = a.shape
        fb, hb, wb, _ = b.shape

        # Resize B to match A's spatial dimensions cleanly
        if (hb, wb) != (ha, wa):
            b_nchw = b.permute(0, 3, 1, 2)
            b_resized = F.interpolate(b_nchw, size=(ha, wa), mode="bilinear", align_corners=False)
            b = b_resized.permute(0, 2, 3, 1).clamp(0.0, 1.0)

        target_frames = min(fa, fb) if match_frames == "Trim to Shortest" else max(fa, fb)
        a = _match_video_frames(a, target_frames)
        b = _match_video_frames(b, target_frames)

        if show_labels:
            bh = max(24, int(banner_height))
            ban_a = _render_label_banner(wa, bh, label_a, (219, 183, 120)).unsqueeze(0).expand(target_frames, -1, -1, -1)
            ban_b = _render_label_banner(wa, bh, label_b, (112, 214, 184)).unsqueeze(0).expand(target_frames, -1, -1, -1)
            a_panel = torch.cat([ban_a, a], dim=1)
            b_panel = torch.cat([ban_b, b], dim=1)
        else:
            a_panel, b_panel = a, b

        ph, pw = int(a_panel.shape[1]), int(a_panel.shape[2])
        div = max(0, int(divider_px))

        if layout == "Stacked (Vertical)":
            if div > 0:
                sep = torch.full((target_frames, div, pw, 3), 0.16, dtype=torch.float32)
                out = torch.cat([a_panel, sep, b_panel], dim=1)
            else:
                out = torch.cat([a_panel, b_panel], dim=1)
        elif layout == "Split Wipe (Animated)":
            out = a_panel.clone()
            for idx in range(target_frames):
                t = idx / float(max(1, target_frames - 1))
                split_x = int(round(pw * (0.15 + 0.70 * t)))
                out[idx, :, split_x:, :] = b_panel[idx, :, split_x:, :]
                if div > 0:
                    x0 = max(0, split_x - div // 2)
                    x1 = min(pw, x0 + div)
                    out[idx, :, x0:x1, :] = torch.tensor([0.86, 0.72, 0.47], dtype=torch.float32)
        else:  # Side-by-Side (Horizontal)
            if div > 0:
                sep = torch.full((target_frames, ph, div, 3), 0.16, dtype=torch.float32)
                out = torch.cat([a_panel, sep, b_panel], dim=2)
            else:
                out = torch.cat([a_panel, b_panel], dim=2)

        summary = (
            f"Video Compare Grid ({layout}) | {label_a} ({fa}f) vs {label_b} ({fb}f) -> "
            f"{out.shape[2]}x{out.shape[1]} x {target_frames}f"
        )
        return (out.clamp(0.0, 1.0), summary)


DEFAULT_STORY_IDEA = (
    "Create a short vertical 9:16 comedy movie with a dramatic hook at the beginning "
    "and a funny reveal at the end about a confident cook trying to cook simple eggs."
)

IDEA_FORMAT_PRESETS = {
    "9:16 Vertical Short (768x1344)": (768, 1344, "vertical 9:16 framing"),
    "9:16 Vertical Fast (576x1024)": (576, 1024, "vertical 9:16 framing"),
    "16:9 Cinema (1344x768)": (1344, 768, "widescreen 16:9 cinematic framing"),
    "1:1 Square (1024x1024)": (1024, 1024, "square 1:1 framing"),
}

IDEA_STYLE_LOCKS = {
    "Cinematic Live-Action Comedy": (
        "cinematic live-action comedy film, crisp 35mm lens, vibrant warm practical lighting, "
        "shallow depth of field, natural skin texture, expressive comedic acting, zero on-screen text or watermarks"
    ),
    "3D Pixar / Disney CGI": (
        "polished 3D CGI feature animation, expressive stylized character acting, warm subsurface lighting, "
        "rich material detail, cinematic depth of field, zero on-screen text or watermarks"
    ),
    "Anime / Studio Ghibli": (
        "high-budget theatrical anime style, expressive hand-drawn faces, warm cel shading, lush kitchen detail, "
        "dynamic comedic motion lines, zero on-screen text or watermarks"
    ),
    "Vintage 35mm Film": (
        "warm 1970s 35mm Kodak film look, soft halation, natural film grain, rich amber highlights, "
        "authentic practical lighting, zero on-screen text or watermarks"
    ),
    "Cyberpunk Neon Noir": (
        "neon-lit cyberpunk comedy aesthetic, teal and amber reflections, atmospheric steam, "
        "anamorphic bokeh, crisp facial expressions, zero on-screen text or watermarks"
    ),
    "Custom": (
        "consistent cinematic look, cohesive wardrobe, lighting, and color grade across every shot, "
        "zero on-screen text or watermarks"
    ),
}

IDEA_PACING_GUIDES = {
    "Hook -> Build -> Chaos -> Funny Reveal": (
        "Beat 1 (OPENING HOOK): Grab attention in the first second with dramatic confidence and an intriguing promise. "
        "Beat 2 (CONFIDENT BUILD): Over-the-top swagger and theatrical technique that hints something is slightly off. "
        "Beat 3 (ESCALATING CHAOS): Comic disaster peaks with fast physical comedy, sizzles, smoke, or flying props. "
        "Beat 4 (FUNNY REVEAL): Unexpected visual punchline reveal at the very end with deadpan comedic timing."
    ),
    "Hook -> Tension -> Twist -> Payoff": (
        "Beat 1 (HOOK): High-stakes intriguing opener. Beat 2 (TENSION): Rising suspense and close-up reactions. "
        "Beat 3 (TWIST): Surprising turn of events. Beat 4 (PAYOFF): Satisfying, memorable closing shot."
    ),
    "Setup -> Journey -> Climax -> Heartfelt Ending": (
        "Beat 1 (SETUP): Warm introduction to character and goal. Beat 2 (JOURNEY): Active progression. "
        "Beat 3 (CLIMAX): Emotional turning point. Beat 4 (RESOLUTION): Uplifting final visual moment."
    ),
    "Product Hook -> Demo -> Transformation -> CTA": (
        "Beat 1 (HOOK): Bold scroll-stopping problem or visual hook. Beat 2 (DEMO): Crisp close-up action showcase. "
        "Beat 3 (TRANSFORMATION): Dramatic before-and-after payoff. Beat 4 (CLOSER): Confident hero finish."
    ),
}

IDEA_MUSIC_HINTS = {
    "Playful Pizzicato & Upbeat Comedy": "Playful pizzicato strings, jaunty clarinet, upbeat comedic percussion, light mischievous rhythm, 118 BPM, clean acoustic studio mix, instrumental comedy score",
    "Cinematic Orchestral Swell": "Dramatic cinematic orchestra starting serious then flipping playful, warm brass swells, crisp strings, punchy timpani accents, 112 BPM, film score mix",
    "Punchy Funk & Percussion": "Groovy upbeat funk bassline, snappy snare and claps, playful brass stabs, energetic short-form rhythm, 120 BPM, crisp modern mix",
    "Warm Acoustic & Lo-Fi": "Warm acoustic guitar plucks, lighthearted marimba, gentle brush drums, cozy upbeat indie film mood, 104 BPM, clean stereo mix",
    "High-Energy Action Synth": "Punchy modern synth bass, tight electronic drums, dramatic risers and comedic stop-hits, 126 BPM, crisp trailer mix",
}


class GeekatplayIdeaToScreenplayBrief:
    """Turn a single short or detailed movie idea into a structured local-LLM director prompt + vertical/cinema timing."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "movie_idea": ("STRING", {"multiline": True, "default": DEFAULT_STORY_IDEA}),
                "format_preset": (list(IDEA_FORMAT_PRESETS.keys()), {"default": "9:16 Vertical Short (768x1344)"}),
                "visual_style": (list(IDEA_STYLE_LOCKS.keys()), {"default": "Cinematic Live-Action Comedy"}),
                "story_structure": (list(IDEA_PACING_GUIDES.keys()), {"default": "Hook -> Build -> Chaos -> Funny Reveal"}),
                "music_style": (list(IDEA_MUSIC_HINTS.keys()), {"default": "Playful Pizzicato & Upbeat Comedy"}),
                "shot_frames": (
                    "INT",
                    {
                        "default": 124,
                        "min": 56,
                        "max": 243,
                        "step": 17,
                        "tooltip": "Frames per shot at 24fps (snapped to MiniMax H3's 17k+5 grid; 124f = ~5.17s/shot -> ~20s 4-shot movie).",
                    },
                ),
                "custom_style_notes": (
                    "STRING",
                    {
                        "default": "",
                        "tooltip": "Optional extra look, wardrobe, or character notes appended to the director brief.",
                    },
                ),
            }
        }

    RETURN_TYPES = ("STRING", "STRING", "INT", "INT", "INT", "FLOAT")
    RETURN_NAMES = ("system_prompt", "user_prompt", "width", "height", "shot_frames", "music_seconds")
    FUNCTION = "build_brief"
    CATEGORY = CATEGORY_V2
    DESCRIPTION = (
        "Converts a single short or long movie idea into a strict JSON screenplay director prompt for ComfyUI's "
        "native local LLM (TextGenerateV2), plus aligned dimensions, H3 frame counts, and music duration."
    )

    def build_brief(
        self,
        movie_idea: str,
        format_preset: str,
        visual_style: str,
        story_structure: str,
        music_style: str,
        shot_frames: int,
        custom_style_notes: str = "",
    ):
        width, height, framing_desc = IDEA_FORMAT_PRESETS.get(
            format_preset, (768, 1344, "vertical 9:16 framing")
        )
        style_lock = IDEA_STYLE_LOCKS.get(visual_style, IDEA_STYLE_LOCKS["Cinematic Live-Action Comedy"])
        if str(custom_style_notes or "").strip():
            style_lock = f"{style_lock}, {str(custom_style_notes).strip()}"
        pacing = IDEA_PACING_GUIDES.get(story_structure, IDEA_PACING_GUIDES["Hook -> Build -> Chaos -> Funny Reveal"])
        music_hint = IDEA_MUSIC_HINTS.get(music_style, IDEA_MUSIC_HINTS["Playful Pizzicato & Upbeat Comedy"])

        snapped_frames = align_h3_frames(shot_frames)
        shot_sec = snapped_frames / 24.0
        music_seconds = round(max(12.0, min(60.0, 4.0 * shot_sec + 1.5)), 1)

        system_prompt = (
            "You are an award-winning short-film screenwriter, visual director, and sound designer. "
            "Expand the user's idea into a tight, hilarious/compelling 4-shot short film blueprint for local AI "
            "keyframe generation (MiniMax H3 Image), local video+dialogue+SFX generation (MiniMax H3 Video), "
            "and local music generation (MiniMax Music 3).\n\n"
            "STRICT OUTPUT RULES:\n"
            "1. Respond with ONE valid JSON object ONLY. No markdown fences, no commentary before or after the JSON.\n"
            "2. Keep ONE consistent main character, outfit, and location across all 4 shots via `character_lock`.\n"
            "3. Each shot is ~5 seconds. Write vivid visual motion, specific camera movement, short punchy spoken "
            "dialogue (under 14 words per shot so it finishes cleanly inside 5 seconds), and realistic diegetic SFX.\n"
            "4. Never put subtitles or on-screen text inside image/video prompts; put short overlay titles ONLY in "
            "`hook_caption` and `reveal_caption`.\n\n"
            "REQUIRED JSON SCHEMA:\n"
            "{\n"
            '  "title": "Short catchy movie title",\n'
            '  "expanded_story": "2-4 sentence expanded story summary with setup, escalation, and funny reveal",\n'
            '  "character_lock": "Exact visual description of the protagonist, face, hair, outfit, and kitchen/location",\n'
            '  "style_lock": "Consistent cinematography, lighting, lens, and color grade",\n'
            '  "music_caption": "MiniMax Music 3 style, tempo BPM, instruments, and comedic/cinematic mood",\n'
            '  "music_lyrics": "[Intro]\\n(instrumental cue)\\n[Build]\\n(escalating rhythm)\\n[Twist]\\n(comedic pause & reveal sting)",\n'
            '  "hook_caption": "3-6 WORD OPENING HOOK",\n'
            '  "reveal_caption": "3-6 WORD FUNNY REVEAL",\n'
            '  "shots": [\n'
            "    {\n"
            '      "beat": "Beat 1 - Opening Hook",\n'
            '      "frame_prompt": "Still keyframe description showing exact framing, pose, expression, props, setting",\n'
            '      "video_prompt": "Continuous 5-second motion, expressive acting, and camera movement starting from the keyframe",\n'
            '      "dialogue": "Short spoken line in natural voice (no outer quotes)",\n'
            '      "sfx": "Specific synchronized ambient & action sound effects",\n'
            '      "transition": "cut"\n'
            "    }\n"
            "  ]\n"
            "}\n"
            "Include EXACTLY 4 objects inside `shots`."
        )

        clean_idea = str(movie_idea or "").strip() or DEFAULT_STORY_IDEA
        user_prompt = (
            f"MOVIE IDEA:\n{clean_idea}\n\n"
            f"FORMAT: {format_preset} ({width}x{height}, {framing_desc}), 4 shots x {shot_sec:.1f}s (~{4*shot_sec:.0f}s total).\n"
            f"PACING STRUCTURE: {pacing}\n"
            f"VISUAL STYLE TARGET: {style_lock}\n"
            f"MUSIC DIRECTION TARGET: {music_hint}\n\n"
            "Return the complete JSON blueprint with exactly 4 shots now."
        )
        return (system_prompt, user_prompt, int(width), int(height), int(snapped_frames), float(music_seconds))


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Resiliently extract a JSON dict from local-LLM text (handles <think>, code fences, trailing commas)."""
    text = str(raw_text or "").strip()
    if not text:
        return None
    # Strip <think>...</think> reasoning blocks if present
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()
    # Strip markdown code fences
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()

    # Locate outermost balanced JSON object
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    in_str = False
    escape = False
    end = -1
    for idx in range(start, len(text)):
        ch = text[idx]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = idx + 1
                    break
    candidate = text[start:end] if end != -1 else text[start:]

    for attempt in (
        candidate,
        re.sub(r",\s*([}\]])", r"\1", candidate),
    ):
        try:
            parsed = json.loads(attempt)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue
    return None


def _framing_label(width: int, height: int) -> str:
    if height > width:
        return "Vertical 9:16"
    if width > height:
        return "Widescreen 16:9"
    return "Square 1:1"


def _build_fallback_screenplay(idea: str, framing: str) -> dict[str, Any]:
    """Fallback 4-beat screenplay used when the LLM output is empty or not JSON."""
    clean_idea = str(idea or "").strip() or DEFAULT_STORY_IDEA
    lower = clean_idea.lower()
    if "egg" in lower and ("cook" in lower or "chef" in lower):
        return {
            "title": "Chef's Masterpiece: Simple Eggs",
            "expanded_story": (
                "An overly dramatic home chef swears he can cook the world's most flawless omelette in seconds. "
                "He flips the pan with Michelin-star swagger, triggers hilarious kitchen chaos as eggs and shells fly everywhere, "
                "and proudly unveils his 'finished' gourmet plate—only to lift the silver cloche and reveal a single sad cereal bowl "
                "(or microwave-ordered takeout egg sandwich) while a chicken stares at him from the counter."
            ),
            "character_lock": (
                "expressive 32-year-old enthusiastic home cook with messy dark hair, crisp white double-breasted chef coat "
                "with rolled sleeves, striped kitchen apron, warm sunlit modern home kitchen with tiled backsplash and copper skillet"
            ),
            "style_lock": IDEA_STYLE_LOCKS["Cinematic Live-Action Comedy"],
            "music_caption": IDEA_MUSIC_HINTS["Playful Pizzicato & Upbeat Comedy"],
            "music_lyrics": "[Intro]\n(playful pizzicato sneak-in)\n[Build]\n(fast mischievous woodwinds and snappy snare)\n[Chaos]\n(frantic upbeat comedy percussion)\n[Outro]\n(sudden record-stop pause and goofy brass punchline sting)",
            "hook_caption": "HOW HARD ARE EGGS?!",
            "reveal_caption": "5-STAR MASTERPIECE...",
            "shots": [
                {
                    "beat": "Beat 1 - Opening Hook",
                    "frame_prompt": f"{framing} close-up of the confident cook holding a fresh brown egg dramatically toward the camera with a smug eyebrow raise, warm kitchen stove behind him, crisp culinary lighting.",
                    "video_prompt": "Quick dramatic dolly-in as the cook spins an egg between his fingers like a magician, winks smugly at the lens, and taps the egg boldly against a gleaming black frying pan.",
                    "dialogue": "People overthink eggs. Watch a master make perfection in ten seconds.",
                    "sfx": "crisp egg tap, dramatic whoosh, gentle stove igniter click",
                    "transition": "cut",
                },
                {
                    "beat": "Beat 2 - Confident Build",
                    "frame_prompt": f"{framing} medium shot of the cook leaning over the sizzling stove with exaggerated Michelin-chef focus, high-tossing a pinch of salt from way above the smoking skillet.",
                    "video_prompt": "Handheld dynamic tracking shot as he dramatically cracks two eggs one-handed with theatrical flair while butter sizzles wildly and a tiny puff of smoke rises from the hot pan.",
                    "dialogue": "Wrist flick, golden butter, zero hesitation—pure culinary poetry!",
                    "sfx": "loud butter sizzle, sharp double eggshell crack, upbeat whisk clink",
                    "transition": "cut",
                },
                {
                    "beat": "Beat 3 - Kitchen Chaos",
                    "frame_prompt": f"{framing} comedic action medium-wide shot of the cook wide-eyed in panic ducking under a wildly flipped frying pan as yellow egg splatter, eggshell pieces, and white smoke billow across the kitchen.",
                    "video_prompt": "Fast energetic handheld camera shakes as the cook attempts an ambitious pan flip, launches scrambled egg straight toward the ceiling, flinches comically as a shell lands right on his nose, and frantically waves a dish towel at the smoke.",
                    "dialogue": "Whoa—wait, abort! Why is it on the ceiling?!",
                    "sfx": "loud pan clang, comedic splat on ceiling, frantic sizzling, gasping yelp",
                    "transition": "crossfade",
                },
                {
                    "beat": "Beat 4 - Funny Reveal",
                    "frame_prompt": f"{framing} deadpan medium shot of the soot-smudged cook proudly presenting a fancy porcelain plate topped with a shiny silver restaurant cloche on the messy counter, big proud grin.",
                    "video_prompt": "Smooth slow push-in as the cook clears his throat, dramatically lifts the shiny silver cloche with a flourish to reveal a tiny raw egg sitting inside a store-bought fast-food wrapper next to a single sad parsley leaf, then stares proudly into the camera.",
                    "dialogue": "Behold... breakfast is served. Five stars, no notes.",
                    "sfx": "metallic cloche ding, sudden comedic silence, tiny deadpan garnish plop",
                    "transition": "cut",
                },
            ],
        }

    return {
        "title": "One-Idea Short Film",
        "expanded_story": f"A punchy 4-beat {framing} short film expanding the concept: {clean_idea}",
        "character_lock": "charismatic expressive protagonist with consistent wardrobe, hair, and vivid cinematic setting",
        "style_lock": IDEA_STYLE_LOCKS["Cinematic Live-Action Comedy"],
        "music_caption": IDEA_MUSIC_HINTS["Playful Pizzicato & Upbeat Comedy"],
        "music_lyrics": "[Intro]\n(energetic rhythmic hook)\n[Build]\n(rising melodic bounce)\n[Climax]\n(fast punchy percussion)\n[Outro]\n(snappy comedic payoff sting)",
        "hook_caption": "WAIT FOR THE END...",
        "reveal_caption": "DID NOT SEE THAT COMING",
        "shots": [
            {
                "beat": "Beat 1 - Opening Hook",
                "frame_prompt": f"{framing} dramatic establishing close-up introducing the main character and hook of: {clean_idea}",
                "video_prompt": f"Confident push-in camera capturing the opening hook moment of {clean_idea}, lively facial expression and clear physical action.",
                "dialogue": "Trust me, this is going to be effortless.",
                "sfx": "crisp room ambience and natural prop sound",
                "transition": "cut",
            },
            {
                "beat": "Beat 2 - Escalating Build",
                "frame_prompt": f"{framing} medium shot showing the protagonist enthusiastically committing to the plan in: {clean_idea}",
                "video_prompt": f"Dynamic tracking shot as the protagonist ramps up the action with playful swagger during {clean_idea}.",
                "dialogue": "See? Total precision—nothing can go wrong.",
                "sfx": "energetic foley motion and escalating environment audio",
                "transition": "cut",
            },
            {
                "beat": "Beat 3 - Peak Chaos",
                "frame_prompt": f"{framing} high-energy wide action shot capturing the hilarious peak chaos of: {clean_idea}",
                "video_prompt": f"Lively handheld camera as things hilariously spiral out of control with expressive reactions in {clean_idea}.",
                "dialogue": "Okay, slight change of plans!",
                "sfx": "snappy physical comedy foley, sudden clatter, surprised gasp",
                "transition": "crossfade",
            },
            {
                "beat": "Beat 4 - Funny Reveal",
                "frame_prompt": f"{framing} deadpan payoff medium shot setting up the unexpected funny reveal ending for: {clean_idea}",
                "video_prompt": f"Slow comedic push-in revealing the hilarious twist ending of {clean_idea} with deadpan eye contact straight to the lens.",
                "dialogue": "Nailed it. Exactly how I planned.",
                "sfx": "comedic beat of silence followed by crisp punchline sound",
                "transition": "cut",
            },
        ],
    }


class GeekatplayScreenplayTimelineCompiler:
    """Parse local-LLM screenplay JSON into character-locked keyframe prompts, MiniMax H3 shot prompts, music cues, captions, and Timeline Editor JSON."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "llm_screenplay_text": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "",
                        "tooltip": "Connect TextGenerateV2.generated_text here. Leave empty to preview/run the built-in Cook & Eggs comedy blueprint.",
                    },
                ),
                "original_idea": ("STRING", {"multiline": True, "default": DEFAULT_STORY_IDEA}),
                "width": ("INT", {"default": 768, "min": 256, "max": 2048, "step": 32}),
                "height": ("INT", {"default": 1344, "min": 256, "max": 2048, "step": 32}),
                "shot_frames": ("INT", {"default": 124, "min": 56, "max": 243, "step": 17}),
                "fps": ("INT", {"default": 24, "min": 12, "max": 60, "step": 1}),
                "seed": ("INT", {"default": 2026, "min": 0, "max": 2**31 - 1, "step": 1}),
                "lock_character_picture1": (
                    "BOOLEAN",
                    {
                        "default": True,
                        "tooltip": "Prepends <Picture 1> character/wardrobe/kitchen lock to Keyframes 2, 3, and 4 so MiniMax H3 Image preserves the exact same actor across every beat.",
                    },
                ),
            }
        }

    RETURN_TYPES = (
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
    )
    RETURN_NAMES = (
        "screenplay_markdown",
        "frame_prompt_1",
        "frame_prompt_2",
        "frame_prompt_3",
        "frame_prompt_4",
        "video_prompt_1",
        "video_prompt_2",
        "video_prompt_3",
        "video_prompt_4",
        "music_caption",
        "music_lyrics",
        "hook_caption",
        "reveal_caption",
        "timeline_project_json",
    )
    FUNCTION = "compile_screenplay"
    CATEGORY = CATEGORY_V2
    DESCRIPTION = (
        "Compiles local-LLM screenplay JSON into 4 character-consistent keyframe prompts, 4 MiniMax H3 video+dialogue+SFX "
        "shot prompts, MiniMax Music 3 cues, Hook/Reveal captions, and a GAPVideoTimelineEditor project JSON."
    )

    def compile_screenplay(
        self,
        llm_screenplay_text: str,
        original_idea: str,
        width: int,
        height: int,
        shot_frames: int,
        fps: int,
        seed: int,
        lock_character_picture1: bool,
    ):
        fallback = _build_fallback_screenplay(original_idea, _framing_label(width, height))
        parsed = _extract_json_object(llm_screenplay_text)
        source_mode = "Local LLM JSON"
        if not parsed or not isinstance(parsed.get("shots"), list) or len(parsed.get("shots") or []) < 2:
            data = fallback
            source_mode = "Resilient Director Fallback (LLM output was empty or non-JSON)"
        else:
            data = parsed

        title = str(data.get("title") or fallback["title"]).strip()
        expanded_story = str(data.get("expanded_story") or fallback["expanded_story"]).strip()
        character_lock = str(data.get("character_lock") or fallback["character_lock"]).strip()
        style_lock = str(data.get("style_lock") or fallback["style_lock"]).strip()
        music_caption = str(data.get("music_caption") or fallback["music_caption"]).strip()
        music_lyrics = str(data.get("music_lyrics") or fallback["music_lyrics"]).strip()
        hook_caption = str(data.get("hook_caption") or fallback["hook_caption"]).strip()[:48]
        reveal_caption = str(data.get("reveal_caption") or fallback["reveal_caption"]).strip()[:48]

        raw_shots = list(data.get("shots") or [])
        while len(raw_shots) < 4:
            raw_shots.append(fallback["shots"][len(raw_shots)])
        shots = raw_shots[:4]

        frame_prompts: list[str] = []
        video_prompts: list[str] = []
        timeline_shots: list[dict[str, Any]] = []
        timeline_transitions: list[dict[str, Any]] = []
        md_lines = [
            f"# {title}",
            f"*Compiler Source: {source_mode}*",
            "",
            "## Expanded Story",
            expanded_story,
            "",
            "## Character & World Lock",
            character_lock,
            "",
            "## Music Direction (MiniMax Music 3)",
            f"- **Caption:** {music_caption}",
            f"- **Hook Overlay:** `{hook_caption}` | **Reveal Overlay:** `{reveal_caption}`",
            "",
            "## 4-Beat Screenplay & Shot List",
        ]

        snapped_frames = align_h3_frames(shot_frames)
        safe_w = round_multiple(width, 32)
        safe_h = round_multiple(height, 32)
        safe_fps = max(12, int(fps))

        for idx, raw_shot in enumerate(shots):
            shot = raw_shot if isinstance(raw_shot, dict) else fallback["shots"][idx]
            beat_name = str(shot.get("beat") or f"Beat {idx + 1}").strip()
            fp = str(shot.get("frame_prompt") or fallback["shots"][idx]["frame_prompt"]).strip()
            vp = str(shot.get("video_prompt") or fallback["shots"][idx]["video_prompt"]).strip()
            dlg = str(shot.get("dialogue") or "").strip().strip('"').strip("'")
            sfx = str(shot.get("sfx") or "").strip()
            trans = str(shot.get("transition") or ("crossfade" if idx == 2 else "cut")).strip().lower()
            if trans not in ("cut", "crossfade", "wipe_left", "wipe_right", "slide_left", "slide_right"):
                trans = "cut"

            if idx == 0 or not lock_character_picture1:
                full_frame_prompt = f"{fp} Character & setting: {character_lock}. Style: {style_lock}."
            else:
                full_frame_prompt = (
                    f"Keeping the exact same character, face, hair, clothing, lighting, and setting from <Picture 1>, "
                    f"{fp} Style: {style_lock}."
                )

            video_parts = [vp, f"Character continuity: {character_lock}."]
            if dlg:
                video_parts.append(f'Spoken dialogue in expressive natural voice: "{dlg}"')
            if sfx:
                video_parts.append(f"Synchronized stereo sound effects: {sfx}.")
            video_parts.append(f"Style: {style_lock}.")
            full_video_prompt = " ".join(video_parts)

            frame_prompts.append(full_frame_prompt)
            video_prompts.append(full_video_prompt)

            shot_id = f"shot_{idx + 1:02d}"
            timeline_shots.append(
                {
                    "id": shot_id,
                    "name": beat_name,
                    "enabled": True,
                    "mode": "t2v",
                    "editorial_frames": snapped_frames,
                    "prompt_original": full_video_prompt,
                    "negative_prompt": "",
                    "seed": int(seed) + idx * 101,
                    "references": [],
                }
            )
            if idx > 0:
                timeline_transitions.append(
                    {
                        "id": f"tr_{idx:02d}",
                        "from_shot": f"shot_{idx:02d}",
                        "to_shot": shot_id,
                        "treatment": trans,
                        "frames": 10 if trans != "cut" else 0,
                        "prompt": "",
                        "seed": None,
                    }
                )

            md_lines.extend(
                [
                    f"### {idx + 1}. {beat_name} ({snapped_frames / safe_fps:.1f}s)",
                    f"- **Keyframe:** {fp}",
                    f"- **Action & Camera:** {vp}",
                    f'- **Dialogue:** "{dlg}"' if dlg else "- **Dialogue:** *(visual comedy / none)*",
                    f"- **SFX:** {sfx or 'natural ambience'}",
                    "",
                ]
            )

        timeline_project = {
            "schema_version": 1,
            "project_id": f"idea_{_slugify(title, 'short')[:24]}_{int(seed) % 10000:04d}",
            "name": title,
            "revision": 1,
            "fps": {"numerator": safe_fps, "denominator": 1},
            "output": {"width": safe_w, "height": safe_h, "container": "mp4"},
            "model": {"profile_id": "minimax-h3", "profile_version": 1, "components": {}, "settings": {"steps": 8}},
            "seed": int(seed),
            "negative_prompt": "",
            "options": {
                "chain_end_frames": False,
                "enhance_before_generate": False,
                "include_music_in_segments": True,
                "transition_timing": "preserve",
                "generated_audio": "mix",
                "generated_audio_gain_db": 0.0,
            },
            "enhancer": {"text_encoder": "", "seed": 0},
            "assets": [],
            "shots": timeline_shots,
            "transitions": timeline_transitions,
            "music_tracks": [],
            "markers": [0, snapped_frames, snapped_frames * 2, snapped_frames * 3],
            "editor_state": {},
        }

        screenplay_markdown = "\n".join(md_lines)
        timeline_project_json = json.dumps(timeline_project, indent=2, ensure_ascii=False)
        return (
            screenplay_markdown,
            frame_prompts[0],
            frame_prompts[1],
            frame_prompts[2],
            frame_prompts[3],
            video_prompts[0],
            video_prompts[1],
            video_prompts[2],
            video_prompts[3],
            music_caption,
            music_lyrics,
            hook_caption,
            reveal_caption,
            timeline_project_json,
        )


V2_NODE_CLASS_MAPPINGS = {
    "GeekatplayH3AcceleratorConfig": GeekatplayH3AcceleratorConfig,
    "GeekatplayLowVRAMOptimizer": GeekatplayLowVRAMOptimizer,
    "GeekatplayLocalDirectorBridge": GeekatplayLocalDirectorBridge,
    "GeekatplayCatalogLauncher": GeekatplayCatalogLauncher,
    "GeekatplayResourceMonitor": GeekatplayResourceMonitor,
    "GeekatplayVideoCompareGrid": GeekatplayVideoCompareGrid,
    "GeekatplayIdeaToScreenplayBrief": GeekatplayIdeaToScreenplayBrief,
    "GeekatplayScreenplayTimelineCompiler": GeekatplayScreenplayTimelineCompiler,
}

V2_NODE_DISPLAY_NAME_MAPPINGS = {
    "GeekatplayH3AcceleratorConfig": "Geekatplay H3 Accelerator Config",
    "GeekatplayLowVRAMOptimizer": "Geekatplay Low-VRAM Optimizer (8GB)",
    "GeekatplayLocalDirectorBridge": "Geekatplay Local Director Bridge",
    "GeekatplayCatalogLauncher": "Geekatplay Workflow Catalog Launcher",
    "GeekatplayResourceMonitor": "Geekatplay Live Resource Monitor",
    "GeekatplayVideoCompareGrid": "Geekatplay Video Compare Grid",
    "GeekatplayIdeaToScreenplayBrief": "Geekatplay Idea -> Director Prompt",
    "GeekatplayScreenplayTimelineCompiler": "Geekatplay Screenplay -> Shots & Timeline",
}
