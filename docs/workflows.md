# Workflows

> **Complete 37-workflow table:** see **[WORKFLOW_CATALOG.md](../WORKFLOW_CATALOG.md)**. It mirrors `catalog/catalog.json`, which feeds the **Templates** browser in ComfyUI; both are edited by hand.

## Included Workflows (`workflows/`)

The numbered workflows (`00`-`15`) follow one layout: color-coded groups from left to right, with **1. START HERE** and a note that lists the model files and folders first. Each has a `GeekatplayResourceMonitor` node. Workflows `01`-`15` end in `CreateVideo -> SaveVideo` plus `GAPVideoExporter`. `SaveVideo` shows ComfyUI's player and saves to the output folder. `GAPVideoExporter` writes `output/Geekatplay/VideoEditorSuite/...` and shows its own preview on the node.

The other workflows end differently: the LTX Director, LTX I2V First/Last and most Smart Timeline render workflows use `SaveVideo` only; Full Edit Chain uses both; the other editorial workflows, Smart Timeline Planner and LipSync GAP Bridge use `GAPVideoExporter` only; the Timeline Video Editor workflows use `GAPTimelineResult`. In Timeline Video Editor - Local Model Templates, **Run** renders nothing: it fills each template's **Model Check** with the model files or nodes that template is missing. Press **Generate** in an editor to render.

### Flagship workflows (`00`-`15`)

| Workflow (`workflows/...`) | Min VRAM | Highlights |
| --- | --- | --- |
| `00 - Geekatplay Video Editor Suite - Master Workflow Catalog.json` | 0GB | Starter hub with Catalog Launcher, Live Resource Monitor, VRAM matrix and Local Director bridge |
| `01 - Geekatplay Video Editor Suite - MiniMax H3 T2V I2V Fast (24GB).json` | 24GB | Pruned `int8_convrot` checkpoint, 8-step Turbo LoRA and native stereo audio |
| `02 - Geekatplay Video Editor Suite - MiniMax H3 R2V Character Lock (24GB).json` | 24GB | Character, wardrobe, style and voice lock with `<Picture 1>`, `<Picture 2>`, `<Audio 1>` |
| `03 - Geekatplay Video Editor Suite - MiniMax H3 Low-VRAM Turbo (8GB).json` | 8GB | NVFP4 text encoder on the CPU, 832x480 / 73-frame caps (on the H3 frame grid), tiled VAE decode and cache purges. Start ComfyUI with `--lowvram` |
| `04 - Geekatplay Video Editor Suite - MiniMax H3 Two-Pass Upscale.json` | 16GB | 1024x576 draft (size from Duration & Speed), 1.5x latent upscale to 1536x864, 6-step refine; Pass-1 `VAEDecodeAudio` goes straight to the export |
| `05 - Geekatplay Video Editor Suite - LTX-2.5 Stereo Audio-to-Video 1440p.json` | 24GB | Audio-driven LTX-2.5: 1280x704, then 2x latent spatial upscale to 2560x1408 |
| `06 - Geekatplay Video Editor Suite - MiniMax H3 Actor Recast & Motion Swap.json` | 24GB | Recast an actor (`<Picture 1>`) into a driving video (`<Video 1>` + `<Audio 1>`) |
| `07 - Geekatplay Video Editor Suite - AI Music Video (MiniMax Music 3 to LTX-2.5).json` | 24GB | Music 3 composes a stereo song, then LTX-2.5 renders a video synced to it |
| `08 - Geekatplay Video Editor Suite - LTX-2.5 Ripple First-Frame Video Restyler.json` | 16GB | Carry an edited frame 1 across a whole video, keeping its audio |
| `09 - Geekatplay Video Editor Suite - FastH3 8-Step Cinema (24GB).json` | 24GB | Distilled FastH3 V2 checkpoint in 8 steps |
| `10 - Geekatplay Video Editor Suite - Wan 2.2 Commercial 4-Step MoE Turbo (Apache 2.0).json` | 12GB | Wan 2.2 14B high-noise and low-noise experts with LightX2V 4-step LoRAs |
| `11 - Geekatplay Video Editor Suite - Side-by-Side Model Showdown (MiniMax H3 vs LTX-2.5).json` | 24GB | One prompt through MiniMax H3, then LTX-2.5, joined into a labeled comparison clip |
| `12 - Geekatplay Video Editor Suite - One-Idea AI Short Film Studio (All-Local).json` | 16-24GB | One idea -> local Qwen 3.5 9B screenplay -> MiniMax H3 Image keyframes -> Music 3 score -> 4 MiniMax H3 8-step shots -> cuts, titles, music ducking, MP4 |
| `13 - Geekatplay Video Editor Suite - Causal Forcing 1.3B 4-Step Image-to-Video (6GB).json` | 6GB | 1.3B Wan 2.1 model distilled to 4 steps; animates a start image at 832x480, 16 fps, up to 81 frames |
| `14 - Geekatplay Video Editor Suite - LTX-Video 2B Distilled 8-Step (6GB).json` | 6GB | 2B FP8 checkpoint in 8 steps, 768x512 at 24 fps; start image or text only |
| `15 - Geekatplay Video Editor Suite - Wan 2.2 5B FastWan 4-Step 720p (8GB).json` | 8GB | Wan 2.2 TI2V 5B with the FastWan LoRA: 1280x704 at 24 fps in 4 steps, tiled decode; start image or text only |

