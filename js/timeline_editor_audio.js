// Music playback for the timeline: one audio clock drives every track and the playhead.

import { envelopeAt, musicRegion } from "./timeline_editor_core.js";

const SAMPLE_RATE = 48000;  // the rate the film is mixed at
const GRAIN = 0.07;
const GRAIN_FADE = 0.01;
const GRAIN_INTERVAL = 50;  // at most 20 starts per second

export class Transport {
    // sources(asset) returns the URLs to try, in order.
    constructor(sources, onError) {
        this.sources = sources;
        this.onError = onError;
        this.context = null;
        this.buffers = new Map();
        this.voices = [];
        this.grains = [];
        this.session = 0;
        this.playing = false;
        this.frame = 0;
    }

    // Must run inside a click or key press, or the browser keeps the context suspended.
    async activate() {
        this.context ??= new AudioContext({ sampleRate: SAMPLE_RATE });
        if (this.context.state === "suspended") await this.context.resume();
    }

    get active() {
        return this.context?.state === "running";
    }

    key(asset) {
        return `${asset.file.type}/${asset.file.subfolder}/${asset.file.name}`;
    }

    load(asset) {
        const key = this.key(asset);
        if (!this.buffers.has(key)) {
            const entry = { buffer: null };
            entry.ready = this.decode(asset).then(
                (buffer) => { entry.buffer = buffer; },
                (error) => {
                    this.buffers.delete(key);
                    if (this.context) this.onError(`${asset.label}: ${error.message}`);
                },
            );
            this.buffers.set(key, entry);
        }
        return this.buffers.get(key).ready;
    }

    async decode(asset) {
        let failure;
        for (const url of this.sources(asset)) {
            const response = await fetch(url);
            if (!response.ok) {
                failure = (await response.json().catch(() => null))?.error ?? `the file could not be loaded (${response.status})`;
                continue;
            }
            try {
                return await this.context.decodeAudioData(await response.arrayBuffer());
            } catch {
                failure = "the browser cannot decode this audio";
            }
        }
        throw new Error(failure);
    }

    tracks() {
        const { project, totalFrames, fps } = this.score;
        const entries = [];
        for (const track of project.music_tracks) {
            const asset = project.assets.find((item) => item.asset_id === track.asset_id);
            const buffer = this.buffers.get(this.key(asset))?.buffer;
            const region = buffer && !track.mute && musicRegion(track, buffer.duration, fps, totalFrames);
            if (region) entries.push({ track, buffer, region });
        }
        return entries;
    }

    async prepare(score) {
        this.score = score;
        const used = new Set(score.project.music_tracks.filter((track) => !track.mute).map((track) => track.asset_id));
        await Promise.all(score.project.assets.filter((asset) => used.has(asset.asset_id)).map((asset) => this.load(asset)));
    }

    // Everything is decoded before the clock starts, so a slow file cannot shift one track against another.
    async play(score, frame) {
        this.stop();
        const session = ++this.session;
        this.playing = true;
        this.frame = frame;
        this.startTime = null;
        await this.activate();
        await this.prepare(score);
        if (session !== this.session) return false;
        this.startFrame = frame;
        this.startTime = this.context.currentTime + 0.05;
        for (const entry of this.tracks()) this.schedule(entry, frame / score.fps);
        return true;
    }

    schedule({ track, buffer, region }, from) {
        const position = Math.max(0, from - region.start);
        const remaining = region.length - position;
        if (remaining <= 0) return;
        const begin = this.startTime + Math.max(0, region.start - from);
        const node = this.context.createBufferSource();
        node.buffer = buffer;
        if (track.loop) {
            node.loop = true;
            node.loopStart = region.offset;
            node.loopEnd = region.offset + region.source;
        }
        // Two gains in series multiply, as the export does when fades overlap.
        const rise = this.context.createGain(), fall = this.context.createGain(), level = this.context.createGain();
        level.gain.value = 10 ** (track.gain_db / 20);
        const fadeIn = Math.min(track.fade_in, region.length), fadeOut = Math.min(track.fade_out, region.length);
        if (fadeIn > position) {
            rise.gain.setValueAtTime(position / fadeIn, begin);
            rise.gain.linearRampToValueAtTime(1, begin + fadeIn - position);
        }
        if (fadeOut > 0) {
            const fadeStart = region.length - fadeOut;
            fall.gain.setValueAtTime(position > fadeStart ? remaining / fadeOut : 1, Math.max(begin, begin + fadeStart - position));
            fall.gain.linearRampToValueAtTime(0, begin + remaining);
        }
        node.connect(rise).connect(fall).connect(level).connect(this.context.destination);
        node.start(begin, region.offset + (position % region.source));
        node.stop(begin + remaining);
        this.voices.push(node);
    }

    // The playhead as heard, or null while files are still being decoded.
    position() {
        if (!this.playing || this.startTime === null) return null;
        return this.startFrame + Math.max(0, this.context.currentTime - this.startTime) * this.score.fps;
    }

    stop() {
        this.session++;
        this.playing = false;
        for (const node of this.voices) node.stop();
        this.voices = [];
        this.silenceGrains();
    }

    silenceGrains() {
        clearTimeout(this.pendingGrain);
        for (const { node, gain } of this.grains) {
            gain.gain.cancelScheduledValues(0);
            gain.gain.setTargetAtTime(0, this.context.currentTime, 0.003);
            node.stop(this.context.currentTime + 0.015);
        }
        this.grains = [];
    }

    // Play a short piece of the mix at a frame. Fast drags keep only the latest position.
    async scrub(score, frame) {
        this.wanted = frame;
        await this.activate();
        await this.prepare(score);
        if (this.wanted !== frame) return;
        clearTimeout(this.pendingGrain);
        const wait = GRAIN_INTERVAL - (performance.now() - (this.lastGrain ?? 0));
        if (wait > 0) this.pendingGrain = setTimeout(() => this.grain(frame), wait);
        else this.grain(frame);
    }

    grain(frame) {
        if (this.playing || !this.context) return;
        this.silenceGrains();
        this.lastGrain = performance.now();
        const now = this.context.currentTime, time = frame / this.score.fps;
        for (const { track, buffer, region } of this.tracks()) {
            const position = time - region.start;
            if (position < 0 || position >= region.length) continue;
            const node = this.context.createBufferSource(), gain = this.context.createGain();
            const level = envelopeAt(track, region, position);
            node.buffer = buffer;
            gain.gain.setValueAtTime(0, now);
            gain.gain.linearRampToValueAtTime(level, now + GRAIN_FADE);
            gain.gain.setValueAtTime(level, now + GRAIN - GRAIN_FADE);
            gain.gain.linearRampToValueAtTime(0, now + GRAIN);
            node.connect(gain).connect(this.context.destination);
            node.start(now, region.offset + (position % region.source), GRAIN);
            this.grains.push({ node, gain });
        }
    }

    dispose() {
        this.stop();
        this.context?.close();
        this.context = null;
        this.buffers.clear();
    }
}
