from .load_video_ui import GAPLoadVideoUI
from .media_utils import media_fingerprint


class GAPSmartTimelineGuideVideoPrep:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "guide_video_path": ("STRING", {"default": ""}),
                "target_duration_frames": ("INT", {"default": 24, "min": 1, "max": 100000, "step": 1}),
                "frame_rate": ("FLOAT", {"default": 24.0, "min": 1.0, "max": 240.0, "step": 1.0}),
                "custom_width": ("INT", {"default": 0, "min": 0, "max": 8192, "step": 1}),
                "custom_height": ("INT", {"default": 0, "min": 0, "max": 8192, "step": 1}),
                "resize_method": (["maintain aspect ratio", "stretch to fit", "pad", "crop"], {"default": "maintain aspect ratio"}),
            },
            "optional": {
                "guide_video_path_input": ("STRING", {"forceInput": True}),
                "target_duration_frames_input": ("INT", {"forceInput": True}),
                "frame_rate_input": ("FLOAT", {"forceInput": True}),
                "custom_width_input": ("INT", {"forceInput": True}),
                "custom_height_input": ("INT", {"forceInput": True}),
            },
        }

    RETURN_TYPES = ("IMAGE", "AUDIO", "FLOAT", "INT", "STRING", "STRING")
    RETURN_NAMES = ("images", "audio", "duration", "frame_count", "guide_video_path", "summary")
    FUNCTION = "prepare_guide_video"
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
    def _active_float(value, override=None):
        if override is not None:
            return float(override)
        return float(value)

    @classmethod
    def IS_CHANGED(cls, guide_video_path, guide_video_path_input=None, **kwargs):
        return media_fingerprint(cls._active_string(guide_video_path, guide_video_path_input))

    def prepare_guide_video(
        self,
        guide_video_path,
        target_duration_frames,
        frame_rate,
        custom_width,
        custom_height,
        resize_method,
        guide_video_path_input=None,
        target_duration_frames_input=None,
        frame_rate_input=None,
        custom_width_input=None,
        custom_height_input=None,
    ):
        active_path = self._active_string(guide_video_path, guide_video_path_input)
        active_duration_frames = max(1, self._active_int(target_duration_frames, target_duration_frames_input))
        active_frame_rate = max(1.0, self._active_float(frame_rate, frame_rate_input))
        active_width = max(0, self._active_int(custom_width, custom_width_input))
        active_height = max(0, self._active_int(custom_height, custom_height_input))

        if not active_path:
            raise ValueError("Smart Timeline Guide Video Prep expects a guide_video_path.")

        loader = GAPLoadVideoUI()
        images, audio, duration_seconds, frame_count = loader.load_video(
            video=active_path,
            frame_rate=int(round(active_frame_rate)),
            display_mode="frames",
            start_time=0.0,
            end_time=0.0,
            duration=0.0,
            start_frame=0,
            end_frame=active_duration_frames,
            duration_frames=active_duration_frames,
            custom_width=active_width,
            custom_height=active_height,
            resize_method=resize_method,
            crop_x=0.0,
            crop_y=0.0,
            crop_w=1.0,
            crop_h=1.0,
        )

        output_height = int(images.shape[1]) if getattr(images, "ndim", 0) >= 3 else 0
        output_width = int(images.shape[2]) if getattr(images, "ndim", 0) >= 3 else 0
        summary = (
            f"Smart Timeline Guide Video Prep | path={active_path} | target_frames={active_duration_frames} | "
            f"loaded_frames={frame_count} | fps={int(round(active_frame_rate))} | output={output_width}x{output_height}"
        )

        return images, audio, duration_seconds, int(frame_count), active_path, summary