The nine LTX Director, LTX I2V First/Last and Smart Timeline render workflows use LTX-2.5 22B Distilled (`int8_convrot`) and `GAPIntAffine` or core math nodes instead of an external math node pack.

### Where The Models Come From

| Models | Source |
| --- | --- |
| MiniMax H3 files (workflows `01`-`04`, `06`, `09` except its FastH3 checkpoint, `11`, `12`, Timeline Reference and First-Last) | `install_or_update.bat --download-h3` (or `--download-h3-8gb` for workflow `03`) |
| LTX-2.5 files (workflows `05`, `07`, `08`, `11`, the LTX Director / I2V / Smart Timeline render workflows) | `install_or_update.bat --download-ltx25` (gated `Lightricks/LTX-2.5`; accept the license and run `hf auth login`) |
| `vae/taeltx2_3.safetensors` (nine LTX Director, I2V and Smart Timeline render workflows) | `install.bat --models-only` |
| MiniMax Music 3 (`07`, `12`), `qwen3.5_9b_w4a8_gptq`, `minimax_h3_image_pruned_int8_convrot` and `minimax_h3_image_vae_fp16` (`12`) | Not downloaded by any installer. Get the files yourself |
| `fastvideo_fasth3_8step_v2_pruned_int8_convrot` (`09`) | Not downloaded by any installer |
| Wan 2.2 high/low-noise fp8 models, LightX2V 4-step LoRAs, `umt5_xxl_fp8_e4m3fn_scaled`, `wan_2.1_vae` (`10`) | Not downloaded by any installer |
| `causal_forcing-framewise` (`TalmajM/causal_forcing_framewise_ComfyUI_repackaged`), `umt5_xxl_fp8_e4m3fn_scaled` and `wan_2.1_vae` (`13`) | Not downloaded by any installer; the workflow note links the files |
| `ltxv-2b-0.9.8-distilled-fp8` (`Lightricks/LTX-Video`) and `t5xxl_fp8_e4m3fn_scaled` (`14`) | Not downloaded by any installer; the workflow note links the files |
| `wan2.2_ti2v_5B_fp16`, `wan2.2_vae`, `Wan2_2_5B_FastWanFullAttn_lora_rank_128_bf16` (`Kijai/WanVideo_comfy`) and `umt5_xxl_fp8_e4m3fn_scaled` (`15`) | Not downloaded by any installer; the workflow note links the files |
| Optional LoRA loaders in `06` and `09` (bypassed) | Not downloaded by any installer; no file is needed unless you enable the node |

