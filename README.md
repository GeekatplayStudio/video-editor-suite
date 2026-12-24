# Geekatplay Video Editor Suite for ComfyUI

**Created by Vladimir Chopine · [geekatplay.com](https://www.geekatplay.com) · [YouTube @geekatplay](https://www.youtube.com/@geekatplay)**

A local AI video production and editing pack for ComfyUI: 40 custom nodes, 37 workflows, a workflow browser, an all-local short-film workflow, a live GPU/VRAM/RAM monitor, a multi-shot Timeline Video Editor, and a set of editorial finishing nodes that need no AI models.

Tested with ComfyUI 0.49.0 and 0.50.0, frontend 1.62.3. `pyproject.toml` declares `requires-comfyui = ">=0.35.0"`; the editorial nodes are the part that should work on older versions, and versions between 0.35.0 and 0.49.0 were not tested.

---

## Visual Tour

### Workflow Catalog Browser (37 workflows)
Click **Templates** in ComfyUI's action bar (or use **Geekatplay > Geekatplay Templates** in the top menu, or the canvas right-click menu). Search and filter by `All`, `8GB Low VRAM`, `MiniMax H3`, `LTX-2.5` or `Tools & Existing`, read the required models, and load a workflow into a new tab.

![Geekatplay Master Workflow Catalog Browser](docs/assets/screenshot-master-catalog.png)

### Main Hub (`00 - Master Workflow Catalog`) & Live Resource Monitor
`workflows/00 - Geekatplay Video Editor Suite - Master Workflow Catalog.json` holds the Catalog Launcher node, the Local Director scene-manifest bridge, a VRAM/model quick reference and a Live Resource Monitor node. The **Monitor** button in the action bar toggles a draggable floating HUD with the same readout over any workflow.

![Main Hub Canvas and Floating Live Monitor](docs/assets/screenshot-main-hub.png)

<p align="center">
  <img src="docs/assets/screenshot-resource-monitor.png" alt="Geekatplay Live GPU VRAM RAM Resource Monitor" width="420" />
</p>

### Interactive Multi-Shot Timeline Video Editor (`GAPVideoTimelineEditor`)
Direct a multi-shot film inside one ComfyUI node: shots, `@imageN` references, first/last frames, generated transitions, multi-track music with waveform and audible scrubbing, beat markers, per-shot caching and resume. The editor has templates for 16 model profiles (LTX-2.5, LTX-2.3, LTX-Video 2B distilled, Wan 2.2 14B and 5B, Wan 2.2 5B 4-step, Wan 2.1, Causal Forcing 1.3B, MiniMax H3, HunyuanVideo 1.5 and original, CogVideoX, Mochi, Cosmos Predict2, Kandinsky 5, SVD). Only some modes were render-tested: LTX-2.5 (t2v, i2v, flf2v), MiniMax H3 (t2v, i2v, flf2v, ref2v), Causal Forcing 1.3B (t2v, i2v), LTX-Video 2B distilled (t2v, i2v), Wan 2.2 5B 4-step (t2v, i2v), Wan 2.2 14B 4-step (t2v) and Kandinsky 5 Lite (i2v). The other templates follow ComfyUI's reference workflows and were not rendered here.

![Timeline Video Editor Interface](docs/assets/screenshot-timeline-editor.png)

### 8 GB MiniMax H3 Workflow & Side-by-Side Model Showdown

| 8 GB Low-VRAM MiniMax H3 Turbo | Side-by-Side Model Showdown (MiniMax H3 vs LTX-2.5) |
| --- | --- |
| ![8GB Low-VRAM MiniMax H3 Workflow](docs/assets/screenshot-8gb-lowvram.png) | ![Side-by-Side Model Showdown Workflow](docs/assets/screenshot-model-showdown.png) |

---

## What's Included at a Glance

- **Workflow Catalog Browser (`js/geekatplay_catalog.js`):** the **Templates** action-bar button, a menu entry, a canvas menu entry and the `GeekatplayCatalogLauncher` node, all backed by `GET /geekatplay/video_catalog`.
- **Live Resource Monitor (`js/geekatplay_resource_monitor.js`, `GeekatplayResourceMonitor`):** shows ComfyUI VRAM, total GPU VRAM, system RAM, GPU load, CPU load, temperature and power (NVIDIA only), peak VRAM, a 60-second history, the running node and step, an elapsed timer and a **Free VRAM** button. It polls once a second while the HUD or a monitor node is visible.
- **Low-VRAM helper (`GeekatplayLowVRAMOptimizer`):** caps width, height and frame count to a VRAM tier (`8GB Ultra-Low`, `12GB Balanced`, `16GB Comfort`, `24GB Workstation`), outputs matching `VAEDecodeTiled` tile sizes, and can empty the cache or unload models at that point of the graph. It does not limit how much VRAM ComfyUI uses. Memory is managed by ComfyUI itself; start it with `--lowvram` or `--reserve-vram` for that.
- **37 workflows in `workflows/`:** workflows `01`-`15` end in `CreateVideo -> SaveVideo` plus `GAPVideoExporter`. `SaveVideo` shows ComfyUI's player; `GAPVideoExporter` writes the file to `output/Geekatplay/VideoEditorSuite` and previews it on its own node. Other workflows end in `SaveVideo`, `GAPVideoExporter` or `GAPTimelineResult`. Each workflow has a note with the models it needs. The LTX workflows use `GAPIntAffine` or core math nodes instead of an external math node pack.
- **Editorial finishing nodes (no AI models):** trim, reverse, loop, ping-pong, speed ramps, freeze holds, picture-in-picture, crossfades/wipes/slides, animated text, audio-bed mixing with ducking, and export to MP4, MOV, WebM, MKV or GIF.
- **Node namespaces:** the timeline and editing nodes use the `GAP` prefix; the nodes added later use `Geekatplay/VideoSuite`. All node IDs are prefixed, so the pack should not collide with other packs.

---

## Quick Install & Model Setup

ComfyUI-KJNodes is required by 9 of the 37 workflows (the LTX Director, LTX I2V First/Last and Smart Timeline render workflows use `VAELoaderKJ` and `LazySwitchKJ`). `install.bat` clones it; `install_or_update.bat` does not, so install it from the ComfyUI Manager or `https://github.com/kijai/ComfyUI-KJNodes` if you use `install_or_update.bat` only. The other 28 workflows need no KJNodes. The four editorial workflows, Smart Timeline Planner and Smart Timeline Director Debug also need no model files.

### `install_or_update.bat` (Python packages and MiniMax H3 / LTX-2.5 models)

1. Place `ComfyUI-Geekatplay-VideoEditorSuite` inside `ComfyUI/custom_nodes/`.
2. Run `install_or_update.bat` with one of the options below. It finds ComfyUI's `python_embeded` or `.venv`, installs `requirements.txt`, `huggingface_hub` and `psutil` with `pip --upgrade-strategy only-if-needed` (it does not change PyTorch), skips pip if ComfyUI is still using that Python, then runs `setup_models.py`.
3. Restart ComfyUI and click **Templates** in the action bar.

| Command | What it does |
| --- | --- |
| `install_or_update.bat` | Installs Python packages, then reports which MiniMax H3 files are missing. No downloads. It does not check LTX-2.5 files. |
| `--check-only` | No pip. Reports missing MiniMax H3 and LTX-2.5 files. No downloads. |
| `--deps-only` | Python packages only. Skips the model step. |
| `--download-h3` | Python packages, then downloads the 7 missing MiniMax H3 files (24GB and 8GB sets) from `Comfy-Org/MiniMax-H3`. |
| `--download-h3-8gb` | Python packages, then downloads only the 5 files the 8GB workflow needs. |
| `--download-ltx25` | Python packages, then downloads the 5 LTX-2.5 files from `Lightricks/LTX-2.5`. The repo is gated: accept its license on Hugging Face and run `hf auth login` first. |
| `--download-all` | Python packages, then downloads every missing MiniMax H3 and LTX-2.5 file. |
| `--models-root PATH`, `--python PATH`, `--no-pause` | Use another models folder or Python, or exit without waiting for a key. |

`setup_models.py` only downloads files that are missing and prints whether `sageattention` is installed. ComfyUI uses it only when started with `--use-sage-attention`.

### `install.bat` (ffmpeg, ComfyUI-KJNodes and the LTX-2.3 files)

`install.bat` installs the Python packages, finds or downloads ffmpeg (and sets the `VHS_FORCE_FFMPEG_PATH` and `IMAGEIO_FFMPEG_EXE` user variables), clones `ComfyUI-KJNodes` (needs `git`), and downloads the LTX-2.3 model set into `ComfyUI/models`. From that set the workflows use `vae/taeltx2_3.safetensors` and the `loras/ltx2/ltx-2.3-22b-distilled-lora-dynamic_fro09_avg_rank_105_bf16.safetensors` alias (its loader is bypassed). The LTX-2.5 files come from `install_or_update.bat --download-ltx25`, not from `install.bat`.

```bat
:: Python packages and ffmpeg only (no KJNodes, no models)
install.bat --deps-only

:: ComfyUI-KJNodes and the LTX-2.3 models only (no pip, ffmpeg still checked; add --skip-ffmpeg to skip it)
install.bat --models-only
```

### Models no installer downloads

You must get these yourself and put them in the folders the workflow note shows:

| Workflow | Files |
| --- | --- |
| `07` AI Music Video, `12` Short Film Studio | `diffusion_models/minimax_music3_dit_int8_convrot.safetensors`, `text_encoders/minimax_music3_text_encoder_pruned_int8_convrot.safetensors`, `vae/minimax_music3_dav.safetensors` |
| `12` Short Film Studio | `text_encoders/qwen3.5_9b_w4a8_gptq.safetensors`, `diffusion_models/minimax_h3_image_pruned_int8_convrot.safetensors`, `vae/minimax_h3_image_vae_fp16.safetensors` |
| `09` FastH3 8-Step Cinema | `diffusion_models/fastvideo_fasth3_8step_v2_pruned_int8_convrot.safetensors` |
| `10` Wan 2.2 4-Step MoE | `diffusion_models/wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors`, `diffusion_models/wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors`, `loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors`, `loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors`, `text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors`, `vae/wan_2.1_vae.safetensors` |
| `13` Causal Forcing 1.3B 4-Step Image-to-Video | `diffusion_models/causal_forcing-framewise.safetensors`, `text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors`, `vae/wan_2.1_vae.safetensors` |
| `14` LTX-Video 2B Distilled 8-Step | `checkpoints/ltxv-2b-0.9.8-distilled-fp8.safetensors`, `text_encoders/t5xxl_fp8_e4m3fn_scaled.safetensors` |
| `15` Wan 2.2 5B FastWan 4-Step 720p | `diffusion_models/wan2.2_ti2v_5B_fp16.safetensors`, `loras/Wan2_2_5B_FastWanFullAttn_lora_rank_128_bf16.safetensors`, `text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors`, `vae/wan2.2_vae.safetensors` |
| `06`, `09` | Each holds a bypassed, optional LoRA loader. Its file name is on the node; no file is needed unless you enable it. |
| LipSync GAP Bridge | `models/latentsync/latentsync_unet.pt` from `ByteDance/LatentSync-1.6` and the SD VAE `models/vae/vae-ft-mse-840000-ema-pruned.safetensors`, plus the separate `ComfyUI-LipSync-GAP` add-on (see below). |

---

## Workflows (37 in `workflows/`)

All 37 are listed with models and tips in **[WORKFLOW_CATALOG.md](WORKFLOW_CATALOG.md)** (it mirrors [`catalog/catalog.json`](catalog/catalog.json)) and can be opened from **Templates**.

### Flagship workflows (`00`-`15`)
Each one has a `GeekatplayResourceMonitor` node and a note listing its models. Workflows `01`-`15` end in `CreateVideo -> SaveVideo` plus `GAPVideoExporter`. Workflows `03`, `13`, `14` and `15` are built for 6-8GB cards.

| # | Workflow | Min VRAM | What It Does |
| --- | --- | --- | --- |
| `00` | **[Master Workflow Catalog](workflows/00%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20Master%20Workflow%20Catalog.json)** | `0GB` | Starter hub: Catalog Launcher node, Live Resource Monitor, VRAM matrix and Local Director bridge |
| `01` | **[MiniMax H3 T2V / I2V Fast (24GB)](workflows/01%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20MiniMax%20H3%20T2V%20I2V%20Fast%20%2824GB%29.json)** | `24GB` | `pruned_int8_convrot` checkpoint, 8-step Turbo LoRA and native stereo audio; optional first frame for I2V |
| `02` | **[MiniMax H3 R2V Character Lock (24GB)](workflows/02%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20MiniMax%20H3%20R2V%20Character%20Lock%20%2824GB%29.json)** | `24GB` | Locks actor, wardrobe, scene style and voice with `<Picture 1>`, `<Picture 2>`, `<Audio 1>` |
| `03` | **[MiniMax H3 Low-VRAM Turbo (8GB)](workflows/03%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20MiniMax%20H3%20Low-VRAM%20Turbo%20%288GB%29.json)** | `8GB` | NVFP4 text encoder on the CPU, 832x480 / 73-frame caps, tiled VAE decode and cache purges. Start ComfyUI with `--lowvram` |
| `04` | **[MiniMax H3 Two-Pass Upscale](workflows/04%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20MiniMax%20H3%20Two-Pass%20Upscale.json)** | `16GB` | 1024x576 draft, 1.5x latent upscale to 1536x864 and a 6-step refine; Pass-1 audio goes straight to the export |
| `05` | **[LTX-2.5 Stereo Audio-to-Video 1440p](workflows/05%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20LTX-2.5%20Stereo%20Audio-to-Video%201440p.json)** | `24GB` | LTX-2.5 22B distilled driven by your stereo track: 1280x704, then 2x latent upscale to 2560x1408 |
| `06` | **[MiniMax H3 Actor Recast & Motion Swap](workflows/06%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20MiniMax%20H3%20Actor%20Recast%20%26%20Motion%20Swap.json)** | `24GB` | Put a new actor (`<Picture 1>`) into a driving video (`<Video 1>` + `<Audio 1>`) |
| `07` | **[AI Music Video (MiniMax Music 3 to LTX-2.5)](workflows/07%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20AI%20Music%20Video%20%28MiniMax%20Music%203%20to%20LTX-2.5%29.json)** | `24GB` | Music 3 composes a stereo song, then LTX-2.5 renders a video synced to it |
| `08` | **[LTX-2.5 Ripple First-Frame Video Restyler](workflows/08%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20LTX-2.5%20Ripple%20First-Frame%20Video%20Restyler.json)** | `16GB` | Edit frame 1 and carry the new look across the video while keeping its audio |
| `09` | **[FastH3 8-Step Cinema (24GB)](workflows/09%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20FastH3%208-Step%20Cinema%20%2824GB%29.json)** | `24GB` | Distilled `fastvideo_fasth3_8step_v2` checkpoint in 8 steps, no Turbo LoRA |
| `10` | **[Wan 2.2 Commercial 4-Step MoE Turbo (Apache 2.0)](workflows/10%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20Wan%202.2%20Commercial%204-Step%20MoE%20Turbo%20%28Apache%202.0%29.json)** | `12GB` | Wan 2.2 14B high-noise and low-noise experts with LightX2V 4-step LoRAs, 832x480 at 16 fps |
| `11` | **[Side-by-Side Model Showdown (MiniMax H3 vs LTX-2.5)](workflows/11%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20Side-by-Side%20Model%20Showdown%20%28MiniMax%20H3%20vs%20LTX-2.5%29.json)** | `24GB` | One prompt through MiniMax H3, then LTX-2.5, joined into a labeled comparison clip |
| `12` | **[One-Idea AI Short Film Studio (All-Local)](workflows/12%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20One-Idea%20AI%20Short%20Film%20Studio%20%28All-Local%29.json)** | `16-24GB` | One idea -> local Qwen 3.5 9B screenplay -> MiniMax H3 Image keyframes -> Music 3 score -> 4 MiniMax H3 8-step shots -> cuts, titles, music ducking, MP4 |
| `13` | **[Causal Forcing 1.3B 4-Step Image-to-Video (6GB)](workflows/13%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20Causal%20Forcing%201.3B%204-Step%20Image-to-Video%20%286GB%29.json)** | `6GB` | 1.3B Wan 2.1 model distilled to 4 steps; animates a start image at 832x480, 16 fps, up to 81 frames |
| `14` | **[LTX-Video 2B Distilled 8-Step (6GB)](workflows/14%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20LTX-Video%202B%20Distilled%208-Step%20%286GB%29.json)** | `6GB` | 2B FP8 checkpoint in 8 steps, 768x512 at 24 fps; start image or text only |
| `15` | **[Wan 2.2 5B FastWan 4-Step 720p (8GB)](workflows/15%20-%20Geekatplay%20Video%20Editor%20Suite%20-%20Wan%202.2%205B%20FastWan%204-Step%20720p%20%288GB%29.json)** | `8GB` | Wan 2.2 TI2V 5B with the FastWan LoRA: 1280x704 at 24 fps in 4 steps, tiled decode; start image or text only |

### Other workflows (21 in `workflows/`)
- **Timeline Video Editor (5):** `Unified Local Generate`, `Local Model Templates`, `Music Timing`, `Reference and First-Last Shots`, `Resume and Reassemble`.
- **Editorial and finishing (4, no AI models):** `Clip Editor Export`, `Full Edit Chain`, `Overlay Showcase`, `Transition Showcase`.
- **Smart Timeline (6):** `Smart Timeline Planner`, `Director Debug`, `Director Render`, `FFLF Lane`, `V2V Lane`, `Unified Render`. Planner and Debug need no models; the other four use LTX-2.5.
- **LTX-2.5 Director and First/Last Frame (5):** `LTX 2.5 Director Lab`, `LTX 2.5 Director (Subgraphs)`, `LTX 2.5 I2V First-Last (2-Stage)`, `LTX 2.5 I2V First-Last (3-Stage)`, `LTX 2.5 I2V First-Last Custom Audio`.
- **Optional add-on bridge (1):** `LipSync GAP Bridge`, for the separate `ComfyUI-LipSync-GAP` pack.

---

## Node Inventory (40 nodes)

### VideoSuite nodes (`Geekatplay/VideoSuite`, 8)
| Node | Purpose |
| --- | --- |
| **`GeekatplayIdeaToScreenplayBrief`** | Turns a movie idea into a JSON-screenplay prompt for ComfyUI's local LLM node (`TextGenerateV2`), plus width, height, MiniMax H3-aligned shot frame count and music length |
| **`GeekatplayScreenplayTimelineCompiler`** | Parses the LLM's screenplay JSON (with a built-in fallback screenplay) into 4 keyframe prompts, 4 MiniMax H3 video prompts, Music 3 caption and lyrics, hook/reveal captions and a `GAPVideoTimelineEditor` project JSON |
| **`GeekatplayResourceMonitor`** | Snapshots device VRAM, RAM, CPU and peak VRAM when it runs; its canvas panel shows live values (see above) |
| **`GeekatplayLowVRAMOptimizer`** | Resolution and frame caps per VRAM tier, matching `VAEDecodeTiled` sizes, optional cache purge or model unload |
| **`GeekatplayH3AcceleratorConfig`** | MiniMax H3 width, height, length and steps for a VRAM tier and accelerator mode; applies the mode's video/audio flow shift to a connected `MODEL` |
| **`GeekatplayVideoCompareGrid`** | Joins two videos as side-by-side, stacked or animated split-wipe, with optional labels |
| **`GeekatplayLocalDirectorBridge`** | Loads one shot from a Local Director (MIT) scene-manifest JSON and builds clip file name prefixes |
| **`GeekatplayCatalogLauncher`** | Lists the catalog's workflows for a category; companion to the browser and the `/geekatplay/video_catalog` routes |

### Timeline Video Editor (5)
`GAPVideoTimelineEditor`, `GAPTimelineGenerate`, `GAPTimelineResult`, `GAPTimelineFrame`, `GAPTimelineSaveShot`

### Editorial, finishing and media loaders (11)
`GAPLoadVideoUI`, `GAPLoadAudioUI`, `GAPMultiImageLoader`, `GAPSpeechLengthCalculator`, `GAPClipEditor`, `GAPLayerComposer`, `GAPTransitionComposer`, `GAPAudioBedMixer`, `GAPMotionTextFX`, `GAPVideoExporter`, `GAPTextExporter`

### LTX Director tools (5)
`GAPDirector`, `GAPDirectorGuide`, `GAPSequencer`, `GAPKeyframer`, `GAPIntAffine`

### Smart Timeline (11)
`GAPSmartTimelinePlanner`, `GAPSmartTimelineRouter`, `GAPSmartTimelineContractSelector`, `GAPSmartTimelineDirectorBridge`, `GAPSmartTimelineDirectorRender`, `GAPSmartTimelineHandoffBridge`, `GAPSmartTimelineGuideVideoPrep`, `GAPSmartTimelineGuideVideoSequencer`, `GAPSmartTimelineFirstLastGuidePrep`, `GAPSmartTimelineSupervisor`, `GAPSmartTimelineAssembler`

Inputs and outputs are in the **[Node Reference](docs/node-reference.md)**.

---

## Editorial Preview GIFs

Real renders of the editing workflows on the example airship clip (CPU only, no AI models).

| Transition Showcase | Clip Editor Export | Full Edit Chain + Music Bed | Overlay Showcase |
| --- | --- | --- | --- |
| ![Transition Showcase](docs/assets/transition-showcase.gif) | ![Clip Editor Export](docs/assets/clip-editor-export.gif) | ![Full Edit Chain](docs/assets/full-edit-chain.gif) | ![Overlay Showcase](docs/assets/overlay-showcase.gif) |

---

## Example Media (Not for Commercial Use)

Every workflow opens with example images, music or video already loaded. They live in `example_media/`, and ComfyUI copies them to `ComfyUI/input/geekatplay_example/` when it starts. It never overwrites a file that is already there.

| Folder | What it is |
| --- | --- |
| `characters/` | Character sheets (moon warrior, fluffy bird, little dragon) and a cast of five characters |
| `dragon/` | "The Little Dragon's First Flight": painted landscapes with matched first and last frames |
| `garden/` | "The Garden Party Trick": one palace-garden scene in 16:9, 1:1 and 9:16 first/last pairs |
| `neon-city/` | "Where Are You?": twenty storyboard frames of a rainy neon city at night |
| `music/` | Two songs: `song-by.mp3` and `cyberpunk-theme.mp3` |
| `video/` | A steampunk airship take-off clip and a moonlit restyle of its first frame |

**All rights to the example media belong to Geekatplay Studio.** The media is provided only for trying the example workflows. Do not use it, or anything made from it, commercially, and do not redistribute it. The GPL-3.0 license covers the code only. See [`example_media/LICENSE.md`](example_media/LICENSE.md).

---

## Model Licensing Notice

| Model Family | Typical Local VRAM | Native Stereo Audio | License |
| --- | --- | --- | --- |
| **MiniMax H3 / Music 3** | 8-24 GB | Yes | **MiniMax Community License** *(non-commercial local use vs. commercial and regional restrictions; verify the official terms before commercial deployment)* |
| **LTX-2.5 22B Distilled** | 16-24 GB | Yes | **Lightricks LTX-2.x Community License** *(gated Hugging Face repo; verify the official terms before commercial deployment)* |
| **Wan 2.2 (14B MoE)** | 12 GB and up | No | **Apache 2.0** |
| **Editorial / finishing workflows** | 0 GB (CPU / ffmpeg) | Passthrough / mix | No AI weights |

---

## Optional Lip-Sync Add-On

For strict mouth sync on talking-head shots, install [GeekatplayStudio/ComfyUI-LipSync-GAP](https://github.com/GeekatplayStudio/ComfyUI-LipSync-GAP) under `ComfyUI/custom_nodes/ComfyUI-LipSync-GAP`, run its `install.bat`, and open `workflows/Geekatplay Video Editor Suite - LipSync GAP Bridge.json`. The bridge loads `models/latentsync/latentsync_unet.pt` from `ByteDance/LatentSync-1.6` and the SD VAE `models/vae/vae-ft-mse-840000-ema-pruned.safetensors`; the add-on's installer downloads the older UNet, so replace it with the 1.6 file. The add-on needs a CUDA GPU for face detection.

---

## Documentation & Compatibility

- **[Workflow Catalog (all 37 workflows)](WORKFLOW_CATALOG.md)**
- **[Getting Started](docs/getting-started.md)**
- **[Node Reference](docs/node-reference.md)**
- **[Workflows Guide](docs/workflows.md)**
- **[Development & Validation](docs/development-and-validation.md)**

**Compatibility & security:**
- Tested with ComfyUI 0.49.0 and 0.50.0, frontend 1.62.3 (see the top of this file).
- Media, catalog, preview and manifest file paths are confined to ComfyUI's `input`, `output` and `temp` folders or the pack's own folders. No credentials, tokens or API keys are stored in the code, docs or workflows.
- Run the unit tests from the pack folder with `python -m unittest discover tests -v`.

**Repository:** [https://github.com/GeekatplayStudio/video-editor-suite](https://github.com/GeekatplayStudio/video-editor-suite)
