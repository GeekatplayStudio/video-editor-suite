# Development And Validation

## Package Identity

- Package name: `comfyui-geekatplay-video-editor-suite`
- Display name: `Geekatplay Video Editor Suite`
- Repository: `https://github.com/GeekatplayStudio/video-editor-suite`

## Validation Commands

### Python Syntax

```powershell
py -3 -m compileall .
```

### Portable ComfyUI Runtime

If you are running ComfyUI portable on Windows, the relevant interpreter may be `python_embeded\python.exe` at the drive root used by your install.

### Unit Tests

Run from the package folder. They need no GPU, models or running server. On a portable install use `python_embeded\python.exe`.

The suite checks, among other things, that every file in `workflows/` has an entry in `catalog/catalog.json` (matching `filename`) and a preview image, so rename a workflow file and its catalog entry together.

```powershell
python -m unittest discover tests
node --test tests/timeline_core.test.mjs
```

`tests/fixtures/timing.json` is shared: the Python and JavaScript timeline rules must both match it.

### Runtime Smoke Tests

The editing and export nodes were smoke-tested with synthetic `IMAGE` and `AUDIO` tensors under ComfyUI 0.49.0. The export test produced a valid MP4 with one video stream and one audio stream.

Under ComfyUI 0.50.0 all 37 workflows pass ComfyUI's prompt validation with `ComfyUI-LipSync-GAP` installed. Running Local Model Templates fills each Model Check without rendering. LipSync GAP Bridge ran on CPU through model loading and audio/video preparation, then stopped at the add-on's face detection, which needs a GPU; a GPU render was not run.

The low-VRAM workflows `13`, `14` and `15` and their three Timeline profiles (Causal Forcing 1.3B, LTX-Video 2B distilled, Wan 2.2 5B 4-step) were rendered in text-to-video and image-to-video on an RTX 3090 that other programs kept nearly full. ComfyUI's own VRAM stayed at or under about 4 GB in each run. They were not run on a 6GB or 8GB card.

## Documentation Sources

- `WORKFLOW_CATALOG.md` mirrors `catalog/catalog.json`. Nothing generates it; edit both by hand when a workflow, title or model list changes.
- The version in `pyproject.toml` (`0.1.0`) is the only version of the pack. `catalog.json` carries the same value.
- Node counts in the README come from `NODE_CLASS_MAPPINGS` in `__init__.py` (40 nodes); workflow counts come from the files in `workflows/` (37).

## Timeline Video Editor Layout

- `timeline/project.py`: project document, reference tags and frame timing. `js/timeline_editor_core.js` mirrors the timing.
- `timeline/profiles.py` and `timeline/adapters.py`: the model list and the native graph for each family. To add a model, add a profile and, if needed, an adapter. List a mode in `verified` only after rendering it and looking at the result.
- `timeline/plan.py` and `timeline/runs.py`: checks, fingerprints, scheduling, reuse and resume.
- `timeline/assembly.py` and `timeline/media.py`: file-based assembly, music mix and export.
- `js/timeline_editor*.js`: the editor. It has no build step.

## Notes For Contributors

- Keep node additions additive rather than replacing existing workflows.
- Preserve `GUIDE_DATA` for guide socket compatibility with copied example workflows.
- Favor focused validation after each edit slice instead of broad repo-wide changes.