### Timeline Video Editor workflows

Five workflows share the same `GAPVideoTimelineEditor` node. Each has a note on the canvas with its steps and requirements.

| `Geekatplay Video Editor Suite - Timeline Video Editor - …` | Shows | Needs |
| --- | --- | --- |
| `Unified Local Generate.json` | The whole journey with one click | Any ready model; set to LTX-2.5 |
| `Local Model Templates.json` | Every supported model with one shot per mode | The files listed beside each editor |
| `Music Timing.json` | Waveform, scrubbing, markers, snapping a cut | Any ready model, example media |
| `Reference and First-Last Shots.json` | First, last and reference images, `@imageN`, a generated bridge | MiniMax H3 fl2va and ref2va files, example media |
| `Resume and Reassemble.json` | Reusing finished shots, resuming, using the film in a graph | Any ready model; set to LTX-2.5 |

Each one has a **Finished Film** player (`GAPTimelineResult`) that shows the film and every shot as soon as a render finishes.

The editor has templates for 16 model profiles. Render-tested modes: LTX-2.5 (t2v, i2v, flf2v), MiniMax H3 (t2v, i2v, flf2v, ref2v), Causal Forcing 1.3B (t2v, i2v), LTX-Video 2B distilled (t2v, i2v), Wan 2.2 5B 4-step (t2v, i2v), Wan 2.2 14B 4-step (t2v) and Kandinsky 5 Lite (i2v). The other templates follow ComfyUI's reference workflows and were not rendered here.

Example media: ComfyUI copies `example_media/` to `ComfyUI/input/geekatplay_example/` when it starts, and never overwrites a file already there. The media belongs to Geekatplay Studio and is for trying the workflows only, not for commercial use; see `example_media/LICENSE.md`.

### `Geekatplay Video Editor Suite - Overlay Showcase.json`

Purpose:
Two source clips are loaded, one is layered on top of the other with `GAPLayerComposer`, titles are added with `GAPMotionTextFX`, and the result is exported with `GAPVideoExporter`.

Use this workflow when:
- You want picture-in-picture, commentary cam, logo bug, or reaction-overlay style edits.
- You want to test overlay fade timing, audio ducking, and title placement in one file.
- You want a direct reference for the recommended finishing chain: `GAPLayerComposer -> GAPMotionTextFX -> GAPVideoExporter`.

Requirements:
- No extra checkpoints, VAEs, or text encoders are required.
- Source clips can come from `ComfyUI/input` or from direct upload inside `GAPLoadVideoUI`.

### `Geekatplay Video Editor Suite - Transition Showcase.json`

![Transition Showcase Preview](assets/transition-showcase.gif)

Purpose:
Two source clips are loaded, transitioned together, passed through text and motion effects, and exported.

Use this workflow when:
- You want to join two clips with a visible transition.
- You want a quick place to test `GAPTransitionComposer` and `GAPMotionTextFX` together.
- You want a reference export chain that preserves audio.

Requirements:
- No extra checkpoints, VAEs, or text encoders are required.
- Source clips can come from `ComfyUI/input` or from direct upload inside `GAPLoadVideoUI`.

### `Geekatplay Video Editor Suite - Clip Editor Export.json`

![Clip Editor Export Preview](assets/clip-editor-export.gif)

Purpose:
One source clip is loaded, edited with `GAPClipEditor`, and exported with `GAPVideoExporter`.

Use this workflow when:
- You want to trim or retime a single clip.
- You want to test loop and ping-pong playback.
- You want a quick export path without the transition stack.

Requirements:
- No extra checkpoints, VAEs, or text encoders are required.

### `Geekatplay Video Editor Suite - Full Edit Chain.json`

![Full Edit Chain Preview](assets/full-edit-chain.gif)

Purpose:
Two source clips are transitioned together, refined with `GAPClipEditor`, can optionally pick up an uploaded music bed through `GAPLoadAudioUI` plus `GAPAudioBedMixer`, are styled with `GAPMotionTextFX`, and are exported with `GAPVideoExporter`.

