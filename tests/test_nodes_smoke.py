"""Runs every node of the suite on small synthetic media, on the CPU and without model files.

The model nodes get a fake LTX model, CLIP and video VAE, so their input handling, latent math
and conditioning plumbing run without weights. GAPTimelineGenerate needs a running server and
real models, so only its input check runs here.

Run from the suite folder with ComfyUI's Python: python -m unittest discover tests
"""

import importlib
import json
import math
import os
import sys
import tempfile
import types
import unittest
import wave
from pathlib import Path

import av
import numpy as np
import torch
from aiohttp import web
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
COMFY_ROOT = ROOT.parent.parent
if str(COMFY_ROOT) not in sys.path:
    sys.path.insert(0, str(COMFY_ROOT))

import comfy.model_patcher  # noqa: E402
import folder_paths  # noqa: E402
from comfy_extras.nodes_minimax_h3 import align_frame_count  # noqa: E402

PKG = "gap_ves_testpkg"
if PKG not in sys.modules:
    package = types.ModuleType(PKG)
    package.__path__ = [str(ROOT)]
    sys.modules[PKG] = package
# The loaders and the timeline register routes on import; nothing here starts a server.
sys.modules.setdefault("server", types.SimpleNamespace(PromptServer=types.SimpleNamespace(instance=types.SimpleNamespace(routes=web.RouteTableDef()))))


def _module(name):
    return importlib.import_module(f"{PKG}.{name}")


audio_bed_mixer = _module("audio_bed_mixer")
clip_editor = _module("clip_editor")
int_math = _module("int_math")
layer_compositor = _module("layer_compositor")
load_audio_ui = _module("load_audio_ui")
load_video_ui = _module("load_video_ui")
ltx_director = _module("ltx_director")
ltx_director_guide = _module("ltx_director_guide")
ltx_keyframer = _module("ltx_keyframer")
ltx_sequencer = _module("ltx_sequencer")
motion_text_fx = _module("motion_text_fx")
multi_image_loader = _module("multi_image_loader")
speech_length_calculator = _module("speech_length_calculator")
text_exporter = _module("text_exporter")
transition_composer = _module("transition_composer")
video_exporter = _module("video_exporter")
planner = _module("smart_timeline_planner")
router = _module("smart_timeline_router")
selector = _module("smart_timeline_contract_selector")
supervisor = _module("smart_timeline_supervisor")
handoff_bridge = _module("smart_timeline_handoff_bridge")
director_bridge = _module("smart_timeline_director_bridge")
director_render = _module("smart_timeline_director_render")
guide_video_prep = _module("smart_timeline_guide_video_prep")
guide_video_sequencer = _module("smart_timeline_guide_video_sequencer")
first_last_prep = _module("smart_timeline_first_last_guide_prep")
assembler = _module("smart_timeline_assembler")
v2_nodes = _module("v2_nodes")
timeline_nodes = _module("timeline.nodes")
timeline_project = _module("timeline.project")


def frames(count, height=64, width=96):
    return torch.rand(count, height, width, 3)


def tone(channels, seconds, rate=44100):
    t = torch.arange(int(seconds * rate)) / rate
    return {"waveform": (0.3 * torch.sin(2 * math.pi * 440 * t)).repeat(1, channels, 1), "sample_rate": rate}


def video_info(path):
    with av.open(path) as container:
        context = container.streams.video[0].codec_context
        return context.name, context.pix_fmt, context.width, context.height, sum(1 for _ in container.decode(video=0))


