"""Engineering 4.5: tests that isolate rules layered behind other checks.

The mutation check (experiments/07_integrity_closure/mutations.py) found rules that no test
noticed when disabled, because another layer still caught the case (the planner's contract check
and replay's, events derived separately from ride_atoms) or because the fixture did not reach
the rule (a fare-class plan supplying the split tree's lost plan, a comparator that did not
double back). Each test here exercises one rule directly.
"""

from __future__ import annotations

from dataclasses import replace
import unittest

from oracle_fixtures import fx
from scenario_adapter import compare, to_production
from unison.models import CompanionConstraint, IndividualJourney, TransferLeg
from unison.routing.collective import _priced, _satisfies_constraint, plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex, build_ride_leg
from unison.routing.split_tree import SplitTreeSolver
from unison.validation import ComparatorEvidence, contract_problems, finalise_plan, replay_journey


def clean(rep: dict) -> list:
    return [k for k in ("invalid", "inadmissible", "false_proof", "false_unreachable", "wrong_instructions",
                        "dismissed_useful") if rep[k]]


class SplitTreeHistoryBanTests(unittest.TestCase):
    def test_the_split_tree_itself_keeps_the_history_that_does_not_double_back(self) -> None:
        # Both prefixes board s at Y and can only part after its one movement Y-X. Through Z (train,
        # then a walk to Y) shares more, but 0's onward leg X-Z-E would return to Z; through Y it
        # would not. Banning 0's split there for every history loses the plan through Y.
        raw = fx({"p1": ("OY", 0, 100), "q1": ("OZ", 0, 150), "s": ("YX", 250, 400),
                  "r": ("XZE", 500, 600, 700)}, ["OE", "OX"], "YX", changes=[("Z", "Y", 50, 50)])
        g, travellers, _ = to_production(raw)
        solver = SplitTreeSolver(CompiledTimetableIndex.build(g), travellers, revisit_exempt=set())
        res = solver.solve()
        outcomes = {(tuple(p.journeys[t].arrival_sec for t in ("0", "1")), p.accompanied_person_moving_sec)
                    for p in res.plans}
        self.assertIn(((700, 400), 500), outcomes)
        self.assertTrue(solver.banned)  # the history through Z was banned, and only that history
        # The plan could also arise from two solo journeys that happen to coincide; the search
        # itself must keep the joint outcome through Y (500 s shared by the block).
        joint = {(o.arrivals, o.shared) for o in solver._solve(solver.ids, ("origin",), 0)}
        self.assertIn(((700, 400), 500), joint)


class DoublingBackExemptionTests(unittest.TestCase):
    def test_a_looping_comparator_does_not_licence_looping_when_a_tie_does_not_loop(self) -> None:
        # t loops O-Y-Z-Y-D; riding it through is 0's most practical earliest journey (no change) but
        # returns to Y. Alighting at Y for q is a tie that does not. 1 rides t to Z.
        raw = fx({"t": ("OYZYD", 0, 100, 200, 300, 400), "q": ("YD", 250, 400)}, ["OD", "OZ"], "Y")
        raw["stops"]["Y"] = "Y"
        rep = compare(raw)
        self.assertEqual(clean(rep), [])
        self.assertIn((400, 200, -200), rep["found"])


class StartStopHistoryTests(unittest.TestCase):
    def test_walking_away_and_riding_back_through_the_start_with_staggered_readiness(self) -> None:
        raw = fx({"a": ("AE", 300, 480), "b": ("EB", 560, 620)}, [("E", "B", 0, None, 0), ("E", "B", 10, None, 0)],
                 "E", changes=[("E", "A", 120, 120)])
        rep = compare(raw)
        self.assertEqual(rep["inadmissible"], [])
        self.assertEqual(clean(rep), [])


class StartStopRevisitTests(unittest.TestCase):
    def test_leaving_the_start_on_foot_and_riding_back_through_it_doubles_back(self) -> None:
        from unison.validation import revisits_station
        g, _, _ = to_production(fx({"a": ("AE", 300, 480), "b": ("EB", 560, 620)}, ["EB"], "E",
                                   changes=[("E", "A", 120, 120)]))
        walk = TransferLeg("transfer", "E", "A", 0, 120, 120, 120, "feed_transfer_rule", "published")
        change = TransferLeg("transfer", "E", "E", 480, 480, 0, 0, "feed_transfer_rule", "published")
        loop = IndividualJourney("0", 0, 0, 620, (walk, build_ride_leg(g, g.trips["a"], 0, 1), change,
                                                  build_ride_leg(g, g.trips["b"], 0, 1)))
        self.assertTrue(revisits_station(g, loop))
        direct = IndividualJourney("0", 0, 560, 620, (build_ride_leg(g, g.trips["b"], 0, 1),))
        self.assertFalse(revisits_station(g, direct))