This workflow is editorial only. `GAPMotionTextFX` overlays captions or titles on the existing frames; it does not send a text prompt into a video-generation model.

Use this workflow when:
- You want one example that demonstrates the longer editorial chain.
- You want to trim or retime after the transition instead of before it.
- You want to upload and trim a background music track directly in the workflow canvas.
- You want a ready-made reference for multi-step clip finishing inside the suite.

Requirements:
- No extra checkpoints, VAEs, or text encoders are required.
- Source videos and optional music can come from `ComfyUI/input` or from direct upload inside the loader nodes.

### `Geekatplay Video Editor Suite - Smart Timeline Planner.json`

Purpose:
Provides a mixed-mode visual timeline planner plus routing, contract-selection, bridging, guide-video prep, guide-video sequencing, first/last-frame guide prep, supervision, and assembly canvas for drafting one manifest across t2v, i2v, v2v, and first/last-frame shots, then feeding that manifest into `GAPSmartTimelineAssembler`.

Use this workflow when:
- You want a single visible planner timeline where you can add text, image, video, and first/last-frame segments without editing raw JSON.
- You want one place to normalize prompts, durations, seeds, and asset references for a mixed-mode project.
- You want one Music Bed area with multiple timeline music tracks and optional per-shot speech audio attached to the plan before you start rendering downstream lanes.
- You want the node to tell you whether the whole manifest can map into `GAPDirector` directly.
- You want lane-specific contract outputs without manually opening `timeline_plan` JSON.
- You want one routed shot contract exposed as lane-ready strings for a reusable render subgraph.
- You want a Director-compatible shot converted into input values that match `GAPDirector` directly.
- You want a guide-video or first/last-frame shot converted into reusable handoff values that match a non-Director lane.
- You want a guide-video shot turned into a ready-made clip load pass that respects the planned duration and resolution.
- You want a guide-video shot turned into automatically placed guide frames inside a reusable v2v latent lane.
- You want a first/last-frame shot turned into a ready-made guide image batch plus insert frames for `GAPSequencer` or `GAPKeyframer`.
- You want a cleaner planning canvas before building a larger orchestration workflow.
- You want a visible place to stitch the already rendered segment clips back together in planner order.
- You want per-lane shot contracts inside `timeline_plan.lane_exports` so the render branches are easier to wire.
- You want a supervisor stage that reports which assembly slots are still missing rendered segment clips.

Requirements:
- No checkpoints are required just to plan the manifest.
- Queueing this workflow by itself is expected to finish quickly. It validates the mixed timeline and writes a supervisor summary text file into `ComfyUI/output/Geekatplay/VideoEditorSuite`.
- This workflow does not render the mixed segments by itself; it plans, routes, and assembles, while the actual t2v/i2v/v2v/first-last renders still happen in their downstream lanes.
- The planner node now lets you upload and stack multiple timeline music tracks plus per-shot speech audio directly from the node UI. Those tracks are exported into the normalized contracts instead of being dropped.

### `Geekatplay Video Editor Suite - Smart Timeline Director Render.json`

Purpose:
Adds a real Director render lane on top of the mixed-mode planner, trimmed down so the workflow renders the Director-compatible (`t2v` / `i2v`) timeline content and saves it as a video.

Use this workflow when:
- You want the planner UI and want all Director-compatible (`t2v` / `i2v`) segments to render on the Director lane even when the full plan also contains non-Director segments.
- You want one bundled example that proves `GAPSmartTimelineDirectorBridge` can drive a live `GAPSmartTimelineDirectorRender` path without showing the standalone `GAPDirector` timeline UI.
- You want to iterate on Director lane output while still rendering `v2v` and `fflf` shots in their dedicated lanes.

