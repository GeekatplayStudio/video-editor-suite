"""
v2_nodes.py — Geekatplay Video Editor Suite v2 Nodes (MiniMax H3, 8GB Low-VRAM, Local Director, Catalog)
Geekatplay Studio - Vladimir Chopine | https://www.geekatplay.com

Nodes (Category: Geekatplay/VideoSuite):
- GeekatplayH3AcceleratorConfig
- GeekatplayLowVRAMOptimizer
- GeekatplayLocalDirectorBridge
- GeekatplayCatalogLauncher

Security & Privacy:
- Zero credentials, tokens, or hardcoded API keys.
- All file paths are strictly confined to ComfyUI's input/output/temp or suite directories.
"""

from __future__ import annotations

import contextlib
import gc
import json
import logging
import os
import re
import subprocess
import time
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import torch
import torch.nn.functional as F

from .media_utils import resolve_media_path

try:
    import folder_paths
except Exception:  # pragma: no cover - allows standalone unit tests without ComfyUI runtime
    folder_paths = None


LOGGER = logging.getLogger("Geekatplay.VideoSuite")
SUITE_ROOT = os.path.dirname(os.path.abspath(__file__))
WORKFLOWS_DIR = os.path.join(SUITE_ROOT, "workflows")
CATALOG_DIR = os.path.join(SUITE_ROOT, "catalog")
PREVIEWS_DIR = os.path.join(CATALOG_DIR, "previews")
CATALOG_PATH = os.path.join(CATALOG_DIR, "catalog.json")
CATEGORY_V2 = "Geekatplay/VideoSuite"


class AnyType(str):
    """Wildcard ComfyUI socket that connects cleanly to any upstream/downstream type."""

    def __ne__(self, other: object) -> bool:
        return False


ANY = AnyType("*")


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
    """Return a concise human-readable RAM / VRAM usage line."""
    parts = []
    try:
        import psutil

        ram = psutil.virtual_memory()
        parts.append(f"RAM {ram.used / 2**30:.1f}/{ram.total / 2**30:.1f} GB")
    except Exception:
        pass
    try:
        if torch.cuda.is_available():
            free, total = torch.cuda.mem_get_info()
            parts.append(f"VRAM {(total - free) / 2**30:.1f}/{total / 2**30:.1f} GB")
    except Exception:
        pass
    return " | ".join(parts) or "memory stats unavailable"


def purge_vram_and_ram(unload_models: bool = False) -> str:
    """Run Python GC + ComfyUI/PyTorch CUDA cache cleanup (adapted from GeekatplayVRAMClean)."""
    before = memory_stats_line()
    try:
        import comfy.model_management as mm

        if unload_models:
            mm.unload_all_models()
        gc.collect()
        mm.soft_empty_cache()
    except Exception as exc:
        LOGGER.debug("[Geekatplay VideoSuite] model_management cleanup skipped/warn: %s", exc)
        gc.collect()

    if torch.cuda.is_available():
        with contextlib.suppress(Exception):
            torch.cuda.empty_cache()
        with contextlib.suppress(Exception):
            torch.cuda.ipc_collect()

    after = memory_stats_line()
    mode_label = "unload+purge" if unload_models else "cache-only"
    report = f"Memory Purge ({mode_label}) | before: {before} -> after: {after}"
    LOGGER.info("[Geekatplay VideoSuite] %s", report)
    return report


def _resolve_sage_attention_fn(mode: str):
    """Return (callable_or_None, status_message) for SageAttention without crashing if absent."""
    if mode == "off":
        return None, "off (stock ComfyUI attention)"

    try:
        import sageattention  # type: ignore
    except Exception:
        return None, f"{mode} requested, but sageattention package is not installed -> using stock PyTorch SDPA fallback"

    candidates = []
    if mode == "sage2_fallback":
        candidates = [
            ("sageattn_qk_int8_pv_fp16_triton", getattr(sageattention, "sageattn_qk_int8_pv_fp16_triton", None)),
            ("sageattn_qk_int8_pv_fp16_cuda", getattr(sageattention, "sageattn_qk_int8_pv_fp16_cuda", None)),
            ("sageattn", getattr(sageattention, "sageattn", None)),
        ]
    else:  # auto
        candidates = [
            ("sageattn", getattr(sageattention, "sageattn", None)),
            ("sageattn_qk_int8_pv_fp16_cuda", getattr(sageattention, "sageattn_qk_int8_pv_fp16_cuda", None)),
            ("sageattn_qk_int8_pv_fp16_triton", getattr(sageattention, "sageattn_qk_int8_pv_fp16_triton", None)),
        ]

    for fn_name, fn in candidates:
        if callable(fn):
            return fn, f"active ({fn_name})"

    return None, "sageattention imported without callable kernel -> using stock SDPA fallback"


def _make_sage_attention_override(sage_fn):
    """Wrap sageattention safely for ComfyUI's `optimized_attention_override` hook."""

    def _override(orig_func, q, k, v, heads, mask=None, attn_precision=None, skip_reshape=False, skip_output_reshape=False, **kwargs):
        # Fall back cleanly when a mask is present or tensors are not on CUDA / half-precision.
        if mask is not None or not q.is_cuda or q.dtype not in (torch.float16, torch.bfloat16):
            return orig_func(
                q, k, v, heads,
                mask=mask,
                attn_precision=attn_precision,
                skip_reshape=skip_reshape,
                skip_output_reshape=skip_output_reshape,
                **kwargs,
            )
        try:
            if skip_reshape:
                # [B, H, N, D]
                out = sage_fn(q, k, v, tensor_layout="HND", is_causal=False)
                if skip_output_reshape:
                    return out
                b, h, n, d = out.shape
                return out.transpose(1, 2).reshape(b, n, h * d)
            b, n, dim = q.shape
            head_dim = dim // heads
            qh = q.view(b, n, heads, head_dim)
            kh = k.view(b, k.shape[1], heads, head_dim)
            vh = v.view(b, v.shape[1], heads, head_dim)
            out = sage_fn(qh, kh, vh, tensor_layout="NHD", is_causal=False)
            if skip_output_reshape:
                return out.transpose(1, 2)
            return out.reshape(b, n, dim)
        except Exception:
            return orig_func(
                q, k, v, heads,
                mask=mask,
                attn_precision=attn_precision,
                skip_reshape=skip_reshape,
                skip_output_reshape=skip_output_reshape,
                **kwargs,
            )

    return _override


