"""File-based cutting and final assembly. Only a few frames are ever held in memory."""

import os

import numpy as np
import torch

from . import media
from ..transition_composer import GAPTransitionComposer


def cut_segment(master, path, frames, width, height, fps, soundtrack):
    """Write one shot at its exact editorial length."""
    reader = media.FrameReader(master)
    try:
        with media.VideoWriter(path, width, height, fps, media.SEGMENT_CRF, soundtrack) as writer:
            for index in range(frames):
                image = reader.get(index)
                if reader.index != index:
                    raise RuntimeError(f"{os.path.basename(master)} holds {reader.index + 1} frames, but the shot needs {frames}.")
                writer.write(image)
    finally:
        reader.close()
    media.check_video(path, width, height, fps, frames, None if soundtrack is None else frames / fps)


def _blend(before, after, progress, treatment):
    primary, secondary = (torch.from_numpy(image).float() for image in (before, after))
    frame = GAPTransitionComposer._make_transition_frame(primary, secondary, progress, treatment)
    return frame.round().to(torch.uint8).numpy()


def held_frames(transition, spans, available):
    """How many frames an effect must repeat because a clip has no footage past the cut."""
    before, after = spans[transition["from_shot"]], spans[transition["to_shot"]]
    tail = max(0, transition["end"] - before["start"] - available[transition["from_shot"]])
    return {"outgoing": tail, "incoming": max(0, after["start"] - transition["start"])}


def assemble(path, timeline, masters, bridges, width, height, fps, soundtrack, on_frame):
    """Write the whole film. masters/bridges map ids to files; on_frame(done) may raise to cancel."""
    spans = timeline["shots"]
    windows = {transition["to_shot"]: transition for transition in timeline["transitions"]}
    total = timeline["total_frames"]
    readers = {}

    def reader(key, file):
        if key not in readers:
            readers[key] = media.FrameReader(file)
        return readers[key]

    try:
        with media.VideoWriter(path, width, height, fps, media.FINAL_CRF, soundtrack) as writer:
            for index, span in enumerate(spans):
                incoming = windows.get(span["shot_id"])
                outgoing = windows.get(spans[index + 1]["shot_id"]) if index + 1 < len(spans) else None
                if incoming:
                    before = spans[index - 1]
                    for frame in range(incoming["start"], incoming["end"]):
                        if incoming["treatment"] == "bridge":
                            image = reader(incoming["id"], bridges[incoming["id"]]).get(frame - incoming["start"])
                        else:
                            progress = (frame - incoming["start"] + 1) / (incoming["end"] - incoming["start"] + 1)
                            image = _blend(reader(before["shot_id"], masters[before["shot_id"]]).get(frame - before["start"]),
                                           reader(span["shot_id"], masters[span["shot_id"]]).get(frame - span["start"]), progress, incoming["treatment"])
                        writer.write(image)
                        on_frame(writer.frames)
                for key in [key for key in readers if key != span["shot_id"]]:
                    readers.pop(key).close()
                for frame in range(incoming["end"] if incoming else span["start"], outgoing["start"] if outgoing else span["end"]):
                    writer.write(reader(span["shot_id"], masters[span["shot_id"]]).get(frame - span["start"]))
                    on_frame(writer.frames)
            if writer.frames != total:
                raise RuntimeError(f"Assembly wrote {writer.frames} of {total} frames.")
    finally:
        for open_reader in readers.values():
            open_reader.close()
    return media.check_video(path, width, height, fps, total, None if soundtrack is None else total / fps)


def soundtrack(project, timeline, music, generated):
    """The film's final stereo mix, or None when nothing should be heard. Returns (samples, peak)."""
    fps, total = project["fps"]["numerator"], timeline["total_frames"]
    options = project["options"]
    audible = [(track, file) for track, file in music if not track["mute"]]
    use_generated = options["generated_audio"] == "mix" and any(generated.values())
    if not audible and not use_generated:
        return None, 0.0
    mix = media.mix_music(audible, total, fps)
    if use_generated:
        spans = [(span["start"], span["end"], generated[span["shot_id"]]) for span in timeline["shots"]]
        mix += media.mix_generated(spans, total, fps, options["generated_audio_gain_db"])
    return mix, float(np.abs(mix).max())


def segment_soundtrack(project, span, frames, generated, music_mix):
    """A shot's own sound, plus its slice of the music when the project asks for it."""
    fps, options = project["fps"]["numerator"], project["options"]
    keep_generated = generated is not None and options["generated_audio"] == "mix"
    if not keep_generated and music_mix is None:
        return None
    samples = np.zeros((2, media.frame_sample(frames, fps)), np.float32)
    if keep_generated:
        source = media.mix_generated([(0, frames, generated)], frames, fps, options["generated_audio_gain_db"])
        samples += source
    if music_mix is not None:
        first = media.frame_sample(span["start"], fps)
        music = music_mix[:, first:first + samples.shape[1]]
        samples[:, :music.shape[1]] += music
    return samples