Requirements:
- Install the LTX-2.5 files (`install_or_update.bat --download-ltx25`) and run `install.bat --models-only` for `ComfyUI-KJNodes` and `taeltx2_3.safetensors`.
- This workflow renders Director-compatible timeline segments on the Director lane. Non-Director (`v2v` / `fflf`) segments still belong in their dedicated lanes, then get stitched with the planner supervisor and assembler.
- Source of truth order in this workflow is `GAPSmartTimelinePlanner -> GAPSmartTimelineRouter -> GAPSmartTimelineContractSelector -> GAPSmartTimelineDirectorBridge -> GAPSmartTimelineDirectorRender`.
- `GAPSmartTimelineDirectorRender` is a clean wrapper around `GAPDirector` for this exact workflow. It accepts only the bridge-fed active values plus render settings such as `epsilon`, `resize_method`, `divisible_by`, and `img_compression`.
- Smart-timeline `negative_prompt` values now flow through the bridge into the render wrapper and drive the live negative conditioning branch instead of being dropped.
- Smart-timeline audio tracks now also flow through the selected shot contract. If the payload contains timeline audio and the workflow already has an audio VAE connected, the wrapper automatically switches to the custom-audio path.
- The bridge now falls back to the selected contract prompt when no manual global prompt override is set, so text prompts are not dropped on selected `t2v`/`i2v` contracts.

### `Geekatplay Video Editor Suite - Smart Timeline Director Debug.json`

Purpose:
Provides a lightweight diagnostic canvas for the mixed-mode planner's Director lane. It stops before model loading and render sampling, then writes the timeline plan JSON plus router, selector, bridge, and supervisor summaries into `ComfyUI/output/Geekatplay/VideoEditorSuite`.

Use this workflow when:
- The render workflow finishes too quickly and you need to know whether `director_shots` is empty, the selector missed the intended contract, or the bridge marked the shot as not Director-ready.
- You want to debug mixed-shot routing without paying the cost of the full LTX branch.
- You want a smaller workflow to inspect before opening the render-capable example.

### `Geekatplay Video Editor Suite - Smart Timeline V2V Lane.json`

Purpose:
Provides a focused guide-video LTX render lane that replaces the manual multi-image guide setup with `GAPSmartTimelineGuideVideoPrep` plus `GAPSmartTimelineGuideVideoSequencer`, while keeping the stable two-stage LTX sampling and decode path from the bundled guide workflows.

Use this workflow when:
- You already have one guide clip and want a reusable bundled path for motion-guided `v2v`-style shots.
- You want the smart-timeline guide-video helper nodes wired into a real LTX lane instead of a planning-only scratchpad.
- You want sampled guide frames spread automatically across the latent timeline without manual `insert_frame_n` widget work.
- You want a workflow that can stand alone or serve as the downstream lane for `GAPSmartTimelinePlanner` guide-video contracts.

Requirements:
- Install the LTX-2.5 files (`install_or_update.bat --download-ltx25`) and run `install.bat --models-only` for `ComfyUI-KJNodes` and `taeltx2_3.safetensors`.
- Match `target_duration_frames` and `frame_rate` in `GAPSmartTimelineGuideVideoPrep` to the shot you intend to render, because the sequencer uses those values to spread guide frames across the latent timeline.

### `Geekatplay Video Editor Suite - Smart Timeline FFLF Lane.json`

Purpose:
Provides a focused first/last-frame Smart Timeline render lane that feeds one routed `fflf` contract through `GAPSmartTimelineHandoffBridge`, `GAPSmartTimelineFirstLastGuidePrep`, and the bundled LTX first/last-frame sampling path.

Use this workflow when:
- You want one reusable bundled lane for Smart Timeline first/last-frame shots without keeping the Director render wrapper on the canvas.
- You want the selected `fflf` contract to drive prompt, duration, and first/last reference images directly into the render path.
- You want a dedicated lane that stays compatible with the existing Smart Timeline planner and handoff contract format.

Requirements:
- Install the LTX-2.5 files (`install_or_update.bat --download-ltx25`) and run `install.bat --models-only` for `ComfyUI-KJNodes` and `taeltx2_3.safetensors`.
- Use this workflow when the selected Smart Timeline shot is `fflf`; the Director render workflow is still Director-only for actual rendering.

