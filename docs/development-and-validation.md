# Development And Validation

## Package Identity

- Package name: `comfyui-geekatplay-video-editor-suite`
- Display name: `Geekatplay Video Editor Suite`
- Repository: `https://github.com/GeekatplayStudio/video-editor-suite`

## Validation Commands

### Python Syntax

```powershell
py -3 -m compileall "O:\ComfyUI\custom_nodes\ComfyUI-Geekatplay-VideoEditorSuite"
```

### Portable ComfyUI Runtime

If you are running ComfyUI portable on Windows, the relevant interpreter may be `python_embeded\python.exe` at the drive root used by your install.

### Unit Tests

Run from the package folder. They need no GPU, models or running server.

```powershell
python -m unittest discover tests
node --test tests/timeline_core.test.mjs
```

`tests/fixtures/timing.json` is shared: the Python and JavaScript timeline rules must both match it.

### Runtime Smoke Tests

The editing and export nodes were smoke-tested with synthetic `IMAGE` and `AUDIO` tensors under the ComfyUI runtime environment. The export test produced a valid MP4 with one video stream and one audio stream.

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
