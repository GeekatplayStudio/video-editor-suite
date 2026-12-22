"""Streaming video/audio file operations for the timeline. Frames are uint8 RGB arrays."""

import hashlib
import math
import os
import uuid
import wave
from fractions import Fraction

import av
from av.video.reformatter import ColorRange, Colorspace
import numpy as np


SAMPLE_RATE = 48000
SEGMENT_CRF = 12
FINAL_CRF = 17


def file_sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def frame_sample(frame, fps):
    """First audio sample of a project frame."""
    return (frame * SAMPLE_RATE * 2 + fps) // (2 * fps)


class VideoWriter:
    """Writes H.264/AAC MP4 one frame at a time; the file only appears under its real name once complete and verified."""

    def __init__(self, path, width, height, fps, crf, audio=None):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.path = path
        self.partial = f"{path}.partial"
        self.width, self.height, self.fps = width, height, fps
        self.audio = audio
        self.frames = 0
        self.info = None
        self.container = av.open(self.partial, "w", format="mp4", options={"movflags": "+faststart"})
        self.stream = self.container.add_stream("libx264", rate=fps, options={"crf": str(crf), "preset": "medium"})
        self.stream.width, self.stream.height, self.stream.pix_fmt = width, height, "yuv420p"
        self.time_base = self.stream.codec_context.time_base = Fraction(1, fps)
        context = self.stream.codec_context
        context.color_primaries = context.color_trc = context.colorspace = 1  # BT.709
        context.color_range = 1  # limited
        if audio is not None:
            self.audio_stream = self.container.add_stream("aac", rate=SAMPLE_RATE, options={"b": "256k"})
            self.audio_stream.layout = "stereo"

    def write(self, image):
        frame = av.VideoFrame.from_ndarray(np.ascontiguousarray(image), format="rgb24")
        frame = frame.reformat(format="yuv420p", src_colorspace=Colorspace.ITU709, dst_colorspace=Colorspace.ITU709, src_color_range=ColorRange.JPEG, dst_color_range=ColorRange.MPEG)
        frame.pts, frame.time_base = self.frames, self.time_base
        self.container.mux(self.stream.encode(frame))
        self.frames += 1

    def __enter__(self):
        return self

    def __exit__(self, error, *_):
        try:
            try:
                if error is None:
                    self.container.mux(self.stream.encode(None))
                    if self.audio is not None:
                        self._write_audio()
            finally:
                self.container.close()
            if error is None:
                self.info = check_video(self.partial, self.width, self.height, self.fps, self.frames, None if self.audio is None else self.frames / self.fps)
                os.replace(self.partial, self.path)
        finally:
            # The container only creates its file when the first packet is written.
            if os.path.exists(self.partial):
                os.remove(self.partial)

    def _write_audio(self):
        samples = np.clip(self.audio, -1.0, 1.0).astype(np.float32)
        for start in range(0, samples.shape[1], 1024):
            frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(samples[:, start:start + 1024]), format="fltp", layout="stereo")
            frame.sample_rate, frame.pts, frame.time_base = SAMPLE_RATE, start, Fraction(1, SAMPLE_RATE)
            self.container.mux(self.audio_stream.encode(frame))
        self.container.mux(self.audio_stream.encode(None))


def read_frames(path):
    with av.open(path) as container:
        container.streams.video[0].thread_type = "AUTO"
        for frame in container.decode(video=0):
            yield frame.to_ndarray(format="rgb24", src_colorspace=Colorspace.ITU709, dst_colorspace=Colorspace.ITU709, src_color_range=ColorRange.MPEG, dst_color_range=ColorRange.JPEG)


class FrameReader:
    """Sequential access by frame index; indexes past either end hold the nearest frame."""

    def __init__(self, path):
        self.frames = read_frames(path)
        self.index = -1
        self.image = None
        self.ended = False

    def get(self, index):
        while not self.ended and self.index < max(0, index):
            image = next(self.frames, None)
            if image is None:
                self.ended = True
            else:
                self.image = image
                self.index += 1
        return self.image

    def close(self):
        self.frames.close()


def read_frame(path, index):
    reader = FrameReader(path)
    try:
        image = reader.get(index)
        if reader.index != index:
            raise ValueError(f"{os.path.basename(path)} has no frame {index}.")
        return image
    finally:
        reader.close()


def probe(path):
    """Decode a finished file completely and report what it really contains."""
    with av.open(path) as container:
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"
        info = {"width": stream.width, "height": stream.height, "fps": float(stream.average_rate), "frames": sum(1 for _ in container.decode(video=0)), "audio": bool(container.streams.audio)}
    info["duration"] = info["frames"] / info["fps"]
    info["audio_duration"] = 0.0
    if info["audio"]:
        with av.open(path) as container:
            info["audio_duration"] = float(sum(frame.samples for frame in container.decode(audio=0)) / container.streams.audio[0].rate)
    return info


def check_video(path, width, height, fps, frames, audio_seconds=None):
    info = probe(path)
    expected = {"width": width, "height": height, "frames": frames}
    wrong = {key: (info[key], value) for key, value in expected.items() if info[key] != value}
    if abs(info["fps"] - fps) > 1e-6:
        wrong["fps"] = (info["fps"], fps)
    # AAC works in 1024-sample packets plus encoder delay, so allow one video frame plus two packets.
    if audio_seconds is not None and abs(info["audio_duration"] - audio_seconds) > 1 / fps + 2048 / SAMPLE_RATE:
        wrong["audio_duration"] = (info["audio_duration"], audio_seconds)
    if wrong:
        raise RuntimeError(f"{os.path.basename(path)} did not verify (found, expected): {wrong}")
    return info


