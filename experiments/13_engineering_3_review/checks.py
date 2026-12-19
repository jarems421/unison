"""Independent contract tests for 9ef01b3. Intentionally red on defects, outside tests/."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from test_txc_school_terms import TEMPLATE, journey, holidays
from test_verification_findings import graph, req
from unison.ingestion.txc import parse_txc_document
from unison.ingestion.london import TransferPolicy, CALIBRATED_POLICY, wire_london_transfers
from unison.ingestion.zones import apply_zones, stations_needing_zones
from unison.fares import evaluate_journey_fare
from unison.models import (AccessStop, CompanionConstraint, IndividualJourney, OnboardState,
                           TransferEdge, TransferLeg, TravellerRequest)
from unison.routing.collective import _plan, plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex, build_ride_leg, find_individual_journeys
from unison.routing.oracle import enumerate_all_feasible_journeys
from unison.validation import replay_journey, replay_plan


def change_case():
    g = graph("OXYD", ("in", (("O", 0, 0), ("X", 600, 600))),
              ("out", (("Y", 690, 690), ("D", 1200, 1200))))
    g.add_transfer(TransferEdge("X", "Y", 180, 60, "feed_transfer_rule", "published"))
    g.add_transfer(TransferEdge("Y", "Y", 20, 0, "same_platform", "estimated"))
    a, b = [build_ride_leg(g, t, 0, 1) for t in g.trips.values()]
    w = TransferLeg("walk", "X", "Y", 600, 660, 60, 180, "feed_transfer_rule", "published")
    s = TransferLeg("transfer", "Y", "Y", 660, 680, 0, 20, "same_platform", "estimated")
    return g, a, w, s, b


def choice(tight, slack):
    g = graph("OXYZD", ("trunk", (("O", 0, 0), ("X", 400, 400))),
              (tight, (("Y", 580, 580), ("D", 1000, 1000))),
              (slack, (("Z", 760, 760), ("D", 1000, 1000))))
    for d in "YZ":
        g.add_transfer(TransferEdge("X", d, 180, 180, "hub_interchange_policy", "estimated"))
    rs = (req("A", "O", "D"), req("B", "O", "X"))
    locks = (CompanionConstraint(("A", "B")),)
    result = plan_collective_journey(CompiledTimetableIndex.build(g), rs, locks)
    return g, dict(zip("AB", rs)), locks, result.recommended_by_category["Balanced"]


class Contracts(unittest.TestCase):
    def test_recorded_end_control(self):
        g, a, w, _, b = change_case()
        for end in (780, 820):
            out = replace(g.trips["out"], calls=(replace(g.trips["out"].calls[0],
                          arrival_sec=790, departure_sec=790), g.trips["out"].calls[1]))
            g.add_trip(out)
            j = IndividualJourney("A", 0, 0, 1200, (a, replace(w, end_sec=end), build_ride_leg(g, out, 0, 1)))
            rep = replay_journey(g, req("A", "O", "D"), j)
            self.assertEqual(rep.ok, end == 780)
            self.assertEqual(rep.connections, [(10, "Y", "published")] if end == 780 else [])

    def test_minimum_cannot_be_reset(self):
        g, a, w, s, b = change_case()
        def check(steps):
            return replay_journey(g, req("A", "O", "D"), IndividualJourney("A", 0, 0, 1200, steps))
        self.assertFalse(check((a, w, b)).ok)
        result = check((a, w, s, b))
        self.assertFalse(result.ok, result.connections)

    def test_onboard_join_has_witness(self):
        g = graph("OYDP", ("solo", (("O", 50, 50), ("D", 500, 500))),
                  ("both", (("P", 0, 0), ("Y", 150, 150), ("D", 550, 550))))
        g.add_transfer(TransferEdge("O", "Y", 100, 100, "street_walk_estimate", "uncertain"))
        idx = CompiledTimetableIndex.build(g)
        rs = (req("A", "O", "D", 50), TravellerRequest("B", (), (AccessStop("D"),), 50,
                                                      onboard=OnboardState("both", 2)))
        locks = (CompanionConstraint(("A", "B"), min_shared_sec=300),)
        res = plan_collective_journey(idx, rs, locks)
        js = dict(res.baselines)
        js["A"] = next(j for j in find_individual_journeys(idx, rs[0], 1400) if j.arrival_sec == 550)
        witness = _plan(g, js, res.baselines, "review")
        rep = replay_plan(g, dict(zip("AB", rs)), witness, locks, {"A": 1400, "B": 1450})
        self.assertTrue(rep.ok, rep.reasons)
        self.assertEqual(rep.accompanied_sec, 800)
        brute = enumerate_all_feasible_journeys(idx, rs[0], 1400)
        print("A oracle arrivals", [j.arrival_sec for j in brute], "replayed join", js["A"].arrival_sec)
        self.assertNotEqual(res.status, "constraint_conflict_proven", res.conflicts)

    def test_unknown_calendar_is_unavailable(self):
        xml = TEMPLATE.format(journeys=journey("bad", "18:30:00", holidays("DaysOfOperation", "missing")))
        doc = parse_txc_document(xml.encode(), "tfl_1-T-_-y05-1.xml", "2026-12-18")
        self.assertEqual(dict(doc.counts)["txc_serviced_organisation_unknown"], 1)
        self.assertEqual([t.trip_id for t in doc.trips], [])

    def test_refresh_covers_original_targets(self):
        g = graph("OD", ("rail", (("O", 0, 0), ("D", 600, 600))))
        g.stops["D"] = replace(g.stops["D"], fare_zones=())
        targets = stations_needing_zones(g)
        self.assertEqual(targets, ["D"])
        apply_zones(g, {"D": (3,)})
        self.assertEqual(stations_needing_zones(g), targets, "refresh overwrites output with just these targets")

    def test_no_new_connection_from_upper_bound(self):
        g = graph("OXYD", ("one", (("O", 0, 0), ("X", 600, 600))),
                  ("two", (("Y", 720, 720), ("D", 1200, 1200))))
        g.planner_interchanges = {("bound", "X", "Y", "one", "two"): 119}
        wire_london_transfers(g, CALIBRATED_POLICY)
        self.assertFalse([e for e in g.transfer_options("X", 60) if e.to_stop_id == "Y"])

    def test_zone_boundary(self):
        g = graph("OD", ("train", (("O", 72000, 72000), ("D", 72600, 72600))))
        g.stops["O"] = replace(g.stops["O"], fare_zones=(2, 3))
        g.stops["D"] = replace(g.stops["D"], fare_zones=(3,))
        j = IndividualJourney("A", 72000, 72000, 72600, (build_ride_leg(g, g.trips["train"], 0, 1),))
        fare = evaluate_journey_fare(g, j)
        self.assertTrue(any("Z3-Z3" in n for n in fare.notes), fare.notes)

    def test_transfer_margin_stable_under_trip_renaming(self):
        def margin(a, b):
            return choice(a, b)[3].comparison["A"].connections[0][0]
        self.assertEqual(margin("a", "z"), margin("z", "a"))

    def test_fragility_is_replayed(self):
        g, requests, locks, plan = choice("a", "z")
        self.assertTrue(plan.comparison["A"].fragile)
        broken = replace(plan.comparison["A"], fragile=False, fragile_connections=())
        altered = replace(plan, comparison={**plan.comparison, "A": broken})
        self.assertFalse(replay_plan(g, requests, altered, locks).ok)

    def test_walk_policy_identity(self):
        self.assertEqual(TransferPolicy().walk_seconds(200, 0), CALIBRATED_POLICY.walk_seconds(200, 0))

    def test_reported_menu_limit(self):
        g = graph("OD", *((str(i), (("O", 10, 10), ("D", 600, 600))) for i in range(25)))
        res = plan_collective_journey(CompiledTimetableIndex.build(g), (req("A", "O", "D"), req("B", "O", "D")),
                                      (CompanionConstraint(("A", "B")),))
        if any("up to 24 journeys" in x for x in res.coverage["limits"]):
            self.assertLessEqual(res.search_diagnostics["menu_product_size"], 24**2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
