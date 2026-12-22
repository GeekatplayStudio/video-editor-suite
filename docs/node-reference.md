# Node Reference

## VideoSuite Nodes (`Geekatplay/VideoSuite`)

### `GeekatplayH3AcceleratorConfig`

Picks MiniMax H3 size, length and step count for a VRAM tier and accelerator mode. It does not patch attention or manage memory; ComfyUI does that (`--use-sage-attention`, `--lowvram`, `--reserve-vram`).

- **Inputs:** `vram_preset` (`24GB Fast` 1344x768 / 124 frames, `12-16GB Balanced` 1024x576 / 124, `8GB Ultra-Low` 832x480 / 81), `checkpoint_preference`, `accelerator_mode`, `aspect_ratio` (`16:9 Landscape`, `9:16 Portrait`, `1:1 Square`), `duration_preset`, `snap_to_h3_grid`, and optional `model`.
- **`accelerator_mode`:** `h3_accelerator_turbo_8step` (8 steps), `h3_accelerator_turbo_4step` (4), `temporal_upscaler_4x_v2` (6 steps, video shift 7.0; the name is historical, this mode does not upscale anything) and `standard_20step` (20). Audio shift is 3.0 in all modes; video shift is 12.0 except in `temporal_upscaler_4x_v2`.
- **`checkpoint_preference`:** only reported in `config_json` and `summary` as the recommended diffusion model file. Load the file with your own loader.
- **`model`:** if connected, the output model gets the mode's video and audio flow shift, the same as `ModelSamplingMiniMaxH3`. If not connected, `model` is `None`.
- **`snap_to_h3_grid`:** snaps `length` to MiniMax H3's `17k + 5` frame grid.
- **Outputs:** `model`, `width`, `height`, `length`, `steps`, `shift_video`, `shift_audio`, `config_json`, `summary`.

### `GeekatplayLowVRAMOptimizer`

Caps resolution and frame count to a VRAM tier, outputs matching `VAEDecodeTiled` sizes, and can empty the cache or unload models at its place in the graph. It does not limit how much VRAM ComfyUI uses; start ComfyUI with `--lowvram` or `--reserve-vram` for that.

- **Inputs:** `vram_profile`, `enforce_resolution_cap`, `requested_width`, `requested_height`, `requested_frames`, `purge_stage`, and optional wildcard `passthrough`.
- **`vram_profile` caps:** `8GB Ultra-Low` 832x480 pixels / 81 frames / VAE tile 256 / temporal 32; `12GB Balanced` 1024x576 / 124 / 384 / 48; `16GB Comfort` 1280x704 / 192 / 512 / 64; `24GB Workstation` 1344x768 / 362 / 768 / 96.
- **`enforce_resolution_cap`:** when on, scales the requested size down to the tier's pixel budget (kept a multiple of 32) and clamps the frame count. When off, only rounds to a multiple of 32.
- **`purge_stage`:** `None`, `Cache Only (Fast)`, or `Unload Models + Full Purge (8GB Stage Boundary)`. The purge runs when the node executes, so it re-runs only when its inputs change. Unloading forces every model to load again.
- **Outputs:** `passthrough` (unchanged), `safe_width`, `safe_height`, `safe_frames`, `vae_tile_size`, `vae_temporal_size`, `memory_report`. It is an output node.

### `GeekatplayLocalDirectorBridge`

JSON scene-manifest loader for Local Director (MIT) batch shot rendering into MiniMax H3 or LTX-2.5.

