# Getting Started

## Quick Start (`install_or_update.bat` + Workflow Browser)

1. Place `ComfyUI-Geekatplay-VideoEditorSuite` inside `ComfyUI/custom_nodes`.
2. Run **`install_or_update.bat`** with one of the options below. It finds ComfyUI's Python (`python_embeded` or `.venv`), installs `requirements.txt`, `huggingface_hub` and `psutil` without changing PyTorch (skipped if ComfyUI is still using that Python), then runs `setup_models.py`.
   - No option: install the Python packages, then list which MiniMax H3 files are missing. Nothing is downloaded and LTX-2.5 files are not checked.
   - `--check-only`: no pip; list missing MiniMax H3 and LTX-2.5 files.
   - `--deps-only`: Python packages only; skip the model step.
   - `--download-h3`: Python packages, then download the 7 missing MiniMax H3 files (24GB and 8GB sets) from `Comfy-Org/MiniMax-H3`.
   - `--download-h3-8gb`: Python packages, then download only the 5 files the 8GB workflow needs.
   - `--download-ltx25`: Python packages, then download the 5 LTX-2.5 files from the gated `Lightricks/LTX-2.5` repo. Accept its license on Hugging Face and run `hf auth login` first.
   - `--download-all`: Python packages, then download every missing MiniMax H3 and LTX-2.5 file.
   - `--models-root PATH`, `--python PATH`, `--no-pause`: use another models folder or Python, or exit without waiting for a key.
3. Install **ComfyUI-KJNodes** if you will open the LTX Director, LTX I2V First/Last or Smart Timeline render workflows (9 workflows). `install.bat` clones it; `install_or_update.bat` does not.
4. Restart ComfyUI and click **Templates** in the action bar (or use **Geekatplay > Geekatplay Templates** in the top menu, or open `workflows/00 - Geekatplay Video Editor Suite - Master Workflow Catalog.json`) to browse all **34 workflows** with VRAM badges, category filters and one-click loading.

Tested with ComfyUI 0.49.0 and 0.50.0, frontend 1.62.3. `pyproject.toml` declares `requires-comfyui = ">=0.35.0"`; other versions were not tested.

> **MiniMax H3 License Note:** MiniMax H3 open weights are governed by the MiniMax H3 Community License (non-commercial local use vs. commercial and regional restrictions). Check official license terms before commercial use.

### Models no installer downloads

You must get these yourself. Each workflow's note lists the exact folder.

- Workflows `07` and `12`: MiniMax Music 3 (`minimax_music3_dit_int8_convrot`, `minimax_music3_text_encoder_pruned_int8_convrot`, `minimax_music3_dav`).
- Workflow `12`: `qwen3.5_9b_w4a8_gptq`, `minimax_h3_image_pruned_int8_convrot`, `minimax_h3_image_vae_fp16`.
- Workflow `09`: `fastvideo_fasth3_8step_v2_pruned_int8_convrot`.
- Workflow `10`: the Wan 2.2 14B high-noise and low-noise fp8 models, the two LightX2V 4-step LoRAs, `umt5_xxl_fp8_e4m3fn_scaled` and `wan_2.1_vae`.
- Workflow `13`: `causal_forcing-framewise` (`TalmajM/causal_forcing_framewise_ComfyUI_repackaged`), `umt5_xxl_fp8_e4m3fn_scaled` and `wan_2.1_vae`.
- Workflow `14`: `ltxv-2b-0.9.8-distilled-fp8` (`Lightricks/LTX-Video`) and `t5xxl_fp8_e4m3fn_scaled`.
- Workflow `15`: `wan2.2_ti2v_5B_fp16`, `wan2.2_vae`, `Wan2_2_5B_FastWanFullAttn_lora_rank_128_bf16` (`Kijai/WanVideo_comfy`) and `umt5_xxl_fp8_e4m3fn_scaled`.
- Workflows `06` and `09`: a bypassed, optional LoRA loader. No file is needed unless you enable it.
- LipSync GAP Bridge: `models/latentsync/latentsync_unet.pt` from `ByteDance/LatentSync-1.6` and the SD VAE `models/vae/vae-ft-mse-840000-ema-pruned.safetensors`, plus the separate `ComfyUI-LipSync-GAP` add-on.