def audio_seconds(path):
    """Decoded length of the first audio stream, or None when the file has no playable audio."""
    try:
        with av.open(path) as container:
            if not container.streams.audio:
                return None
            stream = container.streams.audio[0]
            samples = sum(frame.samples for frame in container.decode(stream))
            return samples / stream.rate if samples else None
    except av.error.FFmpegError:
        return None


def decode_audio(path, start=0.0, end=None):
    """Stereo float32 at the mix rate. Other layouts are downmixed by FFmpeg's standard matrix."""
    chunks = []
    with av.open(path) as container:
        if not container.streams.audio:
            raise ValueError(f"{os.path.basename(path)} has no audio stream.")
        resampler = av.AudioResampler(format="fltp", layout="stereo", rate=SAMPLE_RATE)
        position, limit = 0, math.inf if end is None else round(end * SAMPLE_RATE)
        for frame in container.decode(audio=0):
            frame.pts = None
            for converted in resampler.resample(frame):
                chunks.append(converted.to_ndarray())
                position += converted.samples
            if position >= limit:
                break
        else:
            chunks.extend(converted.to_ndarray() for converted in resampler.resample(None))
    if not chunks:
        return np.zeros((2, 0), np.float32)
    samples = np.concatenate(chunks, axis=1)
    return samples[:, round(start * SAMPLE_RATE):None if end is None else limit]


def write_wav(path, samples):
    """32-bit PCM master of a generated soundtrack."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Unique, so concurrent writers of the same file never share one partial file.
    partial = f"{path}.{uuid.uuid4().hex[:8]}.partial"
    try:
        with wave.open(partial, "wb") as handle:
            handle.setnchannels(2)
            handle.setsampwidth(4)
            handle.setframerate(SAMPLE_RATE)
            # One second at a time: float64 is needed for exact int32 scaling, but not for the whole file at once.
            for start in range(0, samples.shape[1], SAMPLE_RATE):
                chunk = np.clip(samples[:, start:start + SAMPLE_RATE], -1.0, 1.0).T.astype(np.float64)
                handle.writeframes((chunk * (2 ** 31 - 1)).astype("<i4").tobytes())
        os.replace(partial, path)
    except BaseException:
        os.remove(partial)
        raise


def waveform_peaks(path, per_second=100):
    """Min/max pairs measured from the decoded file, plus its real duration."""
    samples = decode_audio(path)
    window = SAMPLE_RATE // per_second
    count = math.ceil(samples.shape[1] / window)
    padded = np.zeros((2, count * window), np.float32)
    padded[:, :samples.shape[1]] = samples
    blocks = padded.transpose(1, 0).reshape(count, window * 2)
    peaks = np.stack([blocks.min(axis=1), blocks.max(axis=1)], axis=1) if count else np.zeros((0, 2))
    return {"duration": samples.shape[1] / SAMPLE_RATE, "per_second": per_second, "peaks": np.round(np.clip(peaks, -1, 1), 3).tolist()}


def _gain(db):
    return 10.0 ** (db / 20.0)


def fades(count, fade_in, fade_out):
    """Linear ramps, identical to the gain automation the editor plays back."""
    envelope = np.ones(count, np.float32)
    length = min(count, round(fade_in * SAMPLE_RATE))
    if length:
        envelope[:length] *= np.arange(length, dtype=np.float32) / length
    length = min(count, round(fade_out * SAMPLE_RATE))
    if length:
        envelope[count - length:] *= np.arange(length, 0, -1, dtype=np.float32) / length
    return envelope


def mix_music(tracks, total_frames, fps):
    """Sum every audible music track at its project position. tracks: [(settings, path)]"""
    total = frame_sample(total_frames, fps)
    mix = np.zeros((2, total), np.float32)
    for track, path in tracks:
        start = frame_sample(track["start_frame"], fps)
        if track["mute"] or start >= total:
            continue
        source = decode_audio(path, track["trim_in"], track["trim_out"])
        if not source.shape[1]:
            raise ValueError(f"Music file {os.path.basename(path)} has no audio inside its trim range.")
        room = total - start
        length = room if track["loop"] else min(room, source.shape[1])
        if length > source.shape[1]:
            source = np.tile(source, (1, math.ceil(length / source.shape[1])))
        # The fade out belongs to the end of the music region, or to the end of the film when that comes first.
        mix[:, start:start + length] += source[:, :length] * fades(length, track["fade_in"], track["fade_out"]) * _gain(track["gain_db"])
    return mix


def mix_generated(spans, total_frames, fps, gain_db):
    """Place each shot's own soundtrack. Overlapping shots crossfade; cuts get a 5 ms declick. spans: [(start, end, path)]"""
    mix = np.zeros((2, frame_sample(total_frames, fps)), np.float32)
    for index, (start, end, path) in enumerate(spans):
        if not path:
            continue
        first, last = frame_sample(start, fps), frame_sample(end, fps)
        source = decode_audio(path)[:, :last - first]
        before = frame_sample(spans[index - 1][1], fps) - first if index else 0
        after = last - frame_sample(spans[index + 1][0], fps) if index + 1 < len(spans) else 0
        envelope = fades(source.shape[1], max(before / SAMPLE_RATE, 0.005), max(after / SAMPLE_RATE, 0.005))
        mix[:, first:first + source.shape[1]] += source * envelope * _gain(gain_db)
    return mix
