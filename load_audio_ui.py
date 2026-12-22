import folder_paths
import os
import torch
import av
from comfy_extras.nodes_audio import load as load_audio_file

from .media_utils import media_fingerprint, resolve_media_path


class GAPLoadAudioUI:
    @classmethod
    def INPUT_TYPES(s):
        files = folder_paths.get_filename_list("audio") if "audio" in folder_paths.folder_names_and_paths else []
        input_dir = folder_paths.get_input_directory()
        if not files and os.path.exists(input_dir):
            all_files = [f for f in os.listdir(input_dir) if os.path.isfile(os.path.join(input_dir, f))]
            files = sorted(folder_paths.filter_files_content_types(all_files, ["audio", "video"]))
        
        if not files or len(files) == 0:
            files = ["none"]

        return {
            "required": {
                "audio": (files, {"audio_upload": True}), # Moved to the top so it appears first
                "start_time": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 100000.0, "step": 0.01}),
                "end_time": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 100000.0, "step": 0.01}),
                "duration": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 100000.0, "step": 0.01}),
            },
            "optional": {
                "audioUI": ("AUDIO_UI",),
                "audio_input": ("STRING", {"forceInput": True}),
                "start_time_input": ("FLOAT", {"forceInput": True}),
                "end_time_input": ("FLOAT", {"forceInput": True}),
                "duration_input": ("FLOAT", {"forceInput": True}),
            }
        }

    CATEGORY = "Geekatplay Studio - Vladimir Chopine/Video Editor Suite"
    RETURN_TYPES = ("AUDIO", "FLOAT")
    RETURN_NAMES = ("audio", "duration")
    FUNCTION = "load_audio"

    @classmethod
    def VALIDATE_INPUTS(cls, audio, **kwargs):
        # Linked paths and files in the output or temp folders are not in the dropdown; load_audio resolves them
        return True

    @classmethod
    def IS_CHANGED(cls, audio, audio_input=None, **kwargs):
        return media_fingerprint(str(audio_input or "").strip() or audio)
    
    def load_audio(
        self,
        audio,
        start_time,
        end_time,
        duration,
        audio_input=None,
        start_time_input=None,
        end_time_input=None,
        duration_input=None,
        **kwargs,
    ):
        active_audio = str(audio_input or "").strip() or audio

        effective_start_time = float(start_time_input if start_time_input is not None else start_time or 0.0)
        if end_time_input is not None:
            effective_end_time = float(end_time_input or 0.0)
        elif duration_input is not None:
            effective_end_time = effective_start_time + max(0.0, float(duration_input or 0.0))
        elif float(end_time or 0.0) > 0.0:
            effective_end_time = float(end_time)
        elif float(duration or 0.0) > 0.0:
            effective_end_time = effective_start_time + max(0.0, float(duration or 0.0))
        else:
            effective_end_time = 0.0

        if active_audio == "none":
            # Nothing selected: silence for the requested span, at least 1 second
            sample_rate = 44100
            requested_duration = max(1.0, effective_end_time - effective_start_time, float(duration_input or duration or 0.0))
            waveform = torch.zeros((2, max(1, int(round(requested_duration * sample_rate)))))
        else:
            audio_path = resolve_media_path(active_audio)
            if audio_path is None:
                raise FileNotFoundError(f"GAPLoadAudioUI: audio file '{active_audio}' was not found in the ComfyUI input, output, or temp folders.")
            try:
                waveform, sample_rate = load_audio_file(audio_path)
            except (av.error.FFmpegError, ValueError) as e:
                raise ValueError(f"GAPLoadAudioUI: cannot decode audio file '{active_audio}': {e}") from e

        # Convert seconds to frames
        start_frame = int(max(0.0, effective_start_time) * sample_rate)
        if effective_end_time > 0:
            end_frame = int(max(effective_end_time, effective_start_time) * sample_rate)
            # Ensure the end_frame does not exceed the actual audio length
            end_frame = min(end_frame, waveform.shape[1])
        else:
            # 0 defaults to the end of the file
            end_frame = waveform.shape[1]
            
        # Ensure start frame stays within bounds and doesn't pass the end frame
        start_frame = min(start_frame, end_frame)
        
        # Trim the waveform tensor -> shape: [channels, time]
        trimmed_waveform = waveform[:, start_frame:end_frame]
        
        # Final safety check: if trimming resulted in zero length, give it a tiny bit of padding 
        # to prevent downstream nodes from crashing on empty tensors
        if trimmed_waveform.shape[1] == 0:
            trimmed_waveform = torch.zeros((waveform.shape[0], 1))
        
        # Format for ComfyUI's standard AUDIO type: [batch, channels, time]
        audio_output = {"waveform": trimmed_waveform.unsqueeze(0), "sample_rate": sample_rate}
        
        # Calculate the final trimmed duration in seconds as a float
        final_duration = float(trimmed_waveform.shape[1] / sample_rate)
        
        return (audio_output, final_duration)