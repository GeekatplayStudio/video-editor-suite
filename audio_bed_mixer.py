import torch

from .media_utils import frame_samples, frame_to_sample, loop_waveform, match_channels, normalize_audio, pad_or_trim_waveform, silence


class GAPAudioBedMixer:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "frame_rate": ("INT", {"default": 24, "min": 1, "max": 240, "step": 1}),
                "frame_count": ("INT", {"default": 1, "min": 1, "max": 100000, "step": 1}),
                "music_start_frame": ("INT", {"default": 0, "min": 0, "max": 100000, "step": 1}),
                "music_end_frame": ("INT", {"default": 0, "min": 0, "max": 100000, "step": 1}),
                "base_audio_gain": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 4.0, "step": 0.05}),
                "music_gain": ("FLOAT", {"default": 0.35, "min": 0.0, "max": 4.0, "step": 0.05}),
                "playback_mode": (["trim", "loop"], {"default": "trim"}),
            },
            "optional": {
                "base_audio": ("AUDIO",),
                "music_audio": ("AUDIO",),
            },
        }

    RETURN_TYPES = ("AUDIO", "FLOAT")
    RETURN_NAMES = ("audio", "duration")
    FUNCTION = "mix_audio"
    CATEGORY = "Geekatplay Studio - Vladimir Chopine/Video Editor Suite"

    def mix_audio(
        self,
        frame_rate,
        frame_count,
        music_start_frame,
        music_end_frame,
        base_audio_gain,
        music_gain,
        playback_mode,
        base_audio=None,
        music_audio=None,
    ):
        target_rate = 44100
        output_samples = frame_samples(frame_count, frame_rate, target_rate)
        duration_seconds = float(max(0, int(frame_count)) / float(frame_rate))

        base_wave = normalize_audio(base_audio, target_rate)
        music_wave = normalize_audio(music_audio, target_rate)

        channel_count = max(
            base_wave.shape[0] if base_wave is not None else 0,
            music_wave.shape[0] if music_wave is not None else 0,
            1,
        )

        base_device = base_wave.device if base_wave is not None else music_wave.device if music_wave is not None else torch.device("cpu")
        base_dtype = base_wave.dtype if base_wave is not None else music_wave.dtype if music_wave is not None else torch.float32
        mix = silence(channel_count, output_samples, base_device, base_dtype)

        if base_wave is not None and float(base_audio_gain) > 0.0:
            base_wave = match_channels(base_wave, channel_count)
            base_wave = pad_or_trim_waveform(base_wave, output_samples)
            mix += base_wave[:, :output_samples] * float(base_audio_gain)

        start_sample = min(output_samples, frame_to_sample(music_start_frame, frame_rate, target_rate))
        if int(music_end_frame) > int(music_start_frame):
            active_samples = min(
                output_samples - start_sample,
                frame_samples(int(music_end_frame) - int(music_start_frame), frame_rate, target_rate),
            )
        else:
            active_samples = output_samples - start_sample
        active_samples = max(0, int(active_samples))

        if music_wave is not None and float(music_gain) > 0.0 and active_samples > 0:
            music_wave = match_channels(music_wave, channel_count)
            if playback_mode == "loop":
                music_buffer = loop_waveform(music_wave, active_samples)
            else:
                music_buffer = silence(channel_count, active_samples, mix.device, mix.dtype)
                copy_samples = min(active_samples, music_wave.shape[-1])
                music_buffer[:, :copy_samples] = music_wave[:, :copy_samples]

            mix[:, start_sample:start_sample + active_samples] += music_buffer[:, :active_samples] * float(music_gain)

        audio_output = {"waveform": mix.unsqueeze(0).contiguous(), "sample_rate": target_rate}
        return audio_output, duration_seconds