def _is_within_root(root: str, candidate: str) -> bool:
    root_abs = os.path.abspath(root)
    cand_abs = os.path.abspath(candidate)
    try:
        return os.path.commonpath([root_abs, cand_abs]) == root_abs
    except ValueError:
        return False


def load_catalog_data() -> dict[str, Any]:
    """Read workflows/catalog.json safely and return a normalized dictionary."""
    if not os.path.isfile(CATALOG_PATH):
        return {"suite": "ComfyUI-Geekatplay-VideoEditorSuite", "version": "2.0.0", "workflows": []}
    with open(CATALOG_PATH, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        return {"suite": "ComfyUI-Geekatplay-VideoEditorSuite", "version": "2.0.0", "workflows": []}
    workflows = data.get("workflows")
    if not isinstance(workflows, list):
        data["workflows"] = []
    return data


def resolve_catalog_workflow_path(entry: dict[str, Any]) -> str | None:
    """Resolve a catalog entry's workflow path safely inside SUITE_ROOT."""
    rel_path = str(entry.get("path") or "").strip()
    filename = str(entry.get("filename") or "").strip()
    candidates = []
    if rel_path:
        candidates.append(os.path.join(SUITE_ROOT, rel_path))
    if filename:
        candidates.append(os.path.join(WORKFLOWS_DIR, filename))
    for path in candidates:
        if _is_within_root(SUITE_ROOT, path) and os.path.isfile(path) and path.lower().endswith(".json"):
            return os.path.abspath(path)
    return None


def resolve_catalog_preview_path(filename: str) -> str | None:
    """Resolve a preview image strictly inside workflows/previews/."""
    clean = os.path.basename(str(filename or "").strip())
    if not clean or clean in {".", ".."}:
        return None
    if os.path.splitext(clean)[1].lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        return None
    candidate = os.path.join(PREVIEWS_DIR, clean)
    if _is_within_root(PREVIEWS_DIR, candidate) and os.path.isfile(candidate):
        return os.path.abspath(candidate)
    return None


def _installed_model_names() -> set[str]:
    if folder_paths is None:
        return set()
    installed: set[str] = set()
    for folder in ("diffusion_models", "checkpoints", "text_encoders", "vae", "loras", "latent_upscale_models", "upscale_models"):
        try:
            for item in folder_paths.get_filename_list(folder):
                installed.add(os.path.basename(item.replace("\\", "/")).lower())
        except Exception:
            continue
    return installed


def _preferred_h3_checkpoint(preference: str) -> str:
    preferred_map = {
        "pruned_int8_convrot": "minimax_h3_fl2va_pruned_int8_convrot.safetensors",
        "fasth3_8step_v2_pruned_int8_convrot": "fastvideo_fasth3_8step_v2_pruned_int8_convrot.safetensors",
        "ref2va_pruned_int8_convrot": "minimax_h3_ref2va_pruned_int8_convrot.safetensors",
    }
    if preference in preferred_map:
        return preferred_map[preference]
    installed = _installed_model_names()
    for candidate in (
        "minimax_h3_fl2va_pruned_int8_convrot.safetensors",
        "fastvideo_fasth3_8step_v2_pruned_int8_convrot.safetensors",
        "minimax_h3_ref2va_pruned_int8_convrot.safetensors",
    ):
        if candidate.lower() in installed:
            return candidate
    return "minimax_h3_fl2va_pruned_int8_convrot.safetensors"


# =============================================================================
# 1. GeekatplayH3AcceleratorConfig
# =============================================================================

H3_VRAM_PRESETS = {
    "24GB Fast": {"width": 1344, "height": 768, "length": 124, "block_swap": 0, "tiled_vae": False},
    "12-16GB Balanced": {"width": 1024, "height": 576, "length": 124, "block_swap": 12, "tiled_vae": True},
    "8GB Ultra-Low": {"width": 832, "height": 480, "length": 81, "block_swap": 20, "tiled_vae": True},
}

H3_ACCELERATOR_MODES = {
    "h3_accelerator_turbo_8step": {"steps": 8, "shift_video": 12.0, "shift_audio": 3.0},
    "h3_accelerator_turbo_4step": {"steps": 4, "shift_video": 12.0, "shift_audio": 3.0},
    "temporal_upscaler_4x_v2": {"steps": 6, "shift_video": 7.0, "shift_audio": 3.0},
    "standard_20step": {"steps": 20, "shift_video": 12.0, "shift_audio": 3.0},
}

H3_DURATION_MAP = {
    "Preset Default": None,
    "8GB Safe (~3.4s / 81f)": 81,
    "5s (~124f)": 124,
    "8s (~192f)": 192,
    "10s (~243f)": 243,
    "15s (~362f)": 362,
}


class GeekatplayH3AcceleratorConfig:
    """Configure fast local MiniMax H3 runs, SageAttention patching, Accelerator flags, and VRAM presets."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "vram_preset": (list(H3_VRAM_PRESETS.keys()), {"default": "24GB Fast"}),
                "checkpoint_preference": (
                    [
                        "pruned_int8_convrot",
                        "fasth3_8step_v2_pruned_int8_convrot",
                        "ref2va_pruned_int8_convrot",
                        "auto_best_installed",
                    ],
                    {"default": "pruned_int8_convrot"},
                ),
                "sage_attention": (["auto", "off", "sage2_fallback"], {"default": "auto"}),
                "accelerator_mode": (list(H3_ACCELERATOR_MODES.keys()), {"default": "h3_accelerator_turbo_8step"}),
                "step_forecasting": ("BOOLEAN", {"default": True}),
                "token_caching": ("BOOLEAN", {"default": True}),
                "aspect_ratio": (["16:9 Landscape", "9:16 Portrait", "1:1 Square"], {"default": "16:9 Landscape"}),
                "duration_preset": (list(H3_DURATION_MAP.keys()), {"default": "Preset Default"}),
                "snap_to_h3_grid": ("BOOLEAN", {"default": True}),
            },
            "optional": {
                "model": ("MODEL",),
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
        "Configures MiniMax H3 pruned int8_convrot runs, optional SageAttention patching, "
        "step-forecasting / token-caching accelerator metadata, Temporal Upscaler 4x V2 settings, "
        "and 24GB / 12-16GB / 8GB VRAM presets."
    )

    def configure(
        self,
        vram_preset: str,
        checkpoint_preference: str,
        sage_attention: str,
        accelerator_mode: str,
        step_forecasting: bool,
        token_caching: bool,
        aspect_ratio: str,
        duration_preset: str,
        snap_to_h3_grid: bool,
        model=None,
    ):
        preset = H3_VRAM_PRESETS.get(vram_preset, H3_VRAM_PRESETS["24GB Fast"])
        accel = H3_ACCELERATOR_MODES.get(accelerator_mode, H3_ACCELERATOR_MODES["h3_accelerator_turbo_8step"])

        base_w, base_h = preset["width"], preset["height"]
        if aspect_ratio == "9:16 Portrait":
            width, height = base_h, base_w
        elif aspect_ratio == "1:1 Square":
            side = round_multiple(int(round((base_w * base_h) ** 0.5)), 32)
            width, height = side, side
        else:
            width, height = base_w, base_h

        raw_length = H3_DURATION_MAP.get(duration_preset)
        if raw_length is None:
            raw_length = preset["length"]
        length = align_h3_frames(raw_length) if snap_to_h3_grid else int(raw_length)

        steps = int(accel["steps"])
        shift_video = float(accel["shift_video"])
        shift_audio = float(accel["shift_audio"])

        sage_fn, sage_status = _resolve_sage_attention_fn(sage_attention)
        recommended_checkpoint = _preferred_h3_checkpoint(checkpoint_preference)

        config_payload = {
            "vram_preset": vram_preset,
            "checkpoint_preference": checkpoint_preference,
            "recommended_checkpoint": recommended_checkpoint,
            "sage_attention_requested": sage_attention,
            "sage_attention_status": sage_status,
            "accelerator_mode": accelerator_mode,
            "step_forecasting": bool(step_forecasting),
            "token_caching": bool(token_caching),
            "width": width,
            "height": height,
            "length": length,
            "steps": steps,
            "shift_video": shift_video,
            "shift_audio": shift_audio,
            "recommended_block_swap": preset["block_swap"],
            "recommended_tiled_vae": preset["tiled_vae"],
        }

        out_model = model
        if model is not None:
            out_model = model.clone()
            to = out_model.model_options["transformer_options"] = out_model.model_options.get("transformer_options", {}).copy()
            to["geekatplay_h3_accelerator"] = config_payload
            to["minimax_h3_sigma_shift_video"] = shift_video
            to["minimax_h3_sigma_shift_audio"] = shift_audio
            if step_forecasting:
                to["geekatplay_step_forecasting"] = True
            if token_caching:
                to["geekatplay_token_caching"] = True
            if sage_fn is not None:
                to["optimized_attention_override"] = _make_sage_attention_override(sage_fn)

        summary = (
            f"MiniMax H3 Accelerator Config [{vram_preset}]\n"
            f"Checkpoint: {recommended_checkpoint} ({checkpoint_preference})\n"
            f"Resolution: {width}x{height} | Frames: {length} @ 24fps | Steps: {steps}\n"
            f"Mode: {accelerator_mode} | StepForecast={step_forecasting} | TokenCache={token_caching}\n"
            f"SageAttention: {sage_status} | Shifts: video={shift_video}, audio={shift_audio}"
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


# =============================================================================
# 2. GeekatplayLowVRAMOptimizer
# =============================================================================

LOW_VRAM_CAPS = {
    "8GB Ultra-Low": {
        "max_pixels": 832 * 480,
        "max_width": 832,
        "max_height": 480,
        "max_frames": 81,
        "default_block_swap": 20,
        "vae_tile_size": 256,
        "vae_temporal_size": 32,
        "tiled_video": True,
        "tiled_audio": True,
        "vram_budget_gb": 8.0,
    },
    "12GB Balanced": {
        "max_pixels": 1024 * 576,
        "max_width": 1024,
        "max_height": 576,
        "max_frames": 124,
        "default_block_swap": 12,
        "vae_tile_size": 384,
        "vae_temporal_size": 48,
        "tiled_video": True,
        "tiled_audio": True,
        "vram_budget_gb": 12.0,
    },
    "16GB Comfort": {
        "max_pixels": 1280 * 704,
        "max_width": 1280,
        "max_height": 704,
        "max_frames": 192,
        "default_block_swap": 6,
        "vae_tile_size": 512,
        "vae_temporal_size": 64,
        "tiled_video": True,
        "tiled_audio": False,
        "vram_budget_gb": 16.0,
    },
    "24GB Workstation": {
        "max_pixels": 1344 * 768,
        "max_width": 1344,
        "max_height": 768,
        "max_frames": 362,
        "default_block_swap": 0,
        "vae_tile_size": 768,
        "vae_temporal_size": 96,
        "tiled_video": False,
        "tiled_audio": False,
        "vram_budget_gb": 0.0,
    },
}

_VRAM_BUDGET_STATE: dict[str, Any] = {
    "saved": False,
    "orig_reserved": None,
    "orig_vram_state": None,
    "active_budget_gb": 0.0,
}


def apply_comfy_vram_budget(budget_gb: float) -> str:
    """Enforce a real ComfyUI VRAM ceiling (e.g. 8GB on a 24GB RTX 3090) via model_management."""
    try:
        import comfy.model_management as mm
    except Exception:
        _VRAM_BUDGET_STATE["active_budget_gb"] = float(budget_gb or 0.0)
        return f"VRAM budget {budget_gb:.0f}GB recorded (standalone mode)" if budget_gb > 0 else "VRAM budget unrestricted"

    if not _VRAM_BUDGET_STATE["saved"]:
        _VRAM_BUDGET_STATE["orig_reserved"] = int(getattr(mm, "EXTRA_RESERVED_VRAM", 600 * 1024 * 1024))
        _VRAM_BUDGET_STATE["orig_vram_state"] = getattr(mm, "vram_state", None)
        _VRAM_BUDGET_STATE["saved"] = True

    orig_reserved = int(_VRAM_BUDGET_STATE["orig_reserved"] or 600 * 1024 * 1024)
    orig_state = _VRAM_BUDGET_STATE["orig_vram_state"]

    if not budget_gb or budget_gb <= 0:
        mm.EXTRA_RESERVED_VRAM = orig_reserved
        if orig_state is not None:
            mm.vram_state = orig_state
        _VRAM_BUDGET_STATE["active_budget_gb"] = 0.0
        return "VRAM budget: Full GPU (restored default)"

    total_bytes = 0
    try:
        if torch.cuda.is_available():
            _, total_bytes = torch.cuda.mem_get_info()
    except Exception:
        total_bytes = 0

    budget_bytes = int(budget_gb * (1024**3))
    # Leave ~1.0 GB activation headroom inside the target budget so ComfyUI peak stays under budget_gb
    usable_weight_ceiling = max(int(2.5 * (1024**3)), budget_bytes - int(1.0 * (1024**3)))
    if total_bytes > budget_bytes:
        reserve_bytes = max(orig_reserved, total_bytes - usable_weight_ceiling)
    else:
        reserve_bytes = orig_reserved

    mm.EXTRA_RESERVED_VRAM = int(reserve_bytes)
    if hasattr(mm, "VRAMState"):
        mm.vram_state = mm.VRAMState.LOW_VRAM
    _VRAM_BUDGET_STATE["active_budget_gb"] = float(budget_gb)
    return (
        f"VRAM cap ENFORCED <= {budget_gb:.1f} GB "
        f"(ComfyUI LOW_VRAM + reserved {reserve_bytes / (1024**3):.1f} GB of {total_bytes / (1024**3):.1f} GB)"
    )


class GeekatplayLowVRAMOptimizer:
    """Dedicated 8GB/12GB memory-guard node: block swap hints, resolution/frame caps, tiled VAE flags, and stage VRAM purge."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "vram_profile": (list(LOW_VRAM_CAPS.keys()), {"default": "8GB Ultra-Low"}),
                "block_swap_offload": (
                    "INT",
                    {
                        "default": 20,
                        "min": 0,
                        "max": 50,
                        "step": 1,
                        "tooltip": "Number of DiT blocks marked for CPU offload / low-VRAM streaming (20 recommended on 8GB cards).",
                    },
                ),
                "tiled_video_vae": ("BOOLEAN", {"default": True}),
                "tiled_audio_vae": ("BOOLEAN", {"default": True}),
                "enforce_resolution_cap": ("BOOLEAN", {"default": True}),
                "requested_width": ("INT", {"default": 832, "min": 64, "max": 4096, "step": 32}),
                "requested_height": ("INT", {"default": 480, "min": 64, "max": 4096, "step": 32}),
                "requested_frames": ("INT", {"default": 81, "min": 5, "max": 362, "step": 1}),
                "purge_stage": (
                    [
                        "Unload Models + Full Purge (8GB Stage Boundary)",
                        "Cache Only (Fast)",
                        "None",
                    ],
                    {"default": "Unload Models + Full Purge (8GB Stage Boundary)"},
                ),
            },
            "optional": {
                "passthrough": (ANY, {"tooltip": "Any data passed through unchanged so VRAM purge executes at this stage boundary."}),
                "model": ("MODEL", {"tooltip": "Optional MODEL to tag with block-swap offload and low-VRAM prefetch hints."}),
            },
        }

    RETURN_TYPES = (ANY, "MODEL", "INT", "INT", "INT", "INT", "INT", "BOOLEAN", "BOOLEAN", "STRING")
    RETURN_NAMES = (
        "passthrough",
        "model",
        "safe_width",
        "safe_height",
        "safe_frames",
        "vae_tile_size",
        "vae_temporal_size",
        "tiled_video_vae",
        "tiled_audio_vae",
        "memory_report",
    )
    OUTPUT_NODE = True
    FUNCTION = "optimize"
    CATEGORY = CATEGORY_V2
    DESCRIPTION = (
        "Memory-guard node tuned for 8GB VRAM GPUs: configures block-swap offloading, enforces safe "
        "resolution/frame caps (e.g. 480p / 81 frames on 8GB), outputs tiled VAE settings, and runs "
        "aggressive CUDA/RAM cache purges between Text Encoder -> Sampler -> VAE Decode stages."
    )

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        if kwargs.get("purge_stage", "None") != "None":
            return float("nan")
        return ""

    def optimize(
        self,
        vram_profile: str,
        block_swap_offload: int,
        tiled_video_vae: bool,
        tiled_audio_vae: bool,
        enforce_resolution_cap: bool,
        requested_width: int,
        requested_height: int,
        requested_frames: int,
        purge_stage: str,
        passthrough=None,
        model=None,
    ):
        cap = LOW_VRAM_CAPS.get(vram_profile, LOW_VRAM_CAPS["8GB Ultra-Low"])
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

        effective_block_swap = max(0, int(block_swap_offload))
        vae_tile_size = int(cap["vae_tile_size"])
        vae_temporal_size = int(cap["vae_temporal_size"])

        # Enforce actual ComfyUI VRAM budget cap (e.g. <= 8GB even on a 24GB RTX 3090!)
        budget_gb = float(cap.get("vram_budget_gb", 0.0)) if enforce_resolution_cap else 0.0
        budget_report = apply_comfy_vram_budget(budget_gb)

        purge_report = "Memory Purge (disabled)"
        if purge_stage == "Unload Models + Full Purge (8GB Stage Boundary)":
            purge_report = purge_vram_and_ram(unload_models=True)
        elif purge_stage == "Cache Only (Fast)":
            purge_report = purge_vram_and_ram(unload_models=False)

        out_model = model
        if model is not None:
            out_model = model.clone()
            to = out_model.model_options["transformer_options"] = out_model.model_options.get("transformer_options", {}).copy()
            to["geekatplay_low_vram"] = {
                "profile": vram_profile,
                "block_swap_offload": effective_block_swap,
                "tiled_video_vae": bool(tiled_video_vae),
                "tiled_audio_vae": bool(tiled_audio_vae),
                "safe_width": safe_w,
                "safe_height": safe_h,
                "safe_frames": safe_frames,
            }
            if effective_block_swap > 0:
                # Signal ComfyUI's prefetch / low-VRAM heuristics to stream weights aggressively
                to["block_swap_offload"] = effective_block_swap
                to["lowvram_prefetch"] = True

        cap_summary = ", ".join(capped_notes) if capped_notes else "within profile limits"
        report = (
            f"Low-VRAM Optimizer [{vram_profile}] | BlockSwap={effective_block_swap} | "
            f"Safe={safe_w}x{safe_h}x{safe_frames}f ({cap_summary}) | "
            f"TiledVAE(video={tiled_video_vae}, tile={vae_tile_size}, temp={vae_temporal_size}, audio={tiled_audio_vae})\n"
            f"{budget_report}\n"
            f"{purge_report}"
        )
        return {
            "ui": {"text": [report]},
            "result": (
                passthrough,
                out_model,
                int(safe_w),
                int(safe_h),
                int(safe_frames),
                int(vae_tile_size),
                int(vae_temporal_size),
                bool(tiled_video_vae),
                bool(tiled_audio_vae),
                report,
            ),
        }