## LTX-2.3 Files, ffmpeg And ComfyUI-KJNodes With `install.bat`

1. Copy `ComfyUI-Geekatplay-VideoEditorSuite` into `ComfyUI/custom_nodes`.
2. Close ComfyUI before the first install so files are not locked.
3. Open the package folder and run `install.bat`.
4. Wait for the script to install Python packages, ffmpeg, `ComfyUI-KJNodes` and the LTX-2.3 model files (a large download).
5. Restart ComfyUI.

To install only the Python packages and ffmpeg (no KJNodes, no models):

```bat
install.bat --deps-only
```

To install only `ComfyUI-KJNodes` and the LTX-2.3 files later (no pip; ffmpeg is still checked unless you add `--skip-ffmpeg`):

```bat
install.bat --models-only
```

## What `install.bat` Adds

`install.bat` installs the Python dependencies listed in `requirements.txt`, finds ffmpeg or downloads it (and sets the `VHS_FORCE_FFMPEG_PATH` and `IMAGEIO_FFMPEG_EXE` user variables), clones `ComfyUI-KJNodes` into `ComfyUI/custom_nodes` (needs `git`), installs its `requirements.txt` when Python is writable, and places these files into your ComfyUI `models` folder:

- `models/checkpoints/ltx-2.3-22b-dev-fp8.safetensors`
- `models/text_encoders/gemma_3_12B_it_fp4_mixed.safetensors`
- `models/text_encoders/ltx-2.3_text_projection_bf16.safetensors`
- `models/vae/LTX23_audio_vae_bf16.safetensors`
- `models/vae/LTX23_video_vae_bf16.safetensors`
- `models/vae/taeltx2_3.safetensors`
- `models/latent_upscale_models/ltx-2.3-spatial-upscaler-x2-1.1.safetensors`
- `models/latent_upscale_models/ltx-2.3-spatial-upscaler-x1.5-1.0.safetensors`
- `models/loras/ltx-2.3-22b-distilled-lora-384.safetensors`
- `models/loras/ltx2/ltx-2.3-22b-distilled-lora-dynamic_fro09_avg_rank_105_bf16.safetensors`

The last path is created as an alias of the previous LoRA. The shipped LTX workflows (`LTX 2.5 ...` and the Smart Timeline render lanes) load `vae/taeltx2_3.safetensors` from this set and keep a loader for the aliased LoRA bypassed. The other files are for your own LTX-2.3 graphs; the LTX-2.5 files these workflows use come from `install_or_update.bat --download-ltx25`.

The LTX workflows use `VAELoaderKJ` and `LazySwitchKJ` from `ComfyUI-KJNodes` and report a missing node pack if it is not installed.

## First Launch Checklist

1. Start ComfyUI after the installer finishes.
2. Confirm that the `Geekatplay Studio - Vladimir Chopine/Video Editor Suite` and `Geekatplay/VideoSuite` categories appear in the node picker.
3. Load one of the four editorial workflows (Clip Editor Export, Full Edit Chain, Overlay Showcase, Transition Showcase) first if you want to validate the suite without touching AI models.
4. Use the LTX workflows after that if you want the timeline-guided generation path.
5. If pip was skipped because ComfyUI was open, close ComfyUI and rerun `install_or_update.bat --deps-only` before opening the LTX workflows.

## First Workflow To Open

To browse every workflow in the suite visually with VRAM tiers and descriptions, click **🎬 Geekatplay Templates** in the top menu bar or open:

- `workflows/00 - Geekatplay Video Editor Suite - Master Workflow Catalog.json`

For the MiniMax H3, 8GB Low-VRAM and LTX-2.5 workflows, see **[WORKFLOW_CATALOG.md](../WORKFLOW_CATALOG.md)**.

