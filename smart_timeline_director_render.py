import json
import logging
import os

from .ltx_director import GAPDirector
from .smart_timeline_planner import contiguous_segment_lengths


log = logging.getLogger(__name__)


IMAGE_GUIDE_FALLBACK_PROMPT = "guided motion following the reference image"
TIMELINE_FALLBACK_PROMPT = "cinematic scene with natural motion"


def _looks_like_data_uri(value):
    if not isinstance(value, str):
        return False
    return value.startswith("data:") or value.startswith("/view?")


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
                "timeline_plan_input": ("STRING", {"forceInput": True}),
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
    CATEGORY = "Geekatplay Studio - Vladimir Chopine/Video Editor Suite"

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
    def _parse_timeline_plan(cls, timeline_plan_input):
        plan_text = str(timeline_plan_input or "").strip()
        if not plan_text:
            return "", None

        try:
            payload = json.loads(plan_text)
        except Exception as exc:
            raise ValueError(f"Smart Timeline Director Render: invalid timeline_plan_input JSON - {exc}") from exc

        if isinstance(payload, list):
            payload = {"segments": payload}
        if not isinstance(payload, dict):
            raise ValueError("Smart Timeline Director Render: timeline_plan_input must be a JSON object.")

        return plan_text, payload

    @staticmethod
    def _lane_count(lane_exports, key):
        if not isinstance(lane_exports, dict):
            return 0
        entries = lane_exports.get(key, [])
        return len(entries) if isinstance(entries, list) else 0

    @classmethod
    def _non_director_lane_error(cls, timeline_plan_payload):
        if not isinstance(timeline_plan_payload, dict):
            return ""

        lane_exports = timeline_plan_payload.get("lane_exports", {})
        director_count = cls._lane_count(lane_exports, "director_shots")
        if director_count > 0:
            return ""

        first_last_count = cls._lane_count(lane_exports, "first_last_frame_shots")
        if first_last_count > 0:
            return (
                "Smart Timeline Director Render only renders Director-compatible t2v/i2v shots. "
                "This plan currently routes to the first/last-frame lane. "
                "Use GAPSmartTimelinePlanner's first_last_frame_shots output with "
                "GAPSmartTimelineHandoffBridge + GAPSmartTimelineFirstLastGuidePrep, then continue in "
                "Geekatplay Video Editor Suite - Smart Timeline FFLF Lane.json. "
                "The raw generic alternatives are LTX I2V First Last Frame 2 Stage Workflow v6.json and "
                "LTX I2V First Last Frame 3 Stage Workflow v6.json."
            )

        guide_video_count = cls._lane_count(lane_exports, "guide_video_shots")
        if guide_video_count > 0:
            return (
                "Smart Timeline Director Render only renders Director-compatible t2v/i2v shots. "
                "This plan currently routes to the guide-video lane. "
                "Use GAPSmartTimelinePlanner's guide_video_shots output with "
                "GAPSmartTimelineHandoffBridge + GAPSmartTimelineGuideVideoPrep, then continue in "
                "Geekatplay Video Editor Suite - Smart Timeline V2V Lane.json."
            )

        return ""

    @staticmethod
    def _build_director_segment(segment):
        mode = str(segment.get("mode", "") or "").strip().lower()
        director_type = str(segment.get("director_type", "image" if mode == "i2v" else "text") or "text").strip().lower()
        director_segment = {
            "id": str(segment.get("id", "") or "segment"),
            "start": max(0, int(segment.get("start", 0) or 0)),
            "length": max(1, int(segment.get("length", segment.get("duration_frames", 1)) or 1)),
            "prompt": str(segment.get("prompt", "") or ""),
            "type": director_type,
        }

        if director_type == "image":
            image_path = str(segment.get("image", "") or "").strip()
            if image_path:
                if _looks_like_data_uri(image_path):
                    director_segment["imageB64"] = image_path
                else:
                    director_segment["imageFile"] = image_path

        return director_segment

    @staticmethod
    def _build_audio_segment(track):
        payload = {
            "id": str(track.get("id", "") or "audio"),
            "kind": str(track.get("kind", "music") or "music"),
            "start": max(0, int(track.get("start", 0) or 0)),
            "length": max(1, int(track.get("length", 1) or 1)),
            "trimStart": max(0, int(track.get("trim_start", track.get("trimStart", 0)) or 0)),
            "gain": float(1.0 if track.get("gain") is None else track["gain"]),
        }

        label = str(track.get("label", "") or "").strip()
        if label:
            payload["label"] = label

        segment_id = str(track.get("segment_id", track.get("segmentId", "")) or "").strip()
        if segment_id:
            payload["segmentId"] = segment_id

        asset = str(track.get("audio", track.get("asset", "")) or "").strip()
        if asset:
            if _looks_like_data_uri(asset):
                payload["audioB64"] = asset
            else:
                payload["audioFile"] = asset
                payload["fileName"] = os.path.basename(asset)

        return payload

    @classmethod
    def _director_payload_from_plan(cls, timeline_plan_payload):
        if not isinstance(timeline_plan_payload, dict):
            return None

        plan_segments = timeline_plan_payload.get("segments", [])
        if not isinstance(plan_segments, list) or not plan_segments:
            return None

        director_segments = []
        image_guide_strengths = []
        for segment in plan_segments:
            if not isinstance(segment, dict):
                continue
            mode = str(segment.get("mode", "") or "").strip().lower()
            if mode not in {"t2v", "i2v"}:
                continue
            director_segments.append(cls._build_director_segment(segment))
            if mode == "i2v":
                guide_strength = segment.get("guide_strength")
                image_guide_strengths.append(f"{float(1.0 if guide_strength is None else guide_strength):.2f}")

        if not director_segments:
            return None

        audio_tracks = timeline_plan_payload.get("audio_tracks", [])
        if not isinstance(audio_tracks, list):
            audio_tracks = []
        audio_segments = [cls._build_audio_segment(track) for track in audio_tracks if isinstance(track, dict)]

        defaults = timeline_plan_payload.get("defaults", {}) if isinstance(timeline_plan_payload.get("defaults"), dict) else {}
        timeline_payload = {
            "segments": director_segments,
            "audioSegments": audio_segments,
        }
        duration_frames = max(1, int(timeline_plan_payload.get("duration_frames", 0) or cls._derive_duration_frames(director_segments)))
        return {
            "timeline_text": json.dumps(timeline_payload, indent=2),
            "timeline_payload": timeline_payload,
            "segments": director_segments,
            "duration_frames": duration_frames,
            "duration_seconds": float(timeline_plan_payload.get("duration_seconds", 0.0) or 0.0),
            "frame_rate": float(timeline_plan_payload.get("frame_rate", 0.0) or 0.0),
            "global_prompt": str(defaults.get("prompt", "") or ""),
            "negative_prompt": str(defaults.get("negative_prompt", "") or "").strip(),
            "local_prompts": " | ".join(str(segment.get("prompt", "") or "").strip() for segment in director_segments if str(segment.get("prompt", "") or "").strip()),
            "segment_lengths": contiguous_segment_lengths(director_segments, duration_frames),
            "guide_strength": ",".join(image_guide_strengths),
            "custom_width": max(0, int(defaults.get("width", 0) or 0)),
            "custom_height": max(0, int(defaults.get("height", 0) or 0)),
        }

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

    @staticmethod
    def _split_local_prompts(local_prompts):
        text = str(local_prompts or "")
        if not text:
            return []
        return [part.strip() for part in text.split("|")]

    @classmethod
    def _resolve_local_prompts(cls, segments, global_prompt, local_prompts):
        if not isinstance(segments, list) or not segments:
            return str(local_prompts or "").strip()

        provided_prompts = cls._split_local_prompts(local_prompts)
        global_fallback = str(global_prompt or "").strip()
        image_only = all(
            str(segment.get("type", segment.get("director_type", "text")) or "").strip().lower() == "image"
            for segment in segments
            if isinstance(segment, dict)
        )
        neutral_fallback = IMAGE_GUIDE_FALLBACK_PROMPT if image_only else TIMELINE_FALLBACK_PROMPT

        resolved_prompts = []
        for index, segment in enumerate(segments, start=1):
            if not isinstance(segment, dict):
                continue

            segment_prompt = str(segment.get("prompt", "") or "").strip()
            provided_prompt = provided_prompts[index - 1] if index - 1 < len(provided_prompts) else ""
            prompt = segment_prompt or provided_prompt

            if prompt:
                resolved_prompts.append(prompt)
                continue

            if global_fallback:
                resolved_prompts.append(global_fallback)
                log.warning("[SmartTimeline] Segment %d prompt was blank; using the global prompt as fallback.", index)
                continue

            if resolved_prompts:
                resolved_prompts.append(resolved_prompts[-1])
                log.warning("[SmartTimeline] Segment %d prompt was blank; reusing the previous segment prompt.", index)
                continue

            resolved_prompts.append(neutral_fallback)
            log.warning(
                "[SmartTimeline] Segment %d prompt was blank and no global prompt was provided; using a neutral fallback prompt.",
                index,
            )

        return " | ".join(resolved_prompts)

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
        timeline_plan_input=None,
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
        _plan_text, timeline_plan_payload = self._parse_timeline_plan(timeline_plan_input)
        plan_render = self._director_payload_from_plan(timeline_plan_payload)
        using_full_plan = plan_render is not None

        if using_full_plan:
            timeline_text = plan_render["timeline_text"]
            timeline_payload = plan_render["timeline_payload"]
            segments = plan_render["segments"]
            derived_duration_frames = max(1, int(plan_render["duration_frames"]))
        else:
            lane_error = self._non_director_lane_error(timeline_plan_payload)
            if lane_error:
                raise ValueError(lane_error)
            timeline_text, timeline_payload, segments = self._parse_timeline_payload(timeline_data_input)
            derived_duration_frames = max(1, self._derive_duration_frames(segments))

        if using_full_plan:
            # When the full planner manifest is Director-compatible, the planner values are the
            # source of truth. Do not let the selected-shot bridge links collapse the render back
            # to one segment's duration or prompt bundle.
            duration_frames = max(1, int(plan_render["duration_frames"]))
            raw_frame_rate = self._coerce_float(plan_render["frame_rate"], 0.0)
            raw_duration_seconds = self._coerce_float(plan_render["duration_seconds"], 0.0)
        else:
            duration_frames = max(1, self._coerce_int(duration_frames_input, 0) or derived_duration_frames)
            raw_frame_rate = self._coerce_float(frame_rate_input, 0.0)
            raw_duration_seconds = self._coerce_float(duration_seconds_input, 0.0)

        if raw_frame_rate <= 0.0 and raw_duration_seconds > 0.0:
            raw_frame_rate = float(duration_frames / raw_duration_seconds)
        frame_rate = max(1.0, raw_frame_rate or 24.0)

        if raw_duration_seconds <= 0.0:
            raw_duration_seconds = float(duration_frames / frame_rate)
        duration_seconds = max(0.1, raw_duration_seconds)

        if using_full_plan:
            global_prompt = str(plan_render["global_prompt"] or "")
            negative_prompt = str(plan_render["negative_prompt"] or "").strip()
            local_prompts = self._resolve_local_prompts(segments, global_prompt, plan_render["local_prompts"])
            segment_lengths = str(plan_render["segment_lengths"] or "").strip() or self._derive_segment_lengths(segments)
            guide_strength = str(plan_render["guide_strength"] or "")
            custom_width = max(0, int(plan_render["custom_width"] or 0))
            custom_height = max(0, int(plan_render["custom_height"] or 0))
        else:
            global_prompt = str(global_prompt_input or "")
            negative_prompt = str(negative_prompt_input or "").strip()
            local_prompts = self._resolve_local_prompts(segments, global_prompt, local_prompts_input)
            segment_lengths = str(segment_lengths_input or "").strip() or self._derive_segment_lengths(segments)
            guide_strength = str(guide_strength_input or "")
            custom_width = max(0, self._coerce_int(custom_width_input, 0))
            custom_height = max(0, self._coerce_int(custom_height_input, 0))
        has_audio_segments = self._has_audio_segments(timeline_payload)
        effective_use_custom_audio = bool(use_custom_audio or (audio_vae is not None and has_audio_segments))

        log.info(
            "[SmartTimeline] GAPSmartTimelineDirectorRender | source=%s | duration_frames=%d | duration_seconds=%.2f | "
            "frame_rate=%.2f | size=%dx%d | timeline_segments=%d | timeline_audio_segments=%d | use_custom_audio=%s | "
            "local_prompts_chars=%d | negative_prompt_chars=%d",
            "full_plan" if using_full_plan else "selected_contract",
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