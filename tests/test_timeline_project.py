"""Run with: python -m unittest discover tests"""

import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "timing.json").read_text(encoding="utf-8"))
spec = importlib.util.spec_from_file_location("timeline_project", ROOT / "timeline" / "project.py")
project = importlib.util.module_from_spec(spec)
spec.loader.exec_module(project)


def document(case=None, **values):
    case = case or {"shots": [["a", 24]]}
    return project.normalize_project({
        "project_id": "p", "options": {"transition_timing": case.get("timing", "preserve")},
        "shots": [{"id": shot[0], "editorial_frames": shot[1], "enabled": len(shot) < 3} for shot in case["shots"]],
        "transitions": [{"id": f"t{index}", "from_shot": a, "to_shot": b, "treatment": treatment, "frames": frames} for index, (a, b, treatment, frames) in enumerate(case.get("transitions", []))],
        **values,
    })


class TimelineTest(unittest.TestCase):
    def test_shared_timelines(self):
        for case in FIXTURE["timelines"]:
            with self.subTest(case["name"]):
                timeline = project.compile_timeline(document(case))
                self.assertEqual([[span["start"], span["end"]] for span in timeline["shots"]], case["spans"])
                self.assertEqual([[item["start"], item["end"], item["cut"]] for item in timeline["transitions"]], case.get("windows", []))
                self.assertEqual(timeline["total_frames"], case["total"])
                self.assertEqual([issue["code"] for issue in timeline["issues"]], case.get("issues", []))

    def test_shared_tags(self):
        for case in FIXTURE["tags"]:
            self.assertEqual(project.prompt_tags(case["text"]), case["tags"])

    def test_shared_modes(self):
        for case in FIXTURE["modes"]:
            self.assertEqual(project.resolve_mode({"mode": "auto", "references": [{"role": role} for role in case["roles"]]}), case["mode"])

    def test_tag_replacement_keeps_literal_text(self):
        self.assertEqual(project.replace_tags(r"@image1 and \@image1 and @image12", lambda number: f"<{number}>"), "<1> and @image1 and <12>")

    def test_rejects_unusable_documents(self):
        for source in ("{", "[]", {"project_id": "../x"}, {"project_id": "p", "schema_version": 2}, {"project_id": "p", "shots": [{"id": "a", "editorial_frames": 0}]},
                       {"project_id": "p", "shots": [{"id": "a", "editorial_frames": float("nan")}]}, {"project_id": "p", "fps": {"numerator": 24000, "denominator": 1001}},
                       {"project_id": "p", "shots": [{"id": "a", "editorial_frames": 1}, {"id": "a", "editorial_frames": 1}]},
                       {"project_id": "p", "shots": [{"id": "a", "editorial_frames": 1, "references": [{"asset_id": "missing"}]}]},
                       {"project_id": "p", "fps": {"denominator": 0}}, {"project_id": "p", "fps": {"denominator": 1.5}},
                       {"project_id": "p", "model": {"components": [1]}}, {"project_id": "p", "model": {"settings": "abc"}},
                       {"project_id": "p", "music_tracks": [{"id": "m", "asset_id": ["a"]}]}):
            with self.subTest(source=source), self.assertRaises(project.ProjectError):
                project.normalize_project(source)

    def test_rejects_two_transitions_for_one_cut(self):
        with self.assertRaises(project.ProjectError):
            document({"shots": [["a", 24], ["b", 24]], "transitions": [["a", "b", "crossfade", 6], ["a", "b", "cut", 0]]})

    def test_rejects_malformed_planner_documents(self):
        for plan in ({"segments": [{"duration_frames": "abc"}]}, {"segments": [], "audio_tracks": ["song.mp3"]}, {"segments": [], "audio_tracks": [{"audio": "song.mp3", "length": "abc"}]}):
            with self.subTest(plan=plan), self.assertRaises(project.ProjectError):
                project.project_from_plan(plan)

    def test_removed_and_unknown_mentions_are_reported(self):
        shot = document()["shots"][0]
        shot["prompt_original"] = "@image1 looks at @removed(cat.png)"
        self.assertEqual([issue["code"] for issue in project.reference_issues(shot)], ["removed_reference", "unknown_reference"])

    def test_imports_a_planner_document(self):
        imported, notes = project.project_from_plan({"frame_rate": 24, "defaults": {"duration_seconds": 2, "width": 640, "height": 352}, "segments": [
            {"label": "One", "prompt": "a", "first_frame": "shots/one.png", "last_frame": "two.png"}, {"prompt": "b", "duration_frames": 10, "image": "data:image/png;base64,AA"}],
            "audio_tracks": [{"audio": "song.mp3", "start": 12, "trim_start": 24, "length": 48, "gain": 0.5}]})
        self.assertEqual([shot["editorial_frames"] for shot in imported["shots"]], [48, 10])
        self.assertEqual([reference["role"] for reference in imported["shots"][0]["references"]], ["first_frame", "last_frame"])
        self.assertEqual(imported["assets"][0]["file"], {"name": "one.png", "subfolder": "shots", "type": "input"})
        self.assertEqual([(track["start_frame"], track["trim_in"], track["trim_out"]) for track in imported["music_tracks"]], [(12, 1.0, 3.0)])
        self.assertAlmostEqual(imported["music_tracks"][0]["gain_db"], -6.02, 2)
        self.assertEqual(len(notes), 1)


if __name__ == "__main__":
    unittest.main()
