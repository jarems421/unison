"""Engineering 2.1: reproductions of the second review's findings, asserting correct behaviour.

Each test was first run against commit 4eaa876 to confirm the finding (see
docs/engineering/04-integrity-closure.md for which failed and why).
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from unison.ingestion.gtfs import load_gtfs_into_graph
from unison.models import (
    AccessStop,
    CollectivePlan,
    CompanionConstraint,
    CoordinationEvent,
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
from unison.recommendations import extract_shared_intervals_and_events
from unison.routing.collective import _combine_layers_dp, plan_collective_journey
from unison.routing.exact import fare_class_mask, forward_earliest, origin_states
from unison.routing.individual import CompiledTimetableIndex, build_ride_leg
from unison.validation import replay_journey, replay_plan

from test_rail_links import LINKS, build_archive


def g_with(stops: str, *trips, zones: dict[str, tuple[int, ...]] | None = None) -> TimetableGraph:
    g = TimetableGraph("closure", "2026-12-18")
    for s in stops:
        g.add_stop(Stop(s, s, fare_zones=(zones or {}).get(s, (2,))))
    for name, calls, mode in trips:
        g.add_trip(Trip(name, g.service_date, name, name, mode, "t",
                        tuple(StopCall(i + 1, st, a, d) for i, (st, a, d) in enumerate(calls))))
    return g


def req(t: str, o: str, d: str, ready: int = 0, **kw) -> TravellerRequest:
    return TravellerRequest(t, (AccessStop(o),) if o else (), (AccessStop(d),), ready, **kw)


# --- 1. Rail continuity and transfer integrity ------------------------------------------


class RailContinuityTests(unittest.TestCase):
    def test_linked_trip_between_different_stations_is_quarantined(self) -> None:
        """A type-4 row naming two different stations must not let a rider teleport between them."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "g.zip"
            # WS ends at Sutton 17:16; SL starts at Sutton 17:18 and calls London Bridge 17:54.
            # This row claims a stay-seated link from Sutton to London Bridge.
            build_archive(path, LINKS + "SUT1,LBG,WS,CATL,4,,,,\n")
            g = TimetableGraph("x", "2026-12-18")
            load_gtfs_into_graph(path, "2026-12-18", g, time_window_sec=(17 * 3600, 24 * 3600))
        bad = [l for l in g.in_seat_links.get(("WS", 2), []) if l.to_trip_id == "CATL"]
        self.assertEqual(bad, [])
        self.assertGreaterEqual(g.ingestion_exceptions.get("in_seat_link_stations_differ", 0), 1)

    def test_prohibited_same_stop_change_is_never_defaulted(self) -> None:
        """No explicit X->X edge and a prohibition at X: the index must not add a default
        same-stop change, and the legal (later) journey must be returned instead of an error."""
        g = g_with("OXD", ("t1", (("O", 0, 0), ("X", 100, 100)), "underground"),
                   ("t2", (("X", 200, 200), ("D", 300, 300)), "underground"),
                   ("direct", (("O", 0, 0), ("D", 900, 900)), "underground"))
        g.prohibited_transfers.add(("X", "X"))
        res = plan_collective_journey(CompiledTimetableIndex.build(g), (req("A", "O", "D"),))
        self.assertEqual(res.status, "ok", res.conflicts)
        self.assertEqual(res.baselines["A"].arrival_sec, 900)


# --- 2. Independent replay -----------------------------------------------------------------


class ReplayClosureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.g = g_with("OXYD", ("t1", (("O", 0, 0), ("X", 600, 600)), "underground"),
                        ("t2", (("Y", 720, 720), ("D", 1200, 1200)), "underground"))
        # Walking X->Y takes 60 s, but boarding at Y needs 300 s after arriving at X
        self.g.add_transfer(TransferEdge("X", "Y", 300, 60, "feed_transfer_rule", "published"))
        self.l1 = build_ride_leg(self.g, self.g.trips["t1"], 0, 1)
        self.l2 = build_ride_leg(self.g, self.g.trips["t2"], 0, 1)

    def test_walk_leg_cannot_bypass_the_boarding_minimum(self) -> None:
        walk = TransferLeg("walk", "X", "Y", 600, 660, 60, 300, "feed_transfer_rule", "published")
        res = replay_journey(self.g, req("A", "O", "D"), IndividualJourney("A", 0, 0, 1200, (self.l1, walk, self.l2)))
        self.assertFalse(res.ok)

    def test_leg_claims_must_match_the_graph(self) -> None:
        g = g_with("OXYD", ("t1", (("O", 0, 0), ("X", 100, 100)), "underground"),
                   ("t2", (("Y", 500, 500), ("D", 900, 900)), "underground"),
                   ("t3", (("O", 0, 0), ("X", 100, 100), ("D", 400, 400)), "underground"))
        g.add_transfer(TransferEdge("X", "Y", 120, 120, "feed_transfer_rule", "published"))
        r = req("A", "O", "D")
        l1, l2 = build_ride_leg(g, g.trips["t1"], 0, 1), build_ride_leg(g, g.trips["t2"], 0, 1)
        honest = TransferLeg("transfer", "X", "Y", 100, 220, 120, 120, "feed_transfer_rule", "published")
        self.assertTrue(replay_journey(g, r, IndividualJourney("A", 0, 0, 900, (l1, honest, l2))).ok)
        upgraded = replace(honest, provenance="station_specific_measured", certainty="verified")
        self.assertFalse(replay_journey(g, r, IndividualJourney("A", 0, 0, 900, (l1, upgraded, l2))).ok)
        through = build_ride_leg(g, g.trips["t3"], 0, 2)
        self.assertTrue(replay_journey(g, r, IndividualJourney("A", 0, 0, 400, (through,))).ok)
        skipped = replace(through, atoms=through.atoms[:1])  # lists only part of the ride
        self.assertFalse(replay_journey(g, r, IndividualJourney("A", 0, 0, 400, (skipped,))).ok)

    def test_origin_departure_time_must_match_the_first_step(self) -> None:
        g = g_with("OD", ("t", (("O", 300, 300), ("D", 900, 900)), "underground"))
        leg = build_ride_leg(g, g.trips["t"], 0, 1)
        for leave in (0, 400):
            res = replay_journey(g, req("A", "O", "D"), IndividualJourney("A", 0, leave, 900, (leg,)))
            self.assertFalse(res.ok, leave)
        self.assertTrue(replay_journey(g, req("A", "O", "D"), IndividualJourney("A", 0, 300, 900, (leg,))).ok)

    def test_traveller_already_at_destination_is_fine(self) -> None:
        g = g_with("OD", ("t", (("O", 0, 0), ("D", 600, 600)), "underground"))
        idx = CompiledTimetableIndex.build(g)
        res = plan_collective_journey(idx, (req("A", "D", "D", ready=100),))
        self.assertEqual(res.status, "ok", res.conflicts)
        self.assertEqual(res.baselines["A"].arrival_sec, 100)
        pair = plan_collective_journey(idx, (req("A", "O", "D"), req("B", "O", "O")))
        self.assertNotEqual(pair.status, "search_error", pair.conflicts)

    def test_missing_shared_interval_and_fabricated_event_are_rejected(self) -> None:
        g = g_with("OXD", ("t", (("O", 0, 0), ("X", 300, 300), ("D", 600, 600)), "underground"))
        tr = g.trips["t"]
        a = IndividualJourney("A", 0, 0, 600, (build_ride_leg(g, tr, 0, 2),))
        b = IndividualJourney("B", 0, 0, 300, (build_ride_leg(g, tr, 0, 1),))
        reqs = {"A": req("A", "O", "D"), "B": req("B", "O", "X")}
        iv, ev = extract_shared_intervals_and_events(g, {"A": a, "B": b})
        honest = CollectivePlan({"A": a, "B": b}, {"A": a, "B": b}, iv, ev)
        self.assertTrue(replay_plan(g, reqs, honest).ok, replay_plan(g, reqs, honest).reasons)
        self.assertFalse(replay_plan(g, reqs, replace(honest, shared_intervals=())).ok)
        fake = CoordinationEvent("split", "O", 0, ("A",), ("B",), "t", "invented")
        self.assertFalse(replay_plan(g, reqs, replace(honest, events=ev + (fake,))).ok)
        self.assertFalse(replay_plan(g, reqs, replace(honest, events=())).ok)

    def test_fragile_assumed_change_is_not_hidden_by_a_tighter_published_one(self) -> None:
        g = g_with("OXYZD", ("t1", (("O", 0, 0), ("X", 100, 100)), "underground"),
                   ("t2", (("Y", 400, 400), ("Z", 500, 500)), "underground"),
                   ("t3", (("Z", 800, 800), ("D", 900, 900)), "national-rail"))
        g.add_transfer(TransferEdge("X", "Y", 240, 240, "hub_interchange_policy", "assumed"))  # 60 s spare
        g.add_transfer(TransferEdge("Z", "Z", 300, 0, "feed_transfer_rule", "published"))      # 0 s spare
        res = plan_collective_journey(CompiledTimetableIndex.build(g), (req("A", "O", "D"),))
        plan = res.recommended_by_category["Balanced"]
        comp = plan.comparison["A"]
        self.assertEqual(comp.tightest_connection[2], "published")
        self.assertTrue(comp.fragile)
        self.assertEqual(comp.fragile_connections, ((60, "Y", "assumed"),))
        self.assertIn("60s spare at Y (assumed time)", plan.explanation)
        # The comparison's connections and saving are checked by replay, not trusted
        reqs = {"A": req("A", "O", "D")}
        self.assertTrue(replay_plan(g, reqs, plan).ok, replay_plan(g, reqs, plan).reasons)
        for bad in (replace(comp, connections=comp.connections[:1]),
                    replace(comp, saving_pence=(comp.saving_pence or 0) + 100)):
            self.assertFalse(replay_plan(g, reqs, replace(plan, comparison={"A": bad})).ok)