If you want the broadest LTX-2.5 Director starting point on one canvas, load:

- `workflows/Geekatplay Video Editor Suite - LTX 2.5 Director Lab.json`

If you want to start with a multi-clip edit, load:

- `workflows/Geekatplay Video Editor Suite - Transition Showcase.json`

If you want to start with a layered picture-in-picture or overlay edit, load:

- `workflows/Geekatplay Video Editor Suite - Overlay Showcase.json`

If you want the longer transition -> clip edit -> text FX -> export pipeline, load:

- `workflows/Geekatplay Video Editor Suite - Full Edit Chain.json`

If you want to draft a mixed-mode manifest before building the generation graph, load:

- `workflows/Geekatplay Video Editor Suite - Smart Timeline Planner.json`

If you want that same mixed-mode planner surface to render the currently selected Director-compatible shot, load:

- `workflows/Geekatplay Video Editor Suite - Smart Timeline Director Render.json`

If that render workflow finishes too fast and you want planner-only diagnostics for the Director lane, load:

- `workflows/Geekatplay Video Editor Suite - Smart Timeline Director Debug.json`

If you want a focused reusable guide-video lane for smart-timeline `v2v` shots, load:

- `workflows/Geekatplay Video Editor Suite - Smart Timeline V2V Lane.json`

If you want to start with a single-clip trim and export workflow, load:

- `workflows/Geekatplay Video Editor Suite - Clip Editor Export.json`

The four editorial workflows (Transition Showcase, Overlay Showcase, Full Edit Chain, Clip Editor Export) are the fastest way to confirm that `GAPLoadVideoUI`, `GAPClipEditor`, `GAPLayerComposer`, `GAPTransitionComposer`, `GAPMotionTextFX`, and `GAPVideoExporter` are all wired correctly. They do not require checkpoints, VAEs, or text encoders.

## Timeline Video Editor

Open `workflows/Geekatplay Video Editor Suite - Timeline Video Editor - Unified Local Generate.json`, or add **Geekatplay Video Timeline Editor** to an empty canvas.

The timeline reads from top to bottom: shots with their first and last frames, time in seconds and frames, transitions, prompts with their reference images, and music. The play controls sit under it, then the preview and the details of the selected shot.

1. **Choose a model** in the *Video model* list. **Model files…** shows what each one needs and the folder it belongs in. Models marked *not render-tested* follow ComfyUI's reference workflow but have not been rendered with this suite.
2. **Add shots** with **+** at the end of the timeline, remove one with its **✕**, and drag shots to reorder them. Set a length by dragging the arrow at either side or typing frames or seconds. *Ripple* moves later shots; *Roll* moves one cut and keeps the film's length.
3. **Write prompts.** Click a shot's prompt. Add images there, type `@` to mention one, and choose which image is the first or last frame. Timeline thumbnails are previews only.
4. **Choose transitions, if you want any.** Click **+ Transition** under a cut and write how one shot becomes the next. The model renders that as a *generated bridge* if it can; crossfades, wipes and slides are edits. *Keep project length* uses frames from both sides of the cut, and *Overlap shots* shortens the film.
5. **Add music, if you want any.** Drag to move it and drag its edges to trim. Press `M` while playing to add markers, then drag cuts onto them with *Snap* on.
6. **Generate.** Shots render one at a time through ComfyUI's queue, so other jobs still get their turn. You can close the browser; the run continues on the server.

Each run is saved in `output/Geekatplay/VideoEditorSuite/<project>/<run>`:

- `segments`: one file per shot, in order
- `final`: the finished film
- `raw`: full clips kept so that later runs can reuse them
- `run.manifest.json`: settings, seeds, files and checksums

Generate again after an edit and only changed shots render. Music and edit effects never cause a new render. A new order only renders generated bridges and shots that start from the previous shot's last frame. **Resume** in the *Results* tab finishes a stopped run as it was when it started.

