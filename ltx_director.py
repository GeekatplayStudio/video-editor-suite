import logging
import json
import base64
import io as _io
import math

import numpy as np
import torch
import av
from PIL import Image, ImageOps

import comfy.model_management

from comfy_api.latest import io

from .media_utils import resolve_media_path
from .prompt_relay import (
    DEFAULT_TEXT_CONTEXT_TOKENS,
    describe_penalty_matrix,
    enforce_penalty_matrix_budget,
    estimate_penalty_matrix,
    get_raw_tokenizer,
    map_token_indices,
    build_segments,
    create_mask_fn,
    distribute_segment_lengths,
    split_local_prompts,
)

from .patches import detect_model_type, apply_patches

log = logging.getLogger(__name__)

# Keep the original socket identifier so copied workflows stay connected.
GuideData = io.Custom("GUIDE_DATA")
LTX_PROMPT_RELAY_SCALED_FRAME_PAD = 2


def _active_string(value, override=None) -> str:
    if isinstance(override, str) and override.strip():
        return override
    return str(value or "")


def _active_int(value, override=None) -> int:
    # 0 is the default of the *_input sockets and means "no override"
    if override:
        try:
            return int(override)
        except Exception:
            pass
    return int(value)


def _active_float(value, override=None) -> float:
    if override:
        try:
            return float(override)
        except Exception:
            pass
    return float(value)


def _coerce_float(value, fallback=0.0) -> float:
    try:
        return float(value)
    except Exception:
        return float(fallback)


def _load_image_tensor(seg: dict) -> torch.Tensor:
    """Decode an image from the ComfyUI input folder (if imageFile provided) or fallback to base64
    to a ComfyUI-style image tensor of shape [1, H, W, 3], float32 in [0, 1]."""
    if seg.get("imageFile"):
        file_path = resolve_media_path(seg["imageFile"])
        if file_path is not None:
            img = ImageOps.exif_transpose(Image.open(file_path)).convert("RGB")
            arr = np.array(img, dtype=np.float32) / 255.0
            return torch.from_numpy(arr).unsqueeze(0)

    b64_str = seg.get("imageB64", "")
    if not b64_str or b64_str.startswith("/view?"):
        raise FileNotFoundError(f"image '{seg.get('imageFile') or b64_str}' was not found in the ComfyUI input, output, or temp folders")

    if "," in b64_str:
        b64_str = b64_str.split(",", 1)[1]
    
    img_bytes = base64.b64decode(b64_str)
    img = ImageOps.exif_transpose(Image.open(_io.BytesIO(img_bytes))).convert("RGB")
    arr = np.array(img, dtype=np.float32) / 255.0
    return torch.from_numpy(arr).unsqueeze(0)


