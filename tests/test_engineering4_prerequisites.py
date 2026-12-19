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
from unison.routing.collective import _start_states, plan_collective_journey
from unison.routing.exact import compact, traveller_bounds
from unison.routing.individual import CompiledTimetableIndex, build_ride_leg
from unison.routing.oracle import enumerate_all_feasible_journeys
from unison.validation import replay_journey, replay_plan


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


class ChainedChangeTests(unittest.TestCase):
    """R2: alight X at 600, walk to Y by 660 (published X-Y minimum 180, so not before 780).
    Inserting an estimated Y-Y change 660-680 let the 690 boarding pass with "10 s spare"."""

    def setUp(self) -> None:
        self.g = graph("OXYZD", ("in", (("O", 0, 0), ("X", 600, 600))),
                       ("out", (("Y", 690, 690), ("D", 1200, 1200))))
        self.g.add_transfer(TransferEdge("X", "Y", 180, 60, "feed_transfer_rule", "published"))
        self.g.add_transfer(TransferEdge("Y", "Y", 20, 0, "same_platform", "estimated"))
        self.g.add_transfer(TransferEdge("X", "Z", 30, 30, "street_walk_estimate", "uncertain"))
        self.g.add_transfer(TransferEdge("Z", "Y", 30, 30, "street_walk_estimate", "uncertain"))
        self.a = build_ride_leg(self.g, self.g.trips["in"], 0, 1)
        self.b = build_ride_leg(self.g, self.g.trips["out"], 0, 1)

    def replay(self, *changes):
        return replay_journey(self.g, req("A", "O", "D"),
                              IndividualJourney("A", 0, 0, 1200, (self.a, *changes, self.b)))

    def leg(self, kind, u, v, t0, t1):
        e = next(e for e in self.g.transfer_options(u, 60) if e.to_stop_id == v)
        return TransferLeg(kind, u, v, t0, t1, e.walk_seconds, e.min_seconds, e.provenance, e.certainty)

    def test_a_self_change_cannot_reset_a_published_minimum(self) -> None:
        self.assertFalse(self.replay(self.leg("walk", "X", "Y", 600, 660)).ok)
        self.assertFalse(self.replay(self.leg("walk", "X", "Y", 600, 660), self.leg("transfer", "Y", "Y", 660, 680)).ok)

    def test_a_two_hop_walk_cannot_bypass_a_minimum_or_a_prohibition(self) -> None:
        two_hop = (self.leg("transfer", "X", "Z", 600, 630), self.leg("transfer", "Z", "Y", 630, 660))
        self.assertFalse(self.replay(*two_hop).ok)
        self.g.prohibited_transfers.add(("X", "Y"))
        self.assertFalse(self.replay(*two_hop).ok)

    def test_a_final_walk_and_egress_stay_valid(self) -> None:
        g = graph("OXY", ("in", (("O", 0, 0), ("X", 600, 600))))
        g.add_transfer(TransferEdge("X", "Y", 180, 60, "feed_transfer_rule", "published"))
        r = TravellerRequest("A", (AccessStop("O"),), (AccessStop("Y", 120),), 0)
        walk = TransferLeg("walk", "X", "Y", 600, 660, 60, 180, "feed_transfer_rule", "published")
        egress = TransferLeg("egress", "Y", "DESTINATION", 660, 780, 120, 120)
        rep = replay_journey(g, r, IndividualJourney("A", 0, 0, 780, (build_ride_leg(g, g.trips["in"], 0, 1), walk, egress)))
        self.assertTrue(rep.ok, rep.reasons)


def locked_choice(tight: str = "a", slack: str = "z", menu_search: str = "runs"):
    """A locked pair shares a 400 s trunk; B alights at X. A continues on one of two trains
    arriving together after identical estimated 180 s changes: one leaves no spare time, the
    other 180 s (review, test_transfer_margin_stable_under_trip_renaming)."""
    g = graph("OXYZD", ("trunk", (("O", 0, 0), ("X", 400, 400))),
              (tight, (("Y", 580, 580), ("D", 1000, 1000))),
              (slack, (("Z", 760, 760), ("D", 1000, 1000))))
    for d in "YZ":
        g.add_transfer(TransferEdge("X", d, 180, 180, "hub_interchange_policy", "estimated"))
    rs = (req("A", "O", "D"), req("B", "O", "X"))
    locks = (CompanionConstraint(("A", "B")),)
    res = plan_collective_journey(CompiledTimetableIndex.build(g), rs, locks, menu_search=menu_search)
    return g, dict(zip("AB", rs)), locks, res


class RobustChoiceTests(unittest.TestCase):
    """Review A: with arrivals, fares and sharing equal, Balanced takes the change with spare time,
    whatever the trips are called and whichever menus built the candidates (the run-anchored
    menus once offered only the scan's first, tight, continuation)."""

    def test_balanced_takes_the_roomier_change(self) -> None:
        for mode in ("runs", "auto"):
            for tight, slack in (("a", "z"), ("z", "a")):
                g, reqs, locks, res = locked_choice(tight, slack, mode)
                a = res.recommended_by_category["Balanced"].journeys["A"]
                rides = [s.trip_id for s in a.steps if isinstance(s, RideLeg)]
                self.assertEqual(rides, ["trunk", slack], f"{mode} {tight}/{slack}")
                self.assertFalse(res.recommended_by_category["Balanced"].comparison["A"].fragile)


