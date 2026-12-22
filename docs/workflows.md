# Workflows

> **Complete 34-Workflow Reference Table:** See **[WORKFLOW_CATALOG.md](../WORKFLOW_CATALOG.md)** (auto-synced with `catalog/catalog.json` and the in-ComfyUI **🎬 Geekatplay Templates** browser).

## Included Workflows (`workflows/`)

Every workflow follows the same layout: numbered color-coded groups from left to right, with **1. START HERE** and a **How It Works** note (including exact model filenames & folders) first, and **Finished Video · Preview & Save** (`CreateVideo -> SaveVideo` + `GAPVideoExporter`, or `GAPTimelineResult`) last. All 13 flagship v2/WOW workflows (`00`–`12`) also include the embedded **`GeekatplayResourceMonitor`** live GPU/VRAM/RAM HUD right on the canvas.

### v2 & WOW Viral Workflows (`00`–`12`)

| Workflow (`workflows/…`) | Min VRAM | Highlights |
| --- | --- | --- |
| `00 - Geekatplay Video Editor Suite - Master Workflow Catalog.json` | 0GB | Starter hub with Catalog Launcher, Live Resource Monitor, VRAM matrix & Local Director bridge |
| `01 - Geekatplay Video Editor Suite - MiniMax H3 T2V I2V Fast (24GB).json` | 24GB | Pruned `int8_convrot` + 8-step Turbo LoRA + SageAttention + native stereo audio |
| `02 - Geekatplay Video Editor Suite - MiniMax H3 R2V Character Lock (24GB).json` | 24GB | Character/wardrobe/style/voice lock using `<Picture 1>`, `<Picture 2>`, `<Audio 1>` |
| `03 - Geekatplay Video Editor Suite - MiniMax H3 Low-VRAM Turbo (8GB).json` | 8GB | 20-block swap, CPU NVFP4 CLIP, 480p / 81f guard, tiled VAE & sequential VRAM purges |
| `04 - Geekatplay Video Editor Suite - MiniMax H3 Temporal Upscaler 4x V2.json` | 16–24GB | Two-pass H3 upscale with Pass-1 `VAEDecodeAudio` bypass preserving stereo audio |
| `05 - Geekatplay Video Editor Suite - LTX-2.5 Stereo Audio-to-Video 4K.json` | 24GB+ | Stereo audio-driven LTX-2.5 + 2× latent spatial upscaler for 2.5K/4K VFX mastering |
| `06 - Geekatplay Video Editor Suite - MiniMax H3 Actor Recast & Motion Swap (Viggle-Style).json` | 24GB | Recast any actor (`<Picture 1>`) into a driving video (`<Video 1>` + `<Audio 1>`) |
| `07 - Geekatplay Video Editor Suite - AI Music Video (MiniMax Music 3 to LTX-2.5).json` | 24GB | One-click MiniMax Music 3 stereo song -> VRAM purge -> beat-synced LTX-2.5 video |
| `08 - Geekatplay Video Editor Suite - LTX-2.5 Ripple First-Frame Video Restyler.json` | 16GB | Propagate an edited Frame 1 style seamlessly across an entire video + original audio |
| `09 - Geekatplay Video Editor Suite - FastH3 8-Step Cinema + Pika Flex (24GB).json` | 24GB | Distilled FastH3 V2 8-step cinema workflow + optional Pika H3 Flex LoRA |
| `10 - Geekatplay Video Editor Suite - Wan 2.2 Commercial 4-Step MoE Turbo (Apache 2.0).json` | 12GB | 100% Apache 2.0 commercial-safe Wan 2.2 14B High/Low-Noise 4-step lightning workflow |
| `11 - Geekatplay Video Editor Suite - Side-by-Side Model Showdown (MiniMax H3 vs LTX-2.5).json` | 24GB | One prompt -> MiniMax H3 -> full VRAM purge -> LTX-2.5 -> labeled Side-by-Side comparison |
| `12 - Geekatplay Video Editor Suite - One-Idea AI Short Film Studio (All-Local).json` | 16–24GB | One idea -> Qwen 3.5 9B local LLM screenplay -> MiniMax H3 Image `<Picture 1>` character-locked keyframes -> MiniMax Music 3 score -> 4× MiniMax H3 8-Step video+dialogue/SFX -> cuts, hook/reveal titles, music ducking & 9:16 MP4 |

*All 9 legacy LTX 2.3 and Smart Timeline render workflows (`LTX 2.5 Director Lab`, `LTX 2.5 Director (Subgraphs)`, `LTX 2.5 I2V First-Last 2-Stage / 3-Stage / Custom Audio`, and Smart Timeline render lanes) have been upgraded to **LTX-2.5 22B Distilled** (`int8_convrot`) with `GAPIntAffine` replacing external math nodes.*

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

Example media: ComfyUI copies the files in `docs/assets/timeline-example` to `ComfyUI/input/geekatplay_example` when it starts, and never overwrites a file already there. The two images were generated with LTX-2.5 and the beat was synthesised for this package.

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
- Run `install.bat` first so the bundled LTX model pack and `ComfyUI-KJNodes` dependency are present.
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
- Run `install.bat` first so the bundled LTX model pack and `ComfyUI-KJNodes` dependency are present.
- Match `target_duration_frames` and `frame_rate` in `GAPSmartTimelineGuideVideoPrep` to the shot you intend to render, because the sequencer uses those values to spread guide frames across the latent timeline.

### `Geekatplay Video Editor Suite - Smart Timeline FFLF Lane.json`

Purpose:
Provides a focused first/last-frame Smart Timeline render lane that feeds one routed `fflf` contract through `GAPSmartTimelineHandoffBridge`, `GAPSmartTimelineFirstLastGuidePrep`, and the bundled LTX first/last-frame sampling path.