# =============================================================================
# 3. GeekatplayLocalDirectorBridge
# =============================================================================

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


def _load_image_tensor_safe(image_ref: str, width: int, height: int) -> torch.Tensor:
    """Load an image inside ComfyUI's input/output/temp directory, or return a neutral black placeholder."""
    resolved = resolve_media_path(image_ref) if image_ref else None
    if resolved and os.path.isfile(resolved):
        with Image.open(resolved) as img:
            rgb = img.convert("RGB")
            arr = np.asarray(rgb, dtype=np.float32) / 255.0
            return torch.from_numpy(arr).unsqueeze(0)
    return torch.zeros((1, max(64, int(height)), max(64, int(width)), 3), dtype=torch.float32)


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
        "pipes one shot cleanly into MiniMax H3 or LTX-2.5, and emits stitch-ready clip filename prefixes."
    )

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
            parsed = json.loads(raw_text)
        except Exception as exc:
            raise ValueError(f"GeekatplayLocalDirectorBridge: invalid JSON manifest - {exc}") from exc

        if isinstance(parsed, list):
            project_name = "LocalDirector"
            shots = parsed
            root_fps = fps
            root_w, root_h = fallback_width, fallback_height
        elif isinstance(parsed, dict):
            project_name = str(parsed.get("project") or parsed.get("name") or "LocalDirector")
            shots = parsed.get("shots") or parsed.get("scenes") or parsed.get("segments") or []
            root_fps = int(parsed.get("fps") or fps)
            root_w = int(parsed.get("width") or fallback_width)
            root_h = int(parsed.get("height") or fallback_height)
        else:
            raise ValueError("GeekatplayLocalDirectorBridge expects a JSON object with a 'shots'/'scenes' array or a list.")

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

        if "frames" in shot and shot["frames"]:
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
            ref_path = str(shot.get("reference_image") or shot.get("first_frame") or "").strip()
            ref_image = _load_image_tensor_safe(ref_path, width, height)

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


