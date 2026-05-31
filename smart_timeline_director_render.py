import json
import logging

from .ltx_director import GAPDirector


log = logging.getLogger(__name__)


class GAPSmartTimelineDirectorRender:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "model": ("MODEL",),
                "clip": ("CLIP",),
                "epsilon": ("FLOAT", {"default": 0.001, "min": 0.0001, "max": 0.99, "step": 0.0001}),
                "use_custom_audio": ("BOOLEAN", {"default": False}),
                "resize_method": (
                    ["maintain aspect ratio", "stretch to fit", "pad", "crop"],
                    {"default": "maintain aspect ratio"},
                ),
                "divisible_by": ("INT", {"default": 32, "min": 1, "max": 256, "step": 1}),
                "img_compression": ("INT", {"default": 18, "min": 0, "max": 100, "step": 1}),
            },
            "optional": {
                "audio_vae": ("VAE",),
                "optional_latent": ("LATENT",),
                "global_prompt_input": ("STRING", {"forceInput": True}),
                "negative_prompt_input": ("STRING", {"forceInput": True}),
                "duration_frames_input": ("INT", {"forceInput": True}),
                "duration_seconds_input": ("FLOAT", {"forceInput": True}),
                "timeline_data_input": ("STRING", {"forceInput": True}),
                "local_prompts_input": ("STRING", {"forceInput": True}),
                "segment_lengths_input": ("STRING", {"forceInput": True}),
                "frame_rate_input": ("FLOAT", {"forceInput": True}),
                "guide_strength_input": ("STRING", {"forceInput": True}),
                "custom_width_input": ("INT", {"forceInput": True}),
                "custom_height_input": ("INT", {"forceInput": True}),
            },
        }

    RETURN_TYPES = ("MODEL", "CONDITIONING", "LATENT", "LATENT", "GUIDE_DATA", "FLOAT", "AUDIO", "CONDITIONING")
    RETURN_NAMES = ("model", "positive", "video_latent", "audio_latent", "guide_data", "frame_rate", "combined_audio", "negative")
    FUNCTION = "render"
    CATEGORY = "Geekatplay Studio/Video Editor Suite"

    @staticmethod
    def _coerce_int(value, default=0):
        try:
            return int(value)
        except Exception:
            return int(default)

    @staticmethod
    def _coerce_float(value, default=0.0):
        try:
            return float(value)
        except Exception:
            return float(default)

    @classmethod
    def _parse_timeline_payload(cls, timeline_data_input):
        timeline_text = str(timeline_data_input or "").strip()
        if not timeline_text:
            raise ValueError(
                "Smart Timeline Director Render: no timeline_data_input was provided. "
                "Connect GAPSmartTimelineDirectorBridge or use a Director-ready contract."
            )

        try:
            payload = json.loads(timeline_text)
        except Exception as exc:
            raise ValueError(f"Smart Timeline Director Render: invalid timeline_data_input JSON - {exc}") from exc

        if not isinstance(payload, dict):
            raise ValueError("Smart Timeline Director Render: timeline_data_input must be a JSON object.")

        segments = payload.get("segments", [])
        if not isinstance(segments, list) or not segments:
            raise ValueError(
                "Smart Timeline Director Render: timeline_data_input has no segments. "
                "The selected contract is not Director-ready."
            )

        return timeline_text, payload, segments

    @classmethod
    def _derive_duration_frames(cls, segments):
        latest_end = 0
        for segment in segments:
            if not isinstance(segment, dict):
                continue
            start = max(0, cls._coerce_int(segment.get("start", 0), 0))
            length = max(0, cls._coerce_int(segment.get("length", segment.get("duration_frames", 0)), 0))
            latest_end = max(latest_end, start + length)
        return latest_end

    @staticmethod
    def _derive_local_prompts(segments):
        prompts = []
        for segment in segments:
            if not isinstance(segment, dict):
                continue
            prompt = str(segment.get("prompt", "") or "").strip()
            if prompt:
                prompts.append(prompt)
        return " | ".join(prompts)

    @classmethod
    def _derive_segment_lengths(cls, segments):
        lengths = []
        for segment in segments:
            if not isinstance(segment, dict):
                continue
            length = max(0, cls._coerce_int(segment.get("length", segment.get("duration_frames", 0)), 0))
            if length > 0:
                lengths.append(str(length))
        return ",".join(lengths)

    @staticmethod
    def _has_audio_segments(timeline_payload):
        if not isinstance(timeline_payload, dict):
            return False
        audio_segments = timeline_payload.get("audioSegments", [])
        return isinstance(audio_segments, list) and any(isinstance(segment, dict) for segment in audio_segments)

    def render(
        self,
        model,
        clip,
        epsilon,
        use_custom_audio,
        resize_method,
        divisible_by,
        img_compression,
        audio_vae=None,
        optional_latent=None,
        global_prompt_input=None,
        negative_prompt_input=None,
        duration_frames_input=None,
        duration_seconds_input=None,
        timeline_data_input=None,
        local_prompts_input=None,
        segment_lengths_input=None,
        frame_rate_input=None,
        guide_strength_input=None,
        custom_width_input=None,
        custom_height_input=None,
    ):
        timeline_text, timeline_payload, segments = self._parse_timeline_payload(timeline_data_input)

        derived_duration_frames = max(1, self._derive_duration_frames(segments))
        duration_frames = max(1, self._coerce_int(duration_frames_input, derived_duration_frames))

        raw_frame_rate = self._coerce_float(frame_rate_input, 0.0)
        raw_duration_seconds = self._coerce_float(duration_seconds_input, 0.0)

        if raw_frame_rate <= 0.0 and raw_duration_seconds > 0.0:
            raw_frame_rate = float(duration_frames / raw_duration_seconds)
        frame_rate = max(1.0, raw_frame_rate or 24.0)

        if raw_duration_seconds <= 0.0:
            raw_duration_seconds = float(duration_frames / frame_rate)
        duration_seconds = max(0.1, raw_duration_seconds)

        global_prompt = str(global_prompt_input or "")
        negative_prompt = str(negative_prompt_input or "").strip()
        local_prompts = str(local_prompts_input or "").strip() or self._derive_local_prompts(segments)
        segment_lengths = str(segment_lengths_input or "").strip() or self._derive_segment_lengths(segments)
        guide_strength = str(guide_strength_input or "")
        custom_width = max(0, self._coerce_int(custom_width_input, 0))
        custom_height = max(0, self._coerce_int(custom_height_input, 0))
        has_audio_segments = self._has_audio_segments(timeline_payload)
        effective_use_custom_audio = bool(use_custom_audio or (audio_vae is not None and has_audio_segments))

        log.info(
            "[SmartTimeline] GAPSmartTimelineDirectorRender | duration_frames=%d | duration_seconds=%.2f | "
            "frame_rate=%.2f | size=%dx%d | timeline_segments=%d | timeline_audio_segments=%d | use_custom_audio=%s | "
            "local_prompts_chars=%d | negative_prompt_chars=%d",
            duration_frames,
            duration_seconds,
            frame_rate,
            custom_width,
            custom_height,
            len(segments),
            len(timeline_payload.get("audioSegments", [])) if isinstance(timeline_payload.get("audioSegments", []), list) else 0,
            effective_use_custom_audio,
            len(local_prompts),
            len(negative_prompt),
        )

        negative_conditioning = clip.encode_from_tokens_scheduled(clip.tokenize(negative_prompt))

        result = GAPDirector.execute(
            model=model,
            clip=clip,
            global_prompt=global_prompt,
            duration_frames=duration_frames,
            duration_seconds=duration_seconds,
            timeline_data=timeline_text,
            local_prompts=local_prompts,
            segment_lengths=segment_lengths,
            guide_strength=guide_strength,
            epsilon=epsilon,
            frame_rate=frame_rate,
            display_mode="seconds",
            custom_width=custom_width,
            custom_height=custom_height,
            resize_method=resize_method,
            divisible_by=divisible_by,
            img_compression=img_compression,
            audio_vae=audio_vae,
            optional_latent=optional_latent,
            use_custom_audio=effective_use_custom_audio,
        )
        return (*result.result, negative_conditioning)