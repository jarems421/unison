"""Engineering 4.5 P1: the independent raw-event oracle on hand-checked fixtures.

These tests check the oracle itself, from the written definitions, with no planner involved:
expected outcomes below were derived by hand from the fixture timetables. Planner agreement is
tested where each finding is fixed (P2, P3 and later), using `scenario_adapter.compare`.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import time
import unittest

import oracle_events as oracle
from oracle_fixtures import FIXTURES, fx

ROOT = Path(__file__).resolve().parents[1]


def pools():
    spec = importlib.util.spec_from_file_location("e17_pools", ROOT / "experiments/17_engineering_4_5/pools.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


class OracleDefinitionTests(unittest.TestCase):
    def test_oracle_imports_no_planner_code(self) -> None:
        src = (ROOT / "tests/oracle_events.py").read_text(encoding="utf-8")
        self.assertNotIn("unison", src.split('"""', 2)[2])

    def test_staggered_join_shares_from_the_later_boarding(self) -> None:
        o = oracle.solve(FIXTURES["stagger"])
        # 0 rides O->D 100-900; 1 boards at X (200, ready 199) to Y (600): 400 s shared each
        self.assertEqual(o.front, {(900, 600, -800)})

    def test_third_rider_joining_keeps_the_pair_continuous(self) -> None:
        o = oracle.solve(FIXTURES["join"])
        (j,) = o.admissible
        self.assertEqual(j.accompanied, 2 * 200 + 3 * 200)  # O-X by two, X-D by three
        self.assertEqual(j.continuous[("0", "1")], 400)  # the pair rides O-X-D without interruption
        self.assertEqual(j.continuous[("0", "2")], 200)

    def test_change_of_vehicle_interrupts_continuity_but_a_link_does_not(self) -> None:
        linked = oracle.solve(FIXTURES["linked"])
        changed = oracle.solve(fx({"t": ("OXD", 100, 500, 900)}, ["OD", "OD"]))
        self.assertEqual(max(j.continuous[("0", "1")] for j in changed.admissible), 800)
        both = fx({"t": ("OX", 100, 500), "u": ("XD", 510, 900)}, ["OD", "OD"], links={("t", 1): [("u", 0)]})
        self.assertEqual(max(j.continuous[("0", "1")] for j in oracle.solve(both).admissible), 400 + 390)  # no dwell
        self.assertEqual(max(j.continuous[("0", "1")] for j in linked.admissible), 400)  # 1 leaves at X
        reboard = fx({"t": ("OX", 100, 500), "u": ("XD", 510, 900)}, ["OD", "OD"], "X")
        self.assertEqual(max(j.continuous[("0", "1")] for j in oracle.solve(reboard).admissible), 400)

    def test_through_rider_stays_aboard_without_pickup_rights_at_the_link(self) -> None:
        o = oracle.solve(FIXTURES["through"])
        (j,) = o.admissible
        word0 = j.paths[0].word
        self.assertIn(("link", "t", 1, "u", 0), word0)
        self.assertNotIn(("alight", "t", 1), word0)

    def test_equal_clock_order_is_irrelevant(self) -> None:
        # F1: zero-second rides O-X and X-Y at the same clock, in either trip-name order
        for name in ("zero z", "zero a"):
            self.assertEqual(oracle.solve(FIXTURES[name]).front, {(600, 600, -1000)}, name)
        for name in ("proof z", "proof a"):
            o = oracle.solve(FIXTURES[name])
            self.assertEqual(len(o.admissible), 1, name)  # the lock can be met: no impossibility
            self.assertEqual(o.earliest["0"], 600, name)

    def test_zero_time_cycle_terminates_and_earns_nothing(self) -> None:
        raw = fx({"a": ("XY", 100, 100), "b": ("YX", 100, 100), "c": ("XD", 100, 400)}, ["XD", "XD"], "XY")
        o = oracle.solve(raw)
        self.assertTrue(o.complete)
        for j in o.admissible:
            self.assertEqual(len(set(j.paths[0].moves)), len(j.paths[0].moves))
        self.assertEqual(min(v[-1] for v in o.vectors), -600)  # only the 300 s ride shares time

    def test_weak_final_ride_is_not_delivery(self) -> None:
        raw = FIXTURES["escort"]
        weak = {**raw, "locks": [{**raw["locks"][0], "kind": "final_ride"}]}
        handoff = {**raw, "locks": [{**raw["locks"][0], "kind": "station_handoff"}]}
        self.assertEqual(len(oracle.solve(weak).admissible), 1)
        self.assertEqual(len(oracle.solve(handoff).admissible), 0)  # 0 never leaves the train with 1
        self.assertEqual(len(oracle.solve(raw).admissible), 0)

    def test_delivery_with_a_return_leg(self) -> None:
        # 1 lives 120 s from X. 0 alights with 1, walks there and back (240 s), then rides on.
        raw = fx({"t": ("OXD", 100, 300, 500), "u": ("XD", 700, 900)}, ["OD", ("O", "X", 0, None, 120)],
                 locks=(((0, 1), 120, 1),))
        o = oracle.solve(raw)
        self.assertEqual(len(o.admissible), 1)
        word = o.admissible[0].paths[0].word
        self.assertIn(("deliver", "X", 240, "X"), word)  # the action names the door it serves
        self.assertEqual(o.admissible[0].arrivals, (900, 420))
        # a station handoff leaves 0 on the platform: boarding u there needs a listed change at X
        handoff = {**raw, "locks": [{**raw["locks"][0], "kind": "station_handoff"}]}
        self.assertEqual(oracle.solve(handoff).admissible, [])
        handoff["changes"] = [["X", "X", 0, 0]]
        self.assertEqual({j.arrivals for j in oracle.solve(handoff).admissible}, {(900, 420)})

    def test_cascade_without_planner_helpers(self) -> None:
        o = oracle.solve(FIXTURES["cascade"])
        # all four ride t from O; 0 leaves at A for u; 1 leaves at B; 2 and 3 ride on to C
        self.assertEqual(o.front, {(820, 700, 1100, 1100, -(4 * 350 + 3 * 350 + 2 * 400))})

    def test_onboard_clock_outside_its_movement_is_unsupported(self) -> None:
        self.assertIn("outside the movement", oracle.solve(FIXTURES["future"]).unsupported)
        ok = fx({"t": ("OXD", 100, 300, 500)}, [("O", "D", 300, ("t", 1), 0), ("X", "D", 300, None, 0)])
        self.assertEqual(oracle.solve(ok).front, {(500, 500, -400)})
        scn = oracle.Scenario(ok)
        for ready, problem in ((300, ""), (500, ""), (299, "outside"), (501, "outside")):
            # aboard from arrival at the previous call (300, including its dwell) to arrival at the next
            got = scn.onboard_problem({**scn.people[0], "ready": ready})
            self.assertEqual(bool(got), bool(problem), ready)

    def test_history_policy_and_its_exemption(self) -> None:
        o = oracle.solve(FIXTURES["loop"])
        self.assertEqual(o.eliminated["history"], 5)  # riding O-X-O to D returns to O
        # when every earliest path doubles back, doubling back is allowed for that person
        raw = fx({"t": ("OXOD", 100, 300, 500, 700)}, ["OD", "OD"])
        self.assertEqual(len(oracle.solve(raw).admissible), 1)

    def test_pick_up_and_set_down_rights(self) -> None:
        raw = fx({"t": ("OXD", 100, 300, 500)}, ["OX", "XD"], no_drop={("t", 1)})
        self.assertIn("unreachable", oracle.solve(raw).unsupported)
        raw = fx({"t": ("OXD", 100, 300, 500)}, ["OD", "XD"], no_pick={("t", 1)})
        self.assertIn("1: unreachable", oracle.solve(raw).unsupported)

    def test_change_minimum_and_walk(self) -> None:
        # alight X at 300; change X->Y min 60 walk 120: board at Y from 420, not 360
        raw = fx({"t": ("OX", 100, 300), "u": ("YD", 400, 800), "v": ("YD", 420, 900)}, ["OD"],
                 changes=[("X", "Y", 60, 120)])
        raw["people"].append({**raw["people"][0], "id": "1"})
        o = oracle.solve(raw)
        self.assertEqual(o.earliest["0"], 900)

    def test_aborted_enumeration_is_unscored(self) -> None:
        o = oracle.solve(FIXTURES["diversity 24"], product_cap=100)
        self.assertFalse(o.complete)
        self.assertEqual(o.front, set())


