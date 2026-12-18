"""Unit tests for common-clock baselines, transfer enforcement, onboard re-rooting,
and recovery of individually Pareto-dominated shared journeys (02-code-and-reuse.md)."""

from __future__ import annotations

import unittest

from unison.models import (
    AccessStop,
    OnboardState,
    Stop,
    StopCall,
    TimetableGraph,
    TransferEdge,
    TravellerRequest,
    Trip,
    parse_hhmmss,
)
from unison.routing.collective import plan_collective_journey
from unison.routing.exact import forward_earliest, origin_states
from unison.routing.individual import CompiledTimetableIndex, find_individual_journeys
from unison.routing.oracle import enumerate_all_feasible_journeys


def build_discriminating_graph() -> TimetableGraph:
    """Constructs the exact counterexample from `docs/research/02-code-and-reuse.md`
    augmented with `T_SOLO_A_EXPRESS` passing `S_HUB` to defeat stop-only `via` queries."""
    g = TimetableGraph(graph_version="discrim-v1", service_date="2026-12-18")
    for sid, name, z in [
        ("O", "Origin", (2,)),
        ("S_HUB", "Split Hub Rail", (2,)),
        ("S_HUB_P2", "Split Hub Platform 2", (2,)),
        ("S_HUB_BUS", "Split Hub Street Bus", (2,)),
        ("DA", "Destination A", (2,)),
        ("DB", "Destination B", (2,)),
    ]:
        g.add_stop(Stop(stop_id=sid, name=name, fare_zones=z, mode_hint="bus" if "BUS" in sid else "rail"))

    g.add_transfer(TransferEdge("S_HUB", "S_HUB_P2", min_seconds=120, walk_seconds=120, provenance="hub_interchange_policy", certainty="verified"))
    g.add_transfer(TransferEdge("S_HUB", "S_HUB_BUS", min_seconds=240, walk_seconds=240, provenance="rail_to_street_estimate", certainty="uncertain"))

    def add_t(tid: str, mode: str, line: str, stops_times: list[tuple[str, str, str]]) -> None:
        calls = tuple(
            StopCall(idx + 1, s, parse_hhmmss(a), parse_hhmmss(d))
            for idx, (s, a, d) in enumerate(stops_times)
        )
        g.add_trip(Trip(tid, "2026-12-18", line, line, mode, "TEST", calls))

    add_t("T_FAST_A", "national-rail", "FastA", [("O", "08:00:00", "08:00:00"), ("DA", "08:40:00", "08:40:00")])
    add_t("T_FAST_B", "national-rail", "FastB", [("O", "08:00:00", "08:00:00"), ("DB", "08:40:00", "08:40:00")])
    # Express A passes S_HUB at 08:34 (set-down only at S_HUB so A cannot board it mid-way,
    # while stop-only `via=S_HUB` queries still pick T_SOLO_A_EXPRESS and discard T_SHARED!)
    g.add_trip(
        Trip(
            "T_SOLO_A_EXPRESS",
            "2026-12-18",
            "ExpA",
            "ExpA",
            "national-rail",
            "TEST",
            (
                StopCall(1, "O", parse_hhmmss("08:02:00"), parse_hhmmss("08:02:00"), True, False),
                StopCall(2, "S_HUB", parse_hhmmss("08:34:00"), parse_hhmmss("08:34:00"), False, True),
                StopCall(3, "DA", parse_hhmmss("08:41:00"), parse_hhmmss("08:41:00"), False, True),
            ),
        )
    )
    add_t("T_SHARED", "national-rail", "SharedTrunk", [("O", "08:00:00", "08:00:00"), ("S_HUB", "08:32:00", "08:32:00")])
    add_t("T_ONWARD_A", "national-rail", "OnwardA", [("S_HUB_P2", "08:35:00", "08:35:00"), ("DA", "08:43:00", "08:43:00")])
    add_t("T_ONWARD_B", "national-rail", "OnwardB", [("S_HUB_P2", "08:35:00", "08:35:00"), ("DB", "08:43:00", "08:43:00")])
    add_t("T_TIGHT_BUS", "bus", "47X", [("S_HUB_BUS", "08:32:30", "08:32:30"), ("DB", "08:38:00", "08:38:00")])
    return g