class FakeVideoVAE:
    downscale_index_formula = (8, 32, 32)

    def encode(self, pixels):
        count, height, width, _ = pixels.shape
        return torch.ones(1, 128, (count - 1) // 8 + 1, height // 32, width // 32)


class RawTokenizer:
    add_eos = True
    model_max_length = 512

    def __call__(self, text):
        return {"input_ids": list(range(len(text.split()) + 1))}


class FakeClip:
    """Counts words as tokens, which is all Prompt Relay needs to map the local prompts."""

    tokenizer = types.SimpleNamespace(gemma=types.SimpleNamespace(tokenizer=RawTokenizer()))

    def tokenize(self, text):
        return text

    def encode_from_tokens_scheduled(self, tokens):
        return [[torch.zeros(1, max(1, len(tokens.split())), 8), {"pooled_output": None}]]


def fake_ltx_model():
    block = torch.nn.Module()
    block.attn2 = torch.nn.Linear(2, 2)
    diffusion_model = torch.nn.Module()
    diffusion_model.patchifier = object()
    diffusion_model.vae_scale_factors = (8, 32, 32)
    diffusion_model.transformer_blocks = torch.nn.ModuleList([block])
    model = torch.nn.Module()
    model.diffusion_model = diffusion_model
    return comfy.model_patcher.ModelPatcher(model, torch.device("cpu"), torch.device("cpu"))


def conditioning():
    return [[torch.zeros(1, 4, 8), {}]]


class NodeSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.folders = (folder_paths.get_input_directory(), folder_paths.get_output_directory(), folder_paths.get_temp_directory())
        for name, setter in (("input", folder_paths.set_input_directory), ("output", folder_paths.set_output_directory), ("temp", folder_paths.set_temp_directory)):
            os.makedirs(os.path.join(cls.tmp.name, name))
            setter(os.path.join(cls.tmp.name, name))

        Image.new("RGB", (96, 64), (200, 30, 30)).save(os.path.join(cls.tmp.name, "input", "red.png"))
        Image.new("RGB", (80, 48), (30, 30, 200)).save(os.path.join(cls.tmp.name, "input", "blue.png"))
        with wave.open(os.path.join(cls.tmp.name, "input", "tone.wav"), "wb") as handle:
            handle.setnchannels(2)
            handle.setsampwidth(2)
            handle.setframerate(22050)
            handle.writeframes((tone(2, 2.0, 22050)["waveform"][0].T.numpy() * 32767).astype(np.int16).tobytes())

        clip = video_exporter.GAPVideoExporter().export_video(
            frames(24), 24, "smoke/clip", "mp4", "auto", "auto", "ultrafast", 23, "", "auto", "128k", True, audio=tone(2, 1.0)
        )
        cls.clip = clip["result"][1] + " [output]"

    @classmethod
    def tearDownClass(cls):
        folder_paths.set_input_directory(cls.folders[0])
        folder_paths.set_output_directory(cls.folders[1])
        folder_paths.set_temp_directory(cls.folders[2])
        cls.tmp.cleanup()

    def assert_synced(self, images, audio, frame_rate):
        expected = round(images.shape[0] / frame_rate * audio["sample_rate"])
        self.assertEqual(audio["waveform"].ndim, 3)
        self.assertLessEqual(abs(audio["waveform"].shape[-1] - expected), 1)
        self.assertTrue(torch.isfinite(audio["waveform"]).all())
        self.assertGreaterEqual(float(images.min()), 0.0)
        self.assertLessEqual(float(images.max()), 1.0)

    def test_audio_nodes(self):
        loader = load_audio_ui.GAPLoadAudioUI()
        audio, duration = loader.load_audio("tone.wav", 0.25, 0.75, 0.0)
        self.assertEqual((audio["sample_rate"], tuple(audio["waveform"].shape)), (22050, (1, 2, 11025)))
        self.assertAlmostEqual(duration, 0.5)
        silence, duration = loader.load_audio("none", 0.0, 0.0, 2.5)
        self.assertEqual((tuple(silence["waveform"].shape), duration), ((1, 2, 110250), 2.5))
        self.assertEqual(loader.load_audio("tone.wav", 9.0, 0.0, 0.0)[0]["waveform"].shape[-1], 1)
        with self.assertRaises(FileNotFoundError):
            loader.load_audio("missing.wav", 0.0, 0.0, 0.0)

        mixer = audio_bed_mixer.GAPAudioBedMixer()
        mixed, duration = mixer.mix_audio(30, 45, 5, 0, 1.0, 0.5, "loop", base_audio=tone(1, 0.5), music_audio=audio)
        self.assertEqual((tuple(mixed["waveform"].shape), duration), ((1, 2, 66150), 1.5))
        self.assertEqual(mixer.mix_audio(24, 1, 0, 0, 1.0, 1.0, "trim")[0]["waveform"].shape[-1], 1838)

    def test_clip_editor(self):
        editor = clip_editor.GAPClipEditor()
        for options, audio in (({}, None), ({"ping_pong": True, "loop_count": 2, "reverse": True}, tone(1, 0.5, 48000)), ({"playback_speed": 2.5, "frame_blend": 0.5}, tone(2, 1.0))):
            kwargs = dict(frame_rate=24, trim_start_frame=2, trim_end_frame=14, playback_speed=1.0, loop_count=1, reverse=False, ping_pong=False, frame_blend=0.0, audio_gain=1.0, fade_in_frames=2, fade_out_frames=2)
            kwargs.update(options)
            images, out_audio, duration, count = editor.edit_clip(frames(20), audio=audio, **kwargs)
            self.assertEqual((images.shape[0], duration), (count, count / 24))
            self.assert_synced(images, out_audio, 24)
        self.assertEqual(editor.edit_clip(frames(5), 24, 100, 0, 1.0, 1, False, False, 0.0, 1.0, 0, 0)[3], 1)

    def test_transition_and_layer_composer(self):
        images, audio, _, count = transition_composer.GAPTransitionComposer.compose_transition(
            frames(20), frames(15, 48, 80), 24, "crossfade", 12, 2, 3, "match primary", True, primary_audio=tone(1, 0.5), secondary_audio=tone(2, 1.0, 48000)
        )
        self.assertEqual((count, tuple(images.shape[1:3])), (27, (64, 96)))
        self.assert_synced(images, audio, 24)
        for transition in ("cut", "wipe_left", "slide_right"):
            images, audio, _, _ = transition_composer.GAPTransitionComposer.compose_transition(frames(1), frames(1), 30, transition, 40, 0, 0, "match secondary", False)
            self.assert_synced(images, audio, 30)

        composer = layer_compositor.GAPLayerComposer()
        for blend, playback in (("screen", "loop"), ("overlay", "hold last"), ("normal", "trim")):
            images, audio, _, count = composer.compose_layers(
                frames(20), frames(5, 20, 30), 24, 10, 40, 1.5, "bottom-right", 4, 4, 0.8, 2, 2, blend, playback, True, 1.0, 1.0, 0.5,
                base_audio=tone(2, 0.5), overlay_audio=tone(1, 0.1),
            )
            self.assertEqual(count, 40 if playback != "trim" else 20)
            self.assert_synced(images, audio, 24)

    def test_motion_text_fx(self):
        fx = motion_text_fx.GAPMotionTextFX()
        kwargs = dict(frame_rate=24, overlay_text="Lighthouse 灯塔 ✓", font_size=20, position="center", margin_x=8, margin_y=8, text_color="#FFF", box_color="#101010", box_opacity=0.5, stroke_color="#000", stroke_width=1, text_start_frame=0, text_end_frame=0, freeze_frame_index=3, freeze_duration_frames=6, ramp_start_frame=0, ramp_end_frame=0, ramp_start_speed=1.0, ramp_end_speed=1.0)
        images, audio, _, count = fx.apply_fx(torch.zeros(10, 64, 160, 3), audio=tone(2, 0.2), **kwargs)
        self.assertEqual(count, 16)
        self.assertGreater(float(images[0].max()), 0.5)
        self.assert_synced(images, audio, 24)

        kwargs.update(freeze_frame_index=-1, ramp_start_frame=2, ramp_end_frame=9, ramp_start_speed=0.5, ramp_end_speed=3.0)
        images, audio, _, _ = fx.apply_fx(frames(10), **kwargs)
        self.assert_synced(images, audio, 24)

        # Text that starts after the clip is not drawn at all
        kwargs.update(ramp_start_speed=1.0, ramp_end_speed=1.0, text_start_frame=50)
        self.assertEqual(float(fx.apply_fx(torch.zeros(4, 64, 160, 3), **kwargs)[0].max()), 0.0)

    def test_video_exporter_and_loader(self):
        exporter = video_exporter.GAPVideoExporter()
        # rgb24 is in the pixel_format menu but libx264 cannot encode it; the codec's own format is used
        result = exporter.export_video(frames(3, 37, 53), 30, "smoke/odd", "mp4", "libx264", "rgb24", "ultrafast", 23, "", "auto", "128k", True, audio=tone(1, 2.0))
        self.assertEqual(video_info(result["result"][0]), ("h264", "yuv420p", 54, 38, 3))
        preview = result["ui"]["images"][0]
        self.assertEqual((preview["subfolder"], preview["type"]), ("smoke", "output"))
        self.assertTrue(preview["filename"].endswith(".mp4"))
        for container, codec, pixel_format, expected in (("mov", "prores_ks", "auto", "prores"), ("mkv", "ffv1", "rgb24", "ffv1"), ("gif", "auto", "yuv420p", "gif")):
            path = exporter.export_video(frames(2), 24, "smoke/fmt", container, codec, pixel_format, "ultrafast", 23, "", "auto", "128k", True)["result"][0]
            self.assertEqual(video_info(path)[0], expected)

        loader = load_video_ui.GAPLoadVideoUI()
        images, audio, duration, count = loader.load_video(self.clip, 24, "seconds", 0.25, 0.75, 0.0, 0, 0, 0)
        self.assertEqual((tuple(images.shape), count, duration), ((12, 64, 96, 3), 12, 0.5))
        self.assert_synced(images, audio, 24)
        images, audio, _, count = loader.load_video(self.clip, 12, "frames", 0.0, 0.0, 0.0, 6, 18, 0, custom_width=64, custom_height=64, resize_method="pad")
        self.assertEqual((tuple(images.shape), count), ((6, 64, 64, 3), 6))
        self.assert_synced(images, audio, 12)
        self.assertEqual(loader.load_video(self.clip, 24, "seconds", 30.0, 0.0, 0.0, 0, 0, 0)[3], 0)

    def test_small_nodes(self):
        loaded = multi_image_loader.GAPMultiImageLoader().load_images("red.png\n\nblue.png", 64, 32, "lanczos", "crop", 32, 18)
        self.assertEqual(len(loaded), 51)
        self.assertEqual((tuple(loaded[0].shape), tuple(loaded[2].shape), tuple(loaded[3].shape)), ((2, 32, 64, 3), (1, 32, 64, 3), (1, 64, 64, 3)))
        with self.assertRaises(RuntimeError):
            multi_image_loader.GAPMultiImageLoader().load_images("missing.png", 0, 0, "lanczos", "keep proportion", 32, 0)

        speech = speech_length_calculator.GAPSpeechLengthCalculator().calculate_speech("She's here. “Привет мир” 'one two three'", 24, 0.5)
        self.assertEqual(speech, (84, 68, 57, "She's here. “Привет мир” 'one two three'"))
        self.assertEqual(int_math.GAPIntAffine().apply(3, 2, a=5), (17,))

        path, relative = text_exporter.GAPTextExporter().export_text("héllo\n世界", "smoke/notes", "md")
        self.assertTrue(relative.startswith("smoke/notes_") and relative.endswith(".md"))
        self.assertEqual(Path(path).read_text(encoding="utf-8"), "héllo\n世界")

    def test_smart_timeline_lanes(self):
        plan_json = json.dumps({
            "defaults": {"width": 96, "height": 64, "duration_seconds": 0.5, "prompt": "global look"},
            "music_track": {"audio": "tone.wav", "gain": 0.5},
            "segments": [
                {"id": "a", "mode": "t2v", "prompt": "street | rain", "seed": "random"},
                {"id": "b", "mode": "i2v", "image": "red.png", "guide_strength": 0.7, "seed": "7"},
                {"id": "c", "mode": "v2v", "prompt": "clip", "video": self.clip, "start": 30, "duration_frames": 10},
                {"id": "d", "mode": "fflf", "prompt": "sweep", "first_frame": "red.png", "last_frame": "blue.png"},
            ],
        })
        plan, director_data, _, _, _, segment_count, duration_frames, _, _ = planner.GAPSmartTimelinePlanner().plan_timeline(plan_json, 24, 768, 512, 2.0)
        self.assertEqual((director_data, segment_count, duration_frames), ("{}", 4, 52))
        routed = router.GAPSmartTimelineRouter().route_timeline("{}", plan)
        self.assertEqual(routed[5:8], (2, 1, 1))
        self.assertIn("| workflow=", routed[8])

        pick = selector.GAPSmartTimelineContractSelector()
        self.assertEqual(pick.select_contract("[]", "array index", 9, 0, routed[1])[17], 0)
        image_contract = pick.select_contract("[]", "array index", 2, 0, routed[1])
        self.assertEqual(image_contract[7:10] + image_contract[16:18], ("b", "i2v", "GAPDirector", 7, 1))
        self.assertEqual(pick.select_contract("[]", "array index", 1, 0, routed[1])[16], 0)
        director_inputs = director_bridge.GAPSmartTimelineDirectorBridge().build_director_inputs("{}", "", image_contract[0])
        self.assertEqual((director_inputs[2], director_inputs[4], director_inputs[8], director_inputs[13]), (12, 24.0, "0.70", 1))

        bridge = handoff_bridge.GAPSmartTimelineHandoffBridge()
        video_handoff = bridge.build_handoff_inputs("{}", "", "", pick.select_contract("[]", "assembly slot", 1, 3, routed[2])[0])
        self.assertEqual((video_handoff[4], video_handoff[9], video_handoff[18]), (self.clip, 10, 1))
        guide = guide_video_prep.GAPSmartTimelineGuideVideoPrep().prepare_guide_video(
            "", 1, 24.0, 0, 0, "crop", guide_video_path_input=video_handoff[4], target_duration_frames_input=video_handoff[9],
            frame_rate_input=video_handoff[11], custom_width_input=video_handoff[12], custom_height_input=video_handoff[13],
        )
        self.assertEqual((tuple(guide[0].shape), guide[3]), ((10, 64, 96, 3), 10))
        self.assert_synced(guide[0], guide[1], 24)

        frame_handoff = bridge.build_handoff_inputs("{}", "", "", routed[3])
        guides = first_last_prep.GAPSmartTimelineFirstLastGuidePrep().prepare_guides(
            "", "", 1, 0, 0, 1.0, 0.5, first_frame_path_input=frame_handoff[5], last_frame_path_input=frame_handoff[6], target_duration_frames_input=frame_handoff[9]
        )
        self.assertEqual((tuple(guides[0].shape), guides[1:6]), ((2, 64, 96, 3), (2, 0, 11, 1.0, 0.5)))

        clips = {"images_1": frames(12), "images_2": frames(4, 32, 48), "images_3": guide[0], "images_4": frames(12), "audio_3": guide[1]}
        report = supervisor.GAPSmartTimelineSupervisor().inspect_timeline("{}", plan, images_1=clips["images_1"])
        self.assertEqual(report[2:6], ("2,3,4", "1,2,3,4", 2, 0))
        for gap_policy, expected_frames in (("trim gaps", 46), ("black frames", 52)):
            images, audio, duration, count, _ = assembler.GAPSmartTimelineAssembler().assemble_timeline("{}", 24, "planner defaults", gap_policy, "loop", timeline_plan_input=plan, **clips)
            self.assertEqual((tuple(images.shape), count, duration), ((expected_frames, 64, 96, 3), expected_frames, expected_frames / 24))
            self.assert_synced(images, audio, 24)
        with self.assertRaises(ValueError):
            assembler.GAPSmartTimelineAssembler().assemble_timeline("{}", 24, "planner defaults", "trim gaps", "strict", timeline_plan_input=plan, **clips)

        positive, _, latent, used, indices, _ = guide_video_sequencer.GAPSmartTimelineGuideVideoSequencer().apply_guides(
            conditioning(), conditioning(), FakeVideoVAE(), {"samples": torch.zeros(1, 128, 13, 2, 3)}, guide[0], 97, 4, "evenly spaced", 0.8
        )
        self.assertEqual((used, latent["samples"].shape[2], json.loads(indices)["insert_frames"]), (4, 17, [0, 32, 64, 96]))
        self.assertEqual(positive[0][1]["keyframe_idxs"].shape[2], 4 * 2 * 3)

    def test_model_nodes_with_fakes(self):
        timeline = {
            "segments": [
                {"id": "s1", "start": 0, "length": 24, "prompt": "a", "type": "text"},
                {"id": "s2", "start": 24, "length": 25, "prompt": "b", "type": "image", "imageFile": "red.png"},
                {"id": "s3", "start": 100, "length": 8, "prompt": "c", "type": "image", "imageFile": "blue.png"},
            ],
            "audioSegments": [{"id": "m", "start": 0, "length": 49, "trimStart": 12, "gain": 0.5, "audioFile": "tone.wav"}],
        }
        model, positive, latent, audio_latent, guide_data, frame_rate, audio = ltx_director.GAPDirector.execute(
            fake_ltx_model(), FakeClip(), "global", 49, 2.0, json.dumps(timeline), "a | b | c", "24,25,0", "0.6,1.0", 0.001, 24.0, "seconds", 0, 0
        ).result
        self.assertEqual(tuple(latent["samples"].shape), (1, 128, 7, 2, 3))
        self.assertEqual((guide_data["insert_frames"], guide_data["strengths"], audio_latent, frame_rate), ([24], [0.6], {}, 24.0))
        self.assertEqual(audio["waveform"].shape[-1], math.ceil(49 / 24 * 44100))
        self.assertIn("diffusion_model.transformer_blocks.0.attn2.forward", model.object_patches)
        with self.assertRaises(ValueError):
            ltx_director.GAPDirector.execute(fake_ltx_model(), FakeClip(), "", 49, 2.0, "", "a | b", "10", "", 0.001)

        plan = planner.GAPSmartTimelinePlanner().plan_timeline(json.dumps({"defaults": {"width": 96, "height": 64}, "segments": [
            {"mode": "t2v", "prompt": "a", "duration_frames": 24}, {"mode": "i2v", "image": "red.png", "duration_frames": 25, "guide_strength": 0.5},
        ]}), 24, 768, 512, 2.0)[0]
        rendered = director_render.GAPSmartTimelineDirectorRender().render(fake_ltx_model(), FakeClip(), 0.001, False, "crop", 32, 0, timeline_plan_input=plan)
        self.assertEqual((len(rendered), tuple(rendered[2]["samples"].shape), rendered[4]["insert_frames"], rendered[4]["strengths"]), (8, (1, 128, 7, 2, 3), [24], [0.5]))

        latent = {"samples": torch.zeros(1, 128, 13, 2, 3)}
        positive, _, guided = ltx_director_guide.GAPDirectorGuide.execute(conditioning(), conditioning(), FakeVideoVAE(), latent, guide_data, 2.0, "bilinear").result
        self.assertEqual(tuple(guided["samples"].shape), (1, 128, 14, 4, 6))

        images = frames(3, 100, 150)
        keyed = ltx_keyframer.GAPKeyframer.execute(FakeVideoVAE(), latent, images, 3, insert_frame_1=0, strength_1=1.0, insert_frame_2=48, strength_2=0.5, insert_frame_3=-1, strength_3=0.25).result[0]
        mask = keyed["noise_mask"][0, 0, :, 0, 0]
        self.assertEqual((mask[0].item(), mask[6].item(), mask[12].item()), (0.0, 0.5, 0.75))

        positive, _, sequenced = ltx_sequencer.GAPSequencer.execute(conditioning(), conditioning(), FakeVideoVAE(), latent, images, 2, insert_mode="seconds", frame_rate=24, insert_second_1=0.0, insert_second_2=2.0, strength_1=1.0, strength_2=0.5).result
        self.assertEqual(sequenced["samples"].shape[2], 15)
        self.assertEqual(sequenced["noise_mask"][0, 0, -2:, 0, 0].tolist(), [0.0, 0.5])

    def test_timeline_nodes(self):
        compiled = v2_nodes.GeekatplayScreenplayTimelineCompiler().compile_screenplay("", "a robot learns to dance", 768, 512, 56, 24, 1, True)
        project, summary, total_frames, seconds = timeline_nodes.GAPVideoTimelineEditor.execute(compiled[13]).result
        self.assertEqual((total_frames, seconds), (len(json.loads(project)["shots"]) * 56, total_frames / 24))
        self.assertIn("4 shots", summary)
        with self.assertRaises(timeline_project.ProjectError):
            timeline_nodes.GAPTimelineGenerate.execute("{}")

        project_id = json.loads(project)["project_id"]
        job = json.dumps({"fps": 24, "width": 96, "height": 64, "frames": 12, "pinned": True, "timing": {"policy": "native", "native_fps": 24}})
        timeline_nodes.GAPTimelineSaveShot.execute(frames(14, 50, 80), project_id, "smoke-run", "shot1", "fp", job, audio=tone(1, 0.2, 22050))
        record = json.loads(Path(folder_paths.get_output_directory(), "Geekatplay", "VideoEditorSuite", project_id, "smoke-run", "raw", "shot1.json").read_text(encoding="utf-8"))
        self.assertEqual((record["master_frames"], record["audio"]), (12, "raw/shot1.wav"))
        with self.assertRaises(RuntimeError):
            timeline_nodes.GAPTimelineSaveShot.execute(frames(3), project_id, "smoke-run", "shot2", "fp", job)

        still = timeline_nodes.GAPTimelineFrame.execute(project_id, "smoke-run", "shot1", 11, "fp").result[0]
        self.assertEqual((tuple(still.shape), still.dtype), ((1, 64, 96, 3), torch.float32))
        with self.assertRaises(timeline_project.ProjectError):
            timeline_nodes.GAPTimelineResult.execute(project)

    def test_v2_nodes(self):
        config = v2_nodes.GeekatplayH3AcceleratorConfig()
        # Every preset length must already sit on MiniMax H3's frame grid, or H3 renders more frames than the preset promises
        for vram_preset in v2_nodes.H3_VRAM_PRESETS:
            for duration_preset in v2_nodes.H3_DURATION_MAP:
                length = config.configure(vram_preset, "auto_best_installed", "standard_20step", "1:1 Square", duration_preset, False)[3]
                self.assertEqual(align_frame_count(length), length)
        optimizer = v2_nodes.GeekatplayLowVRAMOptimizer()
        for vram_profile, cap in v2_nodes.LOW_VRAM_CAPS.items():
            self.assertEqual(align_frame_count(cap["max_frames"]), cap["max_frames"])
            self.assertEqual(optimizer.optimize(vram_profile, True, 64, 64, 362, "None", passthrough=7)["result"][:4], (7, 64, 64, cap["max_frames"]))
        self.assertEqual(optimizer.optimize("8GB Ultra-Low", True, 1920, 1080, 81, "None")["result"][1:4], (832, 480, 73))

        manifest = json.dumps({"project": "Smoke", "shots": [{"prompt": "x", "dialogue": "Hi", "reference_image": "red.png", "frames": 3}]})
        shot = v2_nodes.GeekatplayLocalDirectorBridge().load_shot(manifest, "", 4, "smoke", 24, 768, 512, True)
        self.assertEqual((shot[0], shot[3], tuple(shot[7].shape), shot[9]), ('x Spoken dialogue: "Hi"', 5, (1, 64, 96, 3), 1))
        self.assertGreater(v2_nodes.GeekatplayCatalogLauncher().inspect_catalog("All")["result"][2], 0)
        self.assertEqual(v2_nodes.GeekatplayResourceMonitor().snapshot("smoke", False, passthrough="p")["result"][0], "p")
        brief = v2_nodes.GeekatplayIdeaToScreenplayBrief().build_brief("idea", "1:1 Square (1024x1024)", "Custom", "Hook -> Build -> Chaos -> Funny Reveal", "Warm Acoustic & Lo-Fi", 100, "")
        self.assertEqual(brief[2:5], (1024, 1024, 107))

        grid = v2_nodes.GeekatplayVideoCompareGrid()
        # Clips narrower than the old 32 px banner minimum
        for layout in ("Side-by-Side (Horizontal)", "Stacked (Vertical)", "Split Wipe (Animated)"):
            images, _ = grid.compose(frames(2, 20, 20), frames(3, 30, 10), "A", "B", layout, "Pad Last Frame to Longest", True, 24, 2)
            self.assertEqual((images.shape[0], images.shape[3]), (3, 3))
        self.assertEqual(tuple(grid.compose(frames(2, 20, 20), frames(2), "A", "B", "Stacked (Vertical)", "Trim to Shortest", True, 24, 2)[0].shape), (2, 90, 20, 3))


if __name__ == "__main__":
    unittest.main()