# --- 3. Travellers already aboard -----------------------------------------------------------


class OnboardClosureTests(unittest.TestCase):
    def setUp(self) -> None:
        # Both travellers are on t (O 0 -> X 600 -> D 900), asked at t=300 with X next
        self.g = g_with("OXDE", ("t", (("O", 0, 0), ("X", 600, 600), ("D", 900, 900)), "underground"),
                        ("e", (("X", 700, 700), ("E", 1000, 1000)), "underground"))
        self.g.add_transfer(TransferEdge("X", "X", 60, 0, "same_platform", "verified"))
        self.idx = CompiledTimetableIndex.build(self.g)
        self.a = TravellerRequest("A", (), (AccessStop("E"),), 300, onboard=OnboardState("t", 2))
        self.b = TravellerRequest("B", (), (AccessStop("D"),), 300, onboard=OnboardState("t", 2))

    def test_history_does_not_count_as_future_shared_time(self) -> None:
        res = plan_collective_journey(self.idx, (self.a, self.b))
        self.assertTrue(res.frontier, res.conflicts)
        for p in res.frontier:
            self.assertEqual(p.accompanied_person_moving_sec, 2 * 300)  # only 300..600 is future

    def test_future_riding_together_does_satisfy_a_companion_requirement(self) -> None:
        lock = CompanionConstraint(("A", "B"), min_shared_sec=300)
        res = plan_collective_journey(self.idx, (self.a, self.b), (lock,))
        self.assertEqual(res.status, "ok", res.conflicts)

    def test_movements_before_the_request_are_dropped_and_the_current_one_clipped(self) -> None:
        tr = self.g.trips["t"]
        j = IndividualJourney("A", 700, 700, 900, (build_ride_leg(self.g, tr, 0, 2),))  # asked between X and D
        self.assertEqual([(a.from_stop_id, a.departure_sec, a.arrival_sec) for a in j.ride_atoms], [("X", 700, 900)])
        self.assertEqual(j.riding_sec, 200)

    def test_history_cannot_satisfy_a_companion_requirement(self) -> None:
        lock = CompanionConstraint(("A", "B"), min_shared_sec=400)  # 300 s of future riding together
        res = plan_collective_journey(self.idx, (self.a, self.b), (lock,))
        self.assertNotEqual(res.status, "ok")

    def test_request_needs_one_moment_nobody_is_ready_before(self) -> None:
        early = req("C", "O", "D", ready=0)  # would already be riding t when A asks at 300
        res = plan_collective_journey(self.idx, (self.a, early))
        self.assertEqual(res.status, "unsupported_request")
        later_ask = replace(self.b, ready_time_sec=400)
        self.assertEqual(plan_collective_journey(self.idx, (self.a, later_ask)).status, "unsupported_request")

    def test_group_plans_never_price_an_onboard_traveller(self) -> None:
        c = req("C", "X", "D", ready=300)
        res = plan_collective_journey(self.idx, (self.a, c), menu_search="always")
        for p in res.frontier:
            self.assertIsNone(p.journeys["A"].fare.amount_pence)