class OracleCorpusTests(unittest.TestCase):
    def test_registered_pools_are_reproducible(self) -> None:
        mod = pools()
        for pool, entry in __import__("json").loads(
                (ROOT / "experiments/17_engineering_4_5/pools.json").read_text(encoding="utf-8"))["synthetic"].items():
            self.assertEqual(mod.digest(mod.scenarios(pool)), entry["sha256"], pool)

    def test_regression_corpus_is_enumerable_within_caps(self) -> None:
        mod = pools()
        t0 = time.perf_counter()
        done = aborted = 0
        for raw in mod.scenarios("regression")[:40]:
            o = oracle.solve(raw)
            if o.complete:
                done += 1
            else:
                aborted += 1
        self.assertGreaterEqual(done, 30)
        self.assertLess(time.perf_counter() - t0, 60)


class ShrinkerTests(unittest.TestCase):
    def test_shrinker_keeps_the_failure_and_removes_the_rest(self) -> None:
        from scenario_adapter import shrink  # noqa: PLC0415

        raw = FIXTURES["proof z"]
        noisy = {**raw, "trips": {**raw["trips"], "x1": [["O", 50, 50, 1, 0], ["Y", 900, 900, 0, 1]],
                                  "x2": [["D", 0, 0, 1, 0], ["O", 30, 30, 0, 1]]}}

        def failing(r):  # a stand-in mismatch: a feasible lock that needs the zero-second rides
            o = oracle.solve(r)
            return o.complete and len(o.admissible) >= 1 and o.earliest.get("0") == 600

        small = shrink(noisy, failing)
        self.assertTrue(failing(small))
        self.assertNotIn("x1", small["trips"])
        self.assertNotIn("x2", small["trips"])
        self.assertLessEqual(len(small["trips"]), len(raw["trips"]))


if __name__ == "__main__":
    unittest.main()