**Shot lengths and models.** Models render fixed frame counts and some run at their own frame rate. The editor shows what will be rendered. Surplus frames are trimmed, and speed is kept when frame rates differ. Models that can only end on an image at the very last frame have the clip stretched to fit instead.

**Moving a project.** *Export* saves a zip with the project and its media. *Import* opens that zip, a project JSON file, or a Smart Timeline Planner plan.

**Keyboard.** `Space` plays, arrow keys step one frame (`Shift` for one second), `Home` and `End` jump, `Alt` with left or right moves a shot, `Enter` opens it, `Delete` removes it, and `Ctrl+Z` and `Ctrl+Y` undo and redo.

## Overlay Showcase Walkthrough

1. Open `Geekatplay Video Editor Suite - Overlay Showcase.json`.
2. Load the main clip into the left `GAPLoadVideoUI` node.
3. Load the overlay clip into the right `GAPLoadVideoUI` node.
4. Tune `GAPLayerComposer` for `overlay_start_frame`, `overlay_end_frame`, `overlay_scale`, `position`, `opacity`, `blend_mode`, and `audio_ducking`.
5. Use `playback_mode=hold last` for stable picture-in-picture overlays or `loop` when the overlay clip should repeat.
6. Add the finishing title in `GAPMotionTextFX` after the layer composite so the text sits on top of the final combined frame.
7. Queue the workflow to export the overlay edit.

## Recommended First Pass: Clip Editing Only

1. Open `Geekatplay Video Editor Suite - Clip Editor Export.json`.
2. In `GAPLoadVideoUI`, either choose a file already in `ComfyUI/input` or upload one through the node UI.
3. Leave `display_mode` on seconds if you want to trim by time, or switch to frames if you want exact frame counts.
4. Set only the trim you need first. Keep `custom_width` and `custom_height` at `0` if you want the source resolution.
5. In `GAPClipEditor`, start with just `trim_start_frame`, `trim_end_frame`, and `playback_speed`.
6. Add `loop_count`, `reverse`, `ping_pong`, `frame_blend`, and audio fades only after the basic trim behaves correctly.
7. In `GAPVideoExporter`, keep `container=mp4`, `video_codec=auto`, `pixel_format=auto`, and `preset=medium` for the first test render.
8. Queue the workflow and confirm that the output lands under `ComfyUI/output/Geekatplay/VideoEditorSuite`.

## Transition Showcase Walkthrough

1. Open `Geekatplay Video Editor Suite - Transition Showcase.json`.
2. In the left `GAPLoadVideoUI`, upload or choose the first clip.
3. In the right `GAPLoadVideoUI`, upload or choose the second clip.
4. Keep both loaders on the same `frame_rate` so the transition and audio timing stay predictable.
5. Tune `GAPTransitionComposer` for `transition_type`, `transition_frames`, and any hold frames before or after the transition.
6. Use `resize_mode` to decide which source clip controls the final frame size inside the transition.
7. Tune `GAPMotionTextFX` only after the transition feels correct. Start with overlay text first, then add freeze or speed ramps.
8. Queue the workflow to export a preview file into `ComfyUI/output/Geekatplay/VideoEditorSuite`.

## Clip Editor Export Walkthrough

1. Open `Geekatplay Video Editor Suite - Clip Editor Export.json`.
2. Load one source clip with `GAPLoadVideoUI`.
3. Adjust `GAPClipEditor` for trim range, playback speed, looping, ping-pong playback, frame blending, audio gain, and fades.
4. Keep `trim_end_frame=0` if you want to use the rest of the clip after the start frame.
5. Use `frame_blend` only when `playback_speed` is not `1.0`; otherwise it has no visible effect.
6. Queue the workflow to export the edited clip.

## Full Edit Chain Walkthrough

