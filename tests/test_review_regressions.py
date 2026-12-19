"""Review probes R3-R5 (experiments/05_engineering_review/checks.py) as assertions of the
correct behaviour, plus the comparator and fragility rules from the Engineering 2 brief."""

from __future__ import annotations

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
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex


def graph(*trips: tuple[str, str, str, int, int, str]) -> TimetableGraph:
    g = TimetableGraph("review", "2026-12-18")
    for stop in "OXYD":
        g.add_stop(Stop(stop, stop, fare_zones=(2,)))
    for name, a, b, start, end, mode in trips:
        g.add_trip(Trip(name, g.service_date, name, name, mode, "test",
                        (StopCall(1, a, start, start), StopCall(2, b, end, end))))
    return g


def pair(ready_b: int = 0, detour_c: int | None = None):
    a = TravellerRequest("A", (AccessStop("O"),), (AccessStop("D"),), 0)
    b = TravellerRequest("B", (AccessStop("O"),), (AccessStop("D"),), ready_b)
    return a, b


class OnboardTests(unittest.TestCase):
    def test_rider_already_aboard_reaches_next_call(self) -> None:
        """R3: aboard O->X (0..100), asked at t=50 with X next: was `unreachable_traveller`."""
        g = graph(("first", "O", "X", 0, 100, "underground"))
        req = TravellerRequest("A", (), (AccessStop("X"),), 50, onboard=OnboardState("first", 2))
        res = plan_collective_journey(CompiledTimetableIndex.build(g), (req,))
        self.assertEqual(res.status, "ok")
        j = res.baselines["A"]
        self.assertEqual(j.arrival_sec, 100)
        self.assertEqual([s.trip_id for s in j.steps if isinstance(s, RideLeg)], ["first"])
        self.assertIsNone(j.fare.amount_pence)  # never re-charge or guess the original tap

    def test_unrepresentable_onboard_state_is_unsupported_not_unreachable(self) -> None:
        g = graph(("first", "O", "X", 0, 100, "underground"))
        idx = CompiledTimetableIndex.build(g)
        for state in (OnboardState("ghost", 2), OnboardState("first", 1)):
            req = TravellerRequest("A", (), (AccessStop("X"),), 50, onboard=state)
            self.assertEqual(plan_collective_journey(idx, (req,)).status, "unsupported_request")
        passed = TravellerRequest("A", (), (AccessStop("X"),), 150, onboard=OnboardState("first", 2))
        self.assertEqual(plan_collective_journey(idx, (passed,)).status, "unsupported_request")


class CheapestCoverageTests(unittest.TestCase):
    def test_cheaper_later_bus_survives_to_pricing(self) -> None:
        """R4: rail 0-600 vs bus 60-660 for two identical travellers. Auto found 440p, both 370p."""
        g = graph(("rail", "O", "D", 0, 600, "underground"), ("bus", "O", "D", 60, 660, "bus"))
        idx = CompiledTimetableIndex.build(g)
        for mode in ("runs", "auto", "always"):
            res = plan_collective_journey(idx, pair(), menu_search=mode)
            cheapest = res.recommended_by_category["Cheapest"]
            self.assertEqual(cheapest.total_known_fare_pence, 370, mode)
            self.assertIn("Cheapest", res.coverage["category_notes"])
            self.assertFalse(res.coverage["complete"])


class LockTests(unittest.TestCase):
    def test_hard_requirement_survives_compressed_combination(self) -> None:
        """R5: A must ride with B; B can only take the late train; C only the early one.
        Cartesian found the legal assignment; the compressed path returned `infeasible`."""
        g = graph(("early", "O", "D", 0, 600, "underground"), ("late", "O", "D", 360, 660, "underground"))
        idx = CompiledTimetableIndex.build(g)
        a, b = pair(ready_b=1)
        c = TravellerRequest("C", a.origins, a.destinations, 0, max_detour_sec=0)
        lock = CompanionConstraint(("A", "B"))
        for limit in (12000, 0):
            res = plan_collective_journey(idx, (a, b, c), (lock,), cartesian_exact_limit=limit)
            self.assertEqual(res.status, "ok", (limit, res.conflicts))
            plan = res.recommended_by_category["Balanced"]
            trips = {t: [s.trip_id for s in j.steps if isinstance(s, RideLeg)] for t, j in plan.journeys.items()}
            self.assertEqual(trips, {"A": ["late"], "B": ["late"], "C": ["early"]}, limit)

    def test_short_locked_ride_is_not_replaced_by_separate_travel(self) -> None:
        """A strict pair that can only share 2 minutes must not fall back to separate journeys
        just because the 5-minute usefulness threshold is not met."""
        g = graph(("short", "O", "X", 0, 120, "underground"), ("xd", "X", "D", 300, 900, "underground"),
                  ("xy", "X", "Y", 300, 900, "underground"))
        g.add_transfer(TransferEdge("X", "X", 60, 0, "same_platform", "verified"))
        idx = CompiledTimetableIndex.build(g)
        a = TravellerRequest("A", (AccessStop("O"),), (AccessStop("D"),), 0)
        b = TravellerRequest("B", (AccessStop("O"),), (AccessStop("Y"),), 0)
        res = plan_collective_journey(idx, (a, b), (CompanionConstraint(("A", "B"), min_shared_sec=60),))
        self.assertEqual(res.status, "ok")
        self.assertGreaterEqual(res.recommended_by_category["Balanced"].accompanied_person_moving_sec, 240)


