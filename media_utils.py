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