1. Open `Geekatplay Video Editor Suite - Full Edit Chain.json`.
2. Load the first and second source clips with the two `GAPLoadVideoUI` nodes.
3. Tune `GAPTransitionComposer` for the transition style and overlap.
4. Tune `GAPClipEditor` for trim, retime, loop, or fade behavior on the combined clip.
5. Tune `GAPMotionTextFX` for text overlays, freeze inserts, and speed ramps. Its text field burns titles into the existing frames only; it does not control generated scene content.
6. Tune `GAPVideoExporter` last, because container and codec changes do not affect editorial timing.
7. Queue the workflow to export the final composite clip.

## LTX Workflow Quick Start

1. Run `install_or_update.bat --download-ltx25` for the LTX-2.5 files and `install.bat` for `ComfyUI-KJNodes` and `taeltx2_3.safetensors`.
2. Open one of the LTX workflows from `workflows/`.
3. Read the note inside that workflow before queueing anything.
4. Confirm that the loader nodes inside the workflow point at the downloaded transformer, text encoder, VAEs and upscaler.
5. If you swap in your own files, keep them in the same ComfyUI model folder type so the workflow structure stays valid.

## Choose The Right LTX Starting Workflow

1. Open `Geekatplay Video Editor Suite - LTX 2.5 Director Lab.json` when you want the compatibility-safe expanded Director canvas plus an in-canvas map to the companion LTX workflows.
2. Open `Geekatplay Video Editor Suite - LTX 2.5 Director (Subgraphs).json` when you want the same Director canvas packaged as subgraphs.
3. Open `Geekatplay Video Editor Suite - LTX 2.5 I2V First-Last (2-Stage).json` or `... (3-Stage).json` when you want a dedicated image-to-video, first/last-frame, or sparse multi-keyframe canvas.
4. Open `Geekatplay Video Editor Suite - Smart Timeline V2V Lane.json` when you want the reusable guide-video lane that swaps the manual multi-image guide step for `GAPSmartTimelineGuideVideoPrep` plus `GAPSmartTimelineGuideVideoSequencer`.
5. Open `Geekatplay Video Editor Suite - LTX 2.5 I2V First-Last Custom Audio.json` when you want the custom-audio or audio-driven path.
6. Move the output into the Geekatplay editor/export workflows after generation when you want a stable finishing pass with trims, transitions, overlays, titles, and export controls.

## Mixed-Mode Timeline Planning