class CandidateAdmissionTests(unittest.TestCase):
    """P5 (review F8): useful candidates must not be lost before ranking."""

    # A and F share J from P. A's destination is reached from C6 by bus W; riding on to C7 and back
    # by K also makes W (a tie that doubles back). A's own earliest journey is bus Q. The latest
    # tied exit from J is C7; only the tied exit before it gives A a shareable journey.
    ANALOGUE = fx({"J": ("PRSTUV", 0, 200, 400, 500, 600, 700), "W": ("SA", 550, 900), "K": ("TS", 510, 540),
                   "Q": ("PA", 50, 900)}, ["PA", "PV"], "ST")

    def test_tied_exit_before_a_doubling_back_one_is_offered(self) -> None:
        rep = compare(self.ANALOGUE)
        self.assertEqual(clean(rep), [])
        self.assertIn((900, 700, -800), rep["found"])

    def test_no_menu_slot_goes_to_a_journey_that_doubles_back(self) -> None:
        from unison.validation import revisits_station
        # a companion requirement makes the planner build run-anchored menus (tie pool included)
        raw = fx({"t": ("OYZYD", 0, 100, 200, 300, 400), "q": ("YD", 250, 400)}, ["OD", "OZ"], "Y",
                 locks=(((0, 1), 60, None),))
        g, travellers, cons = to_production(raw)
        trace: dict = {}
        plan_collective_journey(CompiledTimetableIndex.build(g), travellers, cons, trace=trace)
        self.assertTrue(trace.get("menus"))
        self.assertFalse([j for j in trace["menus"]["0"] if revisits_station(g, j)])


class ExitDiversityTests(unittest.TestCase):
    def test_journeys_via_a_run_offer_the_admissible_tied_exit(self) -> None:
        from unison.routing.exact import journeys_via_trip, origin_states, traveller_bounds
        from unison.validation import revisits_station
        g, travellers, _ = to_production(CandidateAdmissionTests.ANALOGUE)
        index = CompiledTimetableIndex.build(g)
        a = travellers[0]
        dest = {d.stop_id: d.walk_seconds for d in a.destinations}
        b = traveller_bounds(index, "0", origin_states(a.origins, 0), dest, 0, a.max_detour_sec, 7200)
        js = journeys_via_trip(index, "0", b, b.reach, "J", dest, 0, admissible=lambda j: not revisits_station(g, j))
        exits = {next(x.to_stop_id for x in j.steps if getattr(x, "trip_id", "") == "J") for j in js}
        self.assertIn("S", exits)  # the tied exit before the doubling-back one


class DominanceSpareTests(unittest.TestCase):
    def test_less_spare_on_weak_changes_never_dominates_whatever_else_it_gains(self) -> None:
        from unison.recommendations import _plan_dominates
        sturdy = ((600,), (500,), 1, 300, 0, 300, (300,), False, 0, 240, ())
        busy = ((600,), (500,), 1, 600, 0, 600, (300,), False, 0, 30, ())  # more company, 30 s spare
        self.assertFalse(_plan_dominates(busy, sturdy))
        self.assertFalse(_plan_dominates(sturdy, busy))


class MenuPriceEvidenceTests(unittest.TestCase):
    def test_approximate_prices_do_not_change_which_journeys_a_capped_menu_keeps(self) -> None:
        import unison.routing.collective as col
        from unison.models import FareEstimate
        runs = {f"r{i:02d}": ("PQRD", 10 * i, 10 * i + 200, 10 * i + 400, 10 * i + 600) for i in range(40)}
        raw = fx(runs, [("P", "D", 0, None, 0), ("Q", "D", 0, None, 0)], "QR", locks=(((0, 1), 60, None),))
        g, travellers, cons = to_production(raw)
        index = CompiledTimetableIndex.build(g)
        real = col.evaluate_journey_fare
        menus = []
        for seed in (1, 2):
            def approx(g_, j, r, seed=seed):
                trips = [x.trip_id for x in j.steps if getattr(x, "trip_id", "")]
                return FareEstimate((hash((seed, tuple(trips))) % 900) + 100, "rule_estimated", "approximation")
            col.evaluate_journey_fare = approx
            try:
                trace: dict = {}
                plan_collective_journey(index, travellers, cons, trace=trace)
            finally:
                col.evaluate_journey_fare = real
            self.assertGreater(len(trace["raw"]["0"]), col.MENU_LIMIT)  # the cap binds
            menus.append({t: sorted(col._action_key(j) for j in js) for t, js in trace["menus"].items()})
        self.assertEqual(menus[0], menus[1])


class ReadyMomentTests(unittest.TestCase):
    def test_ride_atoms_keep_a_zero_second_movement_leaving_at_the_ready_moment(self) -> None:
        g, _, _ = to_production(fx({"t": ("EAB", 250, 250, 490)}, ["EB"]))
        j = IndividualJourney("0", 250, 250, 490, (build_ride_leg(g, g.trips["t"], 0, 2),))
        self.assertEqual([(a.from_stop_id, a.to_stop_id) for a in j.ride_atoms], [("E", "A"), ("A", "B")])
        past = IndividualJourney("0", 260, 260, 490, (build_ride_leg(g, g.trips["t"], 0, 2),))
        self.assertEqual([(a.from_stop_id, a.to_stop_id) for a in past.ride_atoms], [("A", "B")])