class ReplayedSummaryTests(unittest.TestCase):
    """R3: clearing `fragile` on a real plan with zero spare seconds still replayed, and a member
    missing from the comparison escaped checking."""

    def setUp(self) -> None:
        self.g, self.reqs, self.locks, res = locked_choice()
        self.plan = res.recommended_by_category["Balanced"]
        self.assertTrue(replay_plan(self.g, self.reqs, self.plan, self.locks).ok)

    def check(self, plan) -> bool:
        return replay_plan(self.g, self.reqs, plan, self.locks).ok

    def test_a_fragile_warning_cannot_be_removed_or_invented(self) -> None:
        comp = self.plan.comparison["A"]
        hidden = replace(comp, fragile=not comp.fragile, fragile_connections=())
        self.assertFalse(self.check(replace(self.plan, comparison={**self.plan.comparison, "A": hidden})))
        wrong = replace(comp, tightest_connection=(999, "Y", "published"))
        self.assertFalse(self.check(replace(self.plan, comparison={**self.plan.comparison, "A": wrong})))

    def test_every_member_needs_their_own_comparison(self) -> None:
        self.assertFalse(self.check(replace(self.plan, comparison={"A": self.plan.comparison["A"]})))
        swapped = {"A": self.plan.comparison["B"], "B": self.plan.comparison["A"]}
        self.assertFalse(self.check(replace(self.plan, comparison=swapped)))

    def test_the_line_shown_must_be_the_trip_s_line(self) -> None:
        j = self.plan.journeys["A"]
        steps = tuple(replace(s, line_name="Imaginary") if isinstance(s, RideLeg) else s for s in j.steps)
        bad = replace(self.plan, journeys={**self.plan.journeys, "A": replace(j, steps=steps)})
        self.assertFalse(self.check(bad))


class GeneratedInputTests(unittest.TestCase):
    """R4: generated inputs could silently change or invent service."""

    def test_a_zone_refresh_queries_the_stations_it_enriched_before(self) -> None:
        from unison.ingestion.zones import apply_zones, stations_needing_zones
        g = graph("OD", ("rail", (("O", 0, 0), ("D", 600, 600))))
        g.stops["D"] = replace(g.stops["D"], fare_zones=())
        targets = stations_needing_zones(g)
        self.assertEqual(targets, ["D"])
        apply_zones(g, {"D": (3,)})
        self.assertEqual(stations_needing_zones(g), targets)

    def test_a_failed_zone_batch_keeps_previous_values_and_losses_are_refused(self) -> None:
        import json
        import tempfile
        from pathlib import Path as P
        from unittest import mock
        import urllib.error
        from unison.ingestion import zones
        with tempfile.TemporaryDirectory() as tmp:
            out = P(tmp) / "z.json"
            out.write_text(json.dumps({"zones": {"910GA": [2], "910GB": [3]}}), encoding="utf-8")
            fail = urllib.error.URLError("offline")
            with mock.patch.object(zones.urllib.request, "urlopen", side_effect=fail), mock.patch.object(zones.time, "sleep"):
                got = zones.fetch(["910GA", "910GB"], out)
            self.assertEqual(got, {"910GA": [2], "910GB": [3]})
            self.assertEqual(json.loads(out.read_text())["failed_codes"], ["910GA", "910GB"])
            reply = mock.MagicMock()
            reply.__enter__.return_value.read.return_value = json.dumps(
                [{"naptanId": "910GA", "additionalProperties": []}, {"naptanId": "910GB", "additionalProperties": []}]).encode()
            with mock.patch.object(zones.urllib.request, "urlopen", return_value=reply), mock.patch.object(zones.time, "sleep"):
                with self.assertRaises(RuntimeError):
                    zones.fetch(["910GA", "910GB"], out)
            self.assertEqual(json.loads(out.read_text())["zones"], {"910GA": [2], "910GB": [3]})

    def test_an_upper_bound_never_creates_a_connection(self) -> None:
        from unison.ingestion.london import CALIBRATED_POLICY, wire_london_transfers
        g = graph("OXYD", ("one", (("O", 0, 0), ("X", 600, 600))), ("two", (("Y", 720, 720), ("D", 1200, 1200))))
        g.planner_interchanges = {("bound", "X", "Y", "one", "two"): 119}
        counts = wire_london_transfers(g, CALIBRATED_POLICY)
        self.assertFalse([e for e in g.transfer_options("X", 60) if e.to_stop_id == "Y"])
        self.assertEqual(counts["planner_bound_unmatched"], 1)

    def test_the_survey_rejects_reversed_times(self) -> None:
        from unison.ingestion.interchange_survey import harvest
        leg = lambda mode, a, b, dep, arr: {"mode": {"name": mode}, "routeOptions": [{"name": "L"}],
                                            "departurePoint": {"naptanId": a}, "arrivalPoint": {"naptanId": b},
                                            "departureTime": dep, "arrivalTime": arr, "duration": 1}
        payload = {"journeys": [{"legs": [leg("tube", "A", "X", "2026-12-18T19:00:00", "2026-12-18T19:10:00"),
                                          leg("tube", "X", "B", "2026-12-18T19:05:00", "2026-12-18T19:20:00")]}]}
        self.assertEqual(harvest(payload), [])


