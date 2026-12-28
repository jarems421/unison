/** Who is with whom (src/live/company.ts), on a small made-up journey. Run: npm test */
import assert from "node:assert/strict";
import { test } from "node:test";
import type { Action, Part, Ride } from "../src/live/api.ts";
import { company, groups, laneOrder, moments, strands } from "../src/live/company.ts";

const T = 70000;
/** One ride: stops are "S0", "S1"... on `vehicle`, two minutes apart. `mates` ride [who, from, to] of it. */
function ride(vehicle: string, start: number, from: number, to: number, mates: [string[], number, number][] = [], stop = (n: number) => `${vehicle}${n}`): Ride {
  const calls = Array.from({ length: to - from + 1 }, (_, i) => ({ seq: from + i, stop: stop(from + i), arrive_sec: start + i * 120, depart_sec: start + i * 120 }));
  return { vehicle, line: vehicle, mode: "underground", from: calls[0].stop, to: calls[calls.length - 1].stop, from_seq: from, to_seq: to,
    depart_sec: start, arrive_sec: start + (to - from) * 120, stay_seated: false, calls,
    with: mates.map(([who, a, b]) => ({ who, from_seq: a, to_seq: b, moving_sec: (b - a) * 120 })) };
}
const part = (...rides: Ride[]) => ({ rides, actions: [] }) as unknown as Part;
const told = (p: Part, ...actions: Partial<Action>[]) => ({ ...p, actions }) as unknown as Part;

// Ana, Ben and Cal ride V. Cal gets off at 2. Ana and Ben get off at 4: Ana takes W, Ben takes X.
const plan = {
  A: part(ride("V", T, 0, 4, [[["B", "C"], 0, 2], [["B"], 2, 4]]), ride("W", T + 900, 0, 2)),
  B: part(ride("V", T, 0, 4, [[["A", "C"], 0, 2], [["A"], 2, 4]]), ride("X", T + 1000, 0, 1)),
  C: part(ride("V", T, 0, 2, [[["A", "B"], 0, 2]])),
};

test("the organiser's story: set off, split, part, arrive", () => {
  const all = strands("A", plan.A, plan), story = moments(all);
  assert.deepEqual(story.map(m => [m.kind, m.movers.join(""), m.others.join("")]),
    [["start", "ABC", ""], ["split", "C", "AB"], ["part", "AB", ""], ["arrive", "B", ""], ["arrive", "A", ""]]);
  assert.deepEqual(story[2].sides!.map(s => [s.ids, s.next?.line]), [[["A"], "W"], [["B"], "X"]]);
  assert.deepEqual(groups(all, story).map(g => g.map(x => x.ids.join("")).sort()), [["ABC"], ["AB"], ["A", "B"], ["A"]]);
});

test("a friend sees the others only while they share", () => {
  const all = strands("C", told(plan.C, { action: "get_off", vehicle: "V", at: "V2", staying_aboard: ["A", "B"] }));
  assert.deepEqual(all.map(s => [s.id, s.partial]), [["C", false], ["A", true], ["B", true]]);
  assert.ok(all.every(s => s.rides.every(r => r.vehicle === "V" && r.to_seq <= 2)));
  // Ana and Ben stay on: they must not be said to get off with Cal.
  assert.deepEqual(moments(all).map(m => [m.kind, m.movers.join(""), m.others.join("")]), [["start", "CAB", ""], ["split", "C", "AB"]]);
  // Ana's own link: one unbroken strand for Ben across the stop where Cal leaves.
  const ben = strands("A", plan.A).find(s => s.id === "B")!;
  assert.deepEqual(ben.rides.map(r => [r.from_seq, r.to_seq, r.calls.length]), [[0, 4, 5]]);
});

test("boarding a friend's train is meeting them, not setting off with them", () => {
  const mine = told(part(ride("V", T, 2, 4, [[["A"], 2, 4]])), { action: "board", vehicle: "V", at: "V2", joining: ["A"] }, { action: "get_off", vehicle: "V", at: "V4", with: ["A"] });
  assert.deepEqual(moments(strands("D", mine)).map(m => [m.kind, m.movers.join(""), m.others.join("")]), [["join", "D", "A"], ["arrive", "DA", ""]]);
});

test("getting off together and meeting again on another train is not one change", () => {
  const mine = told(part(ride("V", T, 0, 2, [[["A"], 0, 2]]), ride("W", T + 900, 5, 7, [[["A"], 5, 7]])),
    { action: "get_off", vehicle: "V", at: "V2", with: ["A"] }, { action: "board", vehicle: "W", at: "W5", joining: ["A"] });
  assert.deepEqual(moments(strands("D", mine)).map(m => [m.kind, m.movers.join(""), m.others.join("")]),
    [["start", "DA", ""], ["part", "DA", ""], ["join", "D", "A"], ["arrive", "DA", ""]]);
});

test("who you meet or leave", () => {
  const story = moments(strands("A", plan.A, plan));
  assert.deepEqual(story.map(m => company(m, "A").join("")), ["", "C", "B", "", ""]);
  assert.deepEqual(story.map(m => company(m, "C").join("")), ["", "AB", "", "", ""]);
});

test("changing together is one step, and meeting on board is a join", () => {
  const two = {
    A: part(ride("V", T, 0, 2, [[["B"], 0, 2]]), ride("W", T + 600, 3, 6, [[["B"], 3, 6], [["C"], 4, 6]])),
    B: part(ride("V", T, 0, 2, [[["A"], 0, 2]]), ride("W", T + 600, 3, 6, [[["A"], 3, 6], [["C"], 4, 6]])),
    C: part(ride("W", T + 720, 4, 6, [[["A", "B"], 4, 6]])),
  };
  const story = moments(strands("A", two.A, two));
  assert.deepEqual(story.map(m => [m.kind, m.movers.join(""), m.others.join("")]),
    [["start", "AB", ""], ["change", "AB", ""], ["join", "C", "AB"], ["arrive", "ABC", ""]]);
  assert.equal(story[1].next?.line, "W");
});

test("people who ride together stand side by side", () => {
  const order = laneOrder(strands("A", plan.A, plan), "A");
  assert.deepEqual(order, ["A", "B", "C"]);
});