class ContractLayerTests(unittest.TestCase):
    """Each contract check, planner side and replay side, on hand-built journeys."""

    def setUp(self) -> None:
        raw = fx({"t": ("OXD", 100, 300, 500), "u": ("XD", 700, 900)}, ["OD", ("O", "X", 0, None, 120)], "X")
        self.g, travellers, _ = to_production(raw)
        self.reqs = {r.traveller_id: r for r in travellers}
        tr = self.g.trips
        self.recipient = IndividualJourney("1", 0, 100, 420, (
            build_ride_leg(self.g, tr["t"], 0, 1), TransferLeg("egress", "X", "DESTINATION", 300, 420, 120, 120)))
        self.through = IndividualJourney("0", 0, 100, 500, (build_ride_leg(self.g, tr["t"], 0, 2),))
        change = TransferLeg("transfer", "X", "X", 300, 300, 0, 0, "feed_transfer_rule", "published")
        self.handed = IndividualJourney("0", 0, 100, 900, (build_ride_leg(self.g, tr["t"], 0, 1), change,
                                                           build_ride_leg(self.g, tr["u"], 0, 1)))
        walk = TransferLeg("escort", "X", "X", 300, 540, 240, 240, "street_walk_estimate", "estimated")
        self.delivered = IndividualJourney("0", 0, 100, 900, (build_ride_leg(self.g, tr["t"], 0, 1), walk,
                                                              build_ride_leg(self.g, tr["u"], 0, 1)))

    def check(self, escort: IndividualJourney, mode: str) -> tuple[bool, list[str]]:
        c = CompanionConstraint(("0", "1"), mode, "1", 120)
        jmap = {"0": escort, "1": self.recipient}
        members = {t: replay_journey(self.g, self.reqs[t], j) for t, j in jmap.items()}
        self.assertTrue(all(m.ok for m in members.values()), [m.reasons for m in members.values()])
        riders, duration = {}, {}
        for t, m in members.items():
            for trip, seq, dep, arr in m.movements:
                riders.setdefault((trip, seq), set()).add(t)
                duration[(trip, seq)] = arr - dep
        return _satisfies_constraint(jmap, self.g, c), contract_problems(c, members, riders, duration)

    def test_staying_aboard_fails_handover_on_both_sides(self) -> None:
        for mode in ("station_handoff", "escort_to_destination"):
            planner, replay = self.check(self.through, mode)
            self.assertFalse(planner, mode)
            self.assertTrue(replay, mode)
        self.assertEqual(self.check(self.through, "final_ride"), (True, []))

    def test_getting_off_without_the_walk_is_a_handover_not_delivery(self) -> None:
        self.assertEqual(self.check(self.handed, "station_handoff"), (True, []))
        planner, replay = self.check(self.handed, "escort_to_destination")
        self.assertFalse(planner)
        self.assertTrue(replay)

    def test_the_walk_to_the_door_and_back_is_delivery(self) -> None:
        self.assertEqual(self.check(self.delivered, "escort_to_destination"), (True, []))
        short = replace(self.delivered, steps=(self.delivered.steps[0], replace(self.delivered.steps[1], end_sec=480,
                                                                                    walk_seconds=180),
                                               self.delivered.steps[2]))
        planner, replay = self.check(short, "escort_to_destination")
        self.assertFalse(planner)
        self.assertTrue(replay)


class FinalGateEvidenceTests(unittest.TestCase):
    def test_a_different_valid_comparator_than_the_fixed_one_is_rejected(self) -> None:
        # Two identical-looking earliest journeys for 0 (t and t2 both O 100 -> D 700, same fare):
        # the plan cites one, the evidence fixed the other. Nothing else differs.
        raw = fx({"t": ("OXD", 100, 500, 700), "t2": ("OXD", 100, 500, 700), "u": ("XE", 600, 900)}, ["OD", "OE"], "X")
        g, travellers, cons = to_production(raw)
        res = plan_collective_journey(CompiledTimetableIndex.build(g), travellers, cons)
        plan = res.recommended_by_category["Balanced"]
        reqs = {t.traveller_id: t for t in travellers}
        tr = g.trips
        other = "t2" if any(getattr(s, "trip_id", "") == "t" for s in plan.baselines["0"].steps) else "t"
        alt = _priced(g, IndividualJourney("0", 0, 100, 700, (build_ride_leg(g, tr[other], 0, 2),)), reqs["0"])
        ev = {t: ComparatorEvidence(t, plan.baselines[t], c.baseline_tie_fares, c.baseline_ties_unpriced,
                                    c.cheaper_solo, "v") for t, c in plan.comparison.items()}
        deadlines = {t: j.arrival_sec + 900 for t, j in plan.baselines.items()}
        price = lambda j, r: _priced(g, j, r).fare  # noqa: E731
        self.assertEqual(finalise_plan(g, reqs, plan, cons, deadlines, ev, price), [])
        moved = {**ev, "0": replace(ev["0"], baseline=alt)}
        self.assertTrue(finalise_plan(g, reqs, plan, cons, deadlines, moved, price))


if __name__ == "__main__":
    unittest.main()
