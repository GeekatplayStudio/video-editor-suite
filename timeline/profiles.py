"""Local video model profiles: what each model needs, accepts and how long it can render.

Filenames and settings come from ComfyUI's bundled reference workflows. A profile
never downloads anything; missing files are reported so the user can add them.
"""

import math
import os

import folder_paths
import nodes


NEGATIVE = "blurry, low quality, distorted, deformed, extra limbs, flickering, static, subtitles, watermark"
WAN_NEGATIVE = "色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走"

T2V = {"first_frame": 0, "last_frame": 0, "reference": 0}
I2V = {"first_frame": 1, "last_frame": 0, "reference": 0}
FLF = {"first_frame": 1, "last_frame": 1, "reference": 0}


def _file(folder, *names, modes=None):
    return {"folder": folder, "names": list(names), "modes": modes}


WAN_TEXT = _file("text_encoders", "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "umt5_xxl_fp16.safetensors")
WAN_VAE = _file("vae", "wan_2.1_vae.safetensors", "Wan2_1_VAE_bf16.safetensors")
WAN_NODES = ["UNETLoader", "CLIPLoader", "VAELoader", "CLIPTextEncode", "ModelSamplingSD3", "VAEDecode"]
IMAGE_MODES = ("i2v", "flf2v")

# verified lists the modes that were rendered and inspected with this suite. The others follow
# ComfyUI's reference workflows but have not been rendered here.
PROFILES = [
    {
        "id": "ltx-2.5-distilled", "version": 1, "group": "LTX", "name": "LTX-2.5 22B distilled", "adapter": "ltx25", "verified": ["t2v", "i2v", "flf2v"],
        "source": "https://github.com/Lightricks/LTX-2", "fps": None, "grid": (8, 1), "frames": (9, 257), "multiple": 32, "size": (1280, 704),
        "modes": {"t2v": T2V, "i2v": I2V, "flf2v": FLF}, "endpoint": "guide", "bridge": True, "negative": False, "audio": True, "settings": {},
        "nodes": ["LTXVDualCFGGuider", "LTXVAddGuide", "LTXVEmptyLatentAudio", "LTXVConcatAVLatent", "LTXVCropGuides", "LTXVAudioVAEDecode", "ManualSigmas"],
        "files": {
            "model": _file("diffusion_models", "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors"),
            "text_encoder": _file("text_encoders", "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors"),
            "vae": _file("vae", "ltx-2.5-video-vae-bf16.safetensors"),
            "audio_vae": _file("vae", "ltx-2.5-audio-vae-bf16.safetensors"),
        },
    },
    {
        "id": "ltx-2.3-distilled", "version": 1, "group": "LTX", "name": "LTX-2.3 22B distilled", "adapter": "ltx23", "verified": [],
        "source": "https://github.com/Lightricks/LTX-2", "fps": None, "grid": (8, 1), "frames": (9, 257), "multiple": 32, "size": (1280, 704),
        "modes": {"t2v": T2V, "i2v": I2V, "flf2v": FLF}, "endpoint": "guide", "bridge": True, "negative": False, "audio": True, "settings": {},
        "nodes": ["LTXAVTextEncoderLoader", "LTXVAudioVAELoader", "LTXVAddGuide", "LTXVEmptyLatentAudio", "LTXVConcatAVLatent", "LTXVCropGuides", "ManualSigmas"],
        "files": {
            "model": _file("checkpoints", "ltx-2.3-22b-distilled-fp8.safetensors", "ltx-2.3-22b-distilled.safetensors"),
            "text_encoder": _file("text_encoders", "gemma_3_12B_it_fp4_mixed.safetensors", "comfy_gemma_3_12B_it.safetensors"),
        },
    },
    {
        "id": "ltxv-2b-distilled", "version": 1, "group": "LTX", "name": "LTX-Video 2B distilled", "adapter": "ltxv", "verified": ["t2v", "i2v"],
        "source": "https://github.com/Lightricks/LTX-Video", "fps": 24, "grid": (8, 1), "frames": (9, 257), "multiple": 32, "size": (768, 512),
        "modes": {"t2v": T2V, "i2v": I2V}, "endpoint": None, "bridge": False, "negative": False, "audio": False, "settings": {},
        "nodes": ["CheckpointLoaderSimple", "CLIPLoader", "CLIPTextEncode", "LTXVConditioning", "EmptyLTXVLatentVideo", "LTXVImgToVideo", "ManualSigmas", "VAEDecode"],
        "files": {
            "model": _file("checkpoints", "ltxv-2b-0.9.8-distilled-fp8.safetensors", "ltxv-2b-0.9.8-distilled.safetensors"),
            "text_encoder": _file("text_encoders", "t5xxl_fp8_e4m3fn_scaled.safetensors", "t5xxl_fp16.safetensors", "t5xxl_fp8_e4m3fn.safetensors"),
        },
    },
    {
        "id": "wan-2.2-14b-lightning", "version": 1, "group": "Wan 2.2", "name": "Wan 2.2 14B, 4-step", "adapter": "wan22_moe", "verified": ["t2v"],
        "source": "https://github.com/Wan-Video/Wan2.2", "fps": 16, "grid": (4, 1), "frames": (5, 81), "multiple": 16, "size": (832, 480),
        "modes": {"t2v": T2V, "i2v": I2V, "flf2v": FLF}, "endpoint": "final", "bridge": True, "negative": False, "audio": False,
        "settings": {"steps": 4, "cfg": 1.0, "shift": 5.0},
        "nodes": WAN_NODES + ["KSamplerAdvanced", "LoraLoaderModelOnly", "WanImageToVideo", "WanFirstLastFrameToVideo"],
        "files": {
            "t2v_high": _file("diffusion_models", "wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors", modes=("t2v",)),
            "t2v_low": _file("diffusion_models", "wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors", modes=("t2v",)),
            "t2v_high_lora": _file("loras", "wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors", modes=("t2v",)),
            "t2v_low_lora": _file("loras", "wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors", modes=("t2v",)),
            "i2v_high": _file("diffusion_models", "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", modes=IMAGE_MODES),
            "i2v_low": _file("diffusion_models", "wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors", modes=IMAGE_MODES),
            "i2v_high_lora": _file("loras", "wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors", modes=IMAGE_MODES),
            "i2v_low_lora": _file("loras", "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors", modes=IMAGE_MODES),
            "text_encoder": WAN_TEXT, "vae": WAN_VAE,
        },
    },
    {
        "id": "wan-2.2-5b", "version": 1, "group": "Wan 2.2", "name": "Wan 2.2 TI2V 5B", "adapter": "wan22_5b", "verified": [],
        "source": "https://github.com/Wan-Video/Wan2.2", "fps": 24, "grid": (4, 1), "frames": (5, 121), "multiple": 32, "size": (1280, 704),
        "modes": {"t2v": T2V, "i2v": I2V}, "endpoint": None, "bridge": False, "negative": True, "audio": False, "default_negative": WAN_NEGATIVE,
        "settings": {"steps": 20, "cfg": 5.0, "shift": 8.0}, "nodes": WAN_NODES + ["KSampler", "Wan22ImageToVideoLatent", "VAEDecodeTiled"],
        "files": {
            "model": _file("diffusion_models", "wan2.2_ti2v_5B_fp16.safetensors"),
            "text_encoder": WAN_TEXT, "vae": _file("vae", "wan2.2_vae.safetensors"),
        },
    },
    {
        "id": "wan-2.2-5b-fastwan", "version": 1, "group": "Wan 2.2", "name": "Wan 2.2 TI2V 5B, 4-step", "adapter": "wan22_5b", "verified": ["t2v", "i2v"],
        "source": "https://github.com/hao-ai-lab/FastVideo", "fps": 24, "grid": (4, 1), "frames": (5, 121), "multiple": 32, "size": (1280, 704),
        "modes": {"t2v": T2V, "i2v": I2V}, "endpoint": None, "bridge": False, "negative": True, "audio": False, "default_negative": NEGATIVE,
        "settings": {"steps": 4, "cfg": 1.0, "shift": 5.0}, "nodes": WAN_NODES + ["KSampler", "Wan22ImageToVideoLatent", "LoraLoaderModelOnly", "VAEDecodeTiled"],
        "files": {
            "model": _file("diffusion_models", "wan2.2_ti2v_5B_fp16.safetensors"),
            "lora": _file("loras", "Wan2_2_5B_FastWanFullAttn_lora_rank_128_bf16.safetensors"),
            "text_encoder": WAN_TEXT, "vae": _file("vae", "wan2.2_vae.safetensors"),
        },
    },
    {
        "id": "wan-2.1", "version": 1, "group": "Wan 2.1", "name": "Wan 2.1 T2V / I2V", "adapter": "wan21", "verified": [],
        "source": "https://github.com/Wan-Video/Wan2.1", "fps": 16, "grid": (4, 1), "frames": (5, 81), "multiple": 16, "size": (832, 480),
        "modes": {"t2v": T2V, "i2v": I2V}, "endpoint": None, "bridge": False, "negative": True, "audio": False, "default_negative": WAN_NEGATIVE,
        "settings": {"steps": 30, "cfg": 6.0, "shift": 8.0},
        "nodes": WAN_NODES + ["KSampler", "EmptyHunyuanLatentVideo", "WanImageToVideo", "CLIPVisionLoader", "CLIPVisionEncode"],
        "files": {
            "model": _file("diffusion_models", "wan2.1_t2v_1.3B_fp16.safetensors", "wan2.1_t2v_14B_fp8_scaled.safetensors", modes=("t2v",)),
            "i2v_model": _file("diffusion_models", "wan2.1_i2v_480p_14B_fp16.safetensors", "wan2.1_i2v_480p_14B_fp8_scaled.safetensors", modes=("i2v",)),
            "clip_vision": _file("clip_vision", "clip_vision_h.safetensors", modes=("i2v",)),
            "text_encoder": WAN_TEXT, "vae": WAN_VAE,
        },
    },
    {
        "id": "causal-forcing-1.3b", "version": 1, "group": "Wan 2.1", "name": "Causal Forcing 1.3B, 4-step", "adapter": "causal_forcing", "verified": ["t2v", "i2v"],
        "source": "https://github.com/thu-ml/Causal-Forcing", "fps": 16, "grid": (4, 1), "frames": (5, 81), "multiple": 16, "size": (832, 480),
        "modes": {"t2v": T2V, "i2v": I2V}, "endpoint": None, "bridge": False, "negative": False, "audio": False,
        "settings": {"steps": 4}, "nodes": ["UNETLoader", "CLIPLoader", "VAELoader", "CLIPTextEncode", "VAEDecode", "EmptyARVideoLatent", "ARVideoI2V", "SamplerARVideo"],
        "files": {"model": _file("diffusion_models", "causal_forcing-framewise.safetensors"), "text_encoder": WAN_TEXT, "vae": WAN_VAE},
    },
    {
        "id": "minimax-h3", "version": 1, "group": "MiniMax H3", "name": "MiniMax H3 Base", "adapter": "minimax", "verified": ["t2v", "i2v", "flf2v", "ref2v"],
        "source": "https://huggingface.co/MiniMaxAI/MiniMax-H3", "fps": 24, "grid": (17, 5), "frames": (124, 362), "multiple": 32, "size": (864, 480),
        "modes": {"t2v": T2V, "i2v": I2V, "flf2v": FLF, "ref2v": {"first_frame": 0, "last_frame": 0, "reference": 9}},
        "endpoint": "guide", "bridge": True, "negative": False, "audio": True, "tag_format": "<Picture {}>",
        "settings": {"steps": 8, "reference_steps": 20},
        "nodes": ["MiniMaxH3ImageToVideo", "MiniMaxH3AddGuide", "MiniMaxH3ReferenceToVideo", "BasicScheduler", "BasicGuider", "VAEDecodeAudio", "LoraLoaderModelOnly"],
        "files": {
            "model": _file("diffusion_models", "minimax_h3_fl2va_pruned_int8_convrot.safetensors", modes=("t2v", "i2v", "flf2v")),
            "lora": _file("loras", "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors", modes=("t2v", "i2v", "flf2v")),
            "ref_model": _file("diffusion_models", "minimax_h3_ref2va_pruned_int8_convrot.safetensors", modes=("ref2v",)),
            "text_encoder": _file("text_encoders", "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "qwen3vl_32b_minimax_h3_int8_convrot.safetensors"),
            "vae": _file("vae", "minimax_h3_video_vae_int8_convrot.safetensors", "minimax_h3_video_vae_fp16.safetensors"),
            "audio_vae": _file("vae", "minimax_h3_audio_vae_fp32.safetensors"),
        },
    },
    {
        "id": "hunyuan-video-1.5", "version": 1, "group": "HunyuanVideo", "name": "HunyuanVideo 1.5 720p", "adapter": "hunyuan15", "verified": [],
        "source": "https://github.com/Tencent-Hunyuan/HunyuanVideo-1.5", "fps": 24, "grid": (4, 1), "frames": (5, 121), "multiple": 16, "size": (1280, 720),
        "modes": {"t2v": T2V, "i2v": I2V}, "endpoint": None, "bridge": False, "negative": True, "audio": False,
        "settings": {"steps": 20, "cfg": 6.0, "shift": 7.0},
        "nodes": ["DualCLIPLoader", "EmptyHunyuanVideo15Latent", "HunyuanVideo15ImageToVideo", "CLIPVisionEncode", "CFGGuider", "BasicScheduler"],
        "files": {
            "model": _file("diffusion_models", "hunyuanvideo1.5_720p_t2v_fp16.safetensors", modes=("t2v",)),
            "i2v_model": _file("diffusion_models", "hunyuanvideo1.5_720p_i2v_fp16.safetensors", modes=("i2v",)),
            "clip_vision": _file("clip_vision", "sigclip_vision_patch14_384.safetensors", modes=("i2v",)),
            "text_encoder": _file("text_encoders", "qwen_2.5_vl_7b_fp8_scaled.safetensors", "qwen_2.5_vl_7b.safetensors"),
            "text_encoder_2": _file("text_encoders", "byt5_small_glyphxl_fp16.safetensors"),
            "vae": _file("vae", "hunyuanvideo15_vae_fp16.safetensors"),
        },
    },
    {
        "id": "hunyuan-video", "version": 1, "group": "HunyuanVideo", "name": "HunyuanVideo (original) 720p", "adapter": "hunyuan", "verified": [],
        "source": "https://github.com/Tencent-Hunyuan/HunyuanVideo", "fps": 24, "grid": (4, 1), "frames": (5, 129), "multiple": 16, "size": (848, 480),
        "modes": {"t2v": T2V}, "endpoint": None, "bridge": False, "negative": False, "audio": False,
        "settings": {"steps": 20, "guidance": 6.0, "shift": 7.0},
        "nodes": ["DualCLIPLoader", "EmptyHunyuanLatentVideo", "FluxGuidance", "BasicGuider", "BasicScheduler"],
        "files": {
            "model": _file("diffusion_models", "hunyuan_video_t2v_720p_bf16.safetensors"),
            "text_encoder": _file("text_encoders", "clip_l.safetensors"),
            "text_encoder_2": _file("text_encoders", "llava_llama3_fp8_scaled.safetensors", "llava_llama3_fp16.safetensors"),
            "vae": _file("vae", "hunyuan_video_vae_bf16.safetensors"),
        },
    },
    {
        "id": "cogvideox-1.5-5b", "version": 1, "group": "CogVideoX", "name": "CogVideoX 1.5 5B", "adapter": "cogvideox", "verified": [],
        "source": "https://github.com/zai-org/CogVideo", "fps": 16, "grid": (8, 1), "frames": (17, 81), "multiple": 16, "size": (1360, 768),
        "modes": {"t2v": T2V}, "endpoint": None, "bridge": False, "negative": True, "audio": False,
        "settings": {"steps": 50, "cfg": 6.0}, "nodes": ["UNETLoader", "CLIPLoader", "VAELoader", "EmptyHunyuanLatentVideo", "KSampler"],
        "files": {
            "model": _file("diffusion_models", "cogvideox1.5_5b_t2v_bf16.safetensors", "CogVideoX1.5-5B.safetensors"),
            "text_encoder": _file("text_encoders", "t5xxl_fp8_e4m3fn_scaled.safetensors", "t5xxl_fp16.safetensors", "t5xxl_fp8_e4m3fn.safetensors"),
            "vae": _file("vae", "cogvideox_vae_bf16.safetensors", "cogvideox_vae.safetensors"),
        },
    },
    {
        "id": "mochi-1-preview", "version": 1, "group": "Mochi", "name": "Mochi 1 Preview", "adapter": "mochi", "verified": [],
        "source": "https://huggingface.co/genmo/mochi-1-preview", "fps": 24, "grid": (6, 1), "frames": (7, 163), "multiple": 16, "size": (848, 480),
        "modes": {"t2v": T2V}, "endpoint": None, "bridge": False, "negative": True, "audio": False,
        "settings": {"steps": 30, "cfg": 4.5}, "nodes": ["UNETLoader", "CLIPLoader", "VAELoader", "EmptyMochiLatentVideo", "KSampler"],
        "files": {
            "model": _file("diffusion_models", "mochi_preview_bf16.safetensors", "mochi_preview_fp8_scaled.safetensors"),
            "text_encoder": _file("text_encoders", "t5xxl_fp16.safetensors", "t5xxl_fp8_e4m3fn_scaled.safetensors", "t5xxl_fp8_e4m3fn.safetensors"),
            "vae": _file("vae", "mochi_vae.safetensors"),
        },
    },
    {
        "id": "cosmos-predict2-2b", "version": 1, "group": "Cosmos Predict", "name": "Cosmos Predict2 2B Video2World", "adapter": "cosmos2", "verified": [],
        "source": "https://github.com/nvidia-cosmos/cosmos-predict2", "fps": 16, "grid": (4, 1), "frames": (5, 93), "multiple": 16, "size": (848, 480),
        "modes": {"i2v": I2V, "flf2v": FLF}, "endpoint": "final", "bridge": True, "negative": True, "audio": False, "default_negative": NEGATIVE,
        "settings": {"steps": 35, "cfg": 4.0}, "nodes": ["UNETLoader", "CLIPLoader", "VAELoader", "CosmosPredict2ImageToVideoLatent", "KSampler"],
        "files": {
            "model": _file("diffusion_models", "cosmos_predict2_2B_video2world_480p_16fps.safetensors"),
            "text_encoder": _file("text_encoders", "oldt5_xxl_fp8_e4m3fn_scaled.safetensors", "oldt5_xxl_fp16.safetensors"),
            "vae": WAN_VAE,
        },
    },
    {
        "id": "kandinsky-5-lite", "version": 1, "group": "Kandinsky 5", "name": "Kandinsky 5 Lite 5s", "adapter": "kandinsky5", "verified": ["i2v"],
        "source": "https://github.com/kandinskylab/kandinsky-5", "fps": 24, "grid": (4, 1), "frames": (25, 121), "multiple": 16, "size": (768, 512),
        "modes": {"t2v": T2V, "i2v": I2V}, "endpoint": None, "bridge": False, "negative": True, "audio": False,
        "settings": {"steps": 50, "cfg": 5.0, "shift": 5.0},
        "nodes": ["DualCLIPLoader", "Kandinsky5ImageToVideo", "ReplaceVideoLatentFrames", "NormalizeVideoLatentStart", "KSampler"],
        "files": {
            "model": _file("diffusion_models", "kandinsky5lite_t2v_sft_5s.safetensors", modes=("t2v",)),
            "i2v_model": _file("diffusion_models", "kandinsky5lite_i2v_5s.safetensors", modes=("i2v",)),
            "text_encoder": _file("text_encoders", "qwen_2.5_vl_7b_fp8_scaled.safetensors", "qwen_2.5_vl_7b.safetensors"),
            "text_encoder_2": _file("text_encoders", "clip_l.safetensors"),
            "vae": _file("vae", "hunyuan_video_vae_bf16.safetensors"),
        },
    },
    {
        "id": "svd-xt", "version": 1, "group": "Stable Video Diffusion", "name": "SVD-XT (image animation)", "adapter": "svd", "verified": [],
        "source": "https://huggingface.co/stabilityai/stable-video-diffusion-img2vid-xt", "fps": 6, "grid": (1, 0), "frames": (14, 25), "multiple": 64, "size": (1024, 576),
        "modes": {"i2v": I2V}, "endpoint": None, "bridge": False, "negative": False, "audio": False, "ignores_prompt": True,
        "settings": {"steps": 20, "cfg": 2.5, "motion_bucket": 127}, "nodes": ["ImageOnlyCheckpointLoader", "SVD_img2vid_Conditioning", "VideoLinearCFGGuidance", "KSampler"],
        "files": {"model": _file("checkpoints", "svd_xt.safetensors", "svd_xt_1_1.safetensors")},
    },
]
PROFILES_BY_ID = {profile["id"]: profile for profile in PROFILES}
SETTING_LIMITS = {"steps": (1, 200), "reference_steps": (1, 200), "cfg": (0.0, 30.0), "shift": (0.0, 100.0), "guidance": (0.0, 30.0), "motion_bucket": (1, 1023)}


def resolve_files(profile, overrides=None):
    """Match each component to an installed file. Returns {role: filename or None}."""
    resolved = {}
    for role, spec in profile["files"].items():
        available = folder_paths.get_filename_list(spec["folder"])
        override = (overrides or {}).get(role)
        if override in available:
            resolved[role] = override
            continue
        by_name = {}
        for filename in available:
            by_name.setdefault(os.path.basename(filename.replace("\\", "/")).lower(), filename)
        resolved[role] = next((by_name[name.lower()] for name in spec["names"] if name.lower() in by_name), None)
    return resolved


def missing_for_mode(profile, files, mode):
    return [
        {"role": role, "folder": spec["folder"], "name": spec["names"][0]}
        for role, spec in profile["files"].items()
        if (spec["modes"] is None or mode in spec["modes"]) and not files[role]
    ]


def missing_nodes(profile):
    return [name for name in profile["nodes"] if name not in nodes.NODE_CLASS_MAPPINGS]


def describe_profiles():
    """Profile catalog for the editor, with live availability."""
    catalog = []
    for profile in PROFILES:
        files = resolve_files(profile)
        absent = missing_nodes(profile)
        modes = {mode: {"roles": roles, "missing": missing_for_mode(profile, files, mode)} for mode, roles in profile["modes"].items()}
        ready = not absent and any(not mode["missing"] for mode in modes.values())
        catalog.append({
            **{key: profile[key] for key in ("id", "version", "group", "name", "source", "fps", "frames", "multiple", "size", "bridge", "negative", "audio", "settings", "verified")},
            "ignores_prompt": profile.get("ignores_prompt", False),
            "status": "unavailable" if absent else "ready" if ready else "missing",
            "missing_nodes": absent, "modes": modes, "files": files,
            "choices": {role: folder_paths.get_filename_list(spec["folder"]) for role, spec in profile["files"].items()},
        })
    return catalog


def effective_settings(profile, requested):
    settings = dict(profile["settings"])
    for key, default in profile["settings"].items():
        value = requested.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            low, high = SETTING_LIMITS[key]
            settings[key] = type(default)(max(low, min(high, value)))
    return settings


def native_size(profile, width, height):
    multiple = profile["multiple"]
    return max(multiple, round(width / multiple) * multiple), max(multiple, round(height / multiple) * multiple)


def native_timing(profile, editorial_frames, project_fps, last_frame=False):
    """Frames to generate for an exact editorial length, and how they map back to it.

    "trim" plays native frames at their own rate and drops the surplus. "endpoints"
    stretches the clip so its final native frame is the shot's visible last frame,
    for models that can only pin an image to the very end of the generation.
    """
    fps = profile["fps"] or project_fps
    step, offset = profile["grid"]
    shortest, longest = profile["frames"]
    needed = math.floor((editorial_frames - 1) * fps / project_fps + 0.5) + 1
    native = max(needed, shortest)
    native += (offset - native) % step
    policy = "endpoints" if last_frame and profile["endpoint"] == "final" else "trim"
    return {"native_fps": fps, "native_frames": native, "endpoint_index": needed - 1, "policy": policy, "beyond_range": native > longest}


def frame_map(timing, editorial_frames, project_fps):
    """Native frame index for every output frame. Trimmed clips keep the surplus as handles."""
    count = timing["native_frames"]
    if timing["policy"] == "endpoints":
        if editorial_frames == 1:
            return [count - 1]
        return [math.floor(index * (count - 1) / (editorial_frames - 1) + 0.5) for index in range(editorial_frames)]
    indexes = []
    while True:
        native = math.floor(len(indexes) * timing["native_fps"] / project_fps + 0.5)
        if native >= count:
            return indexes
        indexes.append(native)
