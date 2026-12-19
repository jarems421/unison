"""Engineering 4 prerequisites: the findings of the independent Engineering 3 review (R1-R5).

Each test was written from docs/engineering/06-independent-review-engineering-3.md and its
reproduction scripts (experiments/13_engineering_3_review/checks.py) and failed on 9ef01b3.
"""

from __future__ import annotations

from dataclasses import replace
import unittest

from unison.models import (
    AccessStop,
    CompanionConstraint,
    OnboardState,
    RideLeg,
    Stop,
    StopCall,
    TimetableGraph,
    TransferEdge,
    TravellerRequest,
    Trip,
)
from unison.routing.collective import _start_states, plan_collective_journey
from unison.routing.exact import compact, traveller_bounds
from unison.routing.individual import CompiledTimetableIndex
from unison.routing.oracle import enumerate_all_feasible_journeys


def graph(stops: str, *trips) -> TimetableGraph:
    g = TimetableGraph("e4", "2026-12-18")
    for s in stops:
        g.add_stop(Stop(s, s, fare_zones=(2,)))
    for name, calls in trips:
        g.add_trip(Trip(name, g.service_date, name, name, "underground", "t",
                        tuple(StopCall(i + 1, st, a, d) for i, (st, a, d) in enumerate(calls))))
    return g


def req(t: str, o: str, d: str, ready: int = 0, walk: int = 0, **kw) -> TravellerRequest:
    return TravellerRequest(t, (AccessStop(o, walk),), (AccessStop(d),), ready, **kw)


class AdmissibleAccessTests(unittest.TestCase):
    """R1: a strict pair who can ride together for 400 s was told no movement could carry them.

    Menu search let A walk from her origin to another stop before boarding; the exact scans,
    profiles, oracle and split tree did not, so the viable sets behind the conflict proof
    omitted the joining ride. Every search now shares one access contract: from a start stop
    the traveller may board there or take any change edge first."""

    def setUp(self) -> None:
        self.g = graph("OYDP", ("solo", (("O", 50, 50), ("D", 500, 500))),
                       ("both", (("P", 0, 0), ("Y", 150, 150), ("D", 550, 550))))
        self.g.add_transfer(TransferEdge("O", "Y", 100, 100, "street_walk_estimate", "uncertain"))
        self.lock = (CompanionConstraint(("A", "B"), min_shared_sec=300),)
        self.b_aboard = TravellerRequest("B", (), (AccessStop("D"),), 50, onboard=OnboardState("both", 2))

    def plan(self, a: TravellerRequest, b: TravellerRequest):
        return plan_collective_journey(CompiledTimetableIndex.build(self.g), (a, b), self.lock)

    def rides(self, res, t: str) -> list[str]:
        return [s.trip_id for s in res.recommended_by_category["Balanced"].journeys[t].steps if isinstance(s, RideLeg)]

    def test_walking_to_join_a_companion_aboard_is_found(self) -> None:
        res = self.plan(req("A", "O", "D", 50, max_detour_sec=900), self.b_aboard)
        self.assertEqual(res.status, "ok", res.conflicts)
        self.assertEqual(self.rides(res, "A"), ["both"])

    def test_walking_to_join_a_companion_waiting_at_the_stop_is_found(self) -> None:
        res = self.plan(req("A", "O", "D", 50, max_detour_sec=900), req("B", "Y", "D", 50, max_detour_sec=900))
        self.assertEqual(res.status, "ok", res.conflicts)
        self.assertEqual(self.rides(res, "A"), ["both"])

    def test_a_prohibited_walk_makes_the_conflict_real(self) -> None:
        self.g.prohibited_transfers.add(("O", "Y"))
        res = self.plan(req("A", "O", "D", 50, max_detour_sec=900), self.b_aboard)
        self.assertEqual(res.status, "constraint_conflict_proven", res.conflicts)

    def test_access_penalty_and_a_one_second_miss(self) -> None:
        self.g = graph("OYDP", ("solo", (("O", 300, 300), ("D", 700, 700))),
                       ("both", (("P", 0, 0), ("Y", 250, 250), ("D", 650, 650))))
        self.g.add_transfer(TransferEdge("O", "Y", 100, 100, "street_walk_estimate", "uncertain"))
        # Asked at 50: a 100 s walk to O, then 100 s to Y, reaches the 250 departure exactly
        on_time = self.plan(req("A", "O", "D", 50, walk=100, max_detour_sec=900), self.b_aboard)
        self.assertEqual(on_time.status, "ok", on_time.conflicts)
        missed = self.plan(req("A", "O", "D", 50, walk=101, max_detour_sec=900), self.b_aboard)
        self.assertEqual(missed.status, "constraint_conflict_proven", missed.conflicts)

    def test_the_witness_survives_viability_and_the_oracle_finds_it(self) -> None:
        idx = CompiledTimetableIndex.build(self.g)
        a = req("A", "O", "D", 50, max_detour_sec=900)
        starts, _ = _start_states(idx, a)
        b = traveller_bounds(idx, "A", starts, {"D": 0}, 50, 900)
        ct = compact(idx)
        joining = ct.trip_conn_pos[ct.trip_idx["both"]][1]  # Y -> D on the shared train
        self.assertIn(joining, b.viable)
        self.assertIn(550, [j.arrival_sec for j in enumerate_all_feasible_journeys(idx, a, 1400)])


if __name__ == "__main__":
    unittest.main()
