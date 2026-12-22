# Geekatplay Video Editor Suite v2 for ComfyUI

**Created by Vladimir Chopine · [geekatplay.com](https://www.geekatplay.com) · [YouTube @geekatplay](https://www.youtube.com/@geekatplay)**

A complete, creator-ready local AI video production & nonlinear editing suite for **ComfyUI v0.49.0+** — uniting **40 custom nodes**, **34 ready-to-run workflows**, an in-ComfyUI **Master Workflow Catalog Browser**, an all-local **One-Idea AI Short Film Studio**, a **Live GPU / VRAM / RAM Resource Monitor** (with real 8 GB VRAM cap enforcement), an interactive **Multi-Shot Timeline Video Editor**, and a **Zero-VRAM Editorial Finishing Stack**.

---

## Visual Tour

### Master Workflow Catalog Browser (34 Workflows in One Click)
Click **🎬 Geekatplay Templates** in ComfyUI's top menu bar (or right-click the canvas) to search, filter by VRAM tier (`All`, `8GB Low VRAM`, `MiniMax H3`, `LTX-2.5 / Kling`, `Tools & Existing`), inspect required models, and load any workflow cleanly into a new tab.

![Geekatplay Master Workflow Catalog Browser](docs/assets/screenshot-master-catalog.png)

### Main Hub (`00 - Master Workflow Catalog`) & Live Resource Monitor
Open `workflows/00 - Geekatplay Video Editor Suite - Master Workflow Catalog.json` for the interactive Catalog Launcher, Local Director (MIT) scene bridge, VRAM/model matrix, and the live **GPU / VRAM / RAM Resource Monitor** (available as a top-bar pill, a draggable Floating HUD over any workflow, and an embedded canvas node).

![Main Hub Canvas and Floating Live Monitor](docs/assets/screenshot-main-hub.png)

<p align="center">
  <img src="docs/assets/screenshot-resource-monitor.png" alt="Geekatplay Live GPU VRAM RAM Resource Monitor" width="420" />
</p>

### Interactive Multi-Shot Timeline Video Editor (`GAPVideoTimelineEditor`)
Direct a complete multi-shot film inside a single ComfyUI node: shots, `@imageN` references, first/last frames, generated transitions, multi-track music with waveform & audible scrubbing, beat markers, incremental per-shot caching, and resume support — compatible with **LTX-2.5**, **MiniMax H3**, **Wan 2.2**, **HunyuanVideo 1.5**, **Kandinsky 5**, **Cosmos**, and **SVD**.

![Timeline Video Editor Interface](docs/assets/screenshot-timeline-editor.png)

### Real 8 GB Low-VRAM MiniMax H3 Pipeline & Side-by-Side Model Showdown

| 8 GB Low-VRAM MiniMax H3 Turbo (Real 8 GB VRAM Cap) | Side-by-Side Model Showdown (MiniMax H3 vs LTX-2.5) |
| --- | --- |
| ![8GB Low-VRAM MiniMax H3 Workflow](docs/assets/screenshot-8gb-lowvram.png) | ![Side-by-Side Model Showdown Workflow](docs/assets/screenshot-wow-showdown.png) |

---

## What's Included at a Glance

- **Master Workflow Catalog Browser (`js/geekatplay_catalog.js`):** Top-bar **🎬 Geekatplay Templates** launcher + canvas context menu + `GeekatplayCatalogLauncher` node powered by `GET /geekatplay/video_catalog`.
- **Live Resource Monitor (`js/geekatplay_resource_monitor.js` + `GeekatplayResourceMonitor`):** Real-time top-bar pill, draggable Floating HUD, and embedded canvas node showing **ComfyUI VRAM (PyTorch Allocated / Reserved + Hardware Peak)**, **Total GPU VRAM**, **System RAM**, **GPU Load %**, **CPU %**, **Temp (°C) & Power (W)**, **60-second sparkline**, **currently running node & step**, elapsed render timer, and one-click **`🧹 Free VRAM`**.
- **Real 8 GB VRAM Enforcement (`GeekatplayLowVRAMOptimizer`):** Enforces a genuine `<= 8.0 GB` VRAM ceiling directly on `comfy.model_management` (`VRAMState.LOW_VRAM` + `EXTRA_RESERVED_VRAM`), pairs with 20-block swap hints, CPU-offloaded NVFP4 text encoding, 480p / 81-frame guard, tiled video/audio VAE decode, and sequential CUDA/RAM stage purges — so you can test and prove 8 GB execution even on a 24 GB RTX 3090.
- **34 Unified Workflows in `workflows/`:** Every video workflow includes ComfyUI's native **`CreateVideo -> SaveVideo` (`Finished Video · Preview & Save`)** playable video+audio player alongside `GAPVideoExporter` (or `GAPTimelineResult`), complete in-canvas **Required Models** notes, and zero external math-pack dependencies (`GAPIntAffine`).
- **Editorial Finishing Stack (Zero VRAM Required):** Trim, reverse, loop, ping-pong, speed-ramp, freeze-hold, picture-in-picture compositing, crossfades/wipes/slides, animated text overlays, background music ducking, and muxed MP4/MOV/WebM/GIF export.
- **Side-by-Side Safe Namespace:** All legacy/copied timeline tools live under `GAP*` and all new v2 tools live under `Geekatplay/VideoSuite` so this pack coexists cleanly alongside upstream node packs with zero node-ID collisions.

---

## Quick Install & Model Setup

### Recommended: v2 Idempotent Installer (`install_or_update.bat`)

1. Clone or place `ComfyUI-Geekatplay-VideoEditorSuite` inside `ComfyUI/custom_nodes/`.
2. Run **`install_or_update.bat`** (auto-detects ComfyUI's `python_embeded` or `.venv`, installs lightweight packages from `requirements.txt` + `huggingface_hub` + `psutil` **without touching or downgrading PyTorch/CUDA**, checks `sageattention`, and audits installed models).
3. Restart ComfyUI and click **🎬 Geekatplay Templates** in the top menu bar.

```bat
:: Audit environment, SageAttention & installed models (no downloads)
install_or_update.bat --check-only

:: Download missing MiniMax H3 (24GB + 8GB) weights from Comfy-Org/MiniMax-H3
install_or_update.bat --download-h3

:: Download missing MiniMax H3 8GB Ultra-Low VRAM weights only
install_or_update.bat --download-h3-8gb

:: Download missing LTX-2.5 weights (requires accepting Lightricks/LTX-2.5 license + hf auth login)
install_or_update.bat --download-ltx25

:: Install Python dependencies only
install_or_update.bat --deps-only
```

*(Note: The editorial/finishing workflows require **zero AI models** and work immediately after installing Python dependencies. Legacy `install.bat` is also kept for full ffmpeg + `ComfyUI-KJNodes` provisioning.)*

---

## Complete Workflow Suite (34 Workflows in `workflows/`)

All 34 workflows are documented in detail in **[WORKFLOW_CATALOG.md](WORKFLOW_CATALOG.md)** (auto-synced with [`catalog/catalog.json`](catalog/catalog.json)) and launchable directly from **🎬 Geekatplay Templates**.

### Flagship v2 & WOW Viral Workflows (`00`–`12`)
Every flagship workflow includes an embedded **`GeekatplayResourceMonitor`**, complete in-canvas model paths, and native **`CreateVideo -> SaveVideo`** preview + **`GAPVideoExporter`**.

| # | Workflow | Min VRAM | What It Does |
| --- | --- | --- | --- |
| `00` | **[Master Workflow Catalog](workflows/00%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20Master%20Workflow%20Catalog.json)** | `0GB` | Starter hub with Catalog Launcher button, Live Resource Monitor, VRAM matrix & Local Director bridge |
| `01` | **[MiniMax H3 T2V / I2V Fast (24GB)](workflows/01%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20MiniMax%20H3%20T2V%20I2V%20Fast%20%2824GB%29.json)** | `24GB` | Fast RTX 3090 `pruned_int8_convrot` + 8-step Turbo LoRA + SageAttention + native stereo audio |
| `02` | **[MiniMax H3 R2V Character Lock (24GB)](workflows/02%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20MiniMax%20H3%20R2V%20Character%20Lock%20%2824GB%29.json)** | `24GB` | Lock actor identity, wardrobe, scene style & voice via `<Picture 1>`, `<Picture 2>`, `<Audio 1>` |
| `03` | **[MiniMax H3 Low-VRAM Turbo (8GB)](workflows/03%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20MiniMax%20H3%20Low-VRAM%20Turbo%20%288GB%29.json)** | `8GB` | Real `<= 8 GB` VRAM cap + 20-block swap + CPU NVFP4 CLIP + 480p / 81f guard + tiled VAE + stage purges |
| `04` | **[MiniMax H3 Temporal Upscaler 4x V2](workflows/04%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20MiniMax%20H3%20Temporal%20Upscaler%204x%20V2.json)** | `16GB` | Two-pass H3 upscale with Pass-1 `VAEDecodeAudio` bypass so stereo voice & SFX stay untouched |
| `05` | **[LTX-2.5 Stereo Audio-to-Video 4K](workflows/05%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20LTX-2.5%20Stereo%20Audio-to-Video%204K.json)** | `24GB` | Audio-driven LTX-2.5 22B distilled generation + 2× latent spatial upscaler for 2.5K/4K VFX mastering |
| `06` | **[WOW · MiniMax H3 Actor Recast & Motion Swap](workflows/06%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20MiniMax%20H3%20Actor%20Recast%20%26%20Motion%20Swap%20%28Viggle-Style%29.json)** | `24GB` | Viggle-style full-body actor swap: drop `<Picture 1>` into any driving video (`<Video 1>` + `<Audio 1>`) |
| `07` | **[WOW · One-Click AI Music Video (Music 3 -> LTX-2.5)](workflows/07%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20AI%20Music%20Video%20%28MiniMax%20Music%203%20to%20LTX-2.5%29.json)** | `24GB` | MiniMax Music 3 composes an original stereo song -> full VRAM purge -> LTX-2.5 renders beat-synced video |
| `08` | **[WOW · LTX-2.5 Ripple First-Frame Restyler](workflows/08%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20LTX-2.5%20Ripple%20First-Frame%20Video%20Restyler.json)** | `16GB` | Edit just Frame 1 and propagate the new wardrobe, lighting, or style across the full video + audio |
| `09` | **[WOW · FastH3 8-Step Cinema + Pika Flex](workflows/09%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20FastH3%208-Step%20Cinema%20%2B%20Pika%20Flex%20%2824GB%29.json)** | `24GB` | Distilled `fastvideo_fasth3_8step_v2` 8-step cinema pipeline + optional Pika H3 Flex LoRA |
| `10` | **[WOW · Wan 2.2 Commercial 4-Step MoE (Apache 2.0)](workflows/10%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20Wan%202.2%20Commercial%204-Step%20MoE%20Turbo%20%28Apache%202.0%29.json)** | `12GB` | 100% **Apache 2.0** commercial-safe Wan 2.2 14B High/Low-Noise MoE + LightX2V 4-step lightning LoRAs |
| `11` | **[WOW · Side-by-Side Showdown (H3 vs LTX-2.5)](workflows/11%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20Side-by-Side%20Model%20Showdown%20%28MiniMax%20H3%20vs%20LTX-2.5%29.json)** | `24GB` | One shared prompt -> MiniMax H3 -> full VRAM purge -> LTX-2.5 -> labeled Side-by-Side / Split Wipe MP4 |
| `12` | **[WOW · One-Idea AI Short Film Studio (All-Local)](workflows/12%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20One-Idea%20AI%20Short%20Film%20Studio%20%28All-Local%29.json)** | `16–24GB` | Single idea -> Qwen 3.5 9B local LLM screenplay -> MiniMax H3 Image `<Picture 1>` character-locked keyframes -> MiniMax Music 3 score -> 4× MiniMax H3 8-Step video+dialogue/SFX shots -> cuts, hook/reveal titles, music ducking & 9:16 MP4 |

### Additional Workflow Families (21 Workflows in `workflows/`)
- **Timeline Video Editor (5):** `Unified Local Generate`, `Local Model Templates` (all 13 supported model profiles side-by-side), `Music Timing`, `Reference and First-Last Shots`, `Resume and Reassemble`.
- **Zero-VRAM Editorial & Finishing (4):** `Clip Editor Export`, `Full Edit Chain`, `Overlay Showcase`, `Transition Showcase`.
- **Smart Timeline Mixed-Mode Orchestration (6):** `Smart Timeline Planner`, `Director Debug`, `Director Render` *(LTX-2.5)*, `FFLF Lane` *(LTX-2.5)*, `V2V Lane` *(LTX-2.5)*, `Unified Render` *(LTX-2.5)*.
- **LTX-2.5 Director & First/Last Frame (5):** `LTX 2.5 Director Lab`, `LTX 2.5 Director (Subgraphs)`, `LTX 2.5 I2V First-Last (2-Stage)`, `LTX 2.5 I2V First-Last (3-Stage)`, `LTX 2.5 I2V First-Last Custom Audio`.
- **Optional Add-On Bridge (1):** `LipSync GAP Bridge` (for strict phoneme mouth-sync with `GeekatplayStudio/ComfyUI-LipSync-GAP`).

---

## Complete Node Inventory (40 Nodes)

### VideoSuite v2 Nodes (`Geekatplay/VideoSuite` — 8 Nodes)
| Node | Purpose |
| --- | --- |
| **`GeekatplayIdeaToScreenplayBrief`** | Converts a single short or detailed movie idea into a strict JSON local-LLM director prompt (`TextGenerateV2`), format/aspect preset (`9:16`, `16:9`, `1:1`), H3-aligned frame counts & music duration |
| **`GeekatplayScreenplayTimelineCompiler`** | Parses local-LLM screenplay JSON (with resilient fallback) into 4 `<Picture 1>` character-locked keyframe prompts, 4 MiniMax H3 video+dialogue+SFX prompts, Music 3 cues, Hook/Reveal captions & `GAPVideoTimelineEditor` project JSON |
| **`GeekatplayResourceMonitor`** | Live GPU, ComfyUI VRAM (`[8GB CAP]` + Peak), System RAM, CPU, Temp/Power, active node/step, 60s sparkline & `🧹 Free VRAM` button (canvas node + top-bar pill + draggable HUD) |
| **`GeekatplayLowVRAMOptimizer`** | Real ComfyUI VRAM cap enforcement (`8GB` / `12GB` / `16GB` / `24GB`), 20-block swap hints, 480p/81f guard, tiled VAE sizing, and aggressive CUDA/RAM stage purges |
| **`GeekatplayH3AcceleratorConfig`** | MiniMax H3 `pruned_int8_convrot` / FastH3 / Ref2VA config, safe SageAttention patching (auto fallback to PyTorch SDPA), step-forecasting / token-caching flags & VRAM presets |
| **`GeekatplayVideoCompareGrid`** | Auto-matches dimensions & frames of two videos and outputs labeled **Side-by-Side**, **Stacked**, or animated **Split Wipe** comparison clips |
| **`GeekatplayLocalDirectorBridge`** | Path-safe JSON scene-manifest loader for Local Director (MIT) batch shot rendering with consistent stitch-ready clip prefixes |
| **`GeekatplayCatalogLauncher`** | Companion node to the Master Workflow Browser modal and `/geekatplay/video_catalog` routes |

### Interactive Timeline Video Editor (5 Nodes)
- `GAPVideoTimelineEditor`, `GAPTimelineGenerate`, `GAPTimelineResult`, `GAPTimelineFrame`, `GAPTimelineSaveShot`

### Editorial, Finishing & Media Loaders (10 Nodes)
- `GAPLoadVideoUI` *(interactive trim/crop/resize/audio extract)*, `GAPLoadAudioUI` *(waveform trim + linked overrides)*, `GAPMultiImageLoader`, `GAPSpeechLengthCalculator`, `GAPClipEditor`, `GAPLayerComposer`, `GAPTransitionComposer`, `GAPAudioBedMixer`, `GAPMotionTextFX`, `GAPVideoExporter`, `GAPTextExporter`

### Smart Timeline & LTX-2.5 Director Tools (16 Nodes)
- `GAPDirector`, `GAPDirectorGuide`, `GAPSequencer`, `GAPKeyframer`, `GAPIntAffine`
- `GAPSmartTimelinePlanner`, `GAPSmartTimelineRouter`, `GAPSmartTimelineContractSelector`, `GAPSmartTimelineDirectorBridge`, `GAPSmartTimelineDirectorRender`, `GAPSmartTimelineHandoffBridge`, `GAPSmartTimelineGuideVideoPrep`, `GAPSmartTimelineGuideVideoSequencer`, `GAPSmartTimelineFirstLastGuidePrep`, `GAPSmartTimelineSupervisor`, `GAPSmartTimelineAssembler`

---

## Editorial Finishing Preview GIFs

| Transition Showcase | Clip Editor Export | Full Edit Chain + Music Bed |
| --- | --- | --- |
| ![Transition Showcase](docs/assets/transition-showcase.gif) | ![Clip Editor Export](docs/assets/clip-editor-export.gif) | ![Full Edit Chain](docs/assets/full-edit-chain.gif) |

---

## Model Licensing Notice

| Model Family | Typical Local VRAM | Native Stereo Audio | License |
| --- | --- | --- | --- |
| **MiniMax H3 / Music 3** | 8 GB (Low-VRAM Cap) – 24 GB | Yes | **MiniMax Community License** *(non-commercial local use vs. commercial & regional restrictions — verify official terms before commercial deployment)* |
| **LTX-2.5 22B Distilled** | 16–24 GB (32 GB+ for native 4K) | Yes | **Lightricks LTX-2.x Community License** *(gated Hugging Face repo; commercial allowed under Lightricks' revenue threshold)* |
| **Wan 2.2 (14B MoE / 5B)** | 8–24 GB | No | **Apache 2.0** *(permissive commercial license)* |
| **Editorial / Finishing Workflows** | 0 GB (CPU / ffmpeg) | Passthrough / Mix | **No AI weights required** |

---

## Optional Lip-Sync Add-On

For strict phoneme mouth-sync on talking-head shots, install [GeekatplayStudio/ComfyUI-LipSync-GAP](https://github.com/GeekatplayStudio/ComfyUI-LipSync-GAP) under `ComfyUI/custom_nodes/ComfyUI-LipSync-GAP`, run its `install.bat`, and open `workflows/Geekatplay Video Editor Suite - LipSync GAP Bridge.json`.

---

## Documentation & Compatibility

- **[Master Workflow Catalog (All 34 Workflows)](WORKFLOW_CATALOG.md)**
- **[Getting Started](docs/getting-started.md)**
- **[Node Reference](docs/node-reference.md)**
- **[Workflows Guide](docs/workflows.md)**
- **[Development & Validation](docs/development-and-validation.md)**

**Compatibility & Security:**
- Requires **ComfyUI v0.49.0+** for native MiniMax H3, MiniMax Music 3, and LTX-2.5 nodes (editorial nodes support v0.35.0+).
- All media, catalog, preview, and manifest file paths are strictly confined to ComfyUI's `input`, `output`, `temp`, or suite directories. Zero hardcoded credentials, tokens, or API keys anywhere in code, docs, or workflows.
- Run unit tests anytime with `python -m unittest discover tests -v`.

**Repository:** [https://github.com/GeekatplayStudio/video-editor-suite](https://github.com/GeekatplayStudio/video-editor-suite)
