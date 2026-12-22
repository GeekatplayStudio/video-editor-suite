"""Tests for ComfyUI-Geekatplay-VideoEditorSuite v2 nodes, catalog routes, workflows, and previews.

Run with: python -m unittest discover tests
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_module_as_package(module_name: str, file_path: Path):
    pkg_name = "gap_ves_testpkg"
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(ROOT)]
        sys.modules[pkg_name] = pkg

    # Ensure media_utils stub or real module is available inside test package
    if f"{pkg_name}.media_utils" not in sys.modules:
        mu = types.ModuleType(f"{pkg_name}.media_utils")
        mu.resolve_media_path = lambda name: str(ROOT / name) if (ROOT / str(name or "")).is_file() else None
        sys.modules[f"{pkg_name}.media_utils"] = mu

    full_name = f"{pkg_name}.{module_name}"
    spec = importlib.util.spec_from_file_location(full_name, file_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = mod
    spec.loader.exec_module(mod)
    return mod


v2_nodes = _load_module_as_package("v2_nodes", ROOT / "v2_nodes.py")
catalog_routes = _load_module_as_package("catalog_routes", ROOT / "catalog_routes.py")


class FakeModel:
    def __init__(self):
        self.model_options = {"transformer_options": {}}

    def clone(self):
        copy = FakeModel()
        copy.model_options = {"transformer_options": dict(self.model_options.get("transformer_options", {}))}
        return copy


class VideoSuiteV2Test(unittest.TestCase):
    def test_h3_accelerator_config_presets_and_grid_snap(self):
        node = v2_nodes.GeekatplayH3AcceleratorConfig()
        model = FakeModel()
        out = node.configure(
            vram_preset="24GB Fast",
            checkpoint_preference="pruned_int8_convrot",
            sage_attention="off",
            accelerator_mode="h3_accelerator_turbo_8step",
            step_forecasting=True,
            token_caching=True,
            aspect_ratio="16:9 Landscape",
            duration_preset="5s (~124f)",
            snap_to_h3_grid=True,
            model=model,
        )
        patched_model, w, h, length, steps, shift_v, shift_a, cfg_json, summary = out
        self.assertEqual((w, h, length, steps), (1344, 768, 124, 8))
        self.assertEqual(length % 17, 5)
        self.assertAlmostEqual(shift_v, 12.0)
        self.assertAlmostEqual(shift_a, 3.0)
        self.assertIn("geekatplay_h3_accelerator", patched_model.model_options["transformer_options"])
        self.assertIn("pruned_int8_convrot", cfg_json)
        self.assertIn("24GB Fast", summary)

    def test_low_vram_optimizer_caps_8gb(self):
        node = v2_nodes.GeekatplayLowVRAMOptimizer()
        model = FakeModel()
        result = node.optimize(
            vram_profile="8GB Ultra-Low",
            block_swap_offload=20,
            tiled_video_vae=True,
            tiled_audio_vae=True,
            enforce_resolution_cap=True,
            requested_width=1344,
            requested_height=768,
            requested_frames=243,
            purge_stage="None",
            passthrough={"marker": 123},
            model=model,
        )
        passthrough, out_model, sw, sh, sf, tile, temp, tv, ta, report = result["result"]
        self.assertEqual(passthrough, {"marker": 123})
        self.assertLessEqual(sw * sh, 832 * 480 + 32 * 32)
        self.assertEqual(sf, 81)
        self.assertEqual((tile, temp, tv, ta), (256, 32, True, True))
        self.assertEqual(out_model.model_options["transformer_options"]["block_swap_offload"], 20)
        self.assertIn("8GB Ultra-Low", report)

    def test_local_director_bridge_parses_shots(self):
        node = v2_nodes.GeekatplayLocalDirectorBridge()
        manifest = json.dumps(
            {
                "project": "Test Film",
                "fps": 24,
                "shots": [
                    {"id": "s01", "prompt": "Foggy mountain", "dialogue": "Hello world", "duration": 5.0, "seed": 77},
                    {"id": "s02", "prompt": "City night", "dialogue": "", "duration": 3.0, "seed": 88},
                ],
            }
        )
        out = node.load_shot(
            scene_manifest_json=manifest,
            manifest_file_path="",
            shot_index=0,
            project_prefix="Geekatplay/LD",
            fps=24,
            fallback_width=1344,
            fallback_height=768,
            snap_h3_grid=True,
        )
        combined, visual, dialogue, frames, seed, w, h, ref_img, prefix, total, shot_json = out
        self.assertIn("Foggy mountain", combined)
        self.assertIn('"Hello world"', combined)
        self.assertEqual((visual, dialogue, frames, seed, w, h, total), ("Foggy mountain", "Hello world", 124, 77, 1344, 768, 2))
        self.assertEqual(prefix, "Geekatplay/LD/Test_Film/001_s01")
        self.assertEqual(tuple(ref_img.shape), (1, 768, 1344, 3))
        self.assertIn("s01", shot_json)

    def test_catalog_and_workflows_integrity(self):
        payload = catalog_routes.build_catalog_response()
        workflows = payload["workflows"]
        self.assertEqual(len(workflows), 34)
        # Ensure single unified workflow folder (no duplicate example_workflows/ folder)
        self.assertFalse((ROOT / "example_workflows").exists())

        # Every JSON in workflows/ must be registered in catalog.json
        on_disk = {p.name for p in (ROOT / "workflows").glob("*.json")}
        in_catalog = {e["filename"] for e in workflows}
        self.assertEqual(on_disk, in_catalog)

        ids = set()
        for entry in workflows:
            wf_id = entry["id"]
            self.assertNotIn(wf_id, ids, f"Duplicate catalog id: {wf_id}")
            ids.add(wf_id)
            self.assertTrue(entry["available"], f"Missing workflow file for {wf_id}")
            self.assertTrue(entry["preview_url"], f"Missing preview PNG for {wf_id}")

            graph, err = catalog_routes.load_workflow_by_id(wf_id)
            self.assertIsNone(err, f"Failed loading {wf_id}: {err}")
            self.assertIsInstance(graph, dict)
            self.assertIn("nodes", graph)

        # Verify path traversal protection on previews
        self.assertIsNone(v2_nodes.resolve_catalog_preview_path("../catalog.json"))
        self.assertIsNone(v2_nodes.resolve_catalog_preview_path("..\\__init__.py"))

    def test_resource_monitor_and_video_compare_grid(self):
        import torch

        mon = v2_nodes.GeekatplayResourceMonitor()
        res = mon.snapshot(label="UnitTest", poll_interval_ms=1000, reset_peak_on_run=True, passthrough="ok")
        passthrough, report, vram_gb, ram_gb = res["result"]
        self.assertEqual(passthrough, "ok")
        self.assertIn("UnitTest", report)
        self.assertGreaterEqual(vram_gb, 0.0)
        self.assertGreaterEqual(ram_gb, 0.0)

        grid = v2_nodes.GeekatplayVideoCompareGrid()
        vid_a = torch.zeros((4, 64, 96, 3), dtype=torch.float32)
        vid_b = torch.ones((6, 48, 80, 3), dtype=torch.float32)
        out_img, summary = grid.compose(
            video_a=vid_a,
            video_b=vid_b,
            label_a="Model A",
            label_b="Model B",
            layout="Side-by-Side (Horizontal)",
            match_frames="Trim to Shortest",
            show_labels=True,
            banner_height=32,
            divider_px=4,
        )
        # Frames=4, Height=64+32=96, Width=96+4+96=196
        self.assertEqual(tuple(out_img.shape), (4, 96, 196, 3))
        self.assertIn("Model A", summary)

    def test_idea_to_screenplay_and_timeline_compiler(self):
        brief_node = v2_nodes.GeekatplayIdeaToScreenplayBrief()
        sys_p, user_p, w, h, frames, music_sec = brief_node.build_brief(
            movie_idea="A confident cook tries to cook eggs in a vertical short with a funny reveal.",
            format_preset="9:16 Vertical Short (768x1344)",
            visual_style="Cinematic Live-Action Comedy",
            story_structure="Hook -> Build -> Chaos -> Funny Reveal",
            music_style="Playful Pizzicato & Upbeat Comedy",
            shot_frames=124,
            custom_style_notes="",
        )
        self.assertEqual((w, h, frames), (768, 1344, 124))
        self.assertEqual(frames % 17, 5)
        self.assertGreaterEqual(music_sec, 20.0)
        self.assertIn("JSON", sys_p)
        self.assertIn("cook", user_p.lower())

        compiler = v2_nodes.GeekatplayScreenplayTimelineCompiler()
        # 1) Test valid LLM JSON wrapped in <think> + ```json fences
        sample_llm = (
            "<think>planning beats</think>\n```json\n"
            + json.dumps(
                {
                    "title": "Egg Master",
                    "expanded_story": "A smug chef fails at eggs and serves cereal.",
                    "character_lock": "Energetic chef in white coat in warm sunlit kitchen",
                    "style_lock": "35mm comedy film",
                    "music_caption": "Upbeat pizzicato comedy score, 118 BPM",
                    "music_lyrics": "[Intro]\n(playful)\n[Outro]\n(sting)",
                    "hook_caption": "WATCH THIS CHEF",
                    "reveal_caption": "MICHELIN CEREAL",
                    "shots": [
                        {"beat": "Hook", "frame_prompt": "Chef holds egg", "video_prompt": "Chef spins egg", "dialogue": "Easy.", "sfx": "tap", "transition": "cut"},
                        {"beat": "Build", "frame_prompt": "Chef seasons pan", "video_prompt": "Butter sizzles", "dialogue": "Pure art!", "sfx": "sizzle", "transition": "cut"},
                        {"beat": "Chaos", "frame_prompt": "Egg flies up", "video_prompt": "Pan flips wildly", "dialogue": "Uh oh!", "sfx": "splat", "transition": "crossfade"},
                        {"beat": "Reveal", "frame_prompt": "Chef lifts cloche", "video_prompt": "Reveals cereal bowl", "dialogue": "Five stars.", "sfx": "ding", "transition": "cut"},
                    ],
                }
            )
            + "\n```"
        )
        out = compiler.compile_screenplay(sample_llm, "cook eggs", w, h, frames, 24, 2026, True)
        md, f1, f2, f3, f4, v1, v2, v3, v4, m_cap, m_lyr, hook, rev, tl_json = out
        self.assertIn("Egg Master", md)
        self.assertNotIn("<Picture 1>", f1)
        self.assertIn("<Picture 1>", f2)
        self.assertIn("<Picture 1>", f3)
        self.assertIn("<Picture 1>", f4)
        self.assertIn('"Easy."', v1)
        self.assertIn('"Five stars."', v4)
        self.assertEqual((hook, rev), ("WATCH THIS CHEF", "MICHELIN CEREAL"))
        self.assertIn("pizzicato", m_cap.lower())

        # Verify timeline_project_json passes Timeline Editor's normalize_project!
        tl_project = _load_module_as_package("timeline_project", ROOT / "timeline" / "project.py")
        normalized = tl_project.normalize_project(tl_json)
        self.assertEqual(len(normalized["shots"]), 4)
        self.assertEqual(normalized["output"]["width"], 768)
        self.assertEqual(normalized["output"]["height"], 1344)

        # 2) Test resilient fallback when LLM returns empty or non-JSON text
        fb_out = compiler.compile_screenplay("sorry I forgot JSON", "cook trying to cook eggs", w, h, frames, 24, 2026, True)
        self.assertIn("Fallback", fb_out[0])
        self.assertIn("<Picture 1>", fb_out[2])
        self.assertEqual(len(tl_project.normalize_project(fb_out[13])["shots"]), 4)

    def test_v2_workflows_have_valid_links_and_groups(self):
        v2_files = [
            "00 - Geekatplay Video Editor Suite - Master Workflow Catalog.json",
            "01 - Geekatplay Video Editor Suite - MiniMax H3 T2V I2V Fast (24GB).json",
            "02 - Geekatplay Video Editor Suite - MiniMax H3 R2V Character Lock (24GB).json",
            "03 - Geekatplay Video Editor Suite - MiniMax H3 Low-VRAM Turbo (8GB).json",
            "04 - Geekatplay Video Editor Suite - MiniMax H3 Temporal Upscaler 4x V2.json",
            "05 - Geekatplay Video Editor Suite - LTX-2.5 Stereo Audio-to-Video 4K.json",
            "06 - Geekatplay Video Editor Suite - MiniMax H3 Actor Recast & Motion Swap (Viggle-Style).json",
            "07 - Geekatplay Video Editor Suite - AI Music Video (MiniMax Music 3 to LTX-2.5).json",
            "08 - Geekatplay Video Editor Suite - LTX-2.5 Ripple First-Frame Video Restyler.json",
            "09 - Geekatplay Video Editor Suite - FastH3 8-Step Cinema + Pika Flex (24GB).json",
            "10 - Geekatplay Video Editor Suite - Wan 2.2 Commercial 4-Step MoE Turbo (Apache 2.0).json",
            "11 - Geekatplay Video Editor Suite - Side-by-Side Model Showdown (MiniMax H3 vs LTX-2.5).json",
            "12 - Geekatplay Video Editor Suite - One-Idea AI Short Film Studio (All-Local).json",
        ]
        for filename in v2_files:
            with self.subTest(filename=filename):
                data = json.loads((ROOT / "workflows" / filename).read_text(encoding="utf-8"))
                node_ids = {n["id"] for n in data["nodes"]}
                node_types = {n["type"] for n in data["nodes"]}
                self.assertIn("GeekatplayResourceMonitor", node_types, f"{filename}: missing live resource monitor")
                self.assertGreaterEqual(len(data["groups"]), 3)
                for link in data["links"]:
                    lid, src_id, src_slot, dst_id, dst_slot, _ltype = link
                    self.assertIn(src_id, node_ids, f"{filename}: broken src node {src_id} on link {lid}")
                    self.assertIn(dst_id, node_ids, f"{filename}: broken dst node {dst_id} on link {lid}")


if __name__ == "__main__":
    unittest.main()
