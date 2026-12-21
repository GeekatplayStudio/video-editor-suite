# Geekatplay Video Editor Suite

Geekatplay Video Editor Suite is a dedicated ComfyUI package for clip loading, timeline-driven prompt work, clip editing, transitions, motion text effects, and direct video export. It keeps the copied LTX and timeline tools in a separate GAP namespace so the suite can live beside the source package without node-id collisions.

## Highlights

- **v2 Master Workflow Browser & Live Resource Monitor:** Click **🎬 Geekatplay Templates** in ComfyUI's top menu bar (or open `workflows/00 - Geekatplay Video Editor Suite - Master Workflow Catalog.json`) to browse all **33 workflows** with preview cards, VRAM badges (`0GB` / `8GB` / `12GB` / `16GB` / `24GB`), category filter pills, and one-click loading. Watch live GPU, VRAM, System RAM, CPU, temperature, power draw, Peak VRAM, and a 60-second sparkline from the **top-bar live pill**, the draggable **Floating HUD**, or the embedded **`GeekatplayResourceMonitor`** canvas node.
- **v2 MiniMax H3, 8GB Low-VRAM, LTX-2.5 & 6 WOW Viral Workflows:** Dedicated nodes (`GeekatplayH3AcceleratorConfig`, `GeekatplayLowVRAMOptimizer`, `GeekatplayLocalDirectorBridge`, `GeekatplayCatalogLauncher`, `GeekatplayResourceMonitor`, `GeekatplayVideoCompareGrid` under `Geekatplay/VideoSuite`) plus 12 flagship v2/WOW workflows unified inside `workflows/` and a synced [Workflow Catalog](WORKFLOW_CATALOG.md).
- Dedicated `GAP*` node IDs for side-by-side installation with the source node pack.
- Safer branded upload and preview routes for the interactive video loader.
- Practical video-editing nodes for trimming, retiming, looping, ping-pong playback, layered video compositing, transitions, text overlays, freeze holds, speed ramps, audio ducking, muxed export, and LTX timeline safety checks.
- Example workflows that open directly in ComfyUI and give you a starting point for multi-clip edits.

## Timeline Video Editor

`GAPVideoTimelineEditor` is one node for a whole film: shots, a prompt per shot with its own `@image1`-style references, optional transitions and music, and a single **Generate** button.

- Pick a local video model from a list. The editor shows which are ready, which need files, and which modes have been render-tested here. Nothing is downloaded for you.
- Every shot is saved to its own file and the film is assembled automatically, frame-exact, for any number of shots.
- Change one shot and only that shot renders again. Cancelled, failed or interrupted runs can be resumed.
- Play the timeline with music, hear the music while scrubbing, and snap cuts to markers.
- An optional local text model can rewrite prompts. The original is always kept.

