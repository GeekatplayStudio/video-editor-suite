import os

import folder_paths
import torch


def resolve_media_path(name):
    """Resolve an annotated, input-relative, or absolute path to a file inside the input, output, or temp folder."""
    name = str(name or "").strip()
    if not name:
        return None

    relative_name, base_dir = folder_paths.annotated_filepath(name)
    roots = [base_dir] if base_dir else [folder_paths.get_input_directory(), folder_paths.get_output_directory(), folder_paths.get_temp_directory()]
    for path in (os.path.join(roots[0], relative_name), os.path.abspath(relative_name)):
        if os.path.isfile(path) and any(folder_paths.is_within_directory(root, path) for root in roots):
            return path
    return None


def media_fingerprint(name):
    path = resolve_media_path(name)
    if path is None:
        return None
    stat = os.stat(path)
    return (path, stat.st_mtime_ns, stat.st_size)


def pad_or_trim_waveform(waveform: torch.Tensor, target_samples: int) -> torch.Tensor:
    """Set the length by cutting or appending silence, so speed and pitch stay unchanged."""
    waveform = waveform[..., :target_samples]
    return torch.nn.functional.pad(waveform, (0, target_samples - waveform.shape[-1]))


def frame_to_sample(frame: int, frame_rate: float, sample_rate: int) -> int:
    """Index of the first audio sample of a video frame."""
    return max(0, int(round(max(0, frame) / float(frame_rate) * sample_rate)))


def frame_samples(frame_count: int, frame_rate: float, sample_rate: int) -> int:
    """Audio length of a run of frames, never empty."""
    return max(1, frame_to_sample(frame_count, frame_rate, sample_rate))


def stretch_waveform(waveform: torch.Tensor, target_samples: int) -> torch.Tensor:
    """Resample [channels, samples] to target_samples by linear interpolation."""
    target_samples = max(1, int(target_samples))
    if waveform.shape[-1] == target_samples:
        return waveform
    return torch.nn.functional.interpolate(waveform.unsqueeze(0), size=target_samples, mode="linear", align_corners=False)[0]


def normalize_audio(audio: dict | None, target_rate: int) -> torch.Tensor | None:
    """First batch item of an AUDIO as finite float [channels <= 2, samples] at target_rate."""
    if not audio or "waveform" not in audio:
        return None

    waveform = audio["waveform"]
    if waveform.ndim == 2:
        waveform = waveform.unsqueeze(0)
    if waveform.ndim != 3:
        raise ValueError(f"Expected AUDIO waveform with 2 or 3 dims, got shape {tuple(waveform.shape)}")

    waveform = torch.nan_to_num(waveform[0].detach().float(), nan=0.0, posinf=0.0, neginf=0.0)[:2]
    sample_rate = int(audio.get("sample_rate", target_rate))
    if sample_rate != target_rate and waveform.shape[-1] > 0:
        waveform = stretch_waveform(waveform, round(waveform.shape[-1] * target_rate / float(sample_rate)))
    return waveform.contiguous()


def match_channels(waveform: torch.Tensor, channels: int) -> torch.Tensor:
    if waveform.shape[0] == channels:
        return waveform
    if waveform.shape[0] == 1 and channels == 2:
        return waveform.repeat(2, 1)
    return waveform[:channels]


def silence(channels: int, samples: int, device: torch.device, dtype: torch.dtype) -> torch.Tensor:
    return torch.zeros((channels, max(1, int(samples))), dtype=dtype, device=device)


def loop_waveform(waveform: torch.Tensor, target_samples: int) -> torch.Tensor:
    repeats = -(-target_samples // waveform.shape[-1])
    return waveform.repeat(1, repeats)[:, :target_samples]