class ComparatorTests(unittest.TestCase):
    def test_comparator_is_the_cheapest_tied_earliest_journey(self) -> None:
        """S4-like: two journeys reach D at 900. The earliest-departing one changes onto rail and
        costs more; the later direct bus costs less. Savings must be measured against the bus."""
        g = graph(("r1", "O", "X", 0, 300, "national-rail"), ("r2", "X", "D", 400, 900, "national-rail"),
                  ("busd", "O", "D", 200, 900, "bus"))
        g.add_transfer(TransferEdge("X", "X", 60, 0, "same_platform", "verified"))
        idx = CompiledTimetableIndex.build(g)
        res = plan_collective_journey(idx, (TravellerRequest("A", (AccessStop("O"),), (AccessStop("D"),), 0),))
        base = res.baselines["A"]
        self.assertEqual(base.arrival_sec, 900)
        self.assertEqual([s.trip_id for s in base.steps if isinstance(s, RideLeg)], ["busd"])
        comp = res.recommended_by_category["Balanced"].comparison["A"]
        self.assertEqual(comp.baseline_fare_pence, 185)
        self.assertIn(185, comp.baseline_tie_fares)

    def test_direct_train_hidden_behind_a_later_changing_path_is_found(self) -> None:
        """Experiment 04 S4: a direct 18:44 arriving 19:12 was hidden because an 18:50 path with
        changes also arrives at 19:12. The fewest-rides search finds the direct train."""
        g = graph(("direct", "O", "D", 300, 900, "national-rail"),
                  ("r1", "O", "X", 400, 500, "national-rail"), ("r2", "X", "D", 600, 900, "underground"),
                  ("early", "O", "X", 0, 100, "national-rail"), ("late", "X", "D", 200, 900, "underground"))
        g.add_transfer(TransferEdge("X", "X", 60, 0, "same_platform", "verified"))
        idx = CompiledTimetableIndex.build(g)
        res = plan_collective_journey(idx, (TravellerRequest("A", (AccessStop("O"),), (AccessStop("D"),), 0),))
        base = res.baselines["A"]
        self.assertEqual([s.trip_id for s in base.steps if isinstance(s, RideLeg)], ["direct"])

    def test_saving_is_withheld_when_a_tied_journey_has_no_price(self) -> None:
        """S4 on London: the direct tied train passes stations without zone data, so its fare is
        unknown; a saving measured against the priced two-change tie would be overstated."""
        g = graph(("direct", "O", "Y", 300, 600, "national-rail"),
                  ("r1", "O", "X", 0, 100, "national-rail"), ("r2", "X", "Y", 200, 600, "underground"),
                  ("bus", "O", "Y", 0, 900, "bus"))
        g.add_stop(Stop("Y", "Y"))  # no fare zone: the direct train cannot be priced
        g.add_transfer(TransferEdge("X", "X", 60, 0, "same_platform", "verified"))
        idx = CompiledTimetableIndex.build(g)
        req = TravellerRequest("A", (AccessStop("O"),), (AccessStop("Y"),), 0, max_detour_sec=600)
        res = plan_collective_journey(idx, (req, TravellerRequest("B", req.origins, req.destinations, 0, max_detour_sec=600)))
        for plan in res.recommended_by_category.values():
            for c in plan.comparison.values():
                self.assertGreater(c.baseline_ties_unpriced, 0)
                self.assertIsNone(c.saving_pence)

    def test_zero_spare_on_an_assumed_change_is_flagged_fragile(self) -> None:
        """S1 pattern: arrive 20:02, assumed 3-minute change, depart 20:05 -> no spare time."""
        g = graph(("a1", "O", "X", 0, 600, "underground"), ("a2", "Y", "D", 780, 1200, "overground"))
        g.add_transfer(TransferEdge("X", "Y", 180, 180, "hub_interchange_policy", "assumed"))
        idx = CompiledTimetableIndex.build(g)
        res = plan_collective_journey(idx, (TravellerRequest("A", (AccessStop("O"),), (AccessStop("D"),), 0),))
        comp = res.recommended_by_category["Balanced"].comparison["A"]
        self.assertEqual(comp.tightest_connection, (0, "Y", "assumed"))
        self.assertTrue(comp.fragile)


if __name__ == "__main__":
    unittest.main()