Start with `Geekatplay Video Editor Suite - Timeline Video Editor - Unified Local Generate.json` and read [Timeline Video Editor](docs/getting-started.md#timeline-video-editor).

## What Is Different In This Fork

- Every copied node lives under the `GAP*` namespace so this package can stay installed beside the original node pack without collisions.
- The fork adds an editorial finishing stack that is not part of the narrower upstream LTX timeline utilities: `GAPClipEditor`, `GAPAudioBedMixer`, `GAPLayerComposer`, `GAPTransitionComposer`, `GAPMotionTextFX`, and `GAPVideoExporter`.
- Media input is hardened for day-to-day use: the branded video loader uses safer upload and preview routes, and the audio loader falls back to silence instead of crashing on bad inputs.
- PromptRelay safety checks were added so oversized text/video/audio attention masks fail early with explicit guidance instead of dying late after heavy model staging.
- `install.bat` is workflow-oriented in this fork. It installs dependencies, ffmpeg, `ComfyUI-KJNodes`, and the bundled LTX 2.3 model layout used by the packaged example workflows.
- The fork now includes smart timeline orchestration helpers: `GAPSmartTimelinePlanner`, `GAPSmartTimelineContractSelector`, `GAPSmartTimelineDirectorBridge`, `GAPSmartTimelineDirectorRender`, `GAPSmartTimelineHandoffBridge`, `GAPSmartTimelineGuideVideoPrep`, `GAPSmartTimelineGuideVideoSequencer`, `GAPSmartTimelineFirstLastGuidePrep`, `GAPSmartTimelineRouter`, `GAPSmartTimelineSupervisor`, and `GAPSmartTimelineAssembler` for mixed-mode planning, per-shot handoff selection, Director-ready bridging, clean Director shot rendering, non-Director lane handoff bridging, guide-video prep, guide-video sequencing, first/last-frame guide prep, lane routing, slot tracking, and clip stitching.
- Smart Timeline planning now carries multiple timeline music tracks plus per-shot speech audio, and the handoff bridge exposes that speech track directly for the bundled LipSync GAP post-pass.
- Bundled workflow notes and local metadata are kept in sync with this package, including the `GUIDE_DATA` socket type and workflow `cnr_id` values.

## Why This Fork Is Better

- It stays additive. You can install it beside the original pack without node-ID collisions because every copied node is published under the `GAP*` namespace.
- It goes beyond the original LTX utilities by bundling a full editorial finishing stack: `GAPClipEditor`, `GAPAudioBedMixer`, `GAPLayerComposer`, `GAPTransitionComposer`, `GAPMotionTextFX`, and `GAPVideoExporter`.
- It is harder to break in day-to-day use. `GAPLoadVideoUI` uses safer upload and preview handling, `GAPLoadAudioUI` falls back to silence instead of crashing, and `GAPDirector` now preflights PromptRelay memory budgets before expensive LTX jobs start.
- It ships with workflow-ready installation. `install.bat` handles dependencies, ffmpeg setup, `ComfyUI-KJNodes`, and the LTX 2.3 model layout used by the bundled workflows.
- It keeps workflow compatibility in mind. The copied LTX workflows use the same `GUIDE_DATA` socket type, include in-canvas FAQ notes, and now track the local package metadata correctly.

## What This Fork Added

- A dedicated editorial toolchain for trimming, transitions, overlays, titles, freeze holds, speed ramps, and muxed export.
- An experimental `GAPSmartTimelinePlanner` node with a simplified mixed-mode timeline UI that compiles t2v, i2v, v2v, and first/last-frame manifests before you wire the render lanes.
- The planner now supports multiple timeline music tracks and per-shot speech audio, and those tracks are exported into the normalized contracts instead of being dropped.
- An experimental `GAPSmartTimelineContractSelector` node that pulls one routed shot contract at a time and exposes Director-ready or lane-handoff strings without manual JSON parsing.
- An experimental `GAPSmartTimelineDirectorBridge` node that turns one selected Director contract into directly wireable `GAPDirector` inputs.
- An experimental `GAPSmartTimelineDirectorRender` node that wraps `GAPDirector` for bridge-driven smart-timeline shots, keeps only the active render controls on the canvas instead of the full standalone Director editor UI, and now turns bridge negative prompts into a real negative conditioning branch.
- An experimental `GAPSmartTimelineHandoffBridge` node that turns one selected guide-video or first/last-frame contract into directly wireable handoff values for reusable lane subgraphs.
- `GAPLoadAudioUI` now accepts linked path plus linked start/end/duration overrides, so Smart Timeline speech audio can drive the bundled LipSync GAP bridge without manual re-selection or stale trim bounds.
- An experimental `GAPSmartTimelineGuideVideoPrep` node that loads the selected guide clip and emits a trimmed guide-video batch using the handoff duration, fps, and resolution values.
- An experimental `GAPSmartTimelineGuideVideoSequencer` node that samples the prepared guide clip and applies those guide frames across an LTX latent timeline without manual per-frame widget wiring.
- An experimental `GAPSmartTimelineFirstLastGuidePrep` node that loads the selected first and last frame assets and emits `GAPSequencer` / `GAPKeyframer`-ready guide inputs.
- An experimental `GAPSmartTimelineRouter` node that breaks planner output into lane-specific shot contracts and a flat render queue for downstream branches.
- An experimental `GAPSmartTimelineSupervisor` node that tracks which smart-timeline assembly slots are still missing rendered clips.
- An experimental `GAPSmartTimelineAssembler` node that stitches pre-rendered smart-timeline segments back into one clip using the planner manifest.
- Safer media-loading routes and more resilient workflow behavior around missing or invalid source files.
- PromptRelay budget guards for large LTX 2.3 timeline jobs, including early matrix-size estimates for video and audio attention masks.
- A one-click installer path that sets up the bundled LTX 2.3 workflows instead of leaving model and dependency wiring to the user.
- Refreshed bundled workflows and docs so the local package identity, setup notes, and workflow metadata stay in sync.

## README Maintenance Rule

- Every new node, bundled workflow, or user-facing LTX feature added to this fork should also be added to this README.
- When a workflow gains a new mode, dependency, or setup requirement, update both this README and the in-canvas **How It Works** note in the same change.
- If a new feature is experimental or depends on an external node pack, label it clearly here instead of implying that it is built in.

## One-Click Install

### v2 MiniMax H3 / LTX-2.5 Updater (`install_or_update.bat`)

1. Double-click `install_or_update.bat` to detect ComfyUI's Python (`python_embeded` or `.venv`), install lightweight dependencies (`huggingface_hub`, `psutil`, `requirements.txt`) **without modifying PyTorch/CUDA**, check `sageattention`, and audit installed models in `ComfyUI/models/`.
2. Optional flags:
   - `install_or_update.bat --download-h3` — Download missing MiniMax H3 (24GB + 8GB) weights.
   - `install_or_update.bat --download-h3-8gb` — Download missing MiniMax H3 8GB Low-VRAM weights only.
   - `install_or_update.bat --download-ltx25` — Download missing LTX-2.5 weights (requires Hugging Face gated access).
   - `install_or_update.bat --check-only` — Audit environment and models without downloading.

> **MiniMax H3 License Notice:** MiniMax H3 open weights are governed by the **MiniMax H3 Community License** (non-commercial local use vs. commercial and regional restrictions). Review official MiniMax H3 license terms before commercial deployment.

### Legacy LTX 2.3 Bundle Installer (`install.bat`)

1. Place `ComfyUI-Geekatplay-VideoEditorSuite` inside `ComfyUI/custom_nodes`.
2. Double-click `install.bat` from the package folder.
3. Wait for dependency installation, ffmpeg setup, and model downloads to finish.
4. Restart ComfyUI.

### What `install.bat` does

- Installs the Python requirements from `requirements.txt` into your ComfyUI Python environment.
- Downloads an ffmpeg build into the ComfyUI root if ffmpeg is not already available.
- Sets `VHS_FORCE_FFMPEG_PATH` and `IMAGEIO_FFMPEG_EXE` for future runs.
- Downloads the bundled LTX workflow model set into `ComfyUI/models`.
- Creates the workflow-compatible LoRA alias at `models/loras/ltx2/ltx-2.3-22b-distilled-lora-dynamic_fro09_avg_rank_105_bf16.safetensors`.

### Optional Installer Modes

- `install.bat --deps-only`
  Install only Python requirements.
- `install.bat --models-only`
  Download only the bundled LTX workflow models.
- `install.bat --skip-ffmpeg`
  Skip ffmpeg setup if you already manage it yourself.
- `install.bat --no-pause`
  Useful when running from an existing terminal.

## Node Groups

### VideoSuite v2 Nodes (`Geekatplay/VideoSuite`)

- `GeekatplayH3AcceleratorConfig`: configures local MiniMax H3 runs (`pruned_int8_convrot` / FastH3 / Ref2VA), optional SageAttention patching (`auto` / `off` / `sage2_fallback` with safe PyTorch SDPA fallback), step-forecasting / token-caching flags, Temporal Upscaler 4x V2 mode, and `24GB Fast` / `12-16GB Balanced` / `8GB Ultra-Low` presets.
- `GeekatplayLowVRAMOptimizer`: dedicated 8GB VRAM memory-guard passthrough with configurable block-swap offloading (20 blocks on 8GB), safe resolution/frame cap enforcement (832×480 / 81 frames on 8GB), tiled video/audio VAE sizing, and sequential CUDA/RAM cache + model-unload stage purges.
- `GeekatplayLocalDirectorBridge`: reads a Local Director (MIT) scene manifest JSON (`prompt`, `dialogue`, `duration`, `seed`, `reference_image`) and outputs stitch-ready shot parameters and filename prefixes.
- `GeekatplayCatalogLauncher`: companion node to the Master Workflow Browser UI (`js/geekatplay_catalog.js`) and `/geekatplay/video_catalog` routes serving `catalog/catalog.json` and `catalog/previews/`.
- `GeekatplayResourceMonitor`: live GPU, VRAM, System RAM, CPU, temperature, power draw, Peak VRAM, and 60-second sparkline telemetry node + always-available top-bar pill & draggable Floating HUD (`js/geekatplay_resource_monitor.js` + `/geekatplay/system_stats`).
- `GeekatplayVideoCompareGrid`: stitches two video batches into labeled Side-by-Side, Stacked, or animated Split Wipe comparison videos for side-by-side model showdowns.

### Timeline And Guide Tools

- `GAPDirector`: visual prompt timeline editor.
- `GAPSmartTimelineDirectorBridge`: converts a selected Director contract into directly wireable `GAPDirector` input values.
- `GAPSmartTimelineDirectorRender`: bridge-driven Director render wrapper that hides the standalone `GAPDirector` editor controls and now keeps all Director-compatible (`t2v` / `i2v`) segments from the planner timeline instead of collapsing to only the first selected shot.
- `GAPSmartTimelineGuideVideoPrep`: loads guide-video references using smart-timeline handoff values and emits ready-to-wire clip outputs.
- `GAPSmartTimelineGuideVideoSequencer`: samples prepared guide-video frames and applies them directly to an LTX latent timeline.
- `GAPSmartTimelineFirstLastGuidePrep`: loads first/last-frame references and emits guide batches plus insert frames for `GAPSequencer` or `GAPKeyframer`.
- `GAPSmartTimelineHandoffBridge`: converts a selected guide-video or first/last-frame contract into reusable lane handoff values.
- `GAPSmartTimelinePlanner`: visual mixed-mode timeline planner and manifest compiler for t2v, i2v, v2v, and first/last-frame shots.
- `GAPSmartTimelineContractSelector`: selects one routed shot contract and exposes lane-ready strings for reusable render subgraphs.
- `GAPSmartTimelineRouter`: lane-specific export splitter for director, guide-video, and first/last-frame shot contracts.
- `GAPSmartTimelineSupervisor`: slot-completion checker for rendered smart-timeline segment clips.
- `GAPSmartTimelineAssembler`: assembles pre-rendered smart-timeline segment clips into one editorial timeline.
- `GAPDirectorGuide`: guide-image application node for timeline data.
- `GAPSequencer`: guide-frame sequencing across a latent timeline.
- `GAPKeyframer`: in-place frame replacement for keyframe workflows.
- `GAPIntAffine`: small integer affine helper for bundled workflow frame-count math without external math packs.
- `GAPMultiImageLoader`: gallery-driven multi-image loading.

### Timeline Video Editor

- `GAPVideoTimelineEditor`: the timeline, shot, reference, transition and music editor. Outputs the project and loads no video model.
- `GAPTimelineGenerate`: renders every shot of a project and assembles the film from ComfyUI's Run button.
- `GAPTimelineResult`: plays the newest finished film and every shot on the canvas, saves a copy, and loads the film for use in a graph.

### Media Loading And Utility

- `GAPLoadVideoUI`: video trimming, preview, crop, resize, and audio extraction.
- `GAPLoadAudioUI`: audio trimming with interactive controls plus linked audio, start, end, and duration overrides.
- `GAPSpeechLengthCalculator`: quote-aware speech timing helper.

### Editing And Export

- `GAPAudioBedMixer`: mix edited clip audio with an uploaded background music bed.
- `GAPClipEditor`: trim, reverse, loop, ping-pong, retime, frame blend, fades, and audio gain.
- `GAPLayerComposer`: timed video-on-video overlays with blend modes, fades, and audio ducking.
- `GAPTransitionComposer`: crossfades, wipes, slides, hold frames, and audio crossfades between clips.
- `GAPMotionTextFX`: text overlays, freeze inserts, and speed ramps.
- `GAPVideoExporter`: container, codec, preset, bitrate, and audio mux controls.

## Workflows (`workflows/`)

All **33 workflows** live in one unified `workflows/` folder (compatible with both ComfyUI's built-in **Browse Templates** menu and the **🎬 Geekatplay Templates** top-bar browser). Every video workflow includes native ComfyUI `CreateVideo -> SaveVideo` (`Finished Video · Preview & Save`) or `GAPTimelineResult` preview playback alongside `GAPVideoExporter`, and all 12 flagship v2/WOW workflows (`00`–`11`) include the live **`GeekatplayResourceMonitor`** on canvas.

See the complete scannable table with VRAM tiers, required models, and tips in **[WORKFLOW_CATALOG.md](WORKFLOW_CATALOG.md)**.

### New v2 & WOW Viral Workflows (`00`–`11`)

- `workflows/00 - Geekatplay Video Editor Suite - Master Workflow Catalog.json` — Starter hub with the interactive Catalog Launcher node, Live Resource Monitor, VRAM/model matrix, and Local Director bridge.
- `workflows/01 - Geekatplay Video Editor Suite - MiniMax H3 T2V I2V Fast (24GB).json` — Fast RTX 3090 MiniMax H3 `pruned_int8_convrot` + 8-step Turbo LoRA + SageAttention + native stereo audio.
- `workflows/02 - Geekatplay Video Editor Suite - MiniMax H3 R2V Character Lock (24GB).json` — Reference-to-Video locking identity, wardrobe, scene style, and voice (`<Picture 1>`, `<Picture 2>`, `<Audio 1>`).
- `workflows/03 - Geekatplay Video Editor Suite - MiniMax H3 Low-VRAM Turbo (8GB).json` — 8GB VRAM pipeline with 20-block swap, CPU-offloaded NVFP4 text encoder, 480p / 81-frame guard, tiled VAE, and sequential stage purges.
- `workflows/04 - Geekatplay Video Editor Suite - MiniMax H3 Temporal Upscaler 4x V2.json` — Two-pass H3 upscale with Pass-1 `VAEDecodeAudio` bypass so first-pass stereo audio stays untouched.
- `workflows/05 - Geekatplay Video Editor Suite - LTX-2.5 Stereo Audio-to-Video 4K.json` — Audio-driven LTX-2.5 22B distilled generation + 2× latent spatial upscaler for 2.5K/4K VFX mastering.
- `workflows/06 - Geekatplay Video Editor Suite - MiniMax H3 Actor Recast & Motion Swap (Viggle-Style).json` — Swap a new character (`<Picture 1>`) into any driving performance video (`<Video 1>` + `<Audio 1>`) keeping motion, lighting, and voice.
- `workflows/07 - Geekatplay Video Editor Suite - AI Music Video (MiniMax Music 3 to LTX-2.5).json` — One-click original stereo song (MiniMax Music 3) -> VRAM purge -> beat-synced LTX-2.5 music video.
- `workflows/08 - Geekatplay Video Editor Suite - LTX-2.5 Ripple First-Frame Video Restyler.json` — Edit Frame 1 and propagate the new look seamlessly across the full clip while keeping original audio.
- `workflows/09 - Geekatplay Video Editor Suite - FastH3 8-Step Cinema + Pika Flex (24GB).json` — Ultra-fast distilled FastH3 V2 8-step cinema workflow with optional Pika H3 Flex LoRA.
- `workflows/10 - Geekatplay Video Editor Suite - Wan 2.2 Commercial 4-Step MoE Turbo (Apache 2.0).json` — 100% Apache 2.0 commercial-safe Wan 2.2 14B MoE 4-step lightning workflow.
- `workflows/11 - Geekatplay Video Editor Suite - Side-by-Side Model Showdown (MiniMax H3 vs LTX-2.5).json` — One shared prompt -> MiniMax H3 -> full VRAM purge -> LTX-2.5 -> labeled Side-by-Side / Split Wipe comparison MP4.

### Timeline Video Editor, Editorial, Smart Timeline & LTX-2.5 Workflows

- `workflows/Geekatplay Video Editor Suite - Timeline Video Editor - Unified Local Generate.json`
  The complete journey in one editor, text-only so it runs without extra media.
- `workflows/Geekatplay Video Editor Suite - Timeline Video Editor - Local Model Templates.json`
  One small project per supported model, each with a shot for every mode and the exact files it needs.
- `workflows/Geekatplay Video Editor Suite - Timeline Video Editor - Music Timing.json`
  Waveform, audible scrubbing, beat markers and a cut to fix by snapping.
- `workflows/Geekatplay Video Editor Suite - Timeline Video Editor - Reference and First-Last Shots.json`
  Text, first-frame, first-and-last-frame and reference shots with `@imageN` mentions and a generated bridge.
- `workflows/Geekatplay Video Editor Suite - Timeline Video Editor - Resume and Reassemble.json`
  Regenerate one changed shot, reuse the others and load the film into a graph.
- `workflows/Geekatplay Video Editor Suite - Overlay Showcase.json`
  A base clip feeds `GAPLayerComposer`, then `GAPMotionTextFX`, then `GAPVideoExporter` for picture-in-picture and overlay-style edits.
- `workflows/Geekatplay Video Editor Suite - Transition Showcase.json`
  Two loaded clips feed `GAPTransitionComposer`, then `GAPMotionTextFX`, then `GAPVideoExporter`.
- `workflows/Geekatplay Video Editor Suite - Clip Editor Export.json`
  A single loaded clip feeds `GAPClipEditor` and then `GAPVideoExporter` for trim, retime, loop, and fade workflows.
- `workflows/Geekatplay Video Editor Suite - Full Edit Chain.json`
  Two source clips feed `GAPTransitionComposer`, then `GAPClipEditor`, with optional uploaded music through `GAPLoadAudioUI` plus `GAPAudioBedMixer`, then `GAPMotionTextFX`, then `GAPVideoExporter` for a longer editorial stack.
- `workflows/Geekatplay Video Editor Suite - Smart Timeline Planner.json`
  A mixed-mode visual planning canvas that lets you add text, image, video, and first/last-frame segments on one planner timeline, then drills into routed shots with `GAPSmartTimelineContractSelector`, converts Director-compatible shots with `GAPSmartTimelineDirectorBridge`, converts non-Director shots with `GAPSmartTimelineHandoffBridge`, prepares guide clips with `GAPSmartTimelineGuideVideoPrep`, points the guide-video lane at `GAPSmartTimelineGuideVideoSequencer`, prepares first/last-frame guide batches with `GAPSmartTimelineFirstLastGuidePrep`, routes lane-specific contracts through `GAPSmartTimelineRouter`, checks slot readiness with `GAPSmartTimelineSupervisor`, and then feeds the normalized plan into `GAPSmartTimelineAssembler` for stitching pre-rendered segment clips. Queueing the planner alone is expected to finish quickly and write a summary text file; it is not a full render workflow by itself.
- `workflows/Geekatplay Video Editor Suite - Smart Timeline Director Render.json`
  A slimmer render-capable companion to the planner workflow that sends routed Director-compatible contracts through `GAPSmartTimelineDirectorBridge`, `GAPSmartTimelineDirectorRender`, and `SaveVideo`. The wrapper keeps the standalone `GAPDirector` editor widgets hidden while preserving multi-segment text prompts for Director-compatible timeline segments.
- `workflows/Geekatplay Video Editor Suite - Smart Timeline Director Debug.json`
  A small diagnostic workflow that skips the heavy render branch and only writes the planner, router, selector, bridge, and supervisor state to text or JSON files so you can see exactly why a selected shot does or does not qualify for `GAPDirector`.
- `workflows/Geekatplay Video Editor Suite - Smart Timeline V2V Lane.json`
  A focused guide-video LTX lane that replaces the manual multi-image guide setup with `GAPSmartTimelineGuideVideoPrep` plus `GAPSmartTimelineGuideVideoSequencer`, while keeping the stable two-stage LTX render path for reusable v2v shots.
- `workflows/Geekatplay Video Editor Suite - Smart Timeline FFLF Lane.json`
  A focused first/last-frame Smart Timeline lane that routes one `fflf` contract through `GAPSmartTimelineHandoffBridge`, `GAPSmartTimelineFirstLastGuidePrep`, and the bundled LTX first/last-frame render path.
- `workflows/Geekatplay Video Editor Suite - Smart Timeline Unified Render.json`
  A single Smart Timeline canvas that keeps the working Director render path, adds an in-canvas `Render a First & Last Shot` toggle, and routes either the Director output or the first/last-frame lane into one shared `SaveVideo` preview branch.
- `workflows/Geekatplay Video Editor Suite - LTX 2.5 Director Lab.json`
  A compatibility-safe LTX-2.5 Director hub with an in-canvas note pointing to the companion first/last-frame, custom-audio, and lip-sync workflows. All 9 legacy LTX 2.3 and Smart Timeline render workflows are now upgraded to **LTX-2.5 22B Distilled** (`diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors` + Gemma-4 12B + LTX-2.5 video/audio VAEs + 2× latent upscaler) with zero external math-pack dependencies (`GAPIntAffine`).
- `workflows/Geekatplay Video Editor Suite - LipSync GAP Bridge.json`
  An optional post-generation bridge workflow for exact mouth-sync work when `GeekatplayStudio/ComfyUI-LipSync-GAP` is installed.

Bundled workflow refresh note: these JSON files were refreshed to the current local node snapshots. If ComfyUI still shows missing linked audio inputs or older Smart Timeline sockets after updating, close the old canvas copy and reload the workflow from disk so the new node surfaces are picked up.

## Preview GIFs

### Transition Showcase

![Transition Showcase Preview](docs/assets/transition-showcase.gif)

### Clip Editor Export

![Clip Editor Export Preview](docs/assets/clip-editor-export.gif)

### Full Edit Chain

![Full Edit Chain Preview](docs/assets/full-edit-chain.gif)

`Full Edit Chain` is an editorial example, not a text-to-video workflow. `GAPMotionTextFX` only burns overlay text onto the edited frames; it does not steer generation from a prompt. The workflow now also includes an optional `GAPLoadAudioUI -> GAPAudioBedMixer` path so you can upload and trim a background music bed on-canvas before export. Use `Geekatplay Video Editor Suite - LTX 2.3 Director Lab.json` or `GAPDirector` when you want prompt-driven generation.

## Workflow Starting Points

- If you only want editorial tools, start with the four Geekatplay editor/export demo workflows. They do not need checkpoints, VAEs, or text encoders.
- If you want the compatibility-safe bundled LTX entry point, start with `Geekatplay Video Editor Suite - LTX 2.3 Director Lab.json`. It keeps the full expanded Director canvas and points to the companion workflows for the other modes.
- If you want one Smart Timeline render canvas for both Director-compatible shots and first/last-frame shots, start with `Geekatplay Video Editor Suite - Smart Timeline Unified Render.json` and turn on `Render a First & Last Shot` only when the selected shot is `fflf`.
- If you want the mixed timeline planner to actually render all Director-compatible (`t2v` / `i2v`) segments on the Director lane, start with `Geekatplay Video Editor Suite - Smart Timeline Director Render.json`.
- If that render workflow finishes too fast or produces no video, run `Geekatplay Video Editor Suite - Smart Timeline Director Debug.json` first and inspect the exported router, selector, bridge, contract, and plan files in `ComfyUI/output/Geekatplay/VideoEditorSuite`.
- If you want a focused reusable guide-video render lane for smart-timeline `v2v` shots, start with `Geekatplay Video Editor Suite - Smart Timeline V2V Lane.json`.
- If you want a focused reusable first/last-frame render lane for smart-timeline `fflf` shots, start with `Geekatplay Video Editor Suite - Smart Timeline FFLF Lane.json`.
- If you want timeline-driven LTX generation on a smaller canvas, use the other bundled LTX workflows after running `install.bat` so the required models and `ComfyUI-KJNodes` dependency land in the correct places.
- The copied LTX workflows still include in-canvas FAQ notes so you can confirm every expected filename directly inside ComfyUI.
- `GAPDirector` now runs a PromptRelay preflight safety check before large timeline jobs so oversized video or audio attention masks fail early with guidance instead of trying to allocate huge penalty matrices.

## LTX 2.3 Coverage

The current fork already exposes most of the practical LTX 2.3 workflow surface:

- Text to video:
  Use `Geekatplay Video Editor Suite - LTX 2.3 Director Lab.json` or `GAPDirector` directly for timeline-driven prompt changes, then fall back to the smaller bundled LTX examples when you want a narrower canvas.
- Mixed-mode planning:
  Use `GAPSmartTimelinePlanner` when you want one visual planner timeline that mixes t2v, i2v, v2v, and first/last-frame shots. It validates and normalizes mixed segments, exports Director-compatible data only when every segment can map to `GAPDirector`, and annotates assembly slots for `GAPSmartTimelineAssembler`.
- Lane export contracts:
  The planner now also writes `timeline_plan.lane_exports` and `timeline_plan.render_queue`, so mixed timelines emit direct handoff contracts for Director shots, guide-video shots, and first/last-frame shots instead of leaving those branches as plain notes.
- Mixed-mode routing:
  Use `GAPSmartTimelineRouter` right after planning when you want those lane exports split into standalone node outputs instead of manually parsing JSON inside the workflow.
- Per-shot lane handoff:
  Use `GAPSmartTimelineContractSelector` on one routed lane array when you want to drive a reusable Director, guide-video, or first/last-frame subgraph one contract at a time.
- Director bridging:
  Use `GAPSmartTimelineDirectorBridge` after the selector when the chosen contract is Director-compatible and you want outputs that line up directly with `GAPDirector` inputs or with `GAPSmartTimelineDirectorRender`.
- Non-Director handoff bridging:
  Use `GAPSmartTimelineHandoffBridge` after the selector when the chosen contract is a guide-video or first/last-frame shot and you want reusable handoff values for those lanes.
- Guide-video prep:
  Use `GAPSmartTimelineGuideVideoPrep` after the handoff bridge when the chosen shot belongs to the guide-video lane and you want a loaded guide clip that already respects the planned duration and resolution.
- Guide-video sequencing:
  Use `GAPSmartTimelineGuideVideoSequencer` after the prep node inside your v2v lane when you want the loaded guide clip sampled and applied across the latent timeline without manual `insert_frame_n` wiring.
- First/last-frame guide prep:
  Use `GAPSmartTimelineFirstLastGuidePrep` after the handoff bridge when the chosen shot belongs to the first/last-frame lane and you want `multi_input`, insert frames, and strengths ready for `GAPSequencer` or `GAPKeyframer`.
- Mixed-mode supervision:
  Use `GAPSmartTimelineSupervisor` between planning and assembly when you want a quick answer to "which rendered segment slots are still missing" before you run `GAPSmartTimelineAssembler`.
- Mixed-mode assembly:
  Use `GAPSmartTimelineAssembler` after you render each segment clip through its own lane. It consumes the planner manifest, places the segment clips in plan order, optionally preserves timeline gaps, and emits one stitched clip with audio.
- Image to video:
  Use the companion `LTX I2V First Last Frame` workflows, or `GAPDirector` with guide-image timeline segments or `GAPSequencer` plus `GAPMultiImageLoader` for first-frame, last-frame, and multi-keyframe guide workflows.
- Video to video:
  Use `Geekatplay Video Editor Suite - Smart Timeline V2V Lane.json` when you want the focused bundled path, or build your own by feeding a guide clip through `GAPSmartTimelineGuideVideoPrep` plus `GAPSmartTimelineGuideVideoSequencer` inside a guide-driven LTX lane.
- First/last frame and sparse keyframes:
  Use the bundled `LTX I2V First Last Frame` workflows, or build your own with `GAPSequencer` or `GAPKeyframer`.
- Custom audio and audio-driven shots:
  Use `GAPLoadAudioUI` with the bundled custom-audio LTX workflow, or use the `combined_audio` / `audio_latent` outputs from `GAPDirector` when the workflow uses the LTX audio path.
- Editorial finishing after generation:
  Run the generated clip through `GAPClipEditor`, `GAPTransitionComposer`, `GAPLayerComposer`, `GAPMotionTextFX`, and `GAPVideoExporter` instead of rebuilding finishing steps in separate tools.
- Exact lip-sync post pass:
  Use `Geekatplay Video Editor Suite - LipSync GAP Bridge.json` after installing `GeekatplayStudio/ComfyUI-LipSync-GAP` when you need a dedicated mouth-sync stage instead of the lighter audio-driven LTX path.

## Lip-Sync And Stability Notes

- This fork is audio-ready by itself, and now includes a bundled bridge workflow for the org's dedicated lip-sync add-on: `GeekatplayStudio/ComfyUI-LipSync-GAP`.
- The existing LTX workflows support custom audio, audio latents, and audio-aligned export, which is the correct base for audio-driven shots before a stricter mouth-sync pass.
- If you need strict mouth-shape matching, install `ComfyUI-LipSync-GAP` and use `Geekatplay Video Editor Suite - LipSync GAP Bridge.json`. That exact solver is still an optional add-on rather than a built-in node set in this repo.
- The stability work in this fork is focused on predictable workflow opening, safer media I/O, resilient editorial nodes, and early PromptRelay memory checks for long LTX jobs.

## Optional Lip-Sync Add-On

- Recommended add-on: `https://github.com/GeekatplayStudio/ComfyUI-LipSync-GAP`
- Install it under `ComfyUI/custom_nodes/ComfyUI-LipSync-GAP` and run its `install.bat`.
- The bridge workflow expects the LipSync GAP add-on to provide `GapLipSyncModelLoader` and `GapLipSyncSampler`, plus the `latentsync_unet.pt`, Whisper checkpoint, and Mediapipe face landmarker assets described in that repo.

## Documentation

- [Master Workflow Catalog (All 33 Workflows)](WORKFLOW_CATALOG.md)
- [Getting Started](docs/getting-started.md)
- [Node Reference](docs/node-reference.md)
- [Workflows](docs/workflows.md)
- [Development And Validation](docs/development-and-validation.md)

## Compatibility

- Needs ComfyUI 0.35.0 or newer. The timeline editor's prompt enhancement needs 0.44.0 or newer.
- Media paths must be inside ComfyUI's `input`, `output` or `temp` folder. Paths elsewhere on disk are refused.
- This package is additive and does not replace the original WhatDreamsCost package.
- The bundled LTX workflows expect the LTX-capable nodes plus `ComfyUI-KJNodes`; `install.bat` now installs that node pack automatically.
- The custom guide socket type remains `GUIDE_DATA` for workflow compatibility.
- PromptRelay safety guards now block oversized video and scaled-audio attention masks before expensive allocation and report the estimated matrix size in the error.

## Repository

- GitHub: `https://github.com/GeekatplayStudio/video-editor-suite`