class IndividualAndPruningTests(unittest.TestCase):
    def test_recovers_individually_dominated_shared_journey_and_rejects_tight_bus(self) -> None:
        g = build_discriminating_graph()
        idx = CompiledTimetableIndex.build(g)
        t0 = parse_hhmmss("08:00:00")
        req_a = TravellerRequest("A", (AccessStop("O"),), (AccessStop("DA"),), t0, max_detour_sec=300)
        req_b = TravellerRequest("B", (AccessStop("O"),), (AccessStop("DB"),), t0, max_detour_sec=300)

        res = plan_collective_journey(idx, (req_a, req_b))
        self.assertEqual(res.status, "ok")
        self.assertEqual(res.baselines["A"].arrival_sec, parse_hhmmss("08:40:00"))
        self.assertEqual(res.baselines["B"].arrival_sec, parse_hhmmss("08:40:00"))

        best = res.recommended_by_category["Maximum Time Together"]
        self.assertEqual(best.longest_continuous_shared_sec, 32 * 60)
        self.assertEqual(best.journeys["A"].arrival_sec, parse_hhmmss("08:43:00"))
        self.assertEqual(best.journeys["B"].arrival_sec, parse_hhmmss("08:43:00"))

        # Verify against independent exhaustive oracle (zero pruning)
        all_a = enumerate_all_feasible_journeys(idx, req_a, parse_hhmmss("08:45:00"))
        all_b = enumerate_all_feasible_journeys(idx, req_b, parse_hhmmss("08:45:00"))
        # Confirm impossible 30-second bus jump was rejected by both solver and oracle
        self.assertFalse(any(j.arrival_sec == parse_hhmmss("08:38:00") for j in all_b))
        oracle_best_shared = max(
            len(set(ja.ride_atoms) & set(jb.ride_atoms))
            for ja in all_a
            for jb in all_b
        )
        self.assertEqual(oracle_best_shared, 1)

    def test_common_clock_baseline_prevents_shorter_duration_later_departure_fallacy(self) -> None:
        """Audit check (`00-audit.md`): 19:30->19:58 (28m) beats 19:39->20:04 (25m) from 19:30 readiness."""
        g = TimetableGraph(graph_version="clock-v1", service_date="2026-12-18")
        for s in ("KGX", "HNH"):
            g.add_stop(Stop(s, s, fare_zones=(1, 2)))
        g.add_trip(
            Trip(
                "T_EARLY_LONGER",
                "2026-12-18",
                "VIC_BUS",
                "EarlyOption",
                "underground",
                "TfL",
                (
                    StopCall(1, "KGX", parse_hhmmss("19:30:00"), parse_hhmmss("19:30:00")),
                    StopCall(2, "HNH", parse_hhmmss("19:58:00"), parse_hhmmss("19:58:00")),
                ),
            )
        )
        g.add_trip(
            Trip(
                "T_LATE_SHORTER",
                "2026-12-18",
                "TL",
                "LateThameslink",
                "national-rail",
                "TL",
                (
                    StopCall(1, "KGX", parse_hhmmss("19:39:00"), parse_hhmmss("19:39:00")),
                    StopCall(2, "HNH", parse_hhmmss("20:04:00"), parse_hhmmss("20:04:00")),
                ),
            )
        )
        idx = CompiledTimetableIndex.build(g)
        req = TravellerRequest("C", (AccessStop("KGX"),), (AccessStop("HNH"),), parse_hhmmss("19:30:00"))
        res = forward_earliest(idx, "C", origin_states(req.origins, req.ready_time_sec), {"HNH": 0},
                               req.ready_time_sec)
        self.assertEqual(res.arrival_sec, parse_hhmmss("19:58:00"))

    def test_active_onboard_rerooting_restricts_to_current_vehicle(self) -> None:
        """Expressivity test (`01-literature-and-model.md` §3): passenger already aboard cannot board an earlier/parallel train at origin."""
        g = build_discriminating_graph()
        g.add_stop(Stop("MID", "Midway Stop", fare_zones=(2,)))
        g.add_trip(
            Trip(
                "T_ACTIVE",
                "2026-12-18",
                "ACT",
                "ActiveLine",
                "underground",
                "TfL",
                (
                    StopCall(1, "O", parse_hhmmss("08:00:00"), parse_hhmmss("08:00:00")),
                    StopCall(2, "S_HUB", parse_hhmmss("08:30:00"), parse_hhmmss("08:30:00")),
                    StopCall(3, "DA", parse_hhmmss("08:50:00"), parse_hhmmss("08:50:00")),
                ),
            )
        )
        idx = CompiledTimetableIndex.build(g)
        req = TravellerRequest(
            traveller_id="A",
            origins=(),
            destinations=(AccessStop("DA"),),
            ready_time_sec=parse_hhmmss("08:15:00"),
            onboard=OnboardState(trip_id="T_ACTIVE", next_call_seq=2),
        )
        js = find_individual_journeys(idx, req, max_arrival_sec=parse_hhmmss("09:00:00"))
        self.assertTrue(js)
        # Can alight at S_HUB 08:30 -> transfer 2m -> T_ONWARD_A 08:35->08:43, OR stay aboard T_ACTIVE to 08:50;
        # CANNOT use T_FAST_A (08:00->08:40) from station O!
        self.assertEqual(js[0].arrival_sec, parse_hhmmss("08:43:00"))


if __name__ == "__main__":
    unittest.main()