### `Geekatplay Video Editor Suite - Smart Timeline Unified Render.json`

Purpose:
Provides one Smart Timeline render canvas that preserves the working Director render path, adds a manual `Render a First & Last Shot` toggle, and routes either the Director output or the first/last-frame lane into one shared `SaveVideo` preview branch.

Use this workflow when:
- You want to stay on one Smart Timeline canvas instead of switching between the Director render workflow and the dedicated FFLF lane workflow.
- You want Director-compatible `t2v` and `i2v` shots to keep using the existing Director render path.
- You want first/last-frame shots to render on the same canvas by turning on `Render a First & Last Shot` before queueing.

Requirements:
- Leave `Render a First & Last Shot` off for Director-compatible shots and turn it on only when the selected planner shot is `fflf`.
- This unified workflow ends at `SaveVideo` preview/save. For the full Director mux export path, keep using `Geekatplay Video Editor Suite - Smart Timeline Director Render.json`.

### `Geekatplay Video Editor Suite - LTX 2.5 Director Lab.json`

Purpose:
The fully expanded `GAPDirector` canvas for LTX-2.5, plus a hub note that points to the companion first/last-frame, custom-audio, and lip-sync workflows.

Use this workflow when:
- You want the expanded Director workflow without the newer UUID-style core wrapper nodes used by the subgraph-based canvases.
- You want a compatibility-safe starting point for text-to-video and timeline prompt work.
- You want an in-canvas map that tells you which companion workflow to open next for first/last-frame, custom-audio, or lip-sync work.

Requirements:
- Install the LTX-2.5 files (`install_or_update.bat --download-ltx25`) and run `install.bat --models-only` for `ComfyUI-KJNodes` and `taeltx2_3.safetensors`.
- This workflow intentionally stays on the expanded Director canvas instead of embedding the newer subgraph-based first/last-frame lane.

### `Geekatplay Video Editor Suite - LipSync GAP Bridge.json`

Purpose:
Loads a talking-head source clip and target audio, runs them through `GapLipSyncModelLoader` plus `GapLipSyncSampler`, and exports the result with `GAPVideoExporter`.

Use this workflow when:
- You already have a generated or edited source clip and now need stricter mouth-shape matching than the lighter audio-driven LTX path provides.
- You want a Geekatplay-native bridge that uses `GAPLoadVideoUI`, `GAPLoadAudioUI`, and `GAPVideoExporter` instead of depending on VideoHelperSuite nodes.
- You want to reuse the `speech_audio_path` coming out of `GAPSmartTimelineHandoffBridge` so a Smart Timeline shot can hand its narration straight into the lip-sync stage.

Requirements:
- Install `GeekatplayStudio/ComfyUI-LipSync-GAP` separately under `ComfyUI/custom_nodes`.
- Run the LipSync GAP `install.bat` so the `GapLipSyncModelLoader` and `GapLipSyncSampler` nodes load and the `latentsync` model assets are present.
- The bridge loads `models/latentsync/latentsync_unet.pt` from `ByteDance/LatentSync-1.6` and the SD VAE `models/vae/vae-ft-mse-840000-ema-pruned.safetensors`. The add-on runs at 512 px, which matches LatentSync 1.6; its installer downloads the older UNet, so replace it with the 1.6 file.
- Needs a CUDA GPU: the add-on's face detection does not run on CPU.
- `GAPLoadAudioUI` now accepts linked `audio_input`, `start_time_input`, `end_time_input`, and `duration_input` overrides, so the bridge can drive the speech file path and segment-aligned trim window directly instead of making you reselect it manually.

## LTX Workflow Models