def _resize_image(tensor: torch.Tensor, target_w: int, target_h: int, method: str, divisible_by: int) -> torch.Tensor:
    """Resize a [1, H, W, 3] float32 tensor to target dimensions using the given method,
    then snap the final dimensions to be divisible by `divisible_by`."""
    def snap(val, div):
        return max(div, (val // div) * div)

    tw = snap(target_w, divisible_by)
    th = snap(target_h, divisible_by)

    img_np = (tensor[0].cpu().numpy() * 255.0).clip(0, 255).astype(np.uint8)
    pil = Image.fromarray(img_np)
    src_w, src_h = pil.size

    if method == "stretch to fit":
        resized = pil.resize((tw, th), Image.LANCZOS)

    elif method == "maintain aspect ratio":
        ratio = min(tw / src_w, th / src_h)
        new_w = int(src_w * ratio)
        new_h = int(src_h * ratio)
        new_w = snap(new_w, divisible_by)
        new_h = snap(new_h, divisible_by)
        resized = pil.resize((new_w, new_h), Image.LANCZOS)

    elif method == "pad":
        ratio = min(tw / src_w, th / src_h)
        new_w = snap(int(src_w * ratio), divisible_by)
        new_h = snap(int(src_h * ratio), divisible_by)
        inner = pil.resize((new_w, new_h), Image.LANCZOS)
        resized = Image.new("RGB", (tw, th), (0, 0, 0))
        resized.paste(inner, ((tw - new_w) // 2, (th - new_h) // 2))

    elif method == "crop":
        ratio = max(tw / src_w, th / src_h)
        new_w = max(tw, round(src_w * ratio))
        new_h = max(th, round(src_h * ratio))
        inner = pil.resize((new_w, new_h), Image.LANCZOS)
        left = (new_w - tw) // 2
        top = (new_h - th) // 2
        resized = inner.crop((left, top, left + tw, top + th))

    else:
        resized = pil.resize((tw, th), Image.LANCZOS)

    arr = np.array(resized, dtype=np.float32) / 255.0
    return torch.from_numpy(arr).unsqueeze(0)


def _compress_image(tensor: torch.Tensor, crf: int) -> torch.Tensor:
    """Apply H.264 compression artefacts to a [1, H, W, 3] float32 tensor (ComfyUI image format).
    crf=0 means no compression. Uses PyAV to encode/decode a single frame in-memory."""
    if crf == 0:
        return tensor
    img = tensor[0]  # [H, W, 3]
    # Dimensions must be even for H.264
    h = (img.shape[0] // 2) * 2
    w = (img.shape[1] // 2) * 2
    img_np = (img[:h, :w] * 255.0).byte().cpu().numpy()  # uint8 [H, W, 3]

    try:
        buf = _io.BytesIO()
        container = av.open(buf, mode="w", format="mp4")
        stream = container.add_stream("libx264", rate=1)
        stream.width = w
        stream.height = h
        stream.pix_fmt = "yuv420p"
        stream.options = {"crf": str(crf), "preset": "ultrafast"}
        frame = av.VideoFrame.from_ndarray(img_np, format="rgb24")
        for pkt in stream.encode(frame):
            container.mux(pkt)
        for pkt in stream.encode(None):
            container.mux(pkt)
        container.close()

        buf.seek(0)
        container_r = av.open(buf, mode="r")
        decoded = None
        for frame_r in container_r.decode(video=0):
            decoded = frame_r.to_ndarray(format="rgb24")  # [H, W, 3]
            break
        container_r.close()

        if decoded is None:
            return tensor
        arr = torch.from_numpy(decoded.astype(np.float32) / 255.0).to(tensor.device, tensor.dtype)
        # Re-embed into original tensor shape (may have been cropped by even-rounding)
        out = tensor.clone()
        out[0, :h, :w] = arr
        return out
    except Exception as e:
        log.warning("[PromptRelay] img_compression encode/decode failed: %s", e)
        return tensor


def _build_combined_audio(timeline_data_str: str, duration_frames: int, frame_rate: float) -> dict:
    """Parses timeline JSON, loads/trims audio directly from memory using PyAV, 
    and aligns to a global timeline yielding ComfyUI's format.
    Output length explicitly mimics the timeline's duration_frames length."""
    target_sr = 44100
    total_samples = max(1, int(math.ceil(duration_frames / frame_rate * target_sr)))
    empty_audio = {"waveform": torch.zeros((1, 2, total_samples), dtype=torch.float32), "sample_rate": target_sr}

    if not timeline_data_str:
        return empty_audio

    try:
        data = json.loads(timeline_data_str)
        audio_segs = data.get("audioSegments", [])
    except Exception:
        return empty_audio

    if not audio_segs:
        return empty_audio

    out_waveform = torch.zeros((2, total_samples), dtype=torch.float32)

    for seg in audio_segs:
        buffer = None
        if seg.get("audioFile"):
            file_path = resolve_media_path(seg["audioFile"])
            if file_path is not None:
                with open(file_path, "rb") as f:
                    buffer = _io.BytesIO(f.read())
        
        if not buffer and seg.get("audioB64"):
            b64 = seg.get("audioB64")
            if "," in b64:
                b64 = b64.split(",", 1)[1]
            try:
                audio_bytes = base64.b64decode(b64)
                buffer = _io.BytesIO(audio_bytes)
            except ValueError:
                pass
                
        if not buffer:
            log.warning("[PromptRelay] Audio segment %s has no readable audio and stays silent.", seg.get("audioFile") or seg.get("id"))
            continue

        try:
            clip_frames = []
            
            # Use PyAV to decode directly from memory buffer
            with av.open(buffer) as container:
                stream = container.streams.audio[0]
                
                # Setup resampler to ensure output is 44.1kHz, Stereo, Float32 Planar
                resampler = av.AudioResampler(
                    format='fltp',
                    layout='stereo',
                    rate=target_sr,
                )
                
                for frame in container.decode(stream):
                    for resampled_frame in resampler.resample(frame):
                        # to_ndarray() on fltp gives shape (channels, samples)
                        arr = resampled_frame.to_ndarray()
                        clip_frames.append(torch.from_numpy(arr))
                
                # Flush the resampler to get any remaining samples
                for resampled_frame in resampler.resample(None):
                    arr = resampled_frame.to_ndarray()
                    clip_frames.append(torch.from_numpy(arr))

            if not clip_frames:
                continue

            # Concatenate all frame blocks along the samples dimension (dim 1)
            waveform = torch.cat(clip_frames, dim=1) # Shape: [2, total_clip_samples]

            # Calculate interactive trim boundaries
            trim_start_frames = float(seg.get("trimStart", 0))
            length_frames = float(seg.get("length", 1))
            start_frames = float(seg.get("start", 0))

            start_sample_src = int(trim_start_frames / frame_rate * target_sr)
            length_samples = int(length_frames / frame_rate * target_sr)
            end_sample_src = start_sample_src + length_samples

            if start_sample_src < 0: start_sample_src = 0
            if end_sample_src > waveform.shape[1]:
                end_sample_src = waveform.shape[1]

            actual_length = end_sample_src - start_sample_src
            if actual_length <= 0: continue

            # Extract the correct segment of the audio
            clip_waveform = waveform[:, start_sample_src:end_sample_src]

            gain = _coerce_float(seg.get("gain", 1.0), 1.0)
            if gain != 1.0:
                clip_waveform = clip_waveform * float(gain)

            # Position onto the timeline
            start_sample_dst = int(start_frames / frame_rate * target_sr)
            
            if start_sample_dst >= out_waveform.shape[1]:
                continue
                
            end_sample_dst = start_sample_dst + actual_length

            # Clip any trailing overflow so we don't index past the timeline bounds
            if end_sample_dst > out_waveform.shape[1]:
                actual_length = out_waveform.shape[1] - start_sample_dst
                clip_waveform = clip_waveform[:, :actual_length]
                end_sample_dst = start_sample_dst + actual_length
                
            if actual_length <= 0:
                continue

            # Additive composite (allows clips overlapping to sum together naturally)
            out_waveform[:, start_sample_dst:end_sample_dst] += clip_waveform

        except Exception as e:
            log.warning("[PromptRelay] Audio process error for segment %s: %s", seg.get("fileName"), e)
            continue

    return {"waveform": out_waveform.unsqueeze(0), "sample_rate": target_sr}


def _convert_to_latent_lengths(pixel_lengths, temporal_stride, latent_frames):
    """Convert pixel-space segment lengths to integer latent-space lengths using the
    largest-remainder method. Targets the full `latent_frames` when the pixel sum looks
    like full coverage (within one stride of latent_frames * stride). Otherwise targets
    round(total_pixel / temporal_stride) so partial-coverage timelines stay partial.
    """
    if not pixel_lengths:
        return []
    total_pixel = sum(pixel_lengths)
    if total_pixel <= 0:
        return [1] * len(pixel_lengths)

    naive_total = max(1, round(total_pixel / temporal_stride))
    target_total = min(latent_frames, naive_total)
    # Within one frame of full → user clearly intended full coverage; pin to latent_frames.
    if target_total >= latent_frames - 1:
        target_total = latent_frames

    exact = [p * target_total / total_pixel for p in pixel_lengths]
    result = [int(e) for e in exact]
    diff = target_total - sum(result)
    if diff > 0:
        order = sorted(range(len(exact)), key=lambda i: -(exact[i] - int(exact[i])))
        for k in range(diff):
            result[order[k % len(order)]] += 1

    # Ensure every segment has ≥ 1 latent frame (steal from the largest if needed).
    for i in range(len(result)):
        if result[i] < 1:
            max_idx = max(range(len(result)), key=lambda j: result[j])
            if result[max_idx] > 1:
                result[max_idx] -= 1
                result[i] = 1

    return result


def _encode_relay(model, clip, latent, global_prompt, local_prompts, segment_lengths, epsilon, audio_query_tokens=None):
    for name, val in (("global_prompt", global_prompt),
                      ("local_prompts", local_prompts),
                      ("segment_lengths", segment_lengths)):
        if val is None:
            raise ValueError(
                f"PromptRelay: '{name}' arrived as None. "
                "Likely causes: a stale workflow JSON saved with null, the timeline "
                "editor's web extension failing to load, or an upstream node returning None. "
                "Set the field to an empty string or fix the upstream connection."
            )

    locals_list = _normalize_local_prompts(global_prompt, local_prompts)

    arch, patch_size, temporal_stride = detect_model_type(model)

    samples = latent["samples"]
    latent_frames = samples.shape[2]
    tokens_per_frame = (samples.shape[3] // patch_size[1]) * (samples.shape[4] // patch_size[2])

    parsed_lengths = None
    if segment_lengths.strip():
        pixel_lengths = [int(float(x.strip())) for x in segment_lengths.split(",") if x.strip()]
        parsed_lengths = _convert_to_latent_lengths(pixel_lengths, temporal_stride, latent_frames)

    raw_tokenizer = get_raw_tokenizer(clip)
    full_prompt, token_ranges = map_token_indices(raw_tokenizer, global_prompt, locals_list)
    _preflight_prompt_relay_budget(raw_tokenizer, token_ranges, latent_frames, tokens_per_frame, audio_query_tokens, arch)

    log.info("[PromptRelay] Global: tokens [0:%d] (%d tokens)", token_ranges[0][0], token_ranges[0][0])
    for i, (s, e) in enumerate(token_ranges):
        log.info("[PromptRelay] Segment %d: tokens [%d:%d] (%d tokens)", i, s, e, e - s)

    conditioning = clip.encode_from_tokens_scheduled(clip.tokenize(full_prompt))

    effective_lengths = distribute_segment_lengths(len(locals_list), latent_frames, parsed_lengths)

    log.info(
        "[PromptRelay] Latent: %d frames, %d tokens/frame, segments: %s",
        latent_frames, tokens_per_frame, effective_lengths,
    )

    q_token_idx = build_segments(token_ranges, effective_lengths, epsilon, None)
    penalty_cache = {}
    mask_fn = create_mask_fn(q_token_idx, tokens_per_frame, latent_frames, penalty_cache)

    patched = model.clone()
    apply_patches(patched, arch, mask_fn, penalty_cache)

    return patched, conditioning


def _normalize_local_prompts(global_prompt: str, local_prompts: str) -> list[str]:
    raw_locals = split_local_prompts(local_prompts)
    if not raw_locals or (len(raw_locals) == 1 and not raw_locals[0]):
        raise ValueError("At least one local prompt is required.")

    global_fallback = global_prompt.strip()
    normalized = []

    for idx, prompt in enumerate(raw_locals, start=1):
        if prompt:
            normalized.append(prompt)
            continue

        if global_fallback:
            normalized.append(global_fallback)
            log.warning("[PromptRelay] Segment %d was blank; using the global prompt as fallback.", idx)
            continue

        if normalized:
            normalized.append(normalized[-1])
            log.warning("[PromptRelay] Segment %d was blank; reusing the previous segment prompt as fallback.", idx)
            continue

        raise ValueError(
            f"Timeline segment {idx} is missing a prompt. "
            "Add a prompt to that segment or set global_prompt to provide a fallback."
        )

    return normalized


def _estimate_text_context_tokens(raw_tokenizer, token_ranges) -> int:
    explicit_tokens = max((end for _, end in token_ranges), default=0)
    model_max_length = getattr(raw_tokenizer, "model_max_length", 0)
    if not isinstance(model_max_length, int) or model_max_length <= 0 or model_max_length > 8192:
        model_max_length = DEFAULT_TEXT_CONTEXT_TOKENS
    return max(DEFAULT_TEXT_CONTEXT_TOKENS, model_max_length, explicit_tokens)


def _estimate_audio_query_tokens(audio_vae, pixel_frames: int, frame_rate: float) -> int | None:
    if audio_vae is None:
        return None

    try:
        inner = getattr(audio_vae, "first_stage_model", audio_vae)
        audio_freq = int(getattr(inner, "latent_frequency_bins", 0))
        num_audio_latents = int(inner.num_of_latents_from_frames(pixel_frames, float(frame_rate)))
        if audio_freq <= 0 or num_audio_latents <= 0:
            return None
        return audio_freq * num_audio_latents
    except Exception as exc:
        log.warning("[PromptRelay] Could not estimate audio penalty budget: %s", exc)
        return None


def _estimate_ltx_scaled_video_query_tokens(latent_frames: int, tokens_per_frame: int) -> int:
    # LTXAV can hit a scaled cross-attention path that is two latent frames longer
    # than the plain video query estimate, so budget that worst case up front.
    return max(latent_frames + LTX_PROMPT_RELAY_SCALED_FRAME_PAD, 0) * max(tokens_per_frame, 0)


def _preflight_prompt_relay_budget(raw_tokenizer, token_ranges, latent_frames: int, tokens_per_frame: int, audio_query_tokens: int | None = None, arch: str | None = None):
    text_context_tokens = _estimate_text_context_tokens(raw_tokenizer, token_ranges)
    video_query_tokens = latent_frames * tokens_per_frame
    analyses = [
        estimate_penalty_matrix(video_query_tokens, text_context_tokens, "video"),
    ]
    if arch == "ltx":
        scaled_video_query_tokens = _estimate_ltx_scaled_video_query_tokens(latent_frames, tokens_per_frame)
        if scaled_video_query_tokens > video_query_tokens:
            analyses.append(estimate_penalty_matrix(scaled_video_query_tokens, text_context_tokens, "video/scaled-padded"))
    if audio_query_tokens is not None and audio_query_tokens > 0:
        analyses.append(estimate_penalty_matrix(audio_query_tokens, text_context_tokens, "audio/scaled"))

    log.info(
        "[PromptRelay] Preflight penalty budget: text_keys=%d | %s",
        text_context_tokens,
        " | ".join(describe_penalty_matrix(analysis) for analysis in analyses),
    )

    for analysis in analyses:
        enforce_penalty_matrix_budget(analysis["label"], analysis["query_tokens"], analysis["key_tokens"])


class GAPDirector(io.ComfyNode):
    """WYSIWYG timeline variant — segments and lengths come from a visual editor in the node UI."""

    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="GAPDirector",
            display_name="Geekatplay Timeline Director",
            category="Geekatplay Studio - Vladimir Chopine/Video Editor Suite",
            description=(
                "Same as Prompt Relay Encode, but local prompts and segment lengths are edited "
                "visually as draggable blocks on a timeline. The duration_frames input only sets the "
                "timeline scale (pixel space) — actual frame count is still read from the latent."
            ),
            inputs=[
                io.Model.Input("model"),
                io.Clip.Input("clip"),
                io.Vae.Input("audio_vae", optional=True, tooltip="Optional. Connect an Audio VAE to generate audio latents."),
                io.Latent.Input("optional_latent", optional=True, tooltip="Optional. Connect a latent to override the auto-generated one."),
                io.String.Input(
                    "global_prompt", multiline=True, default="",
                    tooltip="Conditions the entire video. Anchors persistent characters, objects, and scene context.",
                ),
                io.String.Input(
                    "global_prompt_input", force_input=True, multiline=True, default="", optional=True,
                    tooltip="Optional linked override for global_prompt.",
                ),
                io.Int.Input(
                    "duration_frames", default=120, min=1, max=10000, step=1,
                    tooltip="Total timeline length in pixel-space frames. Used by the editor for visual scale only.",
                ),
                io.Int.Input(
                    "duration_frames_input", force_input=True, default=0, min=0, max=10000, step=1, optional=True,
                    tooltip="Optional linked override for duration_frames.",
                ),
                io.Float.Input(
                    "duration_seconds", default=5, min=0.1, max=1000.0, step=0.01,
                    tooltip="Total timeline duration in seconds (computed/synced from frames).",
                ),
                io.Float.Input(
                    "duration_seconds_input", force_input=True, default=0.0, min=0.0, max=1000.0, step=0.01, optional=True,
                    tooltip="Optional linked override for duration_seconds.",
                ),
                io.String.Input(
                    "timeline_data", default="",
                    tooltip="JSON state of the timeline editor (auto-managed; do not edit by hand).",
                ),
                io.String.Input(
                    "timeline_data_input", force_input=True, default="", optional=True,
                    tooltip="Optional linked override for timeline_data.",
                ),
                io.Boolean.Input(
                    "use_custom_audio", default=False, optional=True,
                    tooltip="Toggle between using timeline audio (ON) and generating audio from scratch (OFF).",
                ),
                io.String.Input(
                    "local_prompts", multiline=True, default="",
                    tooltip="Auto-populated from the timeline editor.",
                ),
                io.String.Input(
                    "local_prompts_input", force_input=True, multiline=True, default="", optional=True,
                    tooltip="Optional linked override for local_prompts.",
                ),
                io.String.Input(
                    "segment_lengths", default="",
                    tooltip="Auto-populated from the timeline editor (pixel-space frame counts).",
                ),
                io.String.Input(
                    "segment_lengths_input", force_input=True, default="", optional=True,
                    tooltip="Optional linked override for segment_lengths.",
                ),
                io.Float.Input(
                    "epsilon", default=0.001, min=0.0001, max=0.99, step=0.0001,
                    tooltip="Penalty decay parameter. Values below ~0.1 all produce sharp boundaries (paper default 0.001). For softer transitions, try 0.5 or higher.",
                ),
                io.Float.Input(
                    "frame_rate", default=24, min=1, max=240, step=1, optional=True,
                    tooltip="Frames per second — only affects how time is displayed in the timeline editor when time_units is set to 'seconds'.",
                ),
                io.Float.Input(
                    "frame_rate_input", force_input=True, default=0.0, min=0.0, max=240.0, step=1, optional=True,
                    tooltip="Optional linked override for frame_rate.",
                ),
                io.Combo.Input(
                    "display_mode", options=["frames", "seconds"], default="seconds", optional=True,
                    tooltip="Display the ruler, segment ranges, length input, and total in frames or seconds. Internal storage is always pixel-space frames.",
                ),
                io.String.Input(
                    "guide_strength", default="",
                    tooltip="Auto-populated from the timeline editor (comma-separated guide strengths for image segments).",
                ),
                io.String.Input(
                    "guide_strength_input", force_input=True, default="", optional=True,
                    tooltip="Optional linked override for guide_strength.",
                ),
                io.Int.Input(
                    "custom_width", default=0, min=0, max=8192, step=1, optional=True,
                    tooltip="Target output width for all image segments. Set to 0 to use the original image width.",
                ),
                io.Int.Input(
                    "custom_width_input", force_input=True, default=0, min=0, max=8192, step=1, optional=True,
                    tooltip="Optional linked override for custom_width.",
                ),
                io.Int.Input(
                    "custom_height", default=0, min=0, max=8192, step=1, optional=True,
                    tooltip="Target output height for all image segments. Set to 0 to use the original image height.",
                ),
                io.Int.Input(
                    "custom_height_input", force_input=True, default=0, min=0, max=8192, step=1, optional=True,
                    tooltip="Optional linked override for custom_height.",
                ),
                io.Combo.Input(
                    "resize_method",
                    options=["maintain aspect ratio", "stretch to fit", "pad", "crop"],
                    default="maintain aspect ratio",
                    optional=True,
                    tooltip="How to resize image segments to fit the target dimensions.",
                ),
                io.Int.Input(
                    "divisible_by", default=32, min=1, max=256, step=1, optional=True,
                    tooltip="Snap the final output image dimensions to be divisible by this number (e.g. 32 for LTX).",
                ),
                io.Int.Input(
                    "img_compression", default=18, min=0, max=100, step=1, optional=True,
                    tooltip="H.264 CRF compression to apply to each guide image. 0 = no compression, higher = more artefacts.",
                ),
            ],
            outputs=[
                io.Model.Output(display_name="model"),
                io.Conditioning.Output(display_name="positive"),
                io.Latent.Output(display_name="video_latent", tooltip="Auto-generated LTXV empty latent (only populated when no latent is connected)."),
                io.Latent.Output(display_name="audio_latent", tooltip="Auto-generated audio latent (uses custom audio if enabled). Empty unless audio_vae is connected."),
                GuideData.Output(display_name="guide_data"),
                io.Float.Output(display_name="frame_rate", tooltip="The frame rate used for the timeline."),
                io.Audio.Output(display_name="combined_audio", tooltip="Combined timeline audio layout."),
            ],
        )

    @classmethod
    def execute(cls, model, clip, global_prompt, duration_frames, duration_seconds,
                timeline_data, local_prompts, segment_lengths, guide_strength="", epsilon=1e-3,
                frame_rate=24, display_mode="seconds",
                custom_width=768, custom_height=512, resize_method="maintain aspect ratio",
                divisible_by=32, img_compression=0, audio_vae=None, optional_latent=None,
            use_custom_audio=False, global_prompt_input=None, duration_frames_input=None,
            duration_seconds_input=None, timeline_data_input=None, local_prompts_input=None,
            segment_lengths_input=None, frame_rate_input=None, guide_strength_input=None,
            custom_width_input=None, custom_height_input=None) -> io.NodeOutput:

        global_prompt = _active_string(global_prompt, global_prompt_input)
        duration_frames = max(1, _active_int(duration_frames, duration_frames_input))
        duration_seconds = max(0.1, _active_float(duration_seconds, duration_seconds_input))
        timeline_data = _active_string(timeline_data, timeline_data_input)
        local_prompts = _active_string(local_prompts, local_prompts_input)
        segment_lengths = _active_string(segment_lengths, segment_lengths_input)
        frame_rate = max(1.0, _active_float(frame_rate, frame_rate_input))
        guide_strength = _active_string(guide_strength, guide_strength_input)
        custom_width = max(0, _active_int(custom_width, custom_width_input))
        custom_height = max(0, _active_int(custom_height, custom_height_input))
        effective_timeline_segments = 0
        try:
            effective_timeline_segments = len(json.loads(timeline_data or "{}").get("segments", []))
        except Exception:
            effective_timeline_segments = 0

        log.info(
            "[SmartTimeline] GAPDirector start | duration_frames=%d | duration_seconds=%.2f | frame_rate=%.2f | size=%dx%d | timeline_segments=%d | global_prompt_chars=%d | local_prompts_chars=%d",
            duration_frames,
            duration_seconds,
            frame_rate,
            custom_width,
            custom_height,
            effective_timeline_segments,
            len(global_prompt),
            len(local_prompts),
        )

        # --- Build guide_data from image segments FIRST (to derive output dimensions) ---
        guide_data = {"images": [], "insert_frames": [], "strengths": [], "frame_rate": frame_rate}
        derived_w, derived_h = custom_width, custom_height
        try:
            tdata = json.loads(timeline_data) if timeline_data else {}
            img_segs = [s for s in tdata.get("segments", []) if s.get("type", "image") == "image"]
            img_segs.sort(key=lambda s: s["start"])

            strengths = []
            if guide_strength.strip():
                strengths = [float(x.strip()) for x in guide_strength.split(",") if x.strip()]

            # guide_strength has one entry per image segment, including the ones skipped here
            for idx, seg in enumerate(img_segs):
                if not (seg.get("imageFile") or seg.get("imageB64")) or int(seg["start"]) >= duration_frames:
                    continue
                try:
                    tensor = _load_image_tensor(seg)
                except FileNotFoundError as missing_err:
                    log.warning(
                        "[SmartTimeline] Skipping missing guide image on segment %d (%s); "
                        "continuing with text-only guidance for that beat. Place the file in ComfyUI/input "
                        "or pick an uploaded image in the planner to lock that beat visually.",
                        idx,
                        missing_err,
                    )
                    continue

                # Apply resize
                src_h, src_w = tensor.shape[1], tensor.shape[2]

                def snap(val, div):
                    return max(div, (val // div) * div)

                if custom_width > 0 and custom_height > 0:
                    # Both dimensions set — apply selected resize_method (pad, crop, stretch, maintain AR)
                    tensor = _resize_image(tensor, custom_width, custom_height, resize_method, divisible_by)
                elif custom_width > 0:
                    # Width only — scale height from AR, snap both, then resize to exact dimensions
                    tgt_w = snap(custom_width, divisible_by)
                    tgt_h = snap(int(src_h * tgt_w / src_w), divisible_by)
                    tensor = _resize_image(tensor, tgt_w, tgt_h, "stretch to fit", divisible_by)
                elif custom_height > 0:
                    # Height only — scale width from AR, snap both, then resize to exact dimensions
                    tgt_h = snap(custom_height, divisible_by)
                    tgt_w = snap(int(src_w * tgt_h / src_h), divisible_by)
                    tensor = _resize_image(tensor, tgt_w, tgt_h, "stretch to fit", divisible_by)
                else:
                    # Both zero — keep original dimensions, just snap to divisible_by
                    tensor = _resize_image(tensor, src_w, src_h, "maintain aspect ratio", divisible_by)


                # Apply compression
                if img_compression > 0:
                    tensor = _compress_image(tensor, img_compression)

                # Record dimensions of the first processed image for latent generation
                if not guide_data["images"]:
                    derived_h = tensor.shape[1]
                    derived_w = tensor.shape[2]

                strength = strengths[idx] if idx < len(strengths) else 1.0
                guide_data["images"].append(tensor)
                guide_data["insert_frames"].append(int(seg["start"]))
                guide_data["strengths"].append(float(strength))
            
            # If no images were loaded from the timeline, create a dummy image at strength 0
            # to prevent artifacts in text-to-video mode.
            if not guide_data["images"]:
                w = derived_w if derived_w > 0 else 768
                h = derived_h if derived_h > 0 else 512
                w = (w // 32) * 32
                h = (h // 32) * 32
                
                dummy_image = torch.zeros((1, h, w, 3), dtype=torch.float32)
                guide_data["images"].append(dummy_image)
                guide_data["insert_frames"].append(0)
                guide_data["strengths"].append(0.0)
                
                derived_w = w
                derived_h = h
        except Exception as e:
            raise RuntimeError(f"[PromptRelay] Could not build the timeline image guides: {e}") from e

        # --- Auto-generate LTXV latent if none was provided ---
        if optional_latent is None:
            latent_w = max(32, (derived_w // 32) * 32)
            latent_h = max(32, (derived_h // 32) * 32)
            # LTXV temporal: ((length - 1) // 8) + 1 latent frames for length = duration_frames + 1
            latent_t = duration_frames // 8 + 1
            samples = torch.zeros(
                [1, 128, latent_t, latent_h // 32, latent_w // 32],
                device=comfy.model_management.intermediate_device(),
            )
            latent = {"samples": samples}
        else:
            latent = optional_latent

        # Audio must cover exactly the pixel frames the video latent decodes to
        _, _, temporal_stride = detect_model_type(model)
        pixel_frames = (latent["samples"].shape[2] - 1) * temporal_stride + 1
        if optional_latent is None:
            log.info(
                "[PromptRelay] Auto-generated LTXV latent: %dx%d, %d pixel frames (%d latent frames)",
                latent_w, latent_h, pixel_frames, latent_t,
            )

        audio_query_tokens = _estimate_audio_query_tokens(audio_vae, pixel_frames, float(frame_rate))

        patched, conditioning = _encode_relay(
            model, clip, latent, global_prompt, local_prompts, segment_lengths, epsilon, audio_query_tokens,
        )

        # --- Build Audio Output ---
        audio_out = _build_combined_audio(timeline_data, pixel_frames, float(frame_rate))

        # --- Audio Latent Generation ---
        audio_latent = {}
        
        if audio_vae is not None:
            # Helper to generate empty latent
            def get_empty_latent():
                # Support both raw AudioVAE objects and ComfyUI VAE wrappers.
                inner = getattr(audio_vae, "first_stage_model", audio_vae)
                z_channels = audio_vae.latent_channels
                audio_freq = inner.latent_frequency_bins
                num_audio_latents = inner.num_of_latents_from_frames(pixel_frames, float(frame_rate))
                audio_latents = torch.zeros(
                    (1, z_channels, num_audio_latents, audio_freq),
                    device=comfy.model_management.intermediate_device(),
                )
                return {"samples": audio_latents, "type": "audio"}

            if use_custom_audio:
                try:
                    if audio_out is not None:
                        # 1. Encode audio waveform into latent space
                        waveform = audio_out["waveform"]
                        if waveform.ndim == 2:
                            waveform = waveform.unsqueeze(0)
                        if waveform.ndim != 3:
                            raise ValueError(
                                f"Expected custom audio waveform with 2 or 3 dims, got shape {tuple(waveform.shape)}"
                            )

                        # Wrapped ComfyUI VAE expects (batch, samples, channels);
                        # raw AudioVAE expects a dict with waveform in (batch, channels, samples).
                        if hasattr(audio_vae, "first_stage_model"):
                            latent_samples = audio_vae.encode(waveform.movedim(1, -1))
                        else:
                            latent_samples = audio_vae.encode({
                                "waveform": waveform,
                                "sample_rate": audio_out["sample_rate"],
                            })
                        
                        if latent_samples.numel() == 0:
                            raise ValueError("Encoded audio latent is empty (0 elements).")
                        
                        # 2. Create solid mask with value 0.0 (0 means keep/use conditioning, 1 means generate noise)
                        mask = torch.full(
                            (1, latent_samples.shape[-2], latent_samples.shape[-1]), 
                            0.0, 
                            dtype=torch.float32, 
                            device=comfy.model_management.intermediate_device()
                        )
                        
                        # 3. Set Latent Noise Mask
                        audio_latent = {
                            "samples": latent_samples,
                            "type": "audio",
                            "noise_mask": mask.reshape((-1, 1, mask.shape[-2], mask.shape[-1]))
                        }
                        log.info("[PromptRelay] Generated custom audio latent with noise mask (value=0.0).")
                    else:
                        raise ValueError("No audio waveform to encode.")
                except Exception as e:
                    log.error("[PromptRelay] Failed to generate custom audio latent: %s", e)
                    raise e
            else:
                # Generate empty latent
                try:
                    audio_latent = get_empty_latent()
                    log.info("[PromptRelay] Auto-generated empty audio latent.")
                except Exception as e:
                    log.error("[PromptRelay] Could not generate empty audio latent: %s", e)
                    raise e

        return io.NodeOutput(patched, conditioning, latent, audio_latent, guide_data, float(frame_rate), audio_out)

