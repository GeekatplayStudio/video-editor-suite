// Run with: node --test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import * as core from "../js/timeline_editor_core.js";

const fixture = JSON.parse(readFileSync(new URL("./fixtures/timing.json", import.meta.url)));

function document(shots, transitions = [], timing = "preserve") {
    const project = core.newProject();
    project.shots = shots.map(([id, frames, enabled = true]) => ({ ...core.newShot(1, frames), id, name: id, enabled }));
    project.transitions = transitions.map(([from_shot, to_shot, treatment, frames], index) => ({ id: `t${index}`, from_shot, to_shot, treatment, frames, prompt: "", seed: null }));
    project.options.transition_timing = timing;
    return project;
}
const lengths = (project) => project.shots.map((shot) => shot.editorial_frames);
const order = (project) => project.shots.map((shot) => shot.id).join("");

for (const item of fixture.timelines) {
    test(`timeline: ${item.name}`, () => {
        const timeline = core.compileTimeline(document(item.shots, item.transitions, item.timing));
        assert.deepEqual(timeline.shots.map(({ start, end }) => [start, end]), item.spans);
        assert.deepEqual(timeline.transitions.map(({ start, end, cut }) => [start, end, cut]), item.windows ?? []);
        assert.equal(timeline.total_frames, item.total);
        assert.deepEqual(timeline.issues.map((issue) => issue.code), item.issues ?? []);
    });
}

test("tags and modes match the backend", () => {
    for (const item of fixture.tags) assert.deepEqual(core.promptTags(item.text), item.tags);
    for (const item of fixture.modes) assert.equal(core.resolveMode({ mode: "auto", references: item.roles.map((role) => ({ role })) }), item.mode);
});

test("ripple, roll and reorder keep shot identity", () => {
    const project = document([["a", 48], ["b", 48], ["c", 48]]);
    project.shots[1].prompt_original = "keep me";
    core.setDuration(project, "b", 60);
    assert.equal(core.compileTimeline(project).shots[2].start, 108);
    core.setDuration(project, "b", 48);
    assert.equal(core.rollCut(project, "a", 12), 12);
    assert.deepEqual(lengths(project), [60, 36, 48]);
    assert.equal(core.compileTimeline(project).shots[2].start, 96);
    assert.equal(core.rollCut(project, "a", 500), 35);
    assert.deepEqual(lengths(project), [95, 1, 48]);
    assert.equal(core.rollCut(project, "c", 5), 0);
    core.moveShot(project, "c", "a");
    assert.equal(order(project), "cab");
    core.moveShot(project, "c", null);
    assert.equal(order(project), "abc");
    assert.equal(project.shots[1].prompt_original, "keep me");
    core.setDuration(project, "a", -5);
    assert.equal(project.shots[0].editorial_frames, 1);
});

test("a roll skips disabled shots", () => {
    const project = document([["a", 10], ["x", 10, false], ["b", 10]]);
    core.rollCut(project, "a", 3);
    assert.deepEqual(lengths(project), [13, 10, 7]);
});

test("mentions follow their image through reorder, removal and @image10", () => {
    const references = core.renumber(Array.from({ length: 10 }, (_, index) => ({ binding_id: `r${index + 1}`, asset_id: `a${index + 1}`, role: "reference" })));
    const shot = { ...core.newShot(1), references, prompt_original: "@image1 hugs @image2 near @image10, literally \\@image1", prompt_enhanced: "@image2 and @image1" };
    const [first, second, ...rest] = references, label = (reference) => `${reference.asset_id}(x).png`;
    const swapped = core.changeReferences(shot, [second, first, ...rest], label);
    assert.equal(swapped.shot.prompt_original, "@image2 hugs @image1 near @image10, literally \\@image1");
    assert.equal(swapped.shot.prompt_enhanced, "@image1 and @image2");
    const removed = core.changeReferences(shot, [second, ...rest], label);
    assert.equal(removed.shot.prompt_original, "@removed(a1x.png) hugs @image1 near @image9, literally \\@image1");
    assert.ok(core.hasRemovedTag(removed.shot.prompt_original));
    assert.equal(shot.prompt_original.startsWith("@image1 hugs"), true);
});

test("tag under the caret", () => {
    assert.deepEqual(core.tagAtCaret("see @im", 7), { start: 4, end: 7, number: null, query: "im" });
    assert.equal(core.tagAtCaret("see @image12 now", 9).number, 12);
    assert.equal(core.tagAtCaret("me@im", 5), null);
});

test("snapping picks the nearest target in reach", () => {
    assert.equal(core.snapFrame(47.4, [40, 48, 50], 2), 48);
    assert.equal(core.snapFrame(44.4, [40, 48], 2), 44);
    assert.equal(core.snapFrame(-3, [], 0), 0);
});

test("music regions", () => {
    const track = { start_frame: 24, trim_in: 1, trim_out: null, gain_db: 0, fade_in: 1, fade_out: 1, loop: false };
    assert.deepEqual(core.musicRegion(track, 4, 24, 240), { start: 1, length: 3, source: 3, offset: 1 });
    assert.equal(core.musicRegion({ ...track, loop: true }, 4, 24, 240).length, 9);
    assert.equal(core.musicRegion(track, 4, 24, 48).length, 1);
    assert.equal(core.musicRegion(track, 4, 24, 24), null);
    const region = core.musicRegion(track, 4, 24, 240);
    assert.equal(core.envelopeAt(track, region, 0.5), 0.5);
    assert.equal(core.envelopeAt(track, region, 1.5), 1);
    assert.equal(core.envelopeAt(track, region, 2.75), 0.25);
});

test("undo and redo", () => {
    const history = new core.History(2);
    for (const state of ["a", "b", "c"]) history.push(state);
    assert.equal(history.undo("d"), "c");
    assert.equal(history.undo("c"), "b");
    assert.equal(history.undo("b"), null);
    assert.equal(history.redo("b"), "c");
    history.push("x");
    assert.equal(history.redo("y"), null);
});

test("opening documents", () => {
    assert.equal(core.openProject("").shots.length, 1);
    assert.equal(core.openProject('{"project_id":"p","shots":[]}').shots.length, 0);
    assert.throws(() => core.openProject('{"schema_version":9}'), /schema version 9/);
    assert.throws(() => core.openProject("{"));
    const fractional = core.openProject('{"shots":[{"id":"a","editorial_frames":47.9}],"transitions":[{"id":"t","from_shot":"a","to_shot":"b","frames":8.6}],"music_tracks":[{"id":"m","asset_id":"x","start_frame":2.5}],"markers":[3.7,3.2,1]}');
    assert.equal(fractional.shots[0].editorial_frames, 47);
    assert.equal(fractional.transitions[0].frames, 8);
    assert.equal(fractional.music_tracks[0].start_frame, 2);
    assert.deepEqual(fractional.markers, [1, 3]);
});