The LTX-2.5 workflows need the five LTX-2.5 files (`install_or_update.bat --download-ltx25`), `vae/taeltx2_3.safetensors` from `install.bat --models-only`, and `ComfyUI-KJNodes` (`VAELoaderKJ`, `LazySwitchKJ`). Each loads `taeltx2_3.safetensors` through `VAELoaderKJ`; the LTX-2.3 distilled LoRA loader (`loras/ltx2/ltx-2.3-22b-distilled-lora-dynamic_fro09_avg_rank_105_bf16.safetensors`) is bypassed. If `ComfyUI-KJNodes` is missing, ComfyUI reports a missing node pack when you open the workflow.

`install.bat` downloads more LTX-2.3 files than these workflows load (see [Getting Started](getting-started.md#what-installbat-adds)). The extra files are for your own LTX-2.3 graphs.

The timeline-driven LTX nodes run a PromptRelay safety preflight. If an edit would allocate an oversized video or audio attention mask, the workflow stops early with a matrix-size estimate and tuning guidance instead of failing later after heavy model staging.

## LTX Mode Guide

Use the LTX workflows based on the job you are running:

- Text to video:
	Start with `Geekatplay Video Editor Suite - LTX 2.5 Director Lab.json` (expanded Director canvas) or `Geekatplay Video Editor Suite - LTX 2.5 Director (Subgraphs).json`.
- Image to video:
	Use `Geekatplay Video Editor Suite - LTX 2.5 I2V First-Last (2-Stage).json` or `(3-Stage).json` when one or more guide frames should shape the shot.
- First frame, last frame, or sparse keyframes:
	Use the same `LTX 2.5 I2V First-Last` workflows and drive guide placement with `GAPSequencer`.
- Custom audio or audio-driven shots:
	Use `Geekatplay Video Editor Suite - LTX 2.5 I2V First-Last Custom Audio.json`, which exposes `GAPLoadAudioUI` and the custom-audio switch. For audio-only driving with an upscaler, use workflow `05`.
- Exact lip-sync post pass:
	Use `Geekatplay Video Editor Suite - LipSync GAP Bridge.json` after installing `GeekatplayStudio/ComfyUI-LipSync-GAP`.
- Editorial finishing after generation:
	Move the generated clip into the four editorial workflows when you want trims, overlays, transitions, captions, or export tuning.

## Video-To-Video Recipe

There is no separate bundled file named "video to video," but the existing nodes already cover that guide-driven path:

- Load a source clip with `GAPLoadVideoUI`.
- Trim and crop it there so the guide clip length matches the motion reference you want.
- Feed the node's `IMAGE` output into the `multi_input` side of `GAPSequencer` in one of the bundled guide-based LTX workflows.
- Use `insert_mode`, frame placement, and strength controls to decide whether the source clip acts like dense motion guidance or sparse guide frames.

This is the guide-driven path for V2V-style motion transfer; there is no separate V2V solver.

## Lip-Sync Scope

The bundled workflows are audio-ready, not a full phoneme lip-sync package:

- `GAPLoadAudioUI`, `combined_audio`, and the LTX audio latent path give you a stable base for audio-driven shots.
- `GAPSmartTimelinePlanner` can now carry one global music bed plus per-shot speech audio in its normalized contracts.
- That is enough for narration-driven timing and for pipelines that need audio carried cleanly through generation and export.
- If you need strict mouth-shape tracking to speech, install `GeekatplayStudio/ComfyUI-LipSync-GAP`, use `Geekatplay Video Editor Suite - LipSync GAP Bridge.json` as the post-generation stage, and feed it `speech_audio_path` from `GAPSmartTimelineHandoffBridge` when the shot came from Smart Timeline.

## Model Folders In The LTX Workflows

Each LTX workflow has a note with the exact filenames and destination folders:
- `models/diffusion_models/`
- `models/text_encoders/`
- `models/vae/`
- `models/latent_upscale_models/`
- `models/loras/ltx2/` (bypassed loader)

The four editorial workflows (Clip Editor Export, Full Edit Chain, Overlay Showcase, Transition Showcase) need no AI model downloads. They operate on source clips loaded from `ComfyUI/input` or uploaded through `GAPLoadVideoUI`.
