import itertools
import logging
import mimetypes
import os
import re
from pathlib import Path

import torch
import numpy as np
import cv2
import folder_paths
import av
from av.video.reformatter import Colorspace, ColorRange
from server import PromptServer
from aiohttp import web
import comfy.utils

from .media_utils import media_fingerprint, pad_or_trim_waveform, resolve_media_path

PREVIEW_ROUTE = "/gap_video_suite/preview"
UPLOAD_ROUTE = "/gap_video_suite/upload_chunk"
UPLOAD_ASSET_ROUTE = "/gap_video_suite/upload_asset"


def _input_dir() -> Path:
    return Path(folder_paths.get_input_directory()).resolve()


def _safe_upload_name(filename: str) -> str:
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(str(filename or "")).name).strip("._")
    if not safe_name:
        raise web.HTTPBadRequest(text="Invalid filename")
    return safe_name


# Preview the same files the loader accepts: ComfyUI's input, output, and temp folders.
@PromptServer.instance.routes.get(PREVIEW_ROUTE)
async def custom_view(request):
    file_path = resolve_media_path(request.query.get("filename", ""))
    if file_path is not None:
        headers = {"X-Content-Type-Options": "nosniff"}
        # Uploads keep their extension, so an .html or .svg must not run on the ComfyUI origin.
        if folder_paths.is_dangerous_content_type(mimetypes.guess_type(file_path)[0]):
            headers["Content-Type"] = "application/octet-stream"
            headers["Content-Disposition"] = "attachment"
        return web.FileResponse(file_path, headers=headers)
    return web.Response(status=404, text="File not found")

# Chunked uploads are written into ComfyUI's input directory with sanitized names.
@PromptServer.instance.routes.post(UPLOAD_ROUTE)
async def upload_chunk(request):
    post = await request.post()
    file = post.get("file")
    filename = _safe_upload_name(post.get("filename"))
    chunk_index = int(post.get("chunk_index", 0))
    total_chunks = int(post.get("total_chunks", 1))

    if file is None or not hasattr(file, "file"):
        raise web.HTTPBadRequest(text="Missing upload chunk")
    if chunk_index < 0 or total_chunks < 1 or chunk_index >= total_chunks:
        raise web.HTTPBadRequest(text="Invalid chunk metadata")

    file_path = _input_dir() / filename
    # Chunks collect in a .part file, so an existing input with this name is only replaced by a complete upload
    part_path = file_path.with_name(filename + ".part")
    with open(part_path, "ab" if chunk_index > 0 else "wb") as f:
        f.write(file.file.read())

    if chunk_index == total_chunks - 1:
        os.replace(part_path, file_path)
        return web.json_response({"name": filename})
    return web.json_response({"status": "ok"})


@PromptServer.instance.routes.post(UPLOAD_ASSET_ROUTE)
async def upload_asset(request):
    post = await request.post()
    file = post.get("file")

    if file is None or not hasattr(file, "file"):
        raise web.HTTPBadRequest(text="Missing upload file")

    filename = _safe_upload_name(getattr(file, "filename", ""))
    file_path = _input_dir() / filename

    with open(file_path, "wb") as output:
        output.write(file.file.read())

    return web.json_response({"name": filename})