class PriceContainmentTests(unittest.TestCase):
    """R5: price evidence reached decisions beyond its support."""

    def fare(self, zones: dict[str, tuple[int, ...]], mode: str, dep: int, arr: int):
        from unison.fares import evaluate_journey_fare
        g = TimetableGraph("fare", "2026-12-18")  # a Friday
        for sid, z in zones.items():
            g.add_stop(Stop(sid, sid, fare_zones=z))
        o, d = list(zones)
        g.add_trip(Trip("t", g.service_date, "L", "L", mode, "t", (StopCall(1, o, dep, dep), StopCall(2, d, arr, arr))))
        j = IndividualJourney("A", dep, dep, arr, (build_ride_leg(g, g.trips["t"], 0, 1),))
        return evaluate_journey_fare(g, j)

    def test_a_boundary_station_takes_the_narrowest_span(self) -> None:
        f = self.fare({"O": (2, 3), "D": (3,)}, "underground", 72000, 72600)
        self.assertTrue(any("Z3-Z3" in n for n in f.notes), f.notes)
        self.assertEqual(f.amount_pence, 220)

    def test_evening_journeys_into_zone_one_are_off_peak(self) -> None:
        """I059: Colindale (zone 4) to Marylebone (zone 1) at 17:26 on a Friday is 360p, not 480p."""
        inbound = self.fare({"O": (4,), "D": (1,)}, "underground", 17 * 3600 + 26 * 60, 18 * 3600)
        self.assertEqual(inbound.amount_pence, 360)
        outbound = self.fare({"O": (1,), "D": (4,)}, "underground", 17 * 3600 + 26 * 60, 18 * 3600)
        self.assertEqual(outbound.amount_pence, 480)

    def test_an_approximate_rail_price_never_decides_a_saving_or_cheapest(self) -> None:
        from unison.comparison import compare_person
        from unison.models import CollectivePlan, FareEstimate, decision_fare
        approx = self.fare({"O": (3,), "D": (3,)}, "national-rail", 72000, 72600)
        self.assertEqual(approx.confidence, "rule_estimated")
        self.assertIsNone(decision_fare(approx))
        g = graph("OD", ("t", (("O", 0, 0), ("D", 600, 600))))
        leg = build_ride_leg(g, g.trips["t"], 0, 1)
        cheap = IndividualJourney("A", 0, 0, 600, (leg,), FareEstimate(250, "rule_estimated", "approx"))
        base = IndividualJourney("A", 0, 0, 600, (leg,), FareEstimate(300, "verified_tariff", "cell"))
        plan = CollectivePlan({"A": cheap}, {"A": base}, (), ())
        self.assertIsNone(compare_person(plan, "A", None).saving_pence)
        self.assertFalse(plan.all_fares_known)

    def test_balanced_never_rewards_a_saving_the_person_is_not_shown(self) -> None:
        from unison.comparison import compare_person
        from unison.models import CollectivePlan, FareEstimate
        from unison.recommendations import balanced_score
        g = graph("OD", ("t", (("O", 0, 0), ("D", 600, 600))))
        leg = build_ride_leg(g, g.trips["t"], 0, 1)
        cheap = IndividualJourney("A", 0, 0, 600, (leg,), FareEstimate(200, "verified_tariff", "cell"))
        base = IndividualJourney("A", 0, 0, 600, (leg,), FareEstimate(400, "verified_tariff", "cell"))
        plan = CollectivePlan({"A": cheap}, {"A": base}, (), ())
        shown = replace(plan, comparison={"A": compare_person(plan, "A", None)})
        withheld = replace(plan, comparison={"A": compare_person(plan, "A", None, baseline_ties_unpriced=1)})
        self.assertGreater(balanced_score(shown), balanced_score(withheld))
        self.assertEqual(balanced_score(withheld), 0.0)


class BudgetTests(unittest.TestCase):
    """Engineering 4: a planner budget stops cooperatively and never claims a verdict."""

    def test_a_spent_budget_returns_an_explicit_incomplete_search(self) -> None:
        g, reqs, locks, _ = locked_choice()
        res = plan_collective_journey(CompiledTimetableIndex.build(g), tuple(reqs.values()), locks, budget_sec=0.0)
        self.assertEqual(res.status, "search_incomplete")
        self.assertEqual(res.recommended_by_category, {})
        self.assertIn("stopped_in_stage", res.search_diagnostics)
        self.assertFalse(res.coverage["complete"])

    def test_every_result_records_where_its_time_went(self) -> None:
        g, reqs, locks, res = locked_choice()
        self.assertEqual(res.status, "ok")
        self.assertTrue(any(k.startswith("stage_ms_") for k in res.search_diagnostics), res.search_diagnostics)


if __name__ == "__main__":
    unittest.main()