1. Open `Geekatplay Video Editor Suite - Smart Timeline Planner.json` when you want one manifest that mixes `t2v`, `i2v`, `v2v`, and `fflf` shots.
2. Open `Geekatplay Video Editor Suite - Smart Timeline Director Render.json` instead when you want the planner to render the currently selected Director-compatible shot directly.
3. Open `Geekatplay Video Editor Suite - Smart Timeline Director Debug.json` when the render workflow finishes too fast and you need the planner, router, selector, bridge, and supervisor summaries written out as debug files.
4. Use the planner node's built-in timeline UI to add Text, Image, Video, and First/Last segments instead of editing raw `timeline_json` first.
5. Set the planner-wide `FPS`, size, default seconds, and guide defaults in the top settings row, then click each segment block to edit its prompt, duration, asset paths, and optional speech audio.
6. Use the planner node's `Music Bed` section when you want one background track carried through the Smart Timeline contracts.
7. Keep `strict_validation=false` while you are still drafting prompts, durations, asset filenames, and audio references.
8. Read the `summary` output first. It tells you which shots can route into `GAPDirector`, how many timeline audio tracks were exported, and which ones still need dedicated guide-video or first/last-frame lanes.
9. Feed the plan into `GAPSmartTimelineRouter` when you want `director_shots`, `guide_video_shots`, `first_last_frame_shots`, and `render_queue` split into standalone outputs.
10. Feed one router lane output into `GAPSmartTimelineContractSelector` when you want a reusable subgraph to consume one shot contract at a time.
11. Feed the selected contract into `GAPSmartTimelineDirectorBridge` when you want `global_prompt`, `timeline_data`, `local_prompts`, `segment_lengths`, `guide_strength`, `duration_frames`, and size values named exactly the way `GAPDirector` expects them.
12. Feed the selected contract into `GAPSmartTimelineHandoffBridge` when the shot belongs to the guide-video or first/last-frame lanes and you want handoff fields like `guide_video_path`, `first_frame_path`, `last_frame_path`, `target_duration_frames`, `speech_audio_path`, and `custom_width` / `custom_height` already flattened.
13. Feed the handoff bridge outputs into `GAPSmartTimelineGuideVideoPrep` when the chosen shot belongs to the guide-video lane and you want a guide clip loaded with the planned duration, fps, and resolution.
14. Feed the prepared guide clip into `GAPSmartTimelineGuideVideoSequencer` inside your v2v lane when you want sampled guide frames placed across the latent timeline automatically.
15. Feed the handoff bridge outputs into `GAPSmartTimelineFirstLastGuidePrep` when the chosen shot belongs to the first/last-frame lane and you want a ready-made guide batch plus insert frames for `GAPSequencer` or `GAPKeyframer`.
16. Use those router outputs as the normalized source of truth before you wire a larger orchestration graph.
17. Render each segment through its own lane, then connect those clips into `GAPSmartTimelineSupervisor` and read `missing_image_slots` before you assemble.
18. Pass the same `timeline_plan` on to `GAPSmartTimelineAssembler`, then feed rendered clips into `images_1` / `audio_1`, `images_2` / `audio_2`, and so on.
19. When a shot needs exact lip-sync after generation, feed `speech_audio_path` from `GAPSmartTimelineHandoffBridge` into `GAPLoadAudioUI.audio_input` inside the bundled LipSync GAP bridge workflow.
20. Treat the current planner plus contract selector plus Director bridge plus handoff bridge plus guide-video prep plus guide-video sequencer plus first/last guide prep plus router plus supervisor plus assembler path as orchestration and stitching only. It does not run the mixed render lanes internally yet.

## Video-To-Video With Existing Nodes

1. Open `Geekatplay Video Editor Suite - Smart Timeline V2V Lane.json` when you want the ready-made bundled path.
2. Load the reference clip in `GAPSmartTimelineGuideVideoPrep`.
3. Match `target_duration_frames` and `frame_rate` to the shot you want to render.
4. Let `GAPSmartTimelineGuideVideoSequencer` spread sampled guide frames across the latent timeline automatically.

If you prefer to build it manually, the same stable path is `GAPLoadVideoUI` or `GAPSmartTimelineGuideVideoPrep` into a guide-driven LTX lane, then `GAPSmartTimelineGuideVideoSequencer` for automatic frame placement.

## Lip-Sync Expectations

- The LTX workflows support custom audio and the LTX audio latent path.
- That makes them suitable for audio-driven shots and for pipelines that need clean audio carried through the render path.
- For exact mouth matching, install `GeekatplayStudio/ComfyUI-LipSync-GAP` and use `Geekatplay Video Editor Suite - LipSync GAP Bridge.json` after generation.

## LTX Timeline Safety Notes

- `GAPDirector` estimates PromptRelay penalty-matrix size before generation starts.
- If a timeline job would allocate an oversized video or audio attention mask, the node raises an early error with the estimated matrix size and suggests reducing `duration_frames`, lowering `custom_width` or `custom_height`, shortening the shot, or disconnecting `audio_vae` when audio latents are not required.
- Large but still allowed jobs log a warning so you can spot risky settings before they become VRAM problems.

## Notes

- `GAPLoadVideoUI` extracts both `IMAGE` and `AUDIO` outputs, so you can keep audio aligned through editing and export.
- `GAPVideoExporter` writes to the standard ComfyUI output folder using `folder_paths.get_save_image_path`.
- `GAPLoadAudioUI` raises an error when the named audio file is missing or cannot be decoded. Silence is returned only when no audio is selected (`none`).
- For large videos, work on trimmed sections first and then expand your render range once the edit behaves the way you want.