class GAPLoadVideoUI:
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "video": ("STRING", {"default": ""}),
                "start_time": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 100000.0, "step": 0.01}),
                "end_time": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 100000.0, "step": 0.01}),
                "duration": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 100000.0, "step": 0.01}),
                "start_frame": ("INT", {"default": 0, "min": 0, "max": 10000000, "step": 1}),
                "end_frame": ("INT", {"default": 0, "min": 0, "max": 10000000, "step": 1}),
                "duration_frames": ("INT", {"default": 0, "min": 0, "max": 10000000, "step": 1}),  
                "resize_method": (["maintain aspect ratio", "stretch to fit", "pad", "crop"], {"default": "maintain aspect ratio"}),                
                "custom_width": ("INT", {"default": 0, "min": 0, "max": 100000, "step": 8, "tooltip": "Custom width. 0 means original width."}),
                "custom_height": ("INT", {"default": 0, "min": 0, "max": 100000, "step": 8, "tooltip": "Custom height. 0 means original height."}),
                "frame_rate": ("INT", {"default": 24, "min": 1, "max": 120, "step": 1, "tooltip": "Force the video to a specific frame rate for extraction."}),
                "display_mode": (["seconds", "frames"], {"default": "seconds"}),
                "crop_x": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 1.0, "step": 0.001}),
                "crop_y": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 1.0, "step": 0.001}),
                "crop_w": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.001}),
                "crop_h": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.001}),
            }
        }

    RETURN_TYPES = ("IMAGE", "AUDIO", "FLOAT", "INT")
    RETURN_NAMES = ("images", "audio", "duration", "frame_count")
    FUNCTION = "load_video"
    CATEGORY = "Geekatplay Studio - Vladimir Chopine/Video Editor Suite"

    @classmethod
    def IS_CHANGED(cls, video, **kwargs):
        return media_fingerprint(video)

    def load_video(self, video, frame_rate, display_mode, start_time, end_time, duration, start_frame, end_frame, duration_frames, custom_width=0, custom_height=0, resize_method="maintain aspect ratio", crop_x=0.0, crop_y=0.0, crop_w=1.0, crop_h=1.0, **kwargs):
        if not video:
            # Return blank defaults if no video is loaded
            empty_image = torch.zeros((1, 512, 512, 3), dtype=torch.float32)
            empty_audio = {"waveform": torch.zeros((1, 1, 44100)), "sample_rate": 44100}
            return (empty_image, empty_audio, 0.0, 0)

        # 1. Resolve path inside ComfyUI's input, output, or temp folders
        video_path = resolve_media_path(video)
        if video_path is None:
            raise FileNotFoundError(f"Video file not found in the ComfyUI input, output, or temp folders: {video}")

        # Open container to read streams and metadata
        container = av.open(video_path)

        # Determine video stream and duration
        video_stream = container.streams.video[0] if len(container.streams.video) > 0 else None
        video_duration = 0
        if video_stream and video_stream.duration and video_stream.time_base:
            video_duration = float(video_stream.duration * video_stream.time_base)
        elif container.duration:
            # Matroska/WebM only stores the duration on the container
            video_duration = container.duration / av.time_base

        # Determine exact bounds based on frontend mode
        if display_mode == "frames":
            fr = float(frame_rate) if frame_rate > 0 else 24.0
            actual_start_time = float(start_frame) / fr
            actual_end_time = float(end_frame) / fr if (end_frame > 0 and end_frame > start_frame) else video_duration
        else:
            actual_start_time = start_time
            actual_end_time = end_time if (end_time > 0 and end_time > start_time) else video_duration

        if actual_end_time <= 0:
            actual_end_time = float('inf') # Fallback if duration is unknown
        elif video_duration > 0:
            actual_end_time = min(actual_end_time, video_duration)

        orig_w = video_stream.codec_context.width if video_stream else 512
        orig_h = video_stream.codec_context.height if video_stream else 512

        # Seek to the nearest keyframe before the start; the first frame also carries the display rotation
        decoded = ()
        rotation = 0
        if video_stream:
            video_stream.thread_type = "AUTO" # Enable multithreaded decoding
            if video_stream.time_base:
                seek_pts = int(actual_start_time / float(video_stream.time_base))
            else:
                seek_pts = int(actual_start_time * av.time_base)
            container.seek(seek_pts, stream=video_stream, backward=True)

            decoded = container.decode(video_stream)
            first_frame = next(decoded, None)
            if first_frame is not None:
                # Phones store portrait video as landscape frames plus a counterclockwise display rotation
                rotation = round(first_frame.rotation / 90) % 4
                decoded = itertools.chain((first_frame,), decoded)
        if rotation % 2:
            orig_w, orig_h = orig_h, orig_w

        # Determine correct colorspace and color range for PyAV conversion to prevent color shift
        # Improve fallback heuristic to check both dimensions (e.g. 720x1280 vertical video is HD)
        src_colorspace = Colorspace.ITU709 if max(orig_w, orig_h) >= 720 else Colorspace.ITU601
        src_color_range = ColorRange.MPEG

        if video_stream and video_stream.codec_context:
            cc = video_stream.codec_context

            c_space = getattr(cc, 'colorspace', getattr(cc, 'color_space', None))
            if c_space and hasattr(c_space, 'name') and c_space.name != "UNSPECIFIED":
                src_colorspace = c_space
            elif c_space and isinstance(c_space, str) and "unspecified" not in c_space.lower():
                src_colorspace = c_space
            elif isinstance(c_space, int) and c_space not in (0, 2): # PyAV returns plain AVCOL_SPC values; 0 is RGB, 2 is unspecified
                src_colorspace = c_space

            c_range = getattr(cc, 'color_range', None)
            if c_range and hasattr(c_range, 'name') and c_range.name != "UNSPECIFIED":
                src_color_range = c_range
            elif c_range and isinstance(c_range, str) and "unspecified" not in c_range.lower():
                src_color_range = c_range

        # Omit dst_colorspace so swscale defaults naturally for RGB output
        # (passing it can cause the YUV matrix to be applied incorrectly). RGB is always full range.
        reformat_args = {"src_colorspace": src_colorspace, "src_color_range": src_color_range, "dst_color_range": ColorRange.JPEG}

        target_w = custom_width if custom_width > 0 else orig_w
        target_h = custom_height if custom_height > 0 else orig_h

        target_w = target_w - (target_w % 2)
        target_h = target_h - (target_h % 2)

        # Calculate manual crop from interactive UI first
        manual_crop_left = int(orig_w * crop_x)
        manual_crop_top = int(orig_h * crop_y)
        manual_crop_right = orig_w - int(orig_w * (crop_x + crop_w))
        manual_crop_bottom = orig_h - int(orig_h * (crop_y + crop_h))

        # Ensure we don't crop more than the image
        manual_crop_left = max(0, min(manual_crop_left, orig_w - 1))
        manual_crop_top = max(0, min(manual_crop_top, orig_h - 1))
        manual_crop_right = max(0, min(manual_crop_right, orig_w - manual_crop_left - 1))
        manual_crop_bottom = max(0, min(manual_crop_bottom, orig_h - manual_crop_top - 1))

        # After manual crop, the new original dimensions are:
        cropped_orig_w = orig_w - manual_crop_left - manual_crop_right
        cropped_orig_h = orig_h - manual_crop_top - manual_crop_bottom

        # If no custom width/height is provided, use the cropped original dimensions
        if custom_width == 0:
            target_w = cropped_orig_w
            target_w = target_w - (target_w % 2)
        if custom_height == 0:
            target_h = cropped_orig_h
            target_h = target_h - (target_h % 2)

        scale_w, scale_h = target_w, target_h
        pad_left = pad_right = pad_top = pad_bottom = 0
        crop_left = crop_right = crop_top = crop_bottom = 0

        if custom_width > 0 or custom_height > 0:
            if resize_method == "maintain aspect ratio" or resize_method == "pad":
                ratio = min(target_w / cropped_orig_w, target_h / cropped_orig_h)
                scale_w = int(cropped_orig_w * ratio)
                scale_h = int(cropped_orig_h * ratio)
                scale_w = scale_w - (scale_w % 2)
                scale_h = scale_h - (scale_h % 2)

                if resize_method == "pad":
                    pad_x = target_w - scale_w
                    pad_y = target_h - scale_h
                    pad_left = pad_x // 2
                    pad_right = pad_x - pad_left
                    pad_top = pad_y // 2
                    pad_bottom = pad_y - pad_top
                else:
                    target_w, target_h = scale_w, scale_h

            elif resize_method == "crop":
                ratio = max(target_w / cropped_orig_w, target_h / cropped_orig_h)
                scale_w = max(target_w, round(cropped_orig_w * ratio))
                scale_h = max(target_h, round(cropped_orig_h * ratio))

                crop_x = scale_w - target_w
                crop_y = scale_h - target_h
                crop_left = crop_x // 2
                crop_right = crop_x - crop_left
                crop_top = crop_y // 2
                crop_bottom = crop_y - crop_top

            elif resize_method == "stretch to fit":
                scale_w, scale_h = target_w, target_h

        # 2. Extract Video Frames (PyAV) as uint8; a held frame repeats the same array
        frames = []

        if video_stream:
            # Custom sampling to force specific framerate
            frame_interval = 1.0 / float(frame_rate) if frame_rate > 0 else 1.0/24.0
            expected_target_time = actual_start_time
            slot = 0
            time_tolerance = 1e-3 # Matroska timestamps are rounded to 1 ms
            last_frame_time = None

            alloc_end_time = actual_end_time if actual_end_time != float('inf') else video_duration
            expected_frames = 0
            if alloc_end_time > 0:
                duration_to_extract = alloc_end_time - actual_start_time
                if duration_to_extract > 0:
                    expected_frames = int(np.ceil(duration_to_extract / frame_interval)) + 2

            pbar = comfy.utils.ProgressBar(expected_frames) if expected_frames > 0 else None

            for frame in decoded:
                frame_time = frame.time
                if frame_time is None:
                    frame_time = float(frame.pts * float(video_stream.time_base)) if frame.pts and video_stream.time_base else 0.0

                if frame_time < actual_start_time - time_tolerance:
                    continue

                # Add a slight buffer (interval) to ensure we evaluate the boundary correctly
                if frame_time > actual_end_time + frame_interval:
                    break

                # Fix PyAV color shift by forcing proper colorspace and range conversion
                if reformat_args is not None:
                    try:
                        frame = frame.reformat(format="rgb24", **reformat_args)
                    except Exception as e:
                        logging.warning("[GAPLoadVideoUI] Color conversion failed, using PyAV defaults: %s", e)
                        reformat_args = None
                frame_rgb = frame.to_ndarray(format='rgb24')
                if rotation:
                    frame_rgb = np.ascontiguousarray(np.rot90(frame_rgb, rotation))

                # Apply interactive crop first
                if manual_crop_left > 0 or manual_crop_top > 0 or manual_crop_right > 0 or manual_crop_bottom > 0:
                    frame_rgb = frame_rgb[manual_crop_top:orig_h-manual_crop_bottom, manual_crop_left:orig_w-manual_crop_right, :]

                # Now resize to the scaled dimensions
                if scale_w != cropped_orig_w or scale_h != cropped_orig_h:
                    frame_rgb = cv2.resize(frame_rgb, (scale_w, scale_h), interpolation=cv2.INTER_AREA)

                if crop_left > 0 or crop_top > 0 or crop_right > 0 or crop_bottom > 0:
                    frame_rgb = frame_rgb[crop_top:scale_h-crop_bottom, crop_left:scale_w-crop_right, :]
                if pad_left > 0 or pad_top > 0 or pad_right > 0 or pad_bottom > 0:
                    frame_rgb = np.pad(frame_rgb, ((pad_top, pad_bottom), (pad_left, pad_right), (0, 0)), mode='constant', constant_values=0)

                # Duplicate or skip frames based on timestamps to meet the forced frame rate.
                # Strictly less than actual_end_time, so the boundary does not add one extra frame.
                last_frame_time = frame_time
                while expected_target_time <= frame_time + time_tolerance and expected_target_time < actual_end_time - 1e-5:
                    frames.append(frame_rgb)
                    if pbar:
                        pbar.update(1)
                    slot += 1
                    expected_target_time = actual_start_time + slot * frame_interval

            # The last decoded frame is still on screen for the output slots that fall inside its own duration
            if frames:
                last_frame_end = last_frame_time + (1.0 / float(video_stream.average_rate) if video_stream.average_rate else frame_interval)
                while expected_target_time < actual_end_time - 1e-5 and expected_target_time + frame_interval / 2 <= last_frame_end + time_tolerance:
                    frames.append(frames[-1])
                    slot += 1
                    expected_target_time = actual_start_time + slot * frame_interval

            if actual_end_time == float('inf'):
                actual_end_time = expected_target_time

        # Convert frames to ComfyUI Image standard format [N, H, W, C], float32, range 0.0-1.0
        frame_count = len(frames)
        if frames:
            image_tensor = torch.empty((frame_count, *frames[0].shape), dtype=torch.float32)
            for index, frame_rgb in enumerate(frames):
                image_tensor[index] = torch.from_numpy(frame_rgb)
            image_tensor.div_(255.0)
        else:
            # Fallback for an empty slice
            image_tensor = torch.zeros((1, 512, 512, 3), dtype=torch.float32)
        del frames

        # Output accurate final duration in seconds
        final_duration_sec = float(max(0.0, actual_end_time - actual_start_time))
        if frame_count == 0 and final_duration_sec > 0:
            # Fallback estimation only if PyAV completely failed to decode a valid chunk
            calc_fr = float(frame_rate) if frame_rate > 0 else 24.0
            frame_count = int(np.floor(final_duration_sec * calc_fr))

        # 3. Extract Audio (PyAV), cut or padded to the length of the returned frames
        audio_seconds = frame_count / float(frame_rate) if frame_count > 0 else final_duration_sec
        audio_dict = {"waveform": torch.zeros((1, 1, max(1, int(round(audio_seconds * 44100))))), "sample_rate": 44100}

        if len(container.streams.audio) > 0:
            try:
                audio_stream = container.streams.audio[0]
                audio_stream.thread_type = "AUTO"
                sample_rate = getattr(audio_stream, 'rate', 44100) or 44100

                # We must seek again on the container specifically for the audio stream
                if audio_stream.time_base:
                    seek_pts = int(actual_start_time / float(audio_stream.time_base))
                else:
                    seek_pts = int(actual_start_time * av.time_base)

                container.seek(seek_pts, stream=audio_stream, backward=True)

                # Resample to standard float planar format (fltp)
                resampler = av.AudioResampler(format='fltp')

                audio_data = []
                first_frame_time = None

                for frame in container.decode(audio_stream):
                    frame_time = frame.time
                    if frame_time is None:
                        frame_time = float(frame.pts * float(audio_stream.time_base)) if frame.pts and audio_stream.time_base else 0.0

                    # Give a small 1-second buffer to ensure we catch end frames
                    if frame_time > actual_end_time + 1.0:
                        break

                    if first_frame_time is None:
                        first_frame_time = frame_time

                    for r_frame in resampler.resample(frame):
                        audio_data.append(r_frame.to_ndarray())

                if audio_data:
                    waveform = torch.from_numpy(np.concatenate(audio_data, axis=1)).float()

                    start_sample = int((actual_start_time - (first_frame_time or 0.0)) * sample_rate)
                    if start_sample < 0:
                        # The audio track starts later than the requested range
                        waveform = torch.nn.functional.pad(waveform, (-start_sample, 0))
                        start_sample = 0

                    target_samples = max(1, int(round(audio_seconds * sample_rate)))
                    waveform = pad_or_trim_waveform(waveform[:, start_sample:], target_samples)
                    audio_dict = {"waveform": waveform.unsqueeze(0), "sample_rate": sample_rate}

            except Exception as e:
                # Catch gracefully without breaking the pipeline execution
                logging.warning("[GAPLoadVideoUI] Audio track extraction skipped or failed: %s", e)

        # Always close container to free up system memory lock
        container.close()

        return (image_tensor, audio_dict, final_duration_sec, frame_count)
