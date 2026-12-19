"""Engineering 4.5 P2: safe reachability, onboard states, timetable windows and split history.

F1 (review 08): connections at one clock were ordered by opaque trip ID, so a zero-second ride
could be scanned before the ride that makes it reachable, giving a false unreachable verdict or a
false proof of conflict depending on names. F10: an onboard state named a movement the vehicle
had not reached, and the split tree banned a member's split point for every history after one
history doubled back. Each case is checked against the independent oracle (tests/oracle_events.py).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import random
import unittest

import oracle_events as oracle
from oracle_fixtures import FIXTURES, fx
from scenario_adapter import compare, to_production
from unison.models import OnboardState
from unison.routing.collective import plan_collective_journey
from unison.routing.exact import compact, origin_states, traveller_bounds, forward_earliest
from unison.routing.individual import CompiledTimetableIndex
from unison.routing.split_tree import SplitTreeSolver

ROOT = Path(__file__).resolve().parents[1]


def pools():
    spec = importlib.util.spec_from_file_location("e17_pools", ROOT / "experiments/17_engineering_4_5/pools.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def clean(rep: dict) -> list:
    return [k for k in ("invalid", "inadmissible", "false_proof", "false_unreachable") if rep[k]]


class EqualClockTests(unittest.TestCase):
    def test_reachability_does_not_depend_on_trip_names(self) -> None:
        for name in ("zero z", "zero a", "proof z", "proof a"):
            with self.subTest(name):
                rep = compare(FIXTURES[name])
                self.assertEqual(clean(rep), [])
                self.assertEqual(rep["missing"], [])
                self.assertEqual(rep["status"], "ok")

    def test_dependent_zero_second_rides_are_ordered_by_dependency(self) -> None:
        g, _, _ = to_production(FIXTURES["zero z"])
        index = CompiledTimetableIndex.build(g)
        order = [c.trip_id for c in index.connections_fwd]
        self.assertLess(order.index("z"), order.index("a"))  # z (O-X) makes a (X-Y) reachable
        self.assertEqual(index.equal_clock_cycles, ())

    def test_random_names_and_blocks_match_the_oracle(self) -> None:
        rng = random.Random(45)
        for case in range(60):
            stops = "ABCDEF"
            runs = {}
            for k in range(rng.randint(3, 7)):
                a, b = rng.sample(stops, 2)
                t = rng.choice((100, 100, 100, 200))
                runs[f"t{k}"] = (a + b, t, t + rng.choice((0, 0, 0, 50)))
            raw = fx(runs, [rng.choice(stops) + rng.choice(stops) for _ in range(2)], "ABCDEF")
            raw["people"] = [p for p in raw["people"] if p["origin"] != p["dest"]]
            if not raw["people"]:
                continue
            scn = oracle.Scenario(raw)
            earliest = {q["id"]: min((x.arrival for x in scn.paths(q["id"])), default=None) for q in scn.people}
            names = list(raw["trips"])
            for perm in range(3):
                shuffled = names[:]
                rng.shuffle(shuffled)
                renamed = {**raw, "trips": {f"n{shuffled.index(t)}": c for t, c in raw["trips"].items()}}
                g, travellers, _ = to_production(renamed)
                index = CompiledTimetableIndex.build(g)
                for req in travellers:
                    res = forward_earliest(index, req.traveller_id, origin_states(req.origins, req.ready_time_sec),
                                           {d.stop_id: d.walk_seconds for d in req.destinations}, req.ready_time_sec)
                    got = None if res.arrival_sec >= 10**9 else res.arrival_sec
                    self.assertEqual(got, earliest[req.traveller_id], (case, perm, req.traveller_id, raw["trips"]))

    def test_zero_time_cycle_never_supports_a_negative_verdict(self) -> None:
        # X->Y->Z->X all at 100 with zero changes: no single order is valid. Starting at Z, Y is
        # reachable only through the whole cycle. The planner must not claim impossibility.
        raw = fx({"a": ("XY", 100, 100), "b": ("YZ", 100, 100), "c": ("ZX", 100, 100), "d": ("YD", 100, 400),
                  "e": ("ZE", 300, 600)}, [("Z", "D", 0, None, 0), ("Z", "E", 0, None, 0)], "XYZ",
                 locks=(((0, 1), 300, None),))
        g, travellers, cons = to_production(raw)
        index = CompiledTimetableIndex.build(g)
        self.assertTrue(index.equal_clock_cycles)
        res = plan_collective_journey(index, travellers, cons)
        self.assertNotIn(res.status, ("constraint_conflict_proven", "unreachable_traveller"))
        self.assertFalse(res.coverage.get("proof_eligible", True))


class OnboardStateTests(unittest.TestCase):
    def plan(self, ready: int, next_call: int = 3, basis: str = "schedule"):
        raw = fx({"t": ("OXD", 100, 300, 500)}, ["XD", "XD"])
        g, travellers, _ = to_production(raw)
        a = travellers[0]
        from dataclasses import replace
        a = replace(a, origins=(), ready_time_sec=ready, onboard=OnboardState("t", next_call, basis))
        b = replace(travellers[1], ready_time_sec=ready)
        return plan_collective_journey(CompiledTimetableIndex.build(g), (a, b))

    def test_vehicle_that_has_not_reached_the_previous_call_is_rejected(self) -> None:
        res = self.plan(0)  # names X->D (call 3) at 0: the train reaches X only at 300
        self.assertEqual(res.status, "unsupported_request")
        self.assertIn("has not reached", res.conflicts[0])

    def test_movement_interval_endpoints(self) -> None:
        self.assertNotEqual(self.plan(300).status, "unsupported_request")  # at X, about to leave
        self.assertNotEqual(self.plan(500).status, "unsupported_request")  # arriving at D now
        self.assertEqual(self.plan(501).status, "unsupported_request")
        self.assertEqual(self.plan(299).status, "unsupported_request")

    def test_live_match_is_not_a_schedule_state(self) -> None:
        res = self.plan(300, basis="live")
        self.assertEqual(res.status, "unsupported_request")
        self.assertIn("live", res.conflicts[0])


class TimetableWindowTests(unittest.TestCase):
    def setUp(self) -> None:
        raw = fx({"t": ("OX", 64000, 64600), "u": ("XD", 86000, 86500)}, ["OD", "OD"], "X")
        self.g, self.travellers, _ = to_production(raw)
        self.g.time_window_sec = (61200, 86400)  # 17:00-24:00, as the London snapshot

    def test_request_before_the_window_is_rejected(self) -> None:
        from dataclasses import replace
        early = tuple(replace(t, ready_time_sec=50000) for t in self.travellers)
        res = plan_collective_journey(CompiledTimetableIndex.build(self.g), early)
        self.assertEqual(res.status, "unsupported_request")
        self.assertIn("window", res.conflicts[0])

    def test_no_unqualified_negative_verdict_past_the_window_end(self) -> None:
        from dataclasses import replace
        late = tuple(replace(t, ready_time_sec=86300) for t in self.travellers)  # 23:58, nothing runs
        res = plan_collective_journey(CompiledTimetableIndex.build(self.g), late)
        self.assertNotEqual(res.status, "unreachable_traveller")
        self.assertFalse(res.coverage["proof_eligible"])
        self.assertIn("window", " ".join(res.conflicts))


class LinkValidationTests(unittest.TestCase):
    def test_links_across_stations_or_back_in_time_are_not_applied(self) -> None:
        raw = fx({"t": ("OX", 100, 500), "u": ("YD", 510, 900), "v": ("XD", 400, 800)}, ["OD"],
                 links={("t", 1): [("u", 0), ("v", 0)]})
        g, travellers, _ = to_production(raw)
        index = CompiledTimetableIndex.build(g)
        ct = compact(index)
        self.assertEqual(ct.links, {})
        self.assertEqual(index.validation_exceptions.get("in_seat_link_other_station"), 1)
        self.assertEqual(index.validation_exceptions.get("in_seat_link_departs_before_arrival"), 1)
        self.assertEqual(plan_collective_journey(index, travellers).status, "unreachable_traveller")


class SweepFindingTests(unittest.TestCase):
    """Two defects found by the first oracle sweep of the `reach` pool (Engineering 4.5, P2)."""

    def test_zero_second_movement_at_the_ready_moment_is_ridden(self) -> None:
        # reach-7129, shrunk: both board t at E at 250; E-A takes no time. B (ready 250) was
        # told to board at A "to join", because that movement ended at their ready moment.
        raw = fx({"t": ("EAB", 250, 250, 490)}, [("E", "B", 230, None, 0), ("E", "B", 250, None, 90)])
        rep = compare(raw)
        self.assertEqual(rep["wrong_instructions"], [])
        self.assertEqual(clean(rep), [])

    def test_walking_away_from_the_origin_and_riding_back_is_doubling_back(self) -> None:
        # reach-7034, shrunk: from E, walking to A and riding back through E is not a way to start
        # when the direct train from E arrives as early.
        raw = fx({"a": ("AE", 300, 480), "b": ("EB", 560, 620)}, ["EB", "EB"], "E",
                 changes=[("E", "A", 120, 120)])
        rep = compare(raw)
        self.assertEqual(rep["inadmissible"], [])
        self.assertEqual(clean(rep), [])


class ViableSupersetTests(unittest.TestCase):
    def test_every_oracle_usable_movement_is_viable(self) -> None:
        """A conflict proof is sound only if the viable set contains every movement any journey
        within the allowance can use (checked against the oracle's complete path sets)."""
        mod = pools()
        checked = 0
        for raw in mod.scenarios("training")[:200]:
            o = oracle.solve({**raw, "locks": []})
            if not o.complete or o.unsupported:
                continue
            g, travellers, _ = to_production({**raw, "locks": []})
            index = CompiledTimetableIndex.build(g)
            ct = compact(index)
            pos_of = {(ct.trip_ids[ct.trip[p]], ct.call[p]): p for p in range(len(ct.dep))}
            from unison.routing.collective import _start_states, _viable_positions
            for req in travellers:
                starts, why = _start_states(index, req)
                self.assertIsNone(why)
                b = traveller_bounds(index, req.traveller_id, starts,
                                     {d.stop_id: d.walk_seconds for d in req.destinations}, req.ready_time_sec,
                                     req.max_detour_sec, 7200)
                viable = _viable_positions(index, req, b)
                for path in o.paths[req.traveller_id]:
                    for m in path.moves:
                        self.assertIn(pos_of[m], viable, (raw["id"], req.traveller_id, path.word))
                checked += 1
        self.assertGreater(checked, 100)


class SplitHistoryTests(unittest.TestCase):
    HISTORY = fx({"p1": ("OY", 0, 100), "q1": ("OZ", 0, 150), "s": ("YZX", 200, 300, 400),
                  "r": ("XYE", 500, 600, 700)}, ["OE", "OX"], "YZX", name="history")

    def test_a_ban_after_one_history_does_not_remove_another(self) -> None:
        # Both prefixes reach X on s; only the one through Y makes the earliest suffix revisit Y.
        rep = compare(self.HISTORY)
        self.assertEqual(clean(rep), [])
        self.assertIn((700, 400, -500), rep["found"])

    def test_projection_and_memo_do_not_change_the_frontier(self) -> None:
        mod = pools()
        compared = 0
        for raw in mod.scenarios("training")[:120]:
            ppl = [p for p in raw["people"] if not p.get("onboard")]
            if len(ppl) < 2:
                continue
            common = {**raw, "people": [{**p, "origin": ppl[0]["origin"], "ready": ppl[0]["ready"], "access": 0}
                                        for p in ppl[:3] if p["dest"] != ppl[0]["origin"]], "locks": []}
            if len(common["people"]) < 2:
                continue
            g, travellers, _ = to_production(common)
            index = CompiledTimetableIndex.build(g)
            try:
                results = []
                for project, memo in ((True, True), (False, True), (True, False)):
                    solver = SplitTreeSolver(index, travellers, project_history=project, use_memo=memo)
                    res = solver.solve()
                    results.append(sorted((tuple(p.journeys[t].arrival_sec for t in solver.ids),
                                           p.accompanied_person_moving_sec) for p in res.plans))
            except ValueError:
                continue
            self.assertEqual(results[0], results[1], raw["id"])
            self.assertEqual(results[0], results[2], raw["id"])
            compared += 1
        self.assertGreater(compared, 20)

    def test_plan_that_disagrees_with_its_search_is_not_published(self) -> None:
        raw = fx({"t": ("OXD", 100, 300, 500), "u": ("XE", 400, 700)}, ["OD", "OE"], "X")
        g, travellers, _ = to_production(raw)
        solver = SplitTreeSolver(CompiledTimetableIndex.build(g), travellers)
        real = solver._compute_leaf_suffix

        def late(member, kind, split_pos):  # an onward leg that arrives later than the search said
            j = real(member, kind, split_pos)
            from dataclasses import replace
            return None if j is None else replace(j, arrival_sec=j.arrival_sec + 60)

        solver._compute_leaf_suffix = late
        res = solver.solve()
        self.assertTrue(res.consistency_errors)
        for p in res.plans:
            self.assertTrue(all(p.journeys[t].arrival_sec in (500, 700) for t in p.journeys))

    def test_future_masks_satisfy_the_recurrence(self) -> None:
        mod = pools()
        for raw in mod.scenarios("training")[:40]:
            g, _, _ = to_production({**raw, "locks": []})
            index = CompiledTimetableIndex.build(g)
            ct = compact(index)
            from unison.routing.split_tree import _Future
            bits = [1 << i for i in range(len(ct.stop_ids))]
            fut = _Future(ct, set(range(len(ct.dep))), bits)
            self.assertEqual(fut.check_recurrence(ct, bits), [], raw["id"])


if __name__ == "__main__":
    unittest.main()
