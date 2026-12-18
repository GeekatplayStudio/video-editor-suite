import torch
import torch.nn.functional as F

from .media_utils import pad_or_trim_waveform


def _frame_samples(frame_count: int, frame_rate: int, sample_rate: int) -> int:
    return max(1, int(round(max(0, frame_count) / float(frame_rate) * sample_rate)))


def _fit_waveform_samples(waveform: torch.Tensor, target_samples: int) -> torch.Tensor:
    target_samples = max(1, int(target_samples))
    if waveform.shape[-1] == target_samples:
        return waveform
    resized = F.interpolate(waveform.unsqueeze(0), size=target_samples, mode="linear", align_corners=False)
    return resized[0]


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

    @staticmethod
    def _normalize_audio(audio: dict | None, target_rate: int) -> torch.Tensor | None:
        if not audio or "waveform" not in audio:
            return None

        waveform = audio["waveform"]
        if waveform.ndim == 2:
            waveform = waveform.unsqueeze(0)
        if waveform.ndim != 3:
            raise ValueError(f"Expected AUDIO waveform with 2 or 3 dims, got shape {tuple(waveform.shape)}")

        waveform = torch.nan_to_num(waveform[0].detach().float(), nan=0.0, posinf=0.0, neginf=0.0)
        if waveform.shape[0] > 2:
            waveform = waveform[:2]

        sample_rate = int(audio.get("sample_rate", target_rate))
        if sample_rate != target_rate and waveform.shape[-1] > 0:
            target_samples = max(1, int(round(waveform.shape[-1] * target_rate / float(sample_rate))))
            waveform = _fit_waveform_samples(waveform, target_samples)

        return waveform.contiguous()

    @staticmethod
    def _match_channels(waveform: torch.Tensor, channels: int) -> torch.Tensor:
        if waveform.shape[0] == channels:
            return waveform
        if waveform.shape[0] == 1 and channels == 2:
            return waveform.repeat(2, 1)
        return waveform[:channels]

    @staticmethod
    def _silence(channels: int, samples: int, device: torch.device, dtype: torch.dtype) -> torch.Tensor:
        return torch.zeros((channels, max(1, int(samples))), dtype=dtype, device=device)

    @staticmethod
    def _repeat_audio(waveform: torch.Tensor, target_samples: int) -> torch.Tensor:
        if waveform.shape[-1] >= target_samples:
            return waveform[:, :target_samples]
        repeats = max(1, (target_samples + waveform.shape[-1] - 1) // waveform.shape[-1])
        tiled = waveform.repeat(1, repeats)
        return tiled[:, :target_samples]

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
        output_samples = _frame_samples(frame_count, frame_rate, target_rate)
        duration_seconds = float(max(0, int(frame_count)) / float(frame_rate))

        base_wave = self._normalize_audio(base_audio, target_rate)
        music_wave = self._normalize_audio(music_audio, target_rate)

        channel_count = max(
            base_wave.shape[0] if base_wave is not None else 0,
            music_wave.shape[0] if music_wave is not None else 0,
            1,
        )

        base_device = base_wave.device if base_wave is not None else music_wave.device if music_wave is not None else torch.device("cpu")
        base_dtype = base_wave.dtype if base_wave is not None else music_wave.dtype if music_wave is not None else torch.float32
        mix = self._silence(channel_count, output_samples, base_device, base_dtype)

        if base_wave is not None and float(base_audio_gain) > 0.0:
            base_wave = self._match_channels(base_wave, channel_count)
            base_wave = pad_or_trim_waveform(base_wave, output_samples)
            mix += base_wave[:, :output_samples] * float(base_audio_gain)

        start_sample = min(output_samples, _frame_samples(music_start_frame, frame_rate, target_rate))
        if int(music_end_frame) > int(music_start_frame):
            active_samples = min(
                output_samples - start_sample,
                _frame_samples(int(music_end_frame) - int(music_start_frame), frame_rate, target_rate),
            )
        else:
            active_samples = output_samples - start_sample
        active_samples = max(0, int(active_samples))

        if music_wave is not None and float(music_gain) > 0.0 and active_samples > 0:
            music_wave = self._match_channels(music_wave, channel_count)
            if playback_mode == "loop":
                music_buffer = self._repeat_audio(music_wave, active_samples)
            else:
                music_buffer = self._silence(channel_count, active_samples, mix.device, mix.dtype)
                copy_samples = min(active_samples, music_wave.shape[-1])
                music_buffer[:, :copy_samples] = music_wave[:, :copy_samples]

            mix[:, start_sample:start_sample + active_samples] += music_buffer[:, :active_samples] * float(music_gain)

        audio_output = {"waveform": mix.unsqueeze(0).contiguous(), "sample_rate": target_rate}
        return audio_output, duration_seconds