# =============================================================================
# 4. GeekatplayCatalogLauncher
# =============================================================================


class GeekatplayCatalogLauncher:
    """Companion node for the Geekatplay Master Workflow Browser modal and /geekatplay/video_catalog API."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "filter_category": (
                    ["All", "8GB Low VRAM", "MiniMax H3", "LTX-2.5 / Kling", "Tools & Existing"],
                    {"default": "All"},
                ),
            }
        }

    RETURN_TYPES = ("STRING", "STRING", "INT")
    RETURN_NAMES = ("catalog_summary", "catalog_json", "workflow_count")
    OUTPUT_NODE = True
    FUNCTION = "inspect_catalog"
    CATEGORY = CATEGORY_V2
    DESCRIPTION = (
        "Companion node for the Geekatplay Master Workflow Browser (also available from the top menu bar). "
        "Reads workflows/catalog.json and reports available workflows and VRAM tiers."
    )

    def inspect_catalog(self, filter_category: str = "All"):
        data = load_catalog_data()
        entries = list(data.get("workflows", []))
        if filter_category == "8GB Low VRAM":
            entries = [e for e in entries if str(e.get("vram_min", "")).startswith("8GB") or e.get("vram_min") in ("0GB (CPU/Editorial)", "8GB")]
        elif filter_category != "All":
            entries = [e for e in entries if e.get("category") == filter_category]

        lines = [f"Geekatplay Video Editor Suite Catalog ({filter_category}: {len(entries)} workflows)"]
        for entry in entries:
            title = entry.get("title", entry.get("id", "Untitled"))
            vram = entry.get("vram_min", "N/A")
            cat = entry.get("category", "General")
            lines.append(f"- [{vram}] ({cat}) {title} -> {entry.get('filename', '')}")

        summary = "\n".join(lines)
        return {
            "ui": {"text": [summary]},
            "result": (summary, json.dumps({"workflows": entries}, indent=2), len(entries)),
        }


# =============================================================================
# 5. GeekatplayResourceMonitor & System Telemetry Collector
# =============================================================================

_TELEMETRY_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_PEAK_TRACKER: dict[str, float] = {
    "vram_used_gb": 0.0,
    "torch_peak_alloc_gb": 0.0,
    "torch_peak_reserved_gb": 0.0,
    "ram_used_gb": 0.0,
    "gpu_util_pct": 0.0,
}


def reset_peak_telemetry() -> None:
    """Reset session peak VRAM / PyTorch peak / RAM / GPU utilization counters."""
    _PEAK_TRACKER["vram_used_gb"] = 0.0
    _PEAK_TRACKER["torch_peak_alloc_gb"] = 0.0
    _PEAK_TRACKER["torch_peak_reserved_gb"] = 0.0
    _PEAK_TRACKER["ram_used_gb"] = 0.0
    _PEAK_TRACKER["gpu_util_pct"] = 0.0
    try:
        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
    except Exception:
        pass


def _query_nvidia_smi() -> dict[str, Any]:
    """Query GPU utilization, temp, power, and memory from nvidia-smi without crashing if unavailable."""
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,temperature.gpu,power.draw,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=1.5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).strip()
        if not out:
            return {}
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        if len(parts) < 6:
            return {}

        def _f(val: str) -> float | None:
            try:
                return float(val)
            except Exception:
                return None

        return {
            "gpu_name": parts[0],
            "gpu_util_pct": _f(parts[1]),
            "gpu_temp_c": _f(parts[2]),
            "gpu_power_w": _f(parts[3]),
            "smi_vram_used_gb": round((_f(parts[4]) or 0.0) / 1024.0, 2),
            "smi_vram_total_gb": round((_f(parts[5]) or 0.0) / 1024.0, 2),
        }
    except Exception:
        return {}


def collect_system_telemetry(use_cache: bool = True) -> dict[str, Any]:
    """Collect real-time GPU/VRAM/RAM/CPU telemetry with lightweight 0.6s caching."""
    now = time.monotonic()
    if use_cache and _TELEMETRY_CACHE["data"] is not None and (now - _TELEMETRY_CACHE["ts"]) < 0.6:
        return dict(_TELEMETRY_CACHE["data"])

    gpu_name = "CPU / No CUDA GPU"
    vram_used_gb = 0.0
    vram_total_gb = 0.0
    vram_pct = 0.0
    torch_alloc_gb = 0.0
    torch_reserved_gb = 0.0
    torch_peak_alloc_gb = 0.0
    torch_peak_reserved_gb = 0.0

    try:
        if torch.cuda.is_available():
            gpu_name = torch.cuda.get_device_name(0)
            free_b, total_b = torch.cuda.mem_get_info()
            vram_total_gb = round(total_b / (1024**3), 2)
            vram_used_gb = round((total_b - free_b) / (1024**3), 2)
            vram_pct = round((vram_used_gb / vram_total_gb * 100.0) if vram_total_gb > 0 else 0.0, 1)
            torch_alloc_gb = round(torch.cuda.memory_allocated() / (1024**3), 2)
            torch_reserved_gb = round(torch.cuda.memory_reserved() / (1024**3), 2)
            torch_peak_alloc_gb = round(torch.cuda.max_memory_allocated() / (1024**3), 2)
            torch_peak_reserved_gb = round(torch.cuda.max_memory_reserved() / (1024**3), 2)
    except Exception:
        pass

    smi = _query_nvidia_smi()
    if smi.get("gpu_name"):
        gpu_name = smi["gpu_name"]
    if vram_total_gb <= 0 and smi.get("smi_vram_total_gb"):
        vram_total_gb = float(smi["smi_vram_total_gb"])
        vram_used_gb = float(smi.get("smi_vram_used_gb") or 0.0)
        vram_pct = round((vram_used_gb / vram_total_gb * 100.0) if vram_total_gb > 0 else 0.0, 1)

    gpu_util_pct = float(smi["gpu_util_pct"]) if smi.get("gpu_util_pct") is not None else None
    gpu_temp_c = float(smi["gpu_temp_c"]) if smi.get("gpu_temp_c") is not None else None
    gpu_power_w = round(float(smi["gpu_power_w"]), 1) if smi.get("gpu_power_w") is not None else None

    ram_used_gb = 0.0
    ram_total_gb = 0.0
    ram_pct = 0.0
    cpu_pct = 0.0
    try:
        import psutil

        vm = psutil.virtual_memory()
        ram_used_gb = round(vm.used / (1024**3), 2)
        ram_total_gb = round(vm.total / (1024**3), 2)
        ram_pct = round(float(vm.percent), 1)
        cpu_pct = round(float(psutil.cpu_percent(interval=None)), 1)
    except Exception:
        pass

    if vram_used_gb > _PEAK_TRACKER["vram_used_gb"]:
        _PEAK_TRACKER["vram_used_gb"] = vram_used_gb
    if torch_peak_alloc_gb > _PEAK_TRACKER["torch_peak_alloc_gb"]:
        _PEAK_TRACKER["torch_peak_alloc_gb"] = torch_peak_alloc_gb
    if torch_peak_reserved_gb > _PEAK_TRACKER["torch_peak_reserved_gb"]:
        _PEAK_TRACKER["torch_peak_reserved_gb"] = torch_peak_reserved_gb
    if ram_used_gb > _PEAK_TRACKER["ram_used_gb"]:
        _PEAK_TRACKER["ram_used_gb"] = ram_used_gb
    if gpu_util_pct is not None and gpu_util_pct > _PEAK_TRACKER["gpu_util_pct"]:
        _PEAK_TRACKER["gpu_util_pct"] = gpu_util_pct

    queue_running = 0
    queue_pending = 0
    try:
        from server import PromptServer

        if PromptServer is not None and getattr(PromptServer, "instance", None) is not None:
            running, pending = PromptServer.instance.prompt_queue.get_current_queue()
            queue_running = len(running)
            queue_pending = len(pending)
    except Exception:
        pass

    active_budget_gb = float(_VRAM_BUDGET_STATE.get("active_budget_gb") or 0.0)
    comfy_vram_gb = round(max(torch_alloc_gb, torch_reserved_gb), 2)
    comfy_peak_gb = round(max(_PEAK_TRACKER["torch_peak_alloc_gb"], _PEAK_TRACKER["torch_peak_reserved_gb"]), 2)
    comfy_denom_gb = active_budget_gb if active_budget_gb > 0 else (vram_total_gb or 1.0)
    comfy_vram_pct = round(min(100.0, (comfy_vram_gb / comfy_denom_gb) * 100.0), 1)

    snapshot = {
        "timestamp": round(time.time(), 2),
        "gpu_name": gpu_name,
        "vram_used_gb": vram_used_gb,
        "vram_total_gb": vram_total_gb,
        "vram_pct": vram_pct,
        "torch_alloc_gb": torch_alloc_gb,
        "torch_reserved_gb": torch_reserved_gb,
        "comfy_vram_gb": comfy_vram_gb,
        "comfy_peak_gb": comfy_peak_gb,
        "comfy_vram_pct": comfy_vram_pct,
        "vram_budget_gb": active_budget_gb,
        "ram_used_gb": ram_used_gb,
        "ram_total_gb": ram_total_gb,
        "ram_pct": ram_pct,
        "cpu_pct": cpu_pct,
        "gpu_util_pct": gpu_util_pct,
        "gpu_temp_c": gpu_temp_c,
        "gpu_power_w": gpu_power_w,
        "peak_vram_gb": round(_PEAK_TRACKER["vram_used_gb"], 2),
        "peak_ram_gb": round(_PEAK_TRACKER["ram_used_gb"], 2),
        "peak_gpu_util_pct": round(_PEAK_TRACKER["gpu_util_pct"], 1),
        "queue_running": queue_running,
        "queue_pending": queue_pending,
    }
    _TELEMETRY_CACHE["ts"] = now
    _TELEMETRY_CACHE["data"] = snapshot
    return dict(snapshot)


class GeekatplayResourceMonitor:
    """Live GPU/VRAM/RAM/CPU telemetry node & passthrough for monitoring video renders directly on canvas."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "label": ("STRING", {"default": "Live Render Resource Monitor"}),
                "poll_interval_ms": ("INT", {"default": 1000, "min": 500, "max": 5000, "step": 250}),
                "reset_peak_on_run": ("BOOLEAN", {"default": True}),
            },
            "optional": {
                "passthrough": (ANY, {"tooltip": "Optional passthrough to snapshot telemetry at a specific graph stage."}),
            },
        }

    RETURN_TYPES = (ANY, "STRING", "FLOAT", "FLOAT")
    RETURN_NAMES = ("passthrough", "telemetry_report", "vram_used_gb", "ram_used_gb")
    OUTPUT_NODE = True
    FUNCTION = "snapshot"
    CATEGORY = CATEGORY_V2
    DESCRIPTION = (
        "Displays live GPU, VRAM, System RAM, CPU, temperature, power draw, and a 60-second sparkline "
        "directly on the ComfyUI canvas while videos render, with optional stage passthrough."
    )

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    def snapshot(self, label: str = "Live Render Resource Monitor", poll_interval_ms: int = 1000, reset_peak_on_run: bool = True, passthrough=None):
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


