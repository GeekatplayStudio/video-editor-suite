import json
import math
import os

import comfy.audio
import comfy.utils
import torch
from comfy_api.latest import InputImpl, io

from . import media, plan as planning, profiles, runs
from .project import ProjectError, checked_id, normalize_project


CATEGORY = "Geekatplay Studio - Vladimir Chopine/Video Editor Suite"


class GAPVideoTimelineEditor(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="GAPVideoTimelineEditor",
            display_name="Geekatplay Video Timeline Editor",
            category=CATEGORY,
            description="Edit shots, prompts, reference images, transitions and music on one timeline. Loads no video model.",
            inputs=[io.String.Input("project_json", default="", multiline=True, tooltip="The timeline project. The editor on this node maintains it.")],
            outputs=[
                io.String.Output(display_name="project"),
                io.String.Output(display_name="summary"),
                io.Int.Output(display_name="total_frames"),
                io.Float.Output(display_name="duration_seconds"),
            ],
        )

    @classmethod
    def execute(cls, project_json) -> io.NodeOutput:
        project = normalize_project(project_json)
        report = planning.report(project, *planning.build_plan(project))
        fps = project["fps"]["numerator"]
        lines = [f"{project['name']}: {len(report['shots'])} shots, {report['total_frames']} frames, {report['total_frames'] / fps:.3f} s at {fps} fps"]
        lines += [f"{entry['level']}: {entry['message']}" for entry in report["issues"]] + report["changes"]
        return io.NodeOutput(json.dumps(project), "\n".join(lines), report["total_frames"], report["total_frames"] / fps)


class GAPTimelineGenerate(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="GAPTimelineGenerate",
            display_name="Geekatplay Timeline Generate",
            category=CATEGORY,
            description="Renders every shot of a timeline, saves each one, then assembles the film. Work continues in the queue after this node finishes; follow it in the editor.",
            inputs=[io.String.Input("project", force_input=True)],
            outputs=[
                io.String.Output(display_name="run_id"),
                io.String.Output(display_name="manifest_path"),
                io.String.Output(display_name="status"),
            ],
            is_output_node=True,
            not_idempotent=True,
        )

    @classmethod
    def fingerprint_inputs(cls, project):
        return float("nan")

    @classmethod
    def execute(cls, project) -> io.NodeOutput:
        manifest = runs.start(project)
        path = os.path.join(runs.run_dir(manifest["project_id"], manifest["run_id"]), "run.manifest.json")
        return io.NodeOutput(manifest["run_id"], path, "running", ui={"text": [f"Started run {manifest['run_id']} with {len(manifest['items'])} clips."]})


class GAPTimelineResult(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="GAPTimelineResult",
            display_name="Geekatplay Timeline Result",
            category=CATEGORY,
            description="Plays the newest completed film of a timeline project and each of its shots, and loads the film for use in a graph.",
            inputs=[io.String.Input("project", force_input=True)],
            outputs=[
                io.Video.Output(display_name="video"),
                io.String.Output(display_name="video_path"),
                io.String.Output(display_name="segments", tooltip="JSON list of the saved shot files in timeline order."),
                io.String.Output(display_name="manifest"),
            ],
        )

    @classmethod
    def fingerprint_inputs(cls, project):
        return float("nan")

    @classmethod
    def execute(cls, project) -> io.NodeOutput:
        manifest = runs.latest_complete(normalize_project(project)["project_id"])
        if manifest is None:
            raise ProjectError("This timeline has no completed film yet. Generate it first.")
        path = os.path.join(runs.run_dir(manifest["project_id"], manifest["run_id"]), "final", manifest["final"]["file"]["filename"])
        segments = [{key: item[key] for key in ("id", "name", "start", "end", "file")} for item in manifest["items"].values() if item["kind"] == "shot"]
        return io.NodeOutput(InputImpl.VideoFromFile(path), path, json.dumps(segments, indent=2), json.dumps(manifest, indent=2))


