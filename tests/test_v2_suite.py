"""Tests for ComfyUI-Geekatplay-VideoEditorSuite v2 nodes, catalog routes, workflows, and previews.

Run from the suite folder with ComfyUI's Python: python -m unittest discover tests
"""

from __future__ import annotations

import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import torch
from aiohttp import web

ROOT = Path(__file__).resolve().parent.parent
COMFY_ROOT = ROOT.parent.parent
if str(COMFY_ROOT) not in sys.path:
    sys.path.insert(0, str(COMFY_ROOT))

import comfy.model_patcher  # noqa: E402
import comfy.model_sampling  # noqa: E402
import comfy.supported_models  # noqa: E402


def _load_module_as_package(module_name: str, file_path: Path):
    pkg_name = "gap_ves_testpkg"
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(ROOT)]
        sys.modules[pkg_name] = pkg

    full_name = f"{pkg_name}.{module_name}"
    spec = importlib.util.spec_from_file_location(full_name, file_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _stub_server_module():
    server = types.ModuleType("server")
    server.PromptServer = types.SimpleNamespace(instance=types.SimpleNamespace(routes=web.RouteTableDef()))
    return server


v2_nodes = _load_module_as_package("v2_nodes", ROOT / "v2_nodes.py")
with mock.patch.dict(sys.modules, {"server": _stub_server_module()}):
    catalog_routes = _load_module_as_package("catalog_routes", ROOT / "catalog_routes.py")

WIDGET_TYPES = {"INT", "FLOAT", "STRING", "BOOLEAN"}
SEED_CONTROL_VALUES = {"fixed", "increment", "decrement", "randomize"}


def _node_widgets(cls) -> list[tuple[str, Any]]:
    """(widget name, spec) in the order the ComfyUI frontend serializes widgets_values."""
    widgets = []
    inputs = cls.INPUT_TYPES()
    for section in ("required", "optional"):
        for name, spec in inputs.get(section, {}).items():
            input_type, options = spec[0], (spec[1] if len(spec) > 1 else {})
            if not (isinstance(input_type, list) or input_type in WIDGET_TYPES) or options.get("forceInput"):
                continue
            widgets.append((name, spec))
            if input_type == "INT" and (options.get("control_after_generate") or name in ("seed", "noise_seed")):
                widgets.append(("control_after_generate", None))
    return widgets


def _all_nodes(graph: dict) -> list[dict]:
    nodes = list(graph.get("nodes", []))
    for subgraph in (graph.get("definitions") or {}).get("subgraphs") or []:
        nodes += subgraph.get("nodes", [])
    return nodes


def _widget_value_problem(name, spec, value) -> str | None:
    if spec is None:
        return None if value in SEED_CONTROL_VALUES else f"{name}={value!r} is not a seed control mode"
    input_type = spec[0]
    if isinstance(input_type, list):
        return None if value in input_type else f"{name}={value!r} is not one of {input_type}"
    if input_type == "BOOLEAN":
        ok = isinstance(value, bool)
    elif input_type == "INT":
        ok = isinstance(value, int) and not isinstance(value, bool)
    elif input_type == "FLOAT":
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    else:
        ok = isinstance(value, str)
    return None if ok else f"{name}={value!r} is not {input_type}"


class VideoSuiteV2Test(unittest.TestCase):
    def test_h3_accelerator_config_presets_and_grid_snap(self):
        node = v2_nodes.GeekatplayH3AcceleratorConfig()
        out = node.configure(
            vram_preset="24GB Fast",
            checkpoint_preference="pruned_int8_convrot",
            accelerator_mode="temporal_upscaler_4x_v2",
            aspect_ratio="9:16 Portrait",
            duration_preset="5s (~124f)",
            snap_to_h3_grid=True,
        )
        model, w, h, length, steps, shift_v, shift_a, cfg_json, summary = out
        self.assertIsNone(model)
        self.assertEqual((w, h, length, steps), (768, 1344, 124, 6))
        self.assertEqual(length % 17, 5)
        self.assertAlmostEqual(shift_v, 7.0)
        self.assertAlmostEqual(shift_a, 3.0)
        self.assertEqual(json.loads(cfg_json)["recommended_checkpoint"], "minimax_h3_fl2va_pruned_int8_convrot.safetensors")
        self.assertIn("24GB Fast", summary)

    def test_h3_accelerator_applies_mode_shift_to_model_sampling(self):
        config = comfy.supported_models.MiniMaxH3({"image_model": "minimax_h3"})

        class TinyH3(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.model_config = config
                self.model_sampling = comfy.model_sampling.ModelSamplingAV(config)

        patcher = comfy.model_patcher.ModelPatcher(TinyH3(), torch.device("cpu"), torch.device("cpu"))
        model = v2_nodes.GeekatplayH3AcceleratorConfig().configure(
            "24GB Fast", "pruned_int8_convrot", "temporal_upscaler_4x_v2", "16:9 Landscape", "Preset Default", True, model=patcher
        )[0]
        sampling = model.get_model_object("model_sampling")
        self.assertEqual((sampling.shift, sampling.audio_shift), (7.0, 3.0))
        options = model.model_options["transformer_options"]
        self.assertEqual((options["minimax_h3_sigma_shift_video"], options["minimax_h3_sigma_shift_audio"]), (7.0, 3.0))

    def test_low_vram_optimizer_caps_8gb(self):
        node = v2_nodes.GeekatplayLowVRAMOptimizer()
        self.assertEqual(node.INPUT_TYPES()["required"]["purge_stage"][1]["default"], "None")
        result = node.optimize(
            vram_profile="8GB Ultra-Low",
            enforce_resolution_cap=True,
            requested_width=1344,
            requested_height=768,
            requested_frames=243,
            purge_stage="None",
            passthrough={"marker": 123},
        )
        passthrough, sw, sh, sf, tile, temp, report = result["result"]
        self.assertEqual(passthrough, {"marker": 123})
        self.assertLessEqual(sw * sh, 832 * 480 + 32 * 32)
        self.assertEqual(sf, 73)
        self.assertEqual((tile, temp), (256, 32))
        self.assertIn("8GB Ultra-Low", report)

    def test_cache_neutral_nodes_have_no_is_changed(self):
        for cls in (v2_nodes.GeekatplayLowVRAMOptimizer, v2_nodes.GeekatplayResourceMonitor):
            self.assertFalse(hasattr(cls, "IS_CHANGED"), f"{cls.__name__} must not invalidate downstream caches")

    def test_local_director_bridge_parses_shots(self):
        node = v2_nodes.GeekatplayLocalDirectorBridge()
        manifest = {
            "project": "Test Film",
            "fps": 24,
            "shots": [
                {"id": "s01", "prompt": "Foggy mountain", "dialogue": "Hello world", "duration": 5.0, "seed": 77},
                {"id": "s02", "prompt": "City night", "dialogue": "", "duration": 3.0, "seed": 88},
            ],
        }
        args = dict(
            scene_manifest_json=json.dumps(manifest),
            manifest_file_path="",
            shot_index=0,
            project_prefix="Geekatplay/LD",
            fps=24,
            fallback_width=1344,
            fallback_height=768,
            snap_h3_grid=True,
        )
        out = node.load_shot(**args)
        combined, visual, dialogue, frames, seed, w, h, ref_img, prefix, total, shot_json = out
        self.assertIn("Foggy mountain", combined)
        self.assertIn('"Hello world"', combined)
        self.assertEqual((visual, dialogue, frames, seed, w, h, total), ("Foggy mountain", "Hello world", 124, 77, 1344, 768, 2))
        self.assertEqual(prefix, "Geekatplay/LD/Test_Film/001_s01")
        self.assertEqual(tuple(ref_img.shape), (1, 768, 1344, 3))
        self.assertIn("s01", shot_json)
        self.assertEqual(node.IS_CHANGED(**args), node.IS_CHANGED(**args))

        manifest["shots"][0]["reference_image"] = "geekatplay_missing_reference_for_test.png"
        args["scene_manifest_json"] = json.dumps(manifest)
        with self.assertRaises(FileNotFoundError):
            node.load_shot(**args)

    def test_catalog_and_workflows_integrity(self):
        payload = catalog_routes.build_catalog_response()
        workflows = payload["workflows"]
        on_disk = {p.name for p in (ROOT / "workflows").glob("*.json")}
        self.assertEqual(len(workflows), len(on_disk))
        self.assertEqual(on_disk, {e["filename"] for e in workflows})
        self.assertFalse((ROOT / "example_workflows").exists())
        self.assertNotIn("Kling", json.dumps(payload))

        ids = set()
        for entry in workflows:
            wf_id = entry["id"]
            self.assertNotIn(wf_id, ids, f"Duplicate catalog id: {wf_id}")
            ids.add(wf_id)
            self.assertTrue(entry["available"], f"Missing workflow file for {wf_id}")
            self.assertTrue(entry["preview_url"], f"Missing preview PNG for {wf_id}")
            self.assertIn("All", entry["filters"])
            self.assertEqual("8GB Low VRAM" in entry["filters"], bool(entry["low_vram_friendly"]))

            wf_path = catalog_routes.find_workflow_path(wf_id)
            self.assertIsNotNone(wf_path, wf_id)
            graph = json.loads(Path(wf_path).read_text(encoding="utf-8"))
            self.assertIn("nodes", graph)

        self.assertIsNone(catalog_routes.find_workflow_path("does_not_exist"))
        self.assertIsNone(v2_nodes.resolve_catalog_preview_path("../catalog.json"))
        self.assertIsNone(v2_nodes.resolve_catalog_preview_path("..\\__init__.py"))
        self.assertIsNone(v2_nodes.resolve_catalog_workflow_path({"filename": "../catalog/catalog.json"}))

        launcher = v2_nodes.GeekatplayCatalogLauncher()
        low_vram = [e["id"] for e in workflows if "8GB Low VRAM" in e["filters"]]
        self.assertEqual(launcher.inspect_catalog("8GB Low VRAM")["result"][2], len(low_vram))

    def test_resource_monitor_and_video_compare_grid(self):
        mon = v2_nodes.GeekatplayResourceMonitor()
        res = mon.snapshot(label="UnitTest", reset_peak_on_run=True, passthrough="ok")
        passthrough, report, vram_gb, ram_gb = res["result"]
        self.assertEqual(passthrough, "ok")
        self.assertIn("UnitTest", report)
        self.assertGreaterEqual(vram_gb, 0.0)
        self.assertGreater(ram_gb, 0.0)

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

        tl_project = _load_module_as_package("timeline_project", ROOT / "timeline" / "project.py")
        normalized = tl_project.normalize_project(tl_json)
        self.assertEqual(len(normalized["shots"]), 4)
        self.assertEqual(normalized["output"]["width"], 768)
        self.assertEqual(normalized["output"]["height"], 1344)

        fb_out = compiler.compile_screenplay("sorry I forgot JSON", "cook trying to cook eggs", w, h, frames, 24, 2026, True)
        self.assertIn("Fallback", fb_out[0])
        self.assertIn("<Picture 1>", fb_out[2])
        self.assertIn("Vertical 9:16", fb_out[1])
        self.assertEqual(len(tl_project.normalize_project(fb_out[13])["shots"]), 4)

        wide = compiler.compile_screenplay("", "a robot learns to dance", 1344, 768, frames, 24, 1, False)
        self.assertIn("Widescreen 16:9", wide[1])
        self.assertNotIn("Vertical", wide[1])

    def test_workflow_widget_values_match_node_inputs(self):
        problems = []
        for path in sorted((ROOT / "workflows").glob("*.json")):
            graph = json.loads(path.read_text(encoding="utf-8"))
            for node in _all_nodes(graph):
                cls = v2_nodes.V2_NODE_CLASS_MAPPINGS.get(node.get("type"))
                if cls is None:
                    continue
                where = f"{path.name} #{node['id']} {node['type']}"
                widgets = _node_widgets(cls)
                values = node.get("widgets_values")
                if not isinstance(values, list) or len(values) != len(widgets):
                    problems.append(f"{where}: {len(values or [])} widget values for {len(widgets)} widgets")
                    continue
                for (name, spec), value in zip(widgets, values):
                    problem = _widget_value_problem(name, spec, value)
                    if problem:
                        problems.append(f"{where}: {problem}")
                inputs = cls.INPUT_TYPES()
                known_inputs = {*inputs.get("required", {}), *inputs.get("optional", {})}
                for slot in node.get("inputs", []):
                    if slot["name"] not in known_inputs:
                        problems.append(f"{where}: unknown input socket {slot['name']}")
                output_names = [slot["name"] for slot in node.get("outputs", [])]
                if output_names != list(cls.RETURN_NAMES):
                    problems.append(f"{where}: outputs {output_names} != {list(cls.RETURN_NAMES)}")
        self.assertEqual(problems, [], "\n".join(problems))

    def test_v2_workflows_have_valid_links_and_groups(self):
        v2_files = sorted(p for p in (ROOT / "workflows").glob("*.json") if p.name[:2].isdigit())
        self.assertEqual(len(v2_files), 14)
        for path in v2_files:
            with self.subTest(filename=path.name):
                data = json.loads(path.read_text(encoding="utf-8"))
                node_ids = {n["id"] for n in data["nodes"]}
                node_types = {n["type"] for n in data["nodes"]}
                self.assertIn("GeekatplayResourceMonitor", node_types, f"{path.name}: missing live resource monitor")
                self.assertGreaterEqual(len(data["groups"]), 3)
                for link in data["links"]:
                    lid, src_id, src_slot, dst_id, dst_slot, _ltype = link
                    self.assertIn(src_id, node_ids, f"{path.name}: broken src node {src_id} on link {lid}")
                    self.assertIn(dst_id, node_ids, f"{path.name}: broken dst node {dst_id} on link {lid}")
                    self.assertLessEqual(lid, data["last_link_id"], f"{path.name}: link {lid} above last_link_id")


if __name__ == "__main__":
    unittest.main()