# --- 4. Cheapest and comparison integrity ---------------------------------------------------


class ComparisonClosureTests(unittest.TestCase):
    def test_zone1_mask_is_not_crossed_by_staying_aboard(self) -> None:
        g = g_with("PXYZW", ("t", (("P", 0, 0), ("X", 100, 100), ("Y", 200, 200), ("Z", 300, 300),
                                   ("W", 400, 400)), "underground"), zones={"Y": (1,)})
        idx = CompiledTimetableIndex.build(g)
        res = forward_earliest(idx, "A", origin_states((AccessStop("P"),), 0), {"W": 0}, 0,
                               mask=fare_class_mask(idx, "avoid_zone_1"))
        if res.journey is not None:
            self.assertFalse(any(a.to_stop_id == "Y" or a.from_stop_id == "Y" for a in res.journey.ride_atoms))

    def test_masked_search_reconstructs_rides_ended_before_the_mask_and_reboardings(self) -> None:
        """Found on the London rerun: dropping a trip at a masked movement also dropped the
        boarding record an earlier ride on it needed (KeyError), and boarding the same trip
        again after the mask would have rewritten that earlier ride."""
        g = g_with("ABZCDE",
                   ("T", (("A", 0, 0), ("B", 100, 100), ("Z", 200, 200), ("C", 300, 320), ("D", 400, 400)),
                    "underground"),
                   ("u", (("B", 170, 170), ("C", 250, 250)), "bus"),
                   ("v", (("B", 300, 300), ("E", 400, 400)), "bus"), zones={"Z": (1,)})
        idx = CompiledTimetableIndex.build(g)
        mask = fare_class_mask(idx, "avoid_zone_1")
        for dest, rides in (("E", ["T", "v"]), ("D", ["T", "u", "T"])):
            r = req("X", "A", dest)
            res = forward_earliest(idx, "X", origin_states(r.origins, 0), {dest: 0}, 0, ready_time_sec=0, mask=mask)
            self.assertIsNotNone(res.journey, dest)
            self.assertEqual([s.trip_id for s in res.journey.steps if isinstance(s, RideLeg)], rides)
            self.assertFalse(any("Z" in (a.from_stop_id, a.to_stop_id) for a in res.journey.ride_atoms))
            rep = replay_journey(g, r, res.journey)
            self.assertTrue(rep.ok, rep.reasons)

    def test_tied_journey_found_only_by_the_group_search_enters_the_comparison(self) -> None:
        """B's three tied 2-ride routes all reach D at 900. The one via U (national rail, unzoned,
        so unpriced) is found by none of the tie searches (earliest departure finds P, latest
        departure Q, every fare class P), but the group plan uses it to ride with A, so B's
        saving must be withheld."""
        g = g_with("OPUQDE",
                   ("p1", (("O", 0, 0), ("P", 100, 100)), "underground"),
                   ("p2", (("P", 200, 200), ("D", 900, 900)), "underground"),
                   ("u1", (("O", 0, 0), ("U", 400, 400)), "national-rail"),
                   ("u2", (("U", 500, 500), ("D", 900, 900)), "national-rail"),
                   ("ue", (("U", 520, 520), ("E", 900, 900)), "national-rail"),
                   ("q1", (("O", 100, 100), ("Q", 200, 200)), "underground"),
                   ("q2", (("Q", 300, 300), ("D", 900, 900)), "underground"),
                   zones={"U": ()})
        for s in "PUQ":
            g.add_transfer(TransferEdge(s, s, 60, 0, "same_platform", "verified"))
        res = plan_collective_journey(CompiledTimetableIndex.build(g),
                                      (req("A", "O", "E", max_detour_sec=600), req("B", "O", "D", max_detour_sec=600)))
        plan = res.recommended_by_category["Balanced"]
        self.assertTrue(any(s.trip_id == "u1" for s in plan.journeys["B"].steps if isinstance(s, RideLeg)))
        self.assertIsNone(plan.comparison["B"].saving_pence)
        self.assertGreater(plan.comparison["B"].baseline_ties_unpriced, 0)


    def test_one_unknown_fare_imputation_for_ranking_and_fallback(self) -> None:
        """Balanced selection imputed unknown fares from useful plans only, the fallback from all
        plans, so the two could disagree. P1 hides B's fare; a short-sharing plan P3 shows B can
        cost 900p. Imputing 900p for P1 makes P2 the Balanced choice under the one shared rule."""
        from unison.models import FareEstimate
        from unison.recommendations import balanced_score, categorise_collective_plans, pessimistic_fares

        g = g_with("OXD", ("a1", (("O", 0, 0), ("D", 600, 600)), "underground"),
                   ("b1", (("O", 0, 0), ("D", 600, 600)), "underground"),
                   ("s", (("O", 0, 0), ("D", 600, 600)), "underground"),
                   ("s2", (("O", 0, 0), ("D", 660, 660)), "underground"),
                   ("short", (("O", 0, 0), ("X", 120, 120)), "underground"),
                   ("x", (("X", 240, 240), ("D", 600, 600)), "underground"),
                   ("x2", (("X", 250, 250), ("D", 600, 600)), "underground"))
        tr = g.trips

        def j(t, legs, fare):
            legs = [build_ride_leg(g, tr[n], 0, len(tr[n].calls) - 1) for n in legs]
            est = FareEstimate(fare, "verified_tariff" if fare is not None else "partial_or_unknown", "test")
            return IndividualJourney(t, 0, 0, legs[-1].arrival_sec, tuple(legs), fare=est)

        base = {"A": j("A", ["a1"], 300), "B": j("B", ["b1"], 300)}

        def plan(ja, jb):
            iv, ev = extract_shared_intervals_and_events(g, {"A": ja, "B": jb})
            return CollectivePlan({"A": ja, "B": jb}, base, iv, ev)

        p1 = plan(j("A", ["s"], 300), j("B", ["s"], None))
        p2 = plan(j("A", ["s2"], 300), j("B", ["s2"], 300))
        p3 = plan(j("A", ["short", "x"], 300), j("B", ["short", "x2"], 900))  # 2 min together: not useful
        self.assertLess(p3.longest_continuous_shared_sec, 300)
        frontier = [p1, p2, p3]
        worst = pessimistic_fares(frontier)
        chosen, _ = categorise_collective_plans(frontier, pessimistic_fare=worst)
        self.assertEqual(chosen["Balanced"].journeys["B"].steps[0].trip_id, "s2")
        self.assertGreater(balanced_score(chosen["Balanced"], worst), balanced_score(p1, worst))
        default, _ = categorise_collective_plans(frontier)  # defaults to the same frontier-wide map
        self.assertEqual(default["Balanced"].journeys["B"].steps[0].trip_id, "s2")


