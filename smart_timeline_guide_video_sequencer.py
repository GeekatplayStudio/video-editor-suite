import json

import torch
from comfy_extras.nodes_lt import LTXVAddGuide


class GAPSmartTimelineGuideVideoSequencer:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "positive": ("CONDITIONING",),
                "negative": ("CONDITIONING",),
                "vae": ("VAE",),
                "latent": ("LATENT",),
                "guide_frames": ("IMAGE",),
                "target_duration_frames": ("INT", {"default": 24, "min": 1, "max": 100000, "step": 1}),
                "max_guides": ("INT", {"default": 12, "min": 1, "max": 50, "step": 1}),
                "sampling_mode": (
                    [
                        "all if under limit else evenly spaced",
                        "evenly spaced",
                        "first frames",
                        "last frames",
                    ],
                    {"default": "all if under limit else evenly spaced"},
                ),
                "guide_strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}),
            },
            "optional": {
                "target_duration_frames_input": ("INT", {"forceInput": True}),
            },
        }

    RETURN_TYPES = ("CONDITIONING", "CONDITIONING", "LATENT", "INT", "STRING", "STRING")
    RETURN_NAMES = ("positive", "negative", "latent", "guides_used", "selected_frame_indices", "summary")
    FUNCTION = "apply_guides"
    CATEGORY = "Geekatplay Studio - Vladimir Chopine/Video Editor Suite"

    @staticmethod
    def _active_int(value, override=None):
        if override is not None:
            return int(override)
        return int(value)

    @staticmethod
    def _select_frame_indices(frame_count: int, max_guides: int, sampling_mode: str) -> list[int]:
        if frame_count <= 0:
            return []

        usable_guides = max(1, min(int(max_guides), 50, frame_count))
        if frame_count <= usable_guides:
            return list(range(frame_count))

        if sampling_mode == "first frames":
            return list(range(usable_guides))

        if sampling_mode == "last frames":
            start_index = max(0, frame_count - usable_guides)
            return list(range(start_index, frame_count))

        if usable_guides == 1:
            return [0]

        raw_indices = [
            int(round(step * (frame_count - 1) / float(usable_guides - 1)))
            for step in range(usable_guides)
        ]

        selected = []
        seen = set()
        for index in raw_indices:
            clamped = max(0, min(frame_count - 1, index))
            if clamped in seen:
                continue
            selected.append(clamped)
            seen.add(clamped)

        if len(selected) < usable_guides:
            for index in range(frame_count):
                if index in seen:
                    continue
                selected.append(index)
                seen.add(index)
                if len(selected) >= usable_guides:
                    break

        return selected[:usable_guides]

    @staticmethod
    def _spread_positions(selected_indices: list[int], frame_count: int, target_duration_frames: int) -> list[int]:
        if not selected_indices:
            return []

        if frame_count <= 1 or target_duration_frames <= 1:
            return [0 for _ in selected_indices]

        return [
            int(round(index * (target_duration_frames - 1) / float(frame_count - 1)))
            for index in selected_indices
        ]

    def apply_guides(
        self,
        positive,
        negative,
        vae,
        latent,
        guide_frames,
        target_duration_frames,
        max_guides,
        sampling_mode,
        guide_strength,
        target_duration_frames_input=None,
    ):
        scale_factors = vae.downscale_index_formula
        latent_image = latent["samples"].clone()

        if "noise_mask" in latent:
            noise_mask = latent["noise_mask"].clone()
        else:
            batch, _, latent_frames, _, _ = latent_image.shape
            noise_mask = torch.ones(
                (batch, 1, latent_frames, 1, 1),
                dtype=torch.float32,
                device=latent_image.device,
            )

        frame_count = int(guide_frames.shape[0]) if guide_frames is not None else 0
        if frame_count <= 0:
            raise ValueError("Smart Timeline Guide Video Sequencer expects at least one guide frame.")

        active_target_duration = max(1, self._active_int(target_duration_frames, target_duration_frames_input))
        selected_indices = self._select_frame_indices(frame_count, max_guides, sampling_mode)
        insert_positions = self._spread_positions(selected_indices, frame_count, active_target_duration)

        _, _, latent_length, latent_height, latent_width = latent_image.shape
        applied_source_indices = []
        applied_insert_positions = []
        seen_positions = set()

        for source_index, insert_frame in zip(selected_indices, insert_positions):
            if insert_frame in seen_positions:
                continue

            image = guide_frames[source_index : source_index + 1]
            image_1, encoded = LTXVAddGuide.encode(vae, latent_width, latent_height, image, scale_factors)
            frame_idx, latent_idx = LTXVAddGuide.get_latent_index(
                positive,
                latent_length,
                len(image_1),
                insert_frame,
                scale_factors,
            )

            if latent_idx + encoded.shape[2] > latent_length:
                raise ValueError(
                    "Smart Timeline Guide Video Sequencer: conditioning frames exceed the latent sequence length. "
                    "Reduce target_duration_frames or shorten the guide clip."
                )

            positive, negative, latent_image, noise_mask = LTXVAddGuide.append_keyframe(
                positive,
                negative,
                frame_idx,
                latent_image,
                noise_mask,
                encoded,
                float(guide_strength),
                scale_factors,
            )
            applied_source_indices.append(int(source_index))
            applied_insert_positions.append(int(insert_frame))
            seen_positions.add(int(insert_frame))

        guides_used = len(applied_source_indices)
        summary = (
            f"Smart Timeline Guide Video Sequencer | source_frames={frame_count} | guides_used={guides_used} | "
            f"sampling_mode={sampling_mode} | target_duration_frames={active_target_duration}"
        )
        if applied_insert_positions:
            summary += (
                f" | insert_range={applied_insert_positions[0]}-{applied_insert_positions[-1]}"
            )

        selected_frame_indices = json.dumps(
            {
                "source_indices": applied_source_indices,
                "insert_frames": applied_insert_positions,
            },
            indent=2,
        )

        return (
            positive,
            negative,
            {"samples": latent_image, "noise_mask": noise_mask},
            guides_used,
            selected_frame_indices,
            summary,
        )