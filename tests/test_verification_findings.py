"""Engineering 3: the two findings from the independent verification of Engineering 2.1.

1. Replay accepted a walk that ends after the next vehicle leaves, because readiness came only
   from the edge's minimum, not from the recorded leg (arrive 600, minimum 180, walk recorded
   600-820, train at 790: accepted with "10 s spare").
2. Two travellers aboard the same train with 50 s of shared riding left, needing 120 s, were
   told no vehicle could carry them together: the proof ignored the ride in progress.
"""

from __future__ import annotations

import unittest

from unison.models import (
    AccessStop,
    CompanionConstraint,
    IndividualJourney,
    OnboardState,
    RideLeg,
    Stop,
    StopCall,
    TimetableGraph,
    TransferEdge,
    TransferLeg,
    TravellerRequest,
    Trip,
)
from unison.routing.collective import plan_collective_journey
from unison.routing.exact import forward_earliest, origin_states
from unison.routing.individual import CompiledTimetableIndex, build_ride_leg
from unison.routing.oracle import enumerate_all_feasible_journeys
from unison.validation import replay_journey


def graph(stops: str, *trips) -> TimetableGraph:
    g = TimetableGraph("verification", "2026-12-18")
    for s in stops:
        g.add_stop(Stop(s, s, fare_zones=(2,)))
    for name, calls in trips:
        g.add_trip(Trip(name, g.service_date, name, name, "underground", "t",
                        tuple(StopCall(i + 1, st, a, d) for i, (st, a, d) in enumerate(calls))))
    return g


def req(t: str, o: str, d: str, ready: int = 0, **kw) -> TravellerRequest:
    return TravellerRequest(t, (AccessStop(o),), (AccessStop(d),), ready, **kw)


class WalkingAndBoardingOverlapTests(unittest.TestCase):
    def setUp(self) -> None:
        self.g = graph("OXYD", ("t1", (("O", 0, 0), ("X", 600, 600))),
                       ("t2", (("Y", 790, 790), ("D", 1200, 1200))))
        self.g.add_transfer(TransferEdge("X", "Y", 180, 180, "feed_transfer_rule", "published"))
        self.r = req("A", "O", "D")
        self.l1 = build_ride_leg(self.g, self.g.trips["t1"], 0, 1)
        self.l2 = build_ride_leg(self.g, self.g.trips["t2"], 0, 1)

    def journey(self, kind: str, end: int) -> IndividualJourney:
        leg = TransferLeg(kind, "X", "Y", 600, end, 180, 180, "feed_transfer_rule", "published")
        return IndividualJourney("A", 0, 0, 1200, (self.l1, leg, self.l2))

    def test_a_leg_ending_after_the_departure_is_rejected(self) -> None:
        for kind in ("walk", "transfer"):
            res = replay_journey(self.g, self.r, self.journey(kind, 820))
            self.assertFalse(res.ok, kind)
            self.assertFalse(any(c[0] == 10 for c in res.connections), kind)

    def test_the_same_change_recorded_honestly_is_accepted_with_its_real_margin(self) -> None:
        res = replay_journey(self.g, self.r, self.journey("transfer", 780))
        self.assertTrue(res.ok, res.reasons)
        self.assertEqual(res.connections, [(10, "Y", "published")])

    def test_search_never_boards_before_a_walk_longer_than_its_minimum_ends(self) -> None:
        """Minimum 60 s but a 200 s walk: the 700 departure (660 by the minimum alone) cannot
        be caught; search, brute force and replay must agree on the 900 departure."""
        g = graph("OXYD", ("t1", (("O", 0, 0), ("X", 600, 600))),
                  ("early", (("Y", 700, 700), ("D", 1000, 1000))),
                  ("late", (("Y", 900, 900), ("D", 1300, 1300))))
        g.add_transfer(TransferEdge("X", "Y", 60, 200, "street_walk_estimate", "uncertain"))
        idx = CompiledTimetableIndex.build(g)
        r = req("A", "O", "D")
        res = forward_earliest(idx, "A", origin_states(r.origins, 0), {"D": 0}, 0, ready_time_sec=0)
        brute = enumerate_all_feasible_journeys(idx, r, 4000, max_changes=3)
        self.assertEqual(res.arrival_sec, 1300)
        self.assertEqual(min(j.arrival_sec for j in brute), 1300)
        rep = replay_journey(g, r, res.journey)
        self.assertTrue(rep.ok, rep.reasons)
        self.assertEqual(plan_collective_journey(idx, (r,)).baselines["A"].arrival_sec, 1300)


class OnboardConflictProofTests(unittest.TestCase):
    def setUp(self) -> None:
        # Asked at 300 aboard t, next call X at 350: 50 s of riding left together. A gets off at
        # X; B continues to D. Nothing brings A back from beyond X.
        self.g = graph("OXDQ", ("t", (("O", 0, 0), ("X", 350, 350), ("D", 900, 900))),
                       ("u", (("O", 0, 0), ("Q", 400, 400))))
        self.idx = CompiledTimetableIndex.build(self.g)
        self.a = TravellerRequest("A", (), (AccessStop("X"),), 300, onboard=OnboardState("t", 2))
        self.b = TravellerRequest("B", (), (AccessStop("D"),), 300, onboard=OnboardState("t", 2))

    def test_insufficient_time_together_is_proven_with_the_ride_in_progress_counted(self) -> None:
        res = plan_collective_journey(self.idx, (self.a, self.b), (CompanionConstraint(("A", "B"), min_shared_sec=120),))
        self.assertEqual(res.status, "constraint_conflict_proven")
        self.assertIn("at most 0 min 50 s", res.conflicts[0])
        self.assertNotIn("No vehicle", res.conflicts[0])

    def test_the_remaining_ride_is_enough_when_the_requirement_fits(self) -> None:
        res = plan_collective_journey(self.idx, (self.a, self.b), (CompanionConstraint(("A", "B"), min_shared_sec=50),))
        self.assertEqual(res.status, "ok", res.conflicts)

    def test_no_common_vehicle_is_still_reported_as_such(self) -> None:
        c = TravellerRequest("C", (), (AccessStop("Q"),), 300, onboard=OnboardState("u", 2))
        res = plan_collective_journey(self.idx, (self.a, c), (CompanionConstraint(("A", "C"), min_shared_sec=60),))
        self.assertEqual(res.status, "constraint_conflict_proven")
        self.assertIn("No vehicle movement", res.conflicts[0])

    def test_a_loose_bound_is_not_claimed_as_proof(self) -> None:
        """Two 100 s trips each could carry both, but no journey uses both: 200 s by the bound,
        100 s in reality. Needing 150 s is impossible, yet not proven by this argument."""
        g = graph("OD", ("r1", (("O", 0, 0), ("D", 100, 100))), ("r2", (("O", 50, 50), ("D", 150, 150))))
        res = plan_collective_journey(CompiledTimetableIndex.build(g),
                                      (req("A", "O", "D", max_detour_sec=600), req("B", "O", "D", max_detour_sec=600)),
                                      (CompanionConstraint(("A", "B"), min_shared_sec=150),))
        self.assertEqual(res.status, "no_plan_found", res.conflicts)


if __name__ == "__main__":
    unittest.main()
