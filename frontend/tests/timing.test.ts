/** Timing a change between two taps (src/live/timing.ts). */
import assert from "node:assert/strict";
import { test } from "node:test";
import type { Action } from "../src/live/api.ts";
import { isChange, setTiming, tapped, timingOn } from "../src/live/timing.ts";

const shelf = () => { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), removeItem: (k: string) => void m.delete(k) }; };
Object.assign(globalThis, { localStorage: shelf(), sessionStorage: shelf() });
Object.assign(globalThis, { window: globalThis });
const steps = ["walk_to_stop", "board", "get_off", "change", "board", "get_off", "arrive"].map(action => ({ action })) as Action[];

test("only a change straight after getting off is timed", () =>
  assert.deepEqual(steps.map((_, i) => isChange(steps, i)), [false, false, false, true, false, false, false]));
test("from getting off to the next platform, in this plan only", () => {
  assert.equal(tapped(steps, "p", 2, 1000), null);
  assert.equal(tapped(steps, "p", 3, 95_400), 94);
  assert.equal(tapped(steps, "p", 3, 99_000), null); // already used
  tapped(steps, "p", 2, 1000);
  assert.equal(tapped(steps, "q", 3, 50_000), null); // another plan
});
test("off until asked for", () => {
  assert.equal(timingOn(), false);
  setTiming(true); assert.equal(timingOn(), true);
  setTiming(false); assert.equal(timingOn(), false);
});
