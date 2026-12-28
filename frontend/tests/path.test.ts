import assert from "node:assert/strict";
import { test } from "node:test";
import { decode } from "../src/live/path.ts";

// The same text is checked against the server's encoder in tests/test_track_shapes.py.
test("reads the paths the server writes", () =>
  assert.deepEqual(decode("_p~iF~ps|U_ulLnnqC_mqNvxq`@"), [[38.5, -120.2], [40.7, -120.95], [43.252, -126.453]]));