# =============================================================================
# 6. GeekatplayVideoCompareGrid
# =============================================================================


def _load_banner_font(size: int):
    for cand in ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.isfile(cand):
            try:
                return ImageFont.truetype(cand, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _render_label_banner(width: int, height: int, text: str, accent_rgb: tuple[int, int, int]) -> torch.Tensor:
    img = Image.new("RGB", (max(32, width), max(16, height)), (14, 19, 27))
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


# =============================================================================
# 7. GeekatplayIdeaToScreenplayBrief & 8. GeekatplayScreenplayTimelineCompiler
#    All-Local One-Idea -> LLM Screenplay -> Keyframes -> Music -> Video -> Edit
# =============================================================================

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
        except Exception:
            continue
    return None


def _build_fallback_screenplay(idea: str) -> dict[str, Any]:
    """High-craft fallback 4-beat screenplay so queues never break even if a small LLM emits non-JSON prose."""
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
                    "frame_prompt": "Vertical 9:16 close-up of the confident cook holding a fresh brown egg dramatically toward the camera with a smug eyebrow raise, warm kitchen stove behind him, crisp culinary lighting.",
                    "video_prompt": "Quick dramatic dolly-in as the cook spins an egg between his fingers like a magician, winks smugly at the lens, and taps the egg boldly against a gleaming black frying pan.",
                    "dialogue": "People overthink eggs. Watch a master make perfection in ten seconds.",
                    "sfx": "crisp egg tap, dramatic whoosh, gentle stove igniter click",
                    "transition": "cut",
                },
                {
                    "beat": "Beat 2 - Confident Build",
                    "frame_prompt": "Vertical 9:16 medium shot of the cook leaning over the sizzling stove with exaggerated Michelin-chef focus, high-tossing a pinch of salt from way above the smoking skillet.",
                    "video_prompt": "Handheld dynamic tracking shot as he dramatically cracks two eggs one-handed with theatrical flair while butter sizzles wildly and a tiny puff of smoke rises from the hot pan.",
                    "dialogue": "Wrist flick, golden butter, zero hesitation—pure culinary poetry!",
                    "sfx": "loud butter sizzle, sharp double eggshell crack, upbeat whisk clink",
                    "transition": "cut",
                },
                {
                    "beat": "Beat 3 - Kitchen Chaos",
                    "frame_prompt": "Vertical 9:16 comedic action medium-wide shot of the cook wide-eyed in panic ducking under a wildly flipped frying pan as yellow egg splatter, eggshell pieces, and white smoke billow across the kitchen.",
                    "video_prompt": "Fast energetic handheld camera shakes as the cook attempts an ambitious pan flip, launches scrambled egg straight toward the ceiling, flinches comically as a shell lands right on his nose, and frantically waves a dish towel at the smoke.",
                    "dialogue": "Whoa—wait, abort! Why is it on the ceiling?!",
                    "sfx": "loud pan clang, comedic splat on ceiling, frantic sizzling, gasping yelp",
                    "transition": "crossfade",
                },
                {
                    "beat": "Beat 4 - Funny Reveal",
                    "frame_prompt": "Vertical 9:16 deadpan medium shot of the soot-smudged cook proudly presenting a fancy porcelain plate topped with a shiny silver restaurant cloche on the messy counter, big proud grin.",
                    "video_prompt": "Smooth slow push-in as the cook clears his throat, dramatically lifts the shiny silver cloche with a flourish to reveal a tiny raw egg sitting inside a store-bought fast-food wrapper next to a single sad parsley leaf, then stares proudly into the camera.",
                    "dialogue": "Behold... breakfast is served. Five stars, no notes.",
                    "sfx": "metallic cloche ding, sudden comedic silence, tiny deadpan garnish plop",
                    "transition": "cut",
                },
            ],
        }

    return {
        "title": "One-Idea Short Film",
        "expanded_story": f"A punchy 4-beat vertical short film expanding the concept: {clean_idea}",
        "character_lock": "charismatic expressive protagonist with consistent wardrobe, hair, and vivid cinematic setting",
        "style_lock": IDEA_STYLE_LOCKS["Cinematic Live-Action Comedy"],
        "music_caption": IDEA_MUSIC_HINTS["Playful Pizzicato & Upbeat Comedy"],
        "music_lyrics": "[Intro]\n(energetic rhythmic hook)\n[Build]\n(rising melodic bounce)\n[Climax]\n(fast punchy percussion)\n[Outro]\n(snappy comedic payoff sting)",
        "hook_caption": "WAIT FOR THE END...",
        "reveal_caption": "DID NOT SEE THAT COMING",
        "shots": [
            {
                "beat": "Beat 1 - Opening Hook",
                "frame_prompt": f"Vertical 9:16 dramatic establishing close-up introducing the main character and hook of: {clean_idea}",
                "video_prompt": f"Confident push-in camera capturing the opening hook moment of {clean_idea}, lively facial expression and clear physical action.",
                "dialogue": "Trust me, this is going to be effortless.",
                "sfx": "crisp room ambience and natural prop sound",
                "transition": "cut",
            },
            {
                "beat": "Beat 2 - Escalating Build",
                "frame_prompt": f"Vertical 9:16 medium shot showing the protagonist enthusiastically committing to the plan in: {clean_idea}",
                "video_prompt": f"Dynamic tracking shot as the protagonist ramps up the action with playful swagger during {clean_idea}.",
                "dialogue": "See? Total precision—nothing can go wrong.",
                "sfx": "energetic foley motion and escalating environment audio",
                "transition": "cut",
            },
            {
                "beat": "Beat 3 - Peak Chaos",
                "frame_prompt": f"Vertical 9:16 high-energy wide action shot capturing the hilarious peak chaos of: {clean_idea}",
                "video_prompt": f"Lively handheld camera as things hilariously spiral out of control with expressive reactions in {clean_idea}.",
                "dialogue": "Okay, slight change of plans!",
                "sfx": "snappy physical comedy foley, sudden clatter, surprised gasp",
                "transition": "crossfade",
            },
            {
                "beat": "Beat 4 - Funny Reveal",
                "frame_prompt": f"Vertical 9:16 deadpan payoff medium shot setting up the unexpected funny reveal ending for: {clean_idea}",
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
        "shot prompts, MiniMax Music 3 cues, vertical Hook/Reveal captions, and a GAPVideoTimelineEditor project JSON."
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
        fallback = _build_fallback_screenplay(original_idea)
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
