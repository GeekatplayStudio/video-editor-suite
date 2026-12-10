import os

import folder_paths
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image, ImageOps


class GAPSmartTimelineFirstLastGuidePrep:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "first_frame_path": ("STRING", {"default": ""}),
                "last_frame_path": ("STRING", {"default": ""}),
                "target_duration_frames": ("INT", {"default": 24, "min": 1, "max": 100000, "step": 1}),
                "custom_width": ("INT", {"default": 0, "min": 0, "max": 8192, "step": 1}),
                "custom_height": ("INT", {"default": 0, "min": 0, "max": 8192, "step": 1}),
                "first_strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}),
                "last_strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}),
            },
            "optional": {
                "first_frame_path_input": ("STRING", {"forceInput": True}),
                "last_frame_path_input": ("STRING", {"forceInput": True}),
                "target_duration_frames_input": ("INT", {"forceInput": True}),
                "custom_width_input": ("INT", {"forceInput": True}),
                "custom_height_input": ("INT", {"forceInput": True}),
            },
        }

    RETURN_TYPES = ("IMAGE", "INT", "INT", "INT", "FLOAT", "FLOAT", "STRING")
    RETURN_NAMES = (
        "multi_input",
        "num_images",
        "insert_frame_1",
        "insert_frame_2",
        "strength_1",
        "strength_2",
        "summary",
    )
    FUNCTION = "prepare_guides"
    CATEGORY = "Geekatplay Studio - Vladimir Chopine/Video Editor Suite"

    @staticmethod
    def _active_string(value, override=None):
        if isinstance(override, str) and override.strip():
            return override.strip()
        return str(value or "").strip()

    @staticmethod
    def _active_int(value, override=None):
        if override is not None:
            return int(override)
        return int(value)

    @staticmethod
    def _resolve_path(path: str) -> str:
        if not path:
            return ""
        if os.path.exists(path):
            return path
        try:
            annotated = folder_paths.get_annotated_filepath(path)
            if os.path.exists(annotated):
                return annotated
        except Exception:
            pass
        input_path = os.path.join(folder_paths.get_input_directory(), path)
        if os.path.exists(input_path):
            return input_path
        return path

    @staticmethod
    def _target_size(custom_width: int, custom_height: int, source_width: int, source_height: int) -> tuple[int, int]:
        if custom_width > 0 and custom_height > 0:
            return custom_width, custom_height
        if custom_width > 0:
            target_height = max(1, int(round(source_height * custom_width / float(max(1, source_width)))))
            return custom_width, target_height
        if custom_height > 0:
            target_width = max(1, int(round(source_width * custom_height / float(max(1, source_height)))))
            return target_width, custom_height
        return source_width, source_height

    @classmethod
    def _load_image(cls, path: str, custom_width: int, custom_height: int) -> torch.Tensor:
        resolved_path = cls._resolve_path(path)
        if not os.path.exists(resolved_path):
            raise FileNotFoundError(f"Smart Timeline First/Last Guide Prep: image file not found: {path}")

        image = Image.open(resolved_path)
        image = ImageOps.exif_transpose(image).convert("RGB")
        image_np = np.array(image).astype(np.float32) / 255.0
        image_tensor = torch.from_numpy(image_np).unsqueeze(0)

        source_height = int(image_tensor.shape[1])
        source_width = int(image_tensor.shape[2])
        target_width, target_height = cls._target_size(custom_width, custom_height, source_width, source_height)

        if target_width != source_width or target_height != source_height:
            nchw = image_tensor.permute(0, 3, 1, 2)
            resized = F.interpolate(nchw, size=(target_height, target_width), mode="bilinear", align_corners=False)
            image_tensor = resized.permute(0, 2, 3, 1).contiguous()

        return image_tensor.contiguous()

    def prepare_guides(
        self,
        first_frame_path,
        last_frame_path,
        target_duration_frames,
        custom_width,
        custom_height,
        first_strength,
        last_strength,
        first_frame_path_input=None,
        last_frame_path_input=None,
        target_duration_frames_input=None,
        custom_width_input=None,
        custom_height_input=None,
    ):
        active_first_path = self._active_string(first_frame_path, first_frame_path_input)
        active_last_path = self._active_string(last_frame_path, last_frame_path_input)
        active_duration_frames = max(1, self._active_int(target_duration_frames, target_duration_frames_input))
        active_width = max(0, self._active_int(custom_width, custom_width_input))
        active_height = max(0, self._active_int(custom_height, custom_height_input))

        if not active_first_path or not active_last_path:
            raise ValueError(
                "Smart Timeline First/Last Guide Prep expects both first_frame_path and last_frame_path."
            )

        first_image = self._load_image(active_first_path, active_width, active_height)
        last_image = self._load_image(active_last_path, active_width, active_height)

        target_height = max(int(first_image.shape[1]), int(last_image.shape[1]))
        target_width = max(int(first_image.shape[2]), int(last_image.shape[2]))

        if int(first_image.shape[1]) != target_height or int(first_image.shape[2]) != target_width:
            first_image = self._load_image(active_first_path, target_width, target_height)
        if int(last_image.shape[1]) != target_height or int(last_image.shape[2]) != target_width:
            last_image = self._load_image(active_last_path, target_width, target_height)

        multi_input = torch.cat((first_image, last_image), dim=0).contiguous()
        insert_frame_1 = 0
        insert_frame_2 = max(0, active_duration_frames - 1)

        summary = (
            f"Smart Timeline First/Last Guide Prep | images=2 | duration_frames={active_duration_frames} | "
            f"insert_frames={insert_frame_1},{insert_frame_2} | output={target_width}x{target_height}"
        )

        return multi_input, 2, insert_frame_1, insert_frame_2, float(first_strength), float(last_strength), summary