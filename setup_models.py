"""
setup_models.py — Idempotent Model Checker & Downloader for ComfyUI-Geekatplay-VideoEditorSuite v2
Geekatplay Studio - Vladimir Chopine | https://www.geekatplay.com

Features:
- Dynamically resolves <ComfyUI>/models/ (or accepts --models-root).
- Checks installed MiniMax H3 (24GB + 8GB Low-VRAM) and LTX-2.5 models before downloading.
- Downloads ONLY missing files via `huggingface_hub` (resumable, zero PyTorch/CUDA changes).
- Checks `sageattention` availability and reports status without breaking PyTorch/CUDA.
- Zero hardcoded credentials or tokens (uses standard local Hugging Face CLI auth if a repo is gated).

License Notice:
- MiniMax H3 weights are governed by the MiniMax H3 Community License (non-commercial local
  vs. commercial/regional terms — check official license before commercial use).
- LTX-2.5 weights are governed by the Lightricks LTX-2.x Community License (gated on Hugging Face).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import importlib.util
import json
import os
import shutil
import sys


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_COMFY_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))


@dataclass(frozen=True)
class ModelSpec:
    folder: str
    filename: str
    repo_id: str
    repo_path: str
    profiles: tuple[str, ...]
    gated: bool = False
    description: str = ""


MODEL_SPECS: list[ModelSpec] = [
    # MiniMax H3 Core (24GB Fast + 8GB Low-VRAM)
    ModelSpec(
        folder="diffusion_models",
        filename="minimax_h3_fl2va_pruned_int8_convrot.safetensors",
        repo_id="Comfy-Org/MiniMax-H3",
        repo_path="diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors",
        profiles=("h3-core", "h3-8gb", "h3-all", "all"),
        description="MiniMax H3 FL2VA (T2V/I2V/FLF) pruned int8_convrot DiT",
    ),
    ModelSpec(
        folder="diffusion_models",
        filename="minimax_h3_ref2va_pruned_int8_convrot.safetensors",
        repo_id="Comfy-Org/MiniMax-H3",
        repo_path="diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors",
        profiles=("h3-all", "all"),
        description="MiniMax H3 Ref2VA (Character/Voice Lock R2V) pruned int8_convrot DiT",
    ),
    ModelSpec(
        folder="text_encoders",
        filename="qwen3vl_32b_minimax_h3_int8_convrot.safetensors",
        repo_id="Comfy-Org/MiniMax-H3",
        repo_path="text_encoders/qwen3vl_32b_minimax_h3_int8_convrot.safetensors",
        profiles=("h3-core", "h3-all", "all"),
        description="Qwen3-VL 32B MiniMax H3 Text Encoder (INT8 ConvRot, 24GB)",
    ),
    ModelSpec(
        folder="text_encoders",
        filename="qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
        repo_id="Comfy-Org/MiniMax-H3",
        repo_path="text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
        profiles=("h3-8gb", "h3-all", "all"),
        description="Qwen3-VL 32B MiniMax H3 Text Encoder (NVFP4 AWQ, 8GB Low-VRAM / CPU)",
    ),
    ModelSpec(
        folder="vae",
        filename="minimax_h3_video_vae_int8_convrot.safetensors",
        repo_id="Comfy-Org/MiniMax-H3",
        repo_path="vae/minimax_h3_video_vae_int8_convrot.safetensors",
        profiles=("h3-core", "h3-8gb", "h3-all", "all"),
        description="MiniMax H3 Video VAE (INT8 ConvRot)",
    ),
    ModelSpec(
        folder="vae",
        filename="minimax_h3_audio_vae_fp32.safetensors",
        repo_id="Comfy-Org/MiniMax-H3",
        repo_path="vae/minimax_h3_audio_vae_fp32.safetensors",
        profiles=("h3-core", "h3-8gb", "h3-all", "all"),
        description="MiniMax H3 Native Stereo Audio VAE (FP32)",
    ),
    ModelSpec(
        folder="loras",
        filename="minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
        repo_id="Comfy-Org/MiniMax-H3",
        repo_path="loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors",
        profiles=("h3-core", "h3-8gb", "h3-all", "all"),
        description="MiniMax H3 8-Step Turbo Accelerator LoRA (BF16)",
    ),
    # LTX-2.5 Distilled + 2x Spatial Upscaler (gated Lightricks/LTX-2.5 repo)
    ModelSpec(
        folder="diffusion_models",
        filename="ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",
        repo_id="Lightricks/LTX-2.5",
        repo_path="diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",
        profiles=("ltx25", "all"),
        gated=True,
        description="LTX-2.5 22B Distilled Transformer (INT8 ConvRot)",
    ),
    ModelSpec(
        folder="text_encoders",
        filename="gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
        repo_id="Lightricks/LTX-2.5",
        repo_path="text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
        profiles=("ltx25", "all"),
        gated=True,
        description="Gemma-4 12B Text Encoder + Projection for LTX-2.5",
    ),
    ModelSpec(
        folder="vae",
        filename="ltx-2.5-video-vae-bf16.safetensors",
        repo_id="Lightricks/LTX-2.5",
        repo_path="vae/ltx-2.5-video-vae-bf16.safetensors",
        profiles=("ltx25", "all"),
        gated=True,
        description="LTX-2.5 Video VAE (BF16)",
    ),
    ModelSpec(
        folder="vae",
        filename="ltx-2.5-audio-vae-bf16.safetensors",
        repo_id="Lightricks/LTX-2.5",
        repo_path="vae/ltx-2.5-audio-vae-bf16.safetensors",
        profiles=("ltx25", "all"),
        gated=True,
        description="LTX-2.5 Stereo Audio VAE (BF16)",
    ),
    ModelSpec(
        folder="latent_upscale_models",
        filename="ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
        repo_id="Lightricks/LTX-2.5",
        repo_path="latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
        profiles=("ltx25", "all"),
        gated=True,
        description="LTX-2.5 2x Latent Spatial Upscaler (BF16)",
    ),
]


def print_banner():
    print("=" * 74)
    print("  Geekatplay Video Editor Suite v2 — Model & Environment Setup")
    print("  Geekatplay Studio - Vladimir Chopine | https://www.geekatplay.com")
    print("=" * 74)
    print("  LICENSE NOTICE: MiniMax H3 open weights carry non-commercial / regional")
    print("  terms under the MiniMax H3 Community License. Check official terms")
    print("  before commercial deployment.")
    print("=" * 74)


def check_runtime_environment():
    print("\n[ENV] Python:", sys.executable)
    try:
        import torch

        cuda_ver = getattr(torch.version, "cuda", None)
        gpu_name = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU-only / CUDA unavailable"
        print(f"[ENV] PyTorch: {torch.__version__} | CUDA: {cuda_ver} | GPU: {gpu_name}")
    except Exception as exc:
        print(f"[ENV] PyTorch check skipped: {exc}")

    if importlib.util.find_spec("sageattention") is not None:
        print("[ENV] SageAttention: INSTALLED (auto acceleration ready)")
    else:
        print(
            "[ENV] SageAttention: NOT INSTALLED (optional speedup — nodes automatically fall back to PyTorch SDPA).\n"
            "      To enable SageAttention without touching PyTorch/CUDA, install a wheel matching your exact\n"
            "      PyTorch + CUDA version (e.g., pip install --no-deps sageattention)."
        )

    if importlib.util.find_spec("huggingface_hub") is not None:
        print("[ENV] huggingface_hub: INSTALLED")
    else:
        print("[ENV] huggingface_hub: NOT INSTALLED (run install_or_update.bat --deps-only to install)")


def check_catalog_integrity():
    catalog_path = os.path.join(SCRIPT_DIR, "catalog", "catalog.json")
    if not os.path.isfile(catalog_path):
        print(f"[CATALOG] WARNING: missing {catalog_path}")
        return False
    with open(catalog_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    entries = data.get("workflows", [])
    missing_files = []
    for entry in entries:
        rel = entry.get("path", "")
        full = os.path.join(SCRIPT_DIR, rel)
        if not os.path.isfile(full):
            missing_files.append(rel)
    print(f"[CATALOG] {len(entries)} workflows registered | missing files: {len(missing_files)}")
    for mf in missing_files:
        print(f"          MISSING: {mf}")
    return len(missing_files) == 0


def resolve_models_root(custom_root: str = "") -> str:
    if custom_root:
        return os.path.abspath(custom_root)
    return os.path.join(DEFAULT_COMFY_ROOT, "models")


def download_spec(spec: ModelSpec, models_root: str) -> bool:
    dest_dir = os.path.join(models_root, spec.folder)
    os.makedirs(dest_dir, exist_ok=True)
    dest_path = os.path.join(dest_dir, spec.filename)
    if os.path.isfile(dest_path) and os.path.getsize(dest_path) > 0:
        print(f"  [OK]   {spec.folder}/{spec.filename}")
        return True

    try:
        from huggingface_hub import hf_hub_download
    except Exception:
        print("  [ERR]  huggingface_hub is required for downloads. Install via: pip install huggingface_hub")
        return False

    print(f"  [DOWN] {spec.repo_id} :: {spec.repo_path} -> {dest_path}")
    try:
        cached = hf_hub_download(
            repo_id=spec.repo_id,
            filename=spec.repo_path,
            local_dir=models_root,
        )
        # Ensure exact target path if repo_path differed from folder/filename
        if os.path.abspath(cached) != os.path.abspath(dest_path) and os.path.isfile(cached):
            shutil.copy2(cached, dest_path)
        print(f"  [DONE] {spec.folder}/{spec.filename}")
        return True
    except Exception as exc:
        print(f"  [FAIL] {spec.folder}/{spec.filename}: {exc}")
        if spec.gated:
            print(
                f"         Note: {spec.repo_id} is gated on Hugging Face. Accept the license on Hugging Face\n"
                "         and sign in locally via `huggingface-cli login` (or set HF_TOKEN) before retrying."
            )
        return False


def main():
    parser = argparse.ArgumentParser(description="Check or download MiniMax H3 and LTX-2.5 models for VideoEditorSuite v2.")
    parser.add_argument(
        "--models-root",
        default="",
        help="Path to ComfyUI/models directory (defaults to ../../models relative to this script).",
    )
    parser.add_argument(
        "--profile",
        choices=("h3-core", "h3-8gb", "h3-all", "ltx25", "all"),
        default="h3-all",
        help="Which model profile to check or download (default: h3-all).",
    )
    parser.add_argument(
        "--download",
        action="store_true",
        help="Download missing files for the selected profile via huggingface_hub.",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Only inspect installed files and environment; never download.",
    )
    args = parser.parse_args()

    print_banner()
    check_runtime_environment()
    check_catalog_integrity()

    models_root = resolve_models_root(args.models_root)
    print(f"\n[MODELS] Target directory: {models_root}")
    selected = [s for s in MODEL_SPECS if args.profile in s.profiles]
    print(f"[MODELS] Profile: {args.profile} ({len(selected)} files)")

    missing: list[ModelSpec] = []
    for spec in selected:
        dest_path = os.path.join(models_root, spec.folder, spec.filename)
        if os.path.isfile(dest_path) and os.path.getsize(dest_path) > 0:
            size_gb = os.path.getsize(dest_path) / (1024**3)
            print(f"  [FOUND]   {spec.folder}/{spec.filename} ({size_gb:.2f} GB)")
        else:
            print(f"  [MISSING] {spec.folder}/{spec.filename}  — {spec.description}")
            missing.append(spec)

    if not missing:
        print("\n[READY] All models for this profile are already installed.")
        return 0

    if args.check_only or not args.download:
        print(
            f"\n[INFO] {len(missing)} file(s) missing for profile '{args.profile}'.\n"
            f"       Re-run with `--download --profile {args.profile}` (or `install_or_update.bat --download-h3`) to fetch them."
        )
        return 0

    print(f"\n[DOWNLOAD] Fetching {len(missing)} missing file(s)...")
    ok = True
    for spec in missing:
        if not download_spec(spec, models_root):
            ok = False

    if ok:
        print("\n[READY] All missing models downloaded successfully. Restart ComfyUI to refresh model lists.")
        return 0
    print("\n[WARN] One or more model downloads did not complete. Check the messages above.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