# --- 5. Strict companions in compressed optimisation ---------------------------------------


class CompressedLockTests(unittest.TestCase):
    def test_shared_riding_inside_a_locked_group_counts(self) -> None:
        g = g_with("OMDE", ("long", (("O", 0, 0), ("M", 120, 120), ("D", 600, 600)), "underground"),
                   ("m2", (("M", 200, 200), ("D", 600, 600)), "underground"),
                   ("c", (("O", 0, 0), ("E", 300, 300)), "underground"))
        tr = g.trips

        def j(t, legs, arr):
            return IndividualJourney(t, 0, 0, arr, tuple(legs))

        together = j("B", [build_ride_leg(g, tr["long"], 0, 2)], 600)
        apart = j("B", [build_ride_leg(g, tr["long"], 0, 1),
                        TransferLeg("transfer", "M", "M", 120, 180, 0, 60), build_ride_leg(g, tr["m2"], 0, 1)], 600)
        a = j("A", [build_ride_leg(g, tr["long"], 0, 2)], 600)
        c = j("C", [build_ride_leg(g, tr["c"], 0, 1)], 300)
        base = {"A": a, "B": together, "C": c}
        layers = [(("A", "B"), [(a, apart), (a, together)]), (("C",), [(c,)])]
        best, _ = _combine_layers_dp(layers, base, "max_together")
        self.assertIs(best["B"], together)


if __name__ == "__main__":
    unittest.main()
