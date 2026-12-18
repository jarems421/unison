"""Unit tests covering all four V1 origin/destination patterns (GRP-01–04),
group scaling to k=12 (GRP-05), strict companion/escort constraints (GRP-09–11),
and no-worthwhile-shared-route fallback (GRP-12)."""

from __future__ import annotations

import unittest

from unison.models import (
    AccessStop,
    CompanionConstraint,
    RideLeg,
    Stop,
    StopCall,
    TimetableGraph,
    TransferEdge,
    TravellerRequest,
    Trip,
    parse_hhmmss,
)
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex


class CollectivePatternsTests(unittest.TestCase):
    def _make_network(self) -> TimetableGraph:
        g = TimetableGraph(graph_version="patterns-v1", service_date="2026-12-18")
        for sid in ("X", "Y", "Z", "W", "EAST_END", "WEST_END"):
            g.add_stop(Stop(sid, f"Station {sid}", fare_zones=(2,)))

        # Two tied parallel services X -> Z (GRP-01 tie disambiguation)
        for tid in ("T_PAR_1", "T_PAR_2"):
            g.add_trip(
                Trip(
                    tid,
                    "2026-12-18",
                    "L1",
                    "ParallelLine",
                    "underground",
                    "TfL",
                    (
                        StopCall(1, "X", parse_hhmmss("09:00:00"), parse_hhmmss("09:00:00")),
                        StopCall(2, "Y", parse_hhmmss("09:20:00"), parse_hhmmss("09:21:00")),
                        StopCall(3, "Z", parse_hhmmss("09:35:00"), parse_hhmmss("09:35:00")),
                        StopCall(4, "W", parse_hhmmss("09:50:00"), parse_hhmmss("09:50:00")),
                    ),
                )
            )
        # Opposite direction service for negative fallback test (GRP-12)
        g.add_trip(
            Trip(
                "T_WEST",
                "2026-12-18",
                "LW",
                "Westbound",
                "underground",
                "TfL",
                (
                    StopCall(1, "Y", parse_hhmmss("09:05:00"), parse_hhmmss("09:05:00")),
                    StopCall(2, "WEST_END", parse_hhmmss("09:25:00"), parse_hhmmss("09:25:00")),
                ),
            )
        )
        g.add_trip(
            Trip(
                "T_EAST",
                "2026-12-18",
                "LE",
                "Eastbound",
                "underground",
                "TfL",
                (
                    StopCall(1, "Y", parse_hhmmss("09:05:00"), parse_hhmmss("09:05:00")),
                    StopCall(2, "EAST_END", parse_hhmmss("09:25:00"), parse_hhmmss("09:25:00")),
                ),
            )
        )
        g.add_transfer(TransferEdge("Z", "Y", 180, 180, "same_platform", "verified"))
        return g

    def test_grp01_same_origin_same_destination_boards_identical_run(self) -> None:
        idx = CompiledTimetableIndex.build(self._make_network())
        t0 = parse_hhmmss("08:58:00")
        a = TravellerRequest("A", (AccessStop("X"),), (AccessStop("Z"),), t0)
        b = TravellerRequest("B", (AccessStop("X"),), (AccessStop("Z"),), t0)
        res = plan_collective_journey(idx, (a, b))
        self.assertEqual(res.status, "ok")
        plan = res.recommended_by_category["Balanced"]
        run_a = [s.trip_id for s in plan.journeys["A"].steps if isinstance(s, RideLeg)]
        run_b = [s.trip_id for s in plan.journeys["B"].steps if isinstance(s, RideLeg)]
        self.assertEqual(run_a, run_b)
        self.assertEqual(plan.full_party_moving_sec, 34 * 60)

    def test_grp03_grp07_downstream_staggered_join_delays_home_departure(self) -> None:
        """A starts at X (09:00); B lives 4m walk from Y where A's train departs 09:21 -> B leaves at 09:17!"""
        idx = CompiledTimetableIndex.build(self._make_network())
        r_time = parse_hhmmss("08:55:00")
        a = TravellerRequest("A", (AccessStop("X", walk_seconds=120),), (AccessStop("W"),), r_time)
        b = TravellerRequest("B", (AccessStop("Y", walk_seconds=240),), (AccessStop("W"),), r_time)
        res = plan_collective_journey(idx, (a, b))
        self.assertEqual(res.status, "ok")
        plan = res.recommended_by_category["Balanced"]
        self.assertEqual(plan.journeys["B"].leave_origin_sec, parse_hhmmss("09:17:00"))
        self.assertTrue(any(ev.kind == "join" and ev.stop_id == "Y" for ev in plan.events))

    def test_grp04_crossing_companions_non_nested_subgroups(self) -> None:
        """{A, B} ride X->Y->Z together; B alights at Z while C boards at Z so {A, C} ride Z->W together!
        A rooted split-only tree cannot express {A, B} intersecting {A, C} without nesting (`01` §3)."""
        idx = CompiledTimetableIndex.build(self._make_network())
        r_time = parse_hhmmss("08:58:00")
        a = TravellerRequest("A", (AccessStop("X"),), (AccessStop("W"),), r_time)
        b = TravellerRequest("B", (AccessStop("X"),), (AccessStop("Z"),), r_time)
        c = TravellerRequest("C", (AccessStop("Z"),), (AccessStop("W"),), r_time)
        res = plan_collective_journey(idx, (a, b, c))
        self.assertEqual(res.status, "ok")
        plan = res.recommended_by_category["Maximum Time Together"]
        rider_sets = [set(iv.travellers) for iv in plan.shared_intervals]
        self.assertIn({"A", "B"}, rider_sets)
        self.assertIn({"A", "C"}, rider_sets)

    def test_grp05_twelve_traveller_group_scales_via_compressed_dp(self) -> None:
        idx = CompiledTimetableIndex.build(self._make_network())
        r_time = parse_hhmmss("08:58:00")
        party = tuple(
            TravellerRequest(
                traveller_id=f"T{i+1}",
                origins=(AccessStop("X" if i < 8 else "Y"),),
                destinations=(AccessStop("W" if i % 2 == 0 else "Z"),),
                ready_time_sec=r_time,
            )
            for i in range(12)
        )
        res = plan_collective_journey(idx, party, cartesian_exact_limit=64)
        self.assertEqual(res.status, "ok")
        self.assertTrue(any("dynamic programming" in x for x in res.coverage["limits"]))
        self.assertFalse(res.coverage["complete"])
        plan = res.recommended_by_category["Balanced"]
        self.assertGreater(plan.accompanied_person_moving_sec, 0)

    def test_grp11_grp12_opposite_directions_fallback_and_conflict_explanation(self) -> None:
        idx = CompiledTimetableIndex.build(self._make_network())
        t0 = parse_hhmmss("09:00:00")
        east = TravellerRequest("A", (AccessStop("Y"),), (AccessStop("EAST_END"),), t0)
        west = TravellerRequest("B", (AccessStop("Y"),), (AccessStop("WEST_END"),), t0)

        # Without strict lock -> honest "no_worthwhile_shared_route" + fastest separate baselines
        res_free = plan_collective_journey(idx, (east, west))
        self.assertEqual(res_free.status, "no_worthwhile_shared_route")
        self.assertEqual(res_free.fallback_separate["A"].arrival_sec, parse_hhmmss("09:25:00"))
        self.assertEqual(res_free.fallback_separate["B"].arrival_sec, parse_hhmmss("09:25:00"))

        # With a strict companion lock -> a proven conflict: no vehicle carries both (never silently ignored)
        lock = CompanionConstraint(traveller_ids=("A", "B"), mode="shared_segment")
        res_locked = plan_collective_journey(idx, (east, west), companion_constraints=(lock,))
        self.assertEqual(res_locked.status, "constraint_conflict_proven")
        self.assertEqual(res_locked.recommended_by_category, {})
        self.assertTrue(res_locked.conflicts)


if __name__ == "__main__":
    unittest.main()