- **Inputs:** `scene_manifest_json` or `manifest_file_path` (the path overrides the inline JSON and must be inside ComfyUI's `input`, `output` or `temp` folder), `shot_index` (clamped to the available shots), `project_prefix`, `fps`, `fallback_width`, `fallback_height`, `snap_h3_grid`, and optional `reference_image_override`.
- **Manifest:** a JSON object with a `shots`, `scenes` or `segments` array, or a bare array. Each shot can have `prompt`, `dialogue`, `duration` or `frames`, `seed`, `width`, `height` and `reference_image` (or `first_frame`).
- **Reference image:** the override if connected; otherwise the shot's image from the allowed folders, a black frame if the shot names none. A named image that cannot be found raises an error.
- **Outputs:** `combined_prompt` (prompt plus `Spoken dialogue: "..."`), `visual_prompt`, `dialogue`, `frames`, `seed`, `width`, `height`, `reference_image`, `clip_filename_prefix`, `total_shots`, `shot_manifest_json`.

### `GeekatplayCatalogLauncher`

Companion node for the workflow browser (`js/geekatplay_catalog.js`) and the routes `/geekatplay/video_catalog`, `/geekatplay/video_catalog/workflow/{id}` and `/geekatplay/video_catalog/preview/{filename}`.

- **Input:** `filter_category` (`All`, `8GB Low VRAM` for entries marked `low_vram_friendly`, `MiniMax H3`, `LTX-2.5`, `Tools & Existing`).
- **Outputs:** `catalog_summary`, `catalog_json`, `workflow_count`. The browser itself opens from the **Templates** action-bar button, the **Geekatplay > Geekatplay Templates** menu entry or the canvas right-click menu, and loads any workflow onto the canvas.

### `GeekatplayResourceMonitor`

Snapshots device VRAM, system RAM, CPU and peak VRAM when it executes. The same readout is live on the node's canvas panel and in the floating HUD (`js/geekatplay_resource_monitor.js`, `GET /geekatplay/system_stats`).

- **Inputs:** `label`, `reset_peak_on_run`, and optional wildcard `passthrough`.
- **Outputs:** `passthrough` (unchanged), `telemetry_report`, `vram_used_gb`, `ram_used_gb`. It is an output node and re-runs only when its inputs change.
- **Panel and HUD:** ComfyUI VRAM, total GPU VRAM, system RAM, GPU load, CPU load, GPU temperature and power (NVIDIA GPUs only), a 60-second sparkline, peak VRAM, the running node and step, an elapsed timer, **Peak** (reset the peak) and **Free VRAM** (ComfyUI's `/free`). The page polls once a second while a panel or the HUD is visible.
- **Toggle:** the **Monitor** button in ComfyUI's action bar shows or hides the draggable floating HUD; the choice is remembered in the browser.

### `GeekatplayVideoCompareGrid`

Joins two video batches into one comparison clip.

- **Inputs:** `video_a`, `video_b`, `label_a`, `label_b`, `layout` (`Side-by-Side (Horizontal)`, `Stacked (Vertical)`, `Split Wipe (Animated)`), `match_frames` (`Trim to Shortest`, `Pad Last Frame to Longest`), `show_labels`, `banner_height`, `divider_px`.
- `video_b` is resized to `video_a`'s size. Outputs: `compared_images` (an `IMAGE` batch for `CreateVideo`) and `comparison_summary`.

### `GeekatplayIdeaToScreenplayBrief`

Turns a movie idea into a JSON-screenplay prompt for ComfyUI's local LLM node (`TextGenerateV2`), plus size, MiniMax H3 frame count and music length.

- **Inputs:** `movie_idea` (default: a vertical 9:16 comedy about a cook and some eggs), `format_preset` (`9:16 Vertical Short (768x1344)`, `9:16 Vertical Fast (576x1024)`, `16:9 Cinema (1344x768)`, `1:1 Square (1024x1024)`), `visual_style`, `story_structure`, `music_style`, `shot_frames` (56-243, step 17, default 124, snapped to the `17k + 5` grid), `custom_style_notes`.
- **Outputs:** `system_prompt`, `user_prompt`, `width`, `height`, `shot_frames`, `music_seconds` (4 shots plus 1.5 s, limited to 12-60 s).

### `GeekatplayScreenplayTimelineCompiler`

Parses the LLM's screenplay JSON into the downstream prompts, music cues, captions and a `GAPVideoTimelineEditor` project. If the text is empty or not JSON it uses a built-in four-beat screenplay.

- **Inputs:** `llm_screenplay_text`, `original_idea`, `width`, `height`, `shot_frames`, `fps`, `seed`, `lock_character_picture1`.
- **`lock_character_picture1`:** prepends a `<Picture 1>` character, wardrobe and location lock to keyframe prompts 2-4.
- **Outputs (all `STRING`):** `screenplay_markdown`, `frame_prompt_1..4`, `video_prompt_1..4`, `music_caption`, `music_lyrics`, `hook_caption`, `reveal_caption`, `timeline_project_json`.

## Timeline And Guide Nodes

### `GAPDirector`

Visual prompt timeline editor for LTX workflows.

Use it when:
- You want to build prompt segments visually instead of typing comma-separated prompt blocks by hand.
- You want guide-image timing, guide strengths, and audio timing to stay aligned to one timeline.
- You want a single node to output `model`, `positive`, `video_latent`, `audio_latent`, `guide_data`, `frame_rate`, and `combined_audio`.

Important controls:
- `model` and `clip` are the core generation inputs. The `model` output is the patched model to sample with.
- `audio_vae` is optional. `audio_latent` is empty unless it is connected.
- `optional_latent` lets you override the auto-generated latent.
- `global_prompt` is the persistent context that should remain true across the whole shot.
- `duration_frames` controls the visual scale of the editor UI. The actual latent length still comes from the latent path in the workflow.
- `timeline_data`, `local_prompts`, `segment_lengths`, and `guide_strength` are auto-managed by the UI and should normally be left alone.
- `custom_width`, `custom_height`, `resize_method`, `divisible_by`, and `img_compression` control how image segments are prepared before being injected as guides.

Prompt segments are separated by `|` in `local_prompts`. A `|` typed inside one prompt is changed to `/` so it does not split the segment.

Safety behavior:
- `GAPDirector` runs a PromptRelay preflight budget check before generation starts.
- Oversized video or scaled-audio attention masks are blocked early with an error that reports the predicted matrix size and suggests reducing duration, lowering guide resolution, shortening the shot, or disconnecting the audio VAE when audio latents are not needed.
- Large but still allowed jobs emit warnings in the ComfyUI log before mask allocation.

How to use it:
- Connect the model, CLIP, and any LTX latent path the workflow expects.
- Build segments directly inside the timeline UI.
- Use `global_prompt` for character, scene, or style anchors that must stay consistent.
- Use the timeline blocks for local prompt changes, insert points, and guide strength changes.
- Feed `guide_data` into `GAPDirectorGuide` when the workflow needs guide frames applied to a latent.

### `GAPSmartTimelinePlanner`

Compiles a mixed-mode shot manifest into a normalized plan before you wire the actual render lanes.

Use it when:
- You want one planning surface that mixes text-to-video, image-to-video, video-to-video, and first/last-frame shots.
- You want durations, frame ranges, prompts, seeds, and asset references normalized before you build a larger workflow.
- You want to know whether the whole manifest can collapse into `GAPDirector` today or whether some segments still need dedicated v2v or first/last-frame branches.

Important controls:
- The built-in timeline UI is the main control surface. Use its add, move, delete, and segment-edit controls when you want a cleaner mixed-mode planning workflow.
- The planner UI exposes a `Music Bed` section with multiple timeline music tracks plus per-shot `Speech Audio` fields. Those music cues become timeline audio, and shot speech audio stays attached to the selected contract for audio-driven timing or a later lip-sync pass.
- `timeline_json` is still the underlying source manifest. It accepts either a top-level object with `defaults` and `segments`, or a raw array of segment objects.
- `frame_rate`, `default_width`, `default_height`, and `default_segment_seconds` supply fallback values when the JSON omits them.
- `strict_validation` switches between note-only planning and hard validation failures.
- `timeline_json_input` lets another node feed the manifest in as a string.

Outputs:
- `timeline_plan` is the normalized JSON manifest with frame ranges, execution lanes, validation notes per segment, plus grouped `lane_exports` and a flat `render_queue` for downstream render lanes.
- `timeline_plan.audio_tracks` contains the normalized music and speech tracks that the planner exported.
- `director_timeline_data`, `local_prompts`, `segment_lengths`, and `guide_strength` are only populated when every segment is compatible with `GAPDirector` today.
- `summary` is a human-readable routing report intended for quick debugging inside ComfyUI.

Behavior note:
- `t2v` and `i2v` segments can be compiled into `GAPDirector`-compatible timeline data.
- `v2v` and `fflf` segments are planned and validated here, but this first version does not render them internally; they still need their own guide-video or first/last-frame lane downstream.
- The planner UI writes back into `timeline_json`, so advanced users can still inspect or override the raw manifest when needed.
- The normalized plan also includes `assembly_slot` per segment plus top-level `assembly_export_ready` metadata for `GAPSmartTimelineAssembler`.
- `timeline_plan.lane_exports.director_shots`, `guide_video_shots`, and `first_last_frame_shots` are standalone shot contracts intended to be rendered individually and then sent into `GAPSmartTimelineAssembler`.
- Global music becomes `audioSegments` in Director-ready timeline payloads, and per-shot speech audio is clipped into the selected shot contract automatically.
- When a shot includes speech audio, the planner also marks that contract as LipSync-ready and adds the bundled LipSync GAP bridge to its recommended workflows.

Minimal manifest example:

```json
{
	"defaults": {
		"width": 768,
		"height": 512,
		"duration_seconds": 2.0,
		"guide_strength": 0.85
	},
	"music_tracks": [
		{
			"audio": "background_music.mp3",
			"gain": 0.35
		},
		{
			"audio": "impact_hit.wav",
			"start_seconds": 3.0,
			"duration_seconds": 1.2,
			"gain": 0.9
		}
	],
	"segments": [
		{
			"mode": "t2v",
			"prompt": "wide establishing shot of a rainy neon street",
			"speech_audio": "narration.wav"
		},
		{
			"mode": "i2v",
			"prompt": "camera pushes into the storefront",
			"image": "reference_storefront.png"
		},
		{
			"mode": "v2v",
			"prompt": "keep the dancer silhouette and amplify stage lighting",
			"video": "guide_dancer.mp4"
		},
		{
			"mode": "fflf",
			"prompt": "sunrise over the canyon",
			"first_frame": "canyon_start.png",
			"last_frame": "canyon_end.png"
		}
	]
}
```

### `GAPSmartTimelineRouter`

Splits planner lane exports into standalone node outputs so downstream render branches can consume the right shot contracts without manual JSON parsing.

Use it when:
- You already have `timeline_plan` from `GAPSmartTimelinePlanner` and want lane-specific shot lists as direct node outputs.
- You want to hand one JSON string to a Director lane, another to a guide-video lane, and another to a first/last-frame lane.
- You want a readable `render_queue` summary that keeps assembly slot order visible in the canvas.

Important controls:
- `timeline_plan` or `timeline_plan_input` should come from `GAPSmartTimelinePlanner`.
- This node expects planner manifests that already include `lane_exports`.

Outputs:
- `timeline_plan` passes the manifest through unchanged so it can keep flowing into supervision or assembly.
- `director_shots`, `guide_video_shots`, and `first_last_frame_shots` are pretty-printed JSON arrays pulled from `timeline_plan.lane_exports`.
- `render_queue` is the flattened execution order for all mixed-mode segments.
- `director_count`, `guide_video_count`, and `first_last_frame_count` expose the current lane sizes.
- `summary` lists every queued segment with its assembly slot, lane, mode, and first recommended workflow hint.

### `GAPSmartTimelineContractSelector`

Selects one routed shot contract at a time and breaks out the strings most downstream lane graphs need.

Use it when:
- You already have `director_shots`, `guide_video_shots`, or `first_last_frame_shots` from `GAPSmartTimelineRouter`.
- You want one reusable subgraph to consume a single shot contract by array index or assembly slot.
- You want Director-ready strings like `timeline_data`, `local_prompts`, `segment_lengths`, and `guide_strength` without hand-editing JSON.

Important controls:
- `contracts_json` or `contracts_json_input` should come from one router lane output.
- `selection_mode` switches between choosing by one-based array position and choosing by `assembly_slot`.
- `selected_index` is one-based so it lines up with the way users usually count shots in the timeline.

Outputs:
- `contract_json` is the full selected contract object.
- `timeline_data`, `local_prompts`, `segment_lengths`, and `guide_strength` are the director-ready fields when the selected contract came from a Director-compatible lane.
- `workflow_handoff` and `recommended_workflows` expose the downstream instructions for guide-video and first/last-frame lanes.
- `segment_id`, `mode`, `entrypoint`, `matched_index`, `assembly_slot`, `duration_frames`, `duration_seconds`, `width`, `height`, and `seed` expose the most useful scalar fields directly.
- `found` is `1` when a contract matched the selector settings, otherwise `0`.
- `summary` gives a one-line identification string for quick canvas debugging.

### `GAPSmartTimelineDirectorBridge`

Converts one selected Director-compatible shot contract into directly wireable `GAPDirector` inputs.

Use it when:
- You already picked one contract with `GAPSmartTimelineContractSelector` and that contract should run through `GAPDirector`.
- You want the contract fields renamed and flattened to match `GAPDirector` input names.
- You want a quick compatibility check before wiring a reusable Director lane.

Important controls:
- `contract_json` or `contract_json_input` should come from `GAPSmartTimelineContractSelector` `contract_json`.
- `global_prompt_override` lets you add persistent scene or character context on top of the selected shot without editing the planner contract itself.

Outputs:
- `global_prompt`, `duration_frames`, `duration_seconds`, `frame_rate`, `timeline_data`, `local_prompts`, `segment_lengths`, `guide_strength`, `custom_width`, and `custom_height` line up directly with `GAPDirector` inputs.
- `negative_prompt` and `segment_id` are exposed for debugging or future lane-specific logic.
- `director_ready` is `1` only when the selected contract points at `GAPDirector` and already contains timeline data.
- `summary` reports the selected segment and whether the shot is Director-compatible.

### `GAPSmartTimelineDirectorRender`

Wraps `GAPDirector` for the single-shot smart-timeline render path so the canvas only shows the active bridge-fed render controls.

Use it when:
- You already have one Director-ready contract flattened by `GAPSmartTimelineDirectorBridge`.
- You want to render that selected shot without exposing the standalone `GAPDirector` timeline editor widgets on the canvas.
- You want the same render behavior as `GAPDirector`, but with the workflow surface reduced to the values that actually drive the render.

Important controls:
- Feed `global_prompt_input`, `negative_prompt_input`, `duration_frames_input`, `duration_seconds_input`, `timeline_data_input`, `local_prompts_input`, `segment_lengths_input`, `frame_rate_input`, `guide_strength_input`, `custom_width_input`, and `custom_height_input` from `GAPSmartTimelineDirectorBridge`.
- `epsilon`, `use_custom_audio`, `resize_method`, `divisible_by`, and `img_compression` remain local render controls on this wrapper node.
- If the incoming `timeline_data_input` already contains `audioSegments` and an `audio_vae` is connected, the wrapper auto-enables the custom-audio path so planned music and speech tracks make it to the rendered output.

Outputs:
- `model`, `positive`, `video_latent`, `audio_latent`, `guide_data`, `frame_rate`, and `combined_audio` mirror `GAPDirector` exactly.
- `negative` carries a real negative conditioning branch built from `negative_prompt_input`, so smart-timeline negative prompts can actually steer the render instead of falling back to a zeroed positive branch.
- The node validates that the selected shot already contains usable `timeline_data` and then calls `GAPDirector` internally.

### `GAPSmartTimelineHandoffBridge`

Converts one selected guide-video or first/last-frame contract into directly wireable handoff values for reusable lane subgraphs.

Use it when:
- You already picked one contract with `GAPSmartTimelineContractSelector` and that contract should run through a guide-video or first/last-frame lane.
- You want `workflow_handoff` flattened into direct path, duration, and resolution outputs.
- You want a quick compatibility check before wiring a reusable non-Director lane.

Important controls:
- `contract_json` or `contract_json_input` should come from `GAPSmartTimelineContractSelector` `contract_json`.
- `prompt_override` and `negative_prompt_override` let you adjust the selected shot prompt without editing the planner contract.

Outputs:
- `workflow_handoff` passes through the original handoff object for debugging.
- `prompt`, `negative_prompt`, `guide_video_path`, `first_frame_path`, `last_frame_path`, `use_case`, `target_duration_frames`, `target_duration_seconds`, `frame_rate`, `custom_width`, and `custom_height` are the fields most non-Director lane graphs need directly.
- `recommended_workflows`, `segment_id`, `mode`, `entrypoint`, and `seed` stay available for lane routing and debugging.
- `handoff_ready` is `1` only when the selected contract is a guide-video or first/last-frame shot with usable handoff assets.
- `summary` reports the selected segment and whether the shot is ready for a non-Director lane.
- `speech_audio_path`, `speech_trim_start_seconds`, `speech_gain`, and `lipsync_audio_ready` expose the selected shot's narration track so it can drive `GAPLoadAudioUI` or the bundled LipSync GAP bridge without retyping the file path. Use `speech_audio_path -> audio_input`, `speech_trim_start_seconds -> start_time_input`, and `target_duration_seconds -> duration_input` when you want the speech load range to match the selected segment automatically.

### `GAPSmartTimelineGuideVideoPrep`

Loads the selected guide clip and emits a trimmed, resized guide-video batch using the smart-timeline handoff values.

Use it when:
- You already have `guide_video_path`, `target_duration_frames`, `frame_rate`, and size values from `GAPSmartTimelineHandoffBridge`.
- You want a direct smart-timeline entrypoint into the existing guide-video lane without manually typing those values into `GAPLoadVideoUI`.
- You want a lightweight preview or handoff clip before sending the shot into a guide-driven v2v branch.

Important controls:
- `guide_video_path` can come from a widget or from the bridge output.
- `target_duration_frames`, `frame_rate`, `custom_width`, and `custom_height` can also be driven by the bridge.
- `resize_method` mirrors the resize behavior used by `GAPLoadVideoUI`.

Outputs:
- `images`, `audio`, `duration`, and `frame_count` come directly from the wrapped guide-video load pass.
- `guide_video_path` passes through the active path for debugging.
- `summary` reports the selected path, target frame count, effective fps, and loaded output resolution.

### `GAPSmartTimelineGuideVideoSequencer`

Samples a prepared guide clip and applies those guide frames across an LTX latent timeline without manual per-frame widget wiring.

Use it when:
- You already have `images` from `GAPSmartTimelineGuideVideoPrep` or another batched guide-video source.
- You want a reusable smart-timeline v2v lane that does not require hand-entering `insert_frame_n` values into `GAPSequencer`.
- You want to cap the number of guide frames used while still spreading them across the planned shot duration.

Important controls:
- `guide_frames` should come from `GAPSmartTimelineGuideVideoPrep` `images`.
- `target_duration_frames` can come from the prep node's handoff source so guide placement matches the planned shot length.
- `max_guides` caps how many frames are sampled from the guide clip before they are applied to the latent timeline.
- `sampling_mode` decides whether those sampled frames are taken from the start, end, or an even spread across the clip.
- `guide_strength` applies one guide strength value to every sampled frame.

Outputs:
- `positive`, `negative`, and `latent` mirror the `GAPSequencer` / `GAPDirectorGuide` conditioning path and are ready to continue into the rest of the LTX lane.
- `guides_used` reports how many source frames were actually applied after sampling and duplicate-position filtering.
- `selected_frame_indices` reports the chosen source frame indices and their resulting insert positions.
- `summary` reports the source clip size, effective guide count, sampling mode, and insert range.

### `GAPSmartTimelineFirstLastGuidePrep`

Loads the selected first and last frame assets and emits `GAPSequencer` / `GAPKeyframer`-ready guide inputs.

Use it when:
- You already have `first_frame_path`, `last_frame_path`, and duration values from `GAPSmartTimelineHandoffBridge`.
- You want a direct image batch consumer for the first/last-frame lane instead of manually typing file paths into `GAPMultiImageLoader`.
- You want the insert frames for the first and last guide generated automatically from the target shot duration.

Important controls:
- `first_frame_path` and `last_frame_path` can come from widgets or from the bridge outputs.
- `target_duration_frames`, `custom_width`, and `custom_height` can also be driven by bridge outputs.
- `first_strength` and `last_strength` control the default guide strengths for the two generated guide slots.

Outputs:
- `multi_input` is a two-image batch ready for `GAPSequencer` or `GAPKeyframer`.
- `num_images` is always `2` for the first and last frame pair.
- `insert_frame_1` is `0` and `insert_frame_2` is the final frame position derived from `target_duration_frames`.
- `strength_1` and `strength_2` pass through the configured guide strengths.
- `summary` reports the target duration, insert frames, and loaded output resolution.

### `GAPSmartTimelineAssembler`

Stitches pre-rendered smart-timeline segment clips back into one editorial clip using the normalized planner manifest.

Use it when:
- You already rendered each segment through its own t2v, i2v, v2v, or first/last-frame lane.
- You want one node to place those clips in planned order and preserve or trim any intentional gaps.
- You want a lightweight assembly stage before you move into transitions, overlays, or export.

Important controls:
- `timeline_plan` should come from `GAPSmartTimelinePlanner` `timeline_plan` whenever possible.
- `resize_mode` decides whether all assembled clips should match the planner defaults or the first connected segment clip.
- `gap_policy` decides whether planned gaps are removed, filled with black frames, or filled by holding the previous frame.
- `segment_fit` decides how clips are stretched to the planned segment length when the rendered clip is shorter than expected.
- `images_1` / `audio_1` through `images_12` / `audio_12` are ordered assembly slots. Slot `n` corresponds to planner segment `assembly_slot=n`.

Behavior note:
- This node assembles clips sequentially in planner order. It does not layer or overlap segments; for overlapping editorial effects, move the stitched output into `GAPLayerComposer` or `GAPTransitionComposer` afterward.
- Audio gaps are filled with silence even when `gap_policy` holds the previous frame visually.
- The current node supports up to 12 segments per assembly pass.

### `GAPSmartTimelineSupervisor`

Checks a smart-timeline plan against the currently connected rendered segment clips so you can see which assembly slots are still missing.

Use it when:
- You already have `timeline_plan` from `GAPSmartTimelinePlanner` and want a quick readiness check before assembly.
- You want to know which `images_n` slots are still blocking `GAPSmartTimelineAssembler`.
- You want audio coverage reported separately, without treating missing audio as a hard block.

Important controls:
- `timeline_plan` or `timeline_plan_input` should come from `GAPSmartTimelinePlanner`.
- `images_1` / `audio_1` through `images_12` / `audio_12` are checked against planner `assembly_slot` values.

Outputs:
- `timeline_plan` passes the manifest through unchanged so it can continue into `GAPSmartTimelineAssembler`.
- `summary` lists each slot, whether image and audio clips are connected, and whether assembly is ready.
- `missing_image_slots` and `missing_audio_slots` are comma-separated slot lists for quick debugging.
- `next_missing_slot` points at the first missing image slot.
- `ready_to_assemble` is `1` only when all required image slots are connected and the planner says assembly is export-ready.
- `image_completion_ratio` reports how many planned image slots are already filled.

### `GAPDirectorGuide`

Applies `guide_data` from `GAPDirector` to positive conditioning, negative conditioning, and a latent.

Use it when:
- You already have timeline data from `GAPDirector`.
- You want the guide images inserted at the exact frames defined by the timeline editor.

Important controls:
- `positive`, `negative`, `vae`, `latent`, and `guide_data` are all required.
- `scale_by` lets you resize the latent before inserting guides.
- `upscale_method` controls how latent resizing is performed.

### `GAPSequencer`

Places multiple guide images at chosen frame or second positions in a latent timeline.

Use it when:
- You want manual guide placement without the full timeline UI.
- You are building first-frame, last-frame, or sparse multi-keyframe LTX workflows.

Important controls:
- `multi_input` comes from `GAPMultiImageLoader`.
- `num_images` decides how many insert and strength control groups are shown.
- `insert_mode` switches between frame-based and second-based placement.
- `frame_rate` matters only when you use seconds.
- `insert_frame_n` or `insert_second_n` sets the placement for each image.
- `strength_n` controls how strongly each guide influences the latent.

### `GAPKeyframer`

Directly replaces portions of an existing latent sequence with encoded guide images.

Use it when:
- You already know the exact frame index where an image should replace the latent.
- You want more literal keyframe replacement instead of guide-based blending.

Important controls:
- `multi_input` again comes from `GAPMultiImageLoader`.
- `num_images` controls how many `insert_frame_n` and `strength_n` widget groups appear.
- Negative insert frames are supported and count backward from the end of the pixel-space sequence.

### `GAPMultiImageLoader`

Loads multiple images and exposes them both as a batch and as individual outputs.

Use it when:
- You want to feed several guide images into `GAPSequencer` or `GAPKeyframer`.
- You want one loader that can resize, crop, pad, or compress images before guide insertion.

Important controls:
- `image_paths` is a newline-separated list of input images.
- `width`, `height`, `interpolation`, `resize_method`, and `multiple_of` control resizing behavior.
- `img_compression` adds JPEG-style degradation after resize to mimic compressed source material.

Behavior note:
- `multi_output` is a batch. If the loaded images differ in size (for example with `keep proportion`), the rest are center-cropped to the first image's size and a warning is logged. Use `crop`, `pad` or `stretch` to control this.
- The individual `image_N` outputs keep each image's own size.

## Timeline Video Editor Nodes

### `GAPVideoTimelineEditor`

Edits a complete timeline project. See [Timeline Video Editor](getting-started.md#timeline-video-editor) for the controls.

- Input `project_json` is hidden and maintained by the editor.
- Outputs: `project` (validated JSON), `summary` (length, problems and model adjustments), `total_frames`, `duration_seconds`.
- Loads no video model. Its own **Generate** button starts a run without the other nodes.

### `GAPTimelineGenerate`

Starts the same run as the editor's Generate button when you press ComfyUI's Run.

- Input: `project`.
- Outputs: `run_id`, `manifest_path`, `status`.
- The node finishes as soon as the run is accepted. The shots then render as further queue entries, so nodes connected after it cannot wait for the film. Follow progress in the editor.

### `GAPTimelineResult`

Plays the newest finished film of a project, and each of its shots, on the node. It fills in by itself when a render finishes, whether you used the editor's **Generate** or ComfyUI's Run button. **Save a copy…** downloads the video shown; the line below it says where the original was saved.

- Input: `project`.
- Outputs: `video`, `video_path`, `segments` (JSON list of shot files in order), `manifest`.
- The player needs no connected outputs. Connect `video` to use the film in other nodes; that stops with a message when the project has no finished film.

`GAPTimelineFrame` and `GAPTimelineSaveShot` are internal nodes used by a run. You do not need to add them.

## Media Input And Utility Nodes

### `GAPLoadVideoUI`

Interactive video loader with preview, trim, crop, resize, and audio extraction.

Use it when:
- You want a single node to load a source clip and keep video and audio aligned.
- You want to trim and crop before the clip enters the editor stack.

Important controls:
- `video` can point at a file already inside `ComfyUI/input`, an annotated ComfyUI path, or a file uploaded through the node UI.
- `display_mode` switches the trim UI between seconds and frames.
- `start_time`, `end_time`, and `duration` are the second-based trim controls.
- `start_frame`, `end_frame`, and `duration_frames` are the frame-based trim controls.
- `frame_rate` forces a consistent extraction rate even when the source clip uses a different native FPS.
- `resize_method`, `custom_width`, `custom_height`, and the crop controls determine the output frame size.

How to use it:
- Leave `custom_width` and `custom_height` at `0` if you want the source size.
- Use seconds mode for rough trimming and frames mode for precise cut points.
- Use crop first, then resize.
- Treat `end_time=0` or `end_frame=0` as "go to the end of the clip."

Outputs:
- `images`
- `audio`
- `duration`
- `frame_count`

### `GAPLoadAudioUI`

Interactive audio loader with trim controls.

Use it when:
- You need a standalone audio source for a workflow.
- You want a loader that gives a clear error when a named file is missing, and silence only when nothing is selected.
- You want another node to feed the audio path dynamically instead of picking it from the widget dropdown.
- You want visible upload and trim controls for a background music bed in an editorial workflow.

Important controls:
- `audio` can be an audio file or a video file with an audio stream.
- `start_time`, `end_time`, and `duration` trim the loaded waveform.
- `audio_input` is an optional linked override for the file path. Use it when a planner contract or another bridge node already knows which speech or narration file should be loaded.

Behavior note:
- A named file that is missing or cannot be decoded raises an error. With `audio` set to `none`, the node returns silence for the requested span (at least one second).

### `GAPSpeechLengthCalculator`

Estimates spoken duration from quoted text.

Use it when:
- You want a fast frame estimate before building a talking-head or narration-driven timeline.

Important controls:
- Put spoken lines inside quotes. Only quoted text is counted.
- `fps` converts the estimate into frames.
- `additional_time` adds padding on top of the speech estimate.

Outputs:
- Slow, average, and fast frame counts.
- The active text string that was measured.

## Editing And Export Nodes

### `GAPAudioBedMixer`

Mixes one base soundtrack with one uploaded music bed and fits the result to the target clip length.

Use it when:
- You want to add background music to an editorial workflow without leaving ComfyUI.
- You want the music upload and trim controls to stay on-canvas through `GAPLoadAudioUI`.
- You want the final soundtrack length locked to the edited clip instead of the raw music file length.

Important controls:
- `frame_count` and `frame_rate` define the target output duration.
- `music_start_frame` offsets the music bed on the output timeline.
- `music_end_frame=0` means the bed can keep running until the output clip ends.
- `base_audio_gain` keeps the original clip audio at full level, lowers it, or mutes it.
- `music_gain` controls the bed level.
- `playback_mode` decides whether short music clips stop naturally or loop.

Usage note:
- Pair it with `GAPLoadAudioUI` when you want direct upload plus trim controls for the music bed.
- The bundled `Geekatplay Video Editor Suite - Full Edit Chain.json` now uses this path for optional background music.

### `GAPClipEditor`

Single-clip editing node for trimming, retiming, looping, reversing, ping-pong playback, frame blending, audio gain, and fades.

Use it when:
- You already have one clip and want to reshape its timing before export.
- You want a quick editorial node without needing a full NLE.

Important controls:
- `trim_start_frame` and `trim_end_frame` define the source range.
- `trim_end_frame=0` means use the rest of the clip.
- `playback_speed` retimes both video and audio.
- `loop_count` repeats the processed clip.
- `reverse` flips the clip before looping.
- `ping_pong` appends a mirrored playback pass.
- `frame_blend` only matters during retiming and softens frame jumps.
- `audio_gain`, `fade_in_frames`, and `fade_out_frames` shape the resulting audio. The fades apply to audio only; the video is not faded.

Ordering note:
- The node trims first, then reverses, then applies ping-pong, then loops, and finally retimes.

### `GAPTransitionComposer`

Combines two clips with one of several visual transitions.

Use it when:
- You want a simple editorial join between two source clips.
- You want audio to remain aligned through the transition.

Important controls:
- `transition_type` can be `cut`, `crossfade`, `wipe_left`, `wipe_right`, `slide_left`, or `slide_right`.
- `transition_frames` controls the overlap length. `cut` ignores it.
- `hold_before_transition` duplicates the final frame of the first clip before the transition block.
- `hold_after_transition` duplicates the first frame of the post-transition section.
- `resize_mode` decides whether the primary or secondary clip defines the output frame size.
- `audio_crossfade` crossfades the overlapping audio section when a real transition is present.

Usage note:
- Keep both source loaders on the same `frame_rate` for the most predictable result.

### `GAPLayerComposer`

Adds a second timed video layer on top of a base clip with blend modes, placement controls, and mixed audio.

Use it when:
- You want picture-in-picture, logo bugs, reaction cams, corner overlays, or split editorial builds.
- You want the overlay clip to fade in and out without baking that timing into the source media.
- You want base audio to duck automatically while the overlay layer is active.

Important controls:
- `overlay_start_frame` and `overlay_end_frame` define where the overlay appears. `overlay_end_frame=0` uses the overlay clip's native length.
- `overlay_scale`, `position`, `margin_x`, and `margin_y` place the second layer inside the base frame.
- `opacity`, `fade_in_frames`, and `fade_out_frames` shape the visual entrance and exit of the overlay.
- `blend_mode` supports `normal`, `screen`, `add`, `multiply`, and `overlay`.
- `playback_mode` controls how the overlay behaves when the requested range is longer than the source overlay clip: `trim`, `loop`, or `hold last`.
- `extend_output` decides whether the result can grow past the base clip length to keep the overlay visible.
- `base_audio_gain`, `overlay_audio_gain`, and `audio_ducking` shape the mixed soundtrack.

Usage note:
- A practical finishing chain is `GAPLayerComposer -> GAPMotionTextFX -> GAPVideoExporter`.
- The frame controls support long editorial spans up to `100000` frames, matching the rest of the suite's time-based nodes.
- `hold last` only freezes the overlay picture. Overlay audio stays natural and pads with silence instead of repeating the last audio sample.

### `GAPMotionTextFX`

Adds text overlays, freeze-frame inserts, and speed ramps.

Use it when:
- You want titles, captions, lower thirds, or simple hold-frame emphasis.
- You want a light finishing pass after clip assembly.

Important controls:
- `overlay_text` can be multiline.
- `font_size`, `position`, `margin_x`, and `margin_y` control text placement.
- `text_color`, `box_color`, `box_opacity`, `stroke_color`, and `stroke_width` style the title card.
- `text_start_frame` and `text_end_frame` define where the overlay appears. `text_end_frame=0` means run to the end.
- `freeze_frame_index=-1` disables the freeze insert.
- `freeze_duration_frames` inserts a still frame plus matching audio silence.
- `ramp_start_frame`, `ramp_end_frame`, `ramp_start_speed`, and `ramp_end_speed` retime part of the clip.

Usage note:
- Apply overlay text first when you are tuning layout.
- Add freeze inserts and speed ramps after the text placement is stable, because those operations change clip length.
- If you need text on top of a video overlay, place `GAPMotionTextFX` after `GAPLayerComposer` so the caption is rendered on the fully composited frame.

### `GAPVideoExporter`

Output node that encodes `IMAGE` plus optional `AUDIO` into a file and previews it on the node. Browsers cannot play some `mkv` and ProRes files; they are still saved.

Use it when:
- You are ready to render the final editorial result from the suite.

Important controls:
- `filename_prefix` can include subfolders inside the ComfyUI output directory.
- `container` chooses `mp4`, `mov`, `webm`, `mkv`, or `gif`.
- `video_codec` and `audio_codec` can stay on `auto` for the first render.
- `pixel_format=auto` chooses a sensible default for the selected container.
- `preset` and `crf` matter most for H.264 and H.265 style exports.
- `video_bitrate` and `audio_bitrate` accept strings such as `8000k` or `192k`.
- `match_video_length` trims or pads audio so it lands exactly on the exported frame range.

Behavior note:
- `gif` exports ignore audio.
- Output files are written using ComfyUI's normal output-path helper, so the prefix determines the final folder layout.

Outputs: `file_path` (absolute path) and `relative_path` (inside the output folder). The node previews the file as an animated preview, except for `gif`.

### `GAPTextExporter`

Output node that writes a string to a text file in the ComfyUI output folder.

- **Inputs:** `text`, `filename_prefix` (default `Geekatplay/VideoEditorSuite/text_output`), `extension` (`txt`, `md`, `json`).
- **Outputs:** `file_path`, `relative_path`. The Smart Timeline Planner and Director Debug workflows use it for their reports.

### `GAPIntAffine`

Computes `a * multiplier + offset` as an `INT`. It replaces external math nodes in the LTX workflows.

- **Inputs:** `multiplier`, `offset`, and an optional linked `a` (treated as `0` when not connected).
- **Output:** `INT`.
