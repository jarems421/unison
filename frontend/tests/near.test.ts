/** Location hints (src/live/near.ts) on a made-up line of stops about 1.1 km apart. */
import assert from "node:assert/strict";
import { test } from "node:test";
import type { Action, Part, Places } from "../src/live/api.ts";
import { near } from "../src/live/near.ts";

const places = Object.fromEntries([0, 1, 2, 3].map(n => [`S${n}`, { name: `Stop ${n}`, lat: 51.5 + n / 100, lon: -0.1 }])) as unknown as Places;
const rides = [{ vehicle: "V", calls: [0, 1, 2, 3].map(n => ({ seq: n, stop: `S${n}` })) }] as unknown as Part["rides"];
const off = { action: "get_off", vehicle: "V", at: "S3" } as Action;
const at = (lat: number, accuracy = 30) => near(off, rides, places, { lat, lon: -0.1, accuracy });

test("counts stops only at a stop", () => {
  assert.equal(at(51.5), "You’re near Stop 0: 3 stops to Stop 3.");
  assert.equal(at(51.52), "You’re near Stop 2: 1 stop to Stop 3.");
  assert.equal(at(51.515), "Stop 3 is about 1.7 km away in a straight line.");
  assert.equal(at(51.5299), "You’re close to Stop 3.");
});
test("a vague reading claims nothing", () => assert.match(at(51.53, 900)!, /can’t place you/));
test("walking and boarding", () => {
  const fix = { lat: 51.504, lon: -0.1, accuracy: 20 };
  assert.equal(near({ action: "walk_to_stop", to: "S0" }, rides, places, fix), "Stop 0 is about 450 m away in a straight line.");
  assert.equal(near({ action: "board", at: "S0" }, rides, places, { ...fix, lat: 51.5005 }), "You’re at or near Stop 0.");
  assert.equal(near({ action: "arrive" }, rides, places, fix), null);
});