Use this workflow when:
- You want one reusable bundled lane for Smart Timeline first/last-frame shots without keeping the Director render wrapper on the canvas.
- You want the selected `fflf` contract to drive prompt, duration, and first/last reference images directly into the render path.
- You want a dedicated lane that stays compatible with the existing Smart Timeline planner and handoff contract format.

Requirements:
- Run `install.bat` first so the bundled LTX model pack and `ComfyUI-KJNodes` dependency are present.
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

### `Geekatplay Video Editor Suite - LTX 2.3 Director Lab.json`

Purpose:
Keeps the fully expanded `LTX Director Example Workflow (Fixed)` canvas under a Geekatplay entry-point filename, then adds a hub note that points to the companion first/last-frame, custom-audio, and lip-sync workflows.

Use this workflow when:
- You want the expanded Director workflow without the newer UUID-style core wrapper nodes used by the subgraph-based canvases.
- You want a compatibility-safe starting point for text-to-video and timeline prompt work.
- You want an in-canvas map that tells you which companion workflow to open next for first/last-frame, custom-audio, or lip-sync work.

Requirements:
- Run `install.bat` first so the bundled LTX model pack and `ComfyUI-KJNodes` dependency are present.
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
- `GAPLoadAudioUI` now accepts linked `audio_input`, `start_time_input`, `end_time_input`, and `duration_input` overrides, so the bridge can drive the speech file path and segment-aligned trim window directly instead of making you reselect it manually.

## Bundled LTX Workflow Model Pack

Running `install.bat` installs the `ComfyUI-KJNodes` dependency plus the model set used by the bundled LTX workflows into the correct ComfyUI folders:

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

That final `loras/ltx2/...` file is created as a workflow-safe alias so the copied workflow JSON files match the files on disk without manual edits.

The copied LTX workflows also use `VAELoaderKJ` from `ComfyUI-KJNodes` and will report a missing node pack if that repo is not present. The installer now clones `https://github.com/kijai/ComfyUI-KJNodes.git` automatically during the LTX setup path.

The timeline-driven LTX nodes now also run a PromptRelay safety preflight. If an edit would allocate an oversized video or audio attention mask, the workflow stops early with a matrix-size estimate and tuning guidance instead of failing later after heavy model staging.

## LTX 2.3 Mode Guide

Use the bundled LTX workflows based on the job you are actually trying to run:

- Text to video:
	Start with `Geekatplay Video Editor Suite - LTX 2.3 Director Lab.json` when you want the compatibility-safe Director hub, or `LTX Director Example Workflow (Fixed).json` when you want the original fixed canvas directly.
- Image to video:
	Use `LTX I2V First Last Frame 2 Stage Workflow v6.json` or `LTX I2V First Last Frame 3 Stage Workflow v6.json` when one or more guide frames should shape the shot.
- First frame, last frame, or sparse keyframes:
	Use the same `LTX I2V First Last Frame` workflows and drive guide placement with `GAPSequencer`.
- Custom audio or audio-driven shots:
	Use `LTX I2V FFLF Custom Audio Workflow - SUPPORTS LATEST COMFYUI VERSION - V3.json` when you want a bundled example that already exposes `GAPLoadAudioUI` and the custom-audio switch.
- Exact lip-sync post pass:
	Use `Geekatplay Video Editor Suite - LipSync GAP Bridge.json` after installing `GeekatplayStudio/ComfyUI-LipSync-GAP`.
- Editorial finishing after generation:
	Move the generated clip into the four Geekatplay editor/export workflows when you want trims, overlays, transitions, captions, or export tuning.

## Video-To-Video Recipe

There is no separate bundled file named "video to video," but the existing nodes already cover that guide-driven path:

- Load a source clip with `GAPLoadVideoUI`.
- Trim and crop it there so the guide clip length matches the motion reference you want.
- Feed the node's `IMAGE` output into the `multi_input` side of `GAPSequencer` in one of the bundled guide-based LTX workflows.
- Use `insert_mode`, frame placement, and strength controls to decide whether the source clip acts like dense motion guidance or sparse guide frames.

This is the stable way to do V2V-style motion transfer in this fork without pretending there is a separate solver hidden elsewhere.

## Lip-Sync Scope

The bundled workflows are audio-ready, not a full phoneme lip-sync package:

- `GAPLoadAudioUI`, `combined_audio`, and the LTX audio latent path give you a stable base for audio-driven shots.
- `GAPSmartTimelinePlanner` can now carry one global music bed plus per-shot speech audio in its normalized contracts.
- That is enough for narration-driven timing and for pipelines that need audio carried cleanly through generation and export.
- If you need strict mouth-shape tracking to speech, install `GeekatplayStudio/ComfyUI-LipSync-GAP`, use `Geekatplay Video Editor Suite - LipSync GAP Bridge.json` as the post-generation stage, and feed it `speech_audio_path` from `GAPSmartTimelineHandoffBridge` when the shot came from Smart Timeline.

## Existing Legacy-Compatible Workflows

The package also keeps the copied LTX workflows from the original suite under `workflows/`. Those files were bulk-updated to GAP node IDs and remain useful for timeline-driven LTX generation.

Each LTX workflow now includes in-canvas FAQ notes with the exact filenames and destination folders used by that workflow family:
- `models/checkpoints/`
- `models/text_encoders/`
- `models/vae/`
- `models/loras/` or `models/loras/ltx2/`
- `models/latent_upscale_models/`

Use `install.bat` when you want those folders populated automatically and the required `ComfyUI-KJNodes` pack installed alongside them.

The three Geekatplay editor/export demo workflows do not need extra AI model downloads. They operate on source clips loaded from `ComfyUI/input` or uploaded directly through `GAPLoadVideoUI`.