class GAPTimelineFrame(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="GAPTimelineFrame",
            display_name="Geekatplay Timeline Frame",
            category=CATEGORY,
            description="Internal: one frame of a rendered timeline clip.",
            inputs=[
                io.String.Input("project_id"), io.String.Input("run_id"), io.String.Input("item_id"),
                io.Int.Input("frame_index", min=0, max=10 ** 7),
                io.String.Input("content", tooltip="Hash of the clip, so a new render is never served from cache."),
            ],
            outputs=[io.Image.Output()],
            is_dev_only=True,
        )

    @classmethod
    def execute(cls, project_id, run_id, item_id, frame_index, content) -> io.NodeOutput:
        path = os.path.join(runs.run_dir(project_id, run_id), "raw", f"{checked_id(item_id, 'clip id')}.mp4")
        return io.NodeOutput(torch.from_numpy(media.read_frame(path, frame_index)).float().div(255.0).unsqueeze(0))


class GAPTimelineSaveShot(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="GAPTimelineSaveShot",
            display_name="Geekatplay Timeline Save Shot",
            category=CATEGORY,
            description="Internal: stores a generated clip for the timeline.",
            inputs=[
                io.Image.Input("images"),
                io.Audio.Input("audio", optional=True),
                io.String.Input("project_id"), io.String.Input("run_id"), io.String.Input("item_id"),
                io.String.Input("fingerprint"),
                io.String.Input("job"),
            ],
            outputs=[],
            is_output_node=True,
            is_dev_only=True,
        )

    @classmethod
    def execute(cls, images, project_id, run_id, item_id, fingerprint, job, audio=None) -> io.NodeOutput:
        job = json.loads(job)
        fps, width, height = job["fps"], job["width"], job["height"]
        folder = runs.run_dir(project_id, run_id)
        checked_id(item_id, "clip id")

        timing = {**job["timing"], "native_frames": images.shape[0]}
        indexes = profiles.frame_map(timing, job["frames"], fps)
        if len(indexes) < job["frames"]:
            raise RuntimeError(f"The model returned {images.shape[0]} frames ({len(indexes)} at {fps} fps), but this shot needs {job['frames']}.")
        if job["pinned"]:
            indexes = indexes[:job["frames"]]

        master = f"raw/{item_id}.mp4"
        progress = comfy.utils.ProgressBar(len(indexes))
        with media.VideoWriter(os.path.join(folder, master), width, height, fps, media.SEGMENT_CRF) as writer:
            previous, frame = None, None
            for index in indexes:
                if index != previous:
                    frame = cls._frame(images[index], width, height)
                    previous = index
                writer.write(frame)
                progress.update(1)
        media.check_video(os.path.join(folder, master), width, height, fps, len(indexes))

        sound = None
        if audio is not None:
            waveform = comfy.audio.resample(audio["waveform"][0].float().cpu(), audio["sample_rate"], media.SAMPLE_RATE)
            waveform = waveform.expand(2, -1) if waveform.shape[0] == 1 else waveform[:2]
            sound = f"raw/{item_id}.wav"
            media.write_wav(os.path.join(folder, sound), waveform[:, :media.frame_sample(len(indexes), fps)].numpy())

        runs.write_json(os.path.join(folder, "raw", f"{item_id}.json"), {
            "fingerprint": fingerprint, "native_frames_returned": images.shape[0], "master": master, "master_frames": len(indexes), "master_sha256": media.file_sha256(os.path.join(folder, master)),
            "audio": sound, "audio_sha256": sound and media.file_sha256(os.path.join(folder, sound)),
        })
        return io.NodeOutput()

    @staticmethod
    def _frame(image, width, height):
        if image.shape[:2] != (height, width):
            # Cover the output and crop the overhang, so nothing is stretched.
            scale = max(width / image.shape[1], height / image.shape[0])
            size = (math.ceil(image.shape[1] * scale - 1e-6), math.ceil(image.shape[0] * scale - 1e-6))
            image = comfy.utils.common_upscale(image.unsqueeze(0).movedim(-1, 1), *size, "lanczos", "disabled").movedim(1, -1)[0]
            top, left = (size[1] - height) // 2, (size[0] - width) // 2
            image = image[top:top + height, left:left + width]
        return image[..., :3].clamp(0.0, 1.0).mul(255.0).round().to(torch.uint8).cpu().numpy()


NODES = [GAPVideoTimelineEditor, GAPTimelineGenerate, GAPTimelineResult, GAPTimelineFrame, GAPTimelineSaveShot]
