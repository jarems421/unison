"""Engineering 4.5 P3: companion contracts, actions and events, continuity and the final gate.

F2: a rider staying seated across a link was told to alight with someone who finished. F3: a
misspelled mode became ordinary sharing and "escort" checked only the last ride, not delivery.
F4: continuity was measured inside fixed-membership pieces, so a third rider joining broke a pair's
continuous ride. F7: replay checked only some comparison fields. Each case is checked against the
independent oracle where it applies.
"""

from __future__ import annotations

from dataclasses import replace
import unittest

import oracle_events as oracle
from oracle_fixtures import FIXTURES, fx
from scenario_adapter import compare, to_production
from unison.models import CompanionConstraint, CoordinationEvent, InSeatLink, pair_continuous_sec
from unison.routing.collective import _priced, plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex
from unison.validation import ComparatorEvidence, finalise_plan, replay_plan


def plan(raw, **kw):
    kw.setdefault("allow_delivery", True)  # this file exercises the delivery machinery, refused in the trial (C1)
    g, travellers, cons = to_production(raw)
    return g, travellers, cons, plan_collective_journey(CompiledTimetableIndex.build(g), travellers, cons, **kw)


def clean(rep: dict) -> list:
    return [k for k in ("invalid", "inadmissible", "false_proof", "false_unreachable", "wrong_instructions",
                        "dismissed_useful") if rep[k]]


class ThroughServiceInstructionTests(unittest.TestCase):
    """F2: actions come from each person's own predecessor and successor calls."""

    def events(self, raw) -> list:
        _, _, _, res = plan(raw)
        self.assertEqual(res.status, "ok", res.conflicts)
        return [(e.kind, e.stop_id, e.physical_run_id, e.staying_aboard, e.joining_or_alighting)
                for e in res.recommended_by_category["Balanced"].events]

    def test_through_rider_stays_seated_while_the_other_alights(self) -> None:
        self.assertEqual(self.events(FIXTURES["linked"]), [("split", "X", "t", ("0",), ("1",))])
        self.assertEqual(clean(compare(FIXTURES["through"])), [])

    def test_both_linked_riders_continuing_is_not_an_event(self) -> None:
        raw = fx({"t": ("OX", 100, 500), "u": ("XD", 510, 900)}, ["OD", "OD"], links={("t", 1): [("u", 0)]})
        self.assertEqual(self.events(raw), [])
        self.assertEqual(clean(compare(raw)), [])

    def test_division_without_set_down_parts_the_riders_seated(self) -> None:
        # t divides at X: its front portion goes on to D, the rear portion continues as u to E.
        raw = fx({"t": ("OXD", 100, 500, 900), "u": ("XE", 510, 950)}, ["OD", "OE"],
                 links={("t", 1): [("u", 0)]}, no_drop={("t", 1)})
        self.assertEqual(self.events(raw), [("divide", "X", "t", ("0",), ("1",))])
        self.assertEqual(clean(compare(raw)), [])

    def test_stay_aboard_versus_alight_and_reboard(self) -> None:
        stay = fx({"t": ("OXD", 100, 500, 900)}, ["OD", "OX"])
        self.assertEqual(self.events(stay), [("split", "X", "t", ("0",), ("1",))])

    def test_corrupted_events_are_rejected(self) -> None:
        g, travellers, cons, res = plan(FIXTURES["linked"])
        p = res.recommended_by_category["Balanced"]
        reqs = {t.traveller_id: t for t in travellers}
        (ev,) = p.events
        self.assertTrue(replay_plan(g, reqs, p, cons).ok)
        corrupt = {
            "vehicle": replace(ev, physical_run_id="u"),
            "stop": replace(ev, stop_id="O"),
            "time": replace(ev, time_sec=ev.time_sec + 1),
            "roles swapped": replace(ev, staying_aboard=ev.joining_or_alighting, joining_or_alighting=ev.staying_aboard),
            "both told to alight": CoordinationEvent("handover", ev.stop_id, ev.time_sec, (), ("0", "1"),
                                                     ev.physical_run_id, "both alight"),
            "kind": replace(ev, kind="divide"),
        }
        for name, bad in corrupt.items():
            with self.subTest(name):
                self.assertFalse(replay_plan(g, reqs, replace(p, events=(bad,)), cons).ok)
        self.assertFalse(replay_plan(g, reqs, replace(p, events=(ev, ev)), cons).ok)  # multiplicity
        self.assertFalse(replay_plan(g, reqs, replace(p, events=()), cons).ok)


class CompanionRequestValidationTests(unittest.TestCase):
    """F3: a request is validated, never reinterpreted."""

    def status(self, *cons, travellers=None) -> tuple[str, tuple]:
        raw = fx({"t": ("OXD", 100, 300, 500)}, ["OD", "OX", "XD"])
        g, trav, _ = to_production(raw)
        res = plan_collective_journey(CompiledTimetableIndex.build(g), travellers or trav, cons)
        return res.status, res.conflicts

    def test_malformed_requests_are_refused(self) -> None:
        cases = {
            "unknown mode": CompanionConstraint(("0", "1"), "misspelled", "1"),
            "unknown measure": CompanionConstraint(("0", "1"), measure="mostly"),
            "same person twice": CompanionConstraint(("0", "0", "1")),
            "unknown traveller": CompanionConstraint(("0", "9")),
            "recipient outside": CompanionConstraint(("0", "1"), "escort_to_destination", "2"),
            "recipient missing": CompanionConstraint(("0", "1"), "station_handoff", None),
            "negative time": CompanionConstraint(("0", "1"), min_shared_sec=-5),
            "escort fields on plain sharing": CompanionConstraint(("0", "1"), "shared_segment", "1"),
        }
        for name, c in cases.items():
            with self.subTest(name):
                self.assertEqual(self.status(c)[0], "unsupported_request")
        twice = CompanionConstraint(("0", "1"), min_shared_sec=60)
        self.assertEqual(self.status(twice, replace(twice, traveller_ids=("1", "0")))[0], "unsupported_request")

    def test_duplicate_traveller_ids_and_bad_times_are_refused(self) -> None:
        raw = fx({"t": ("OXD", 100, 300, 500)}, ["OD", "OX"])
        _, trav, _ = to_production(raw)
        self.assertEqual(self.status(travellers=(trav[0], replace(trav[1], traveller_id="0")))[0], "unsupported_request")
        self.assertEqual(self.status(travellers=(trav[0], replace(trav[1], max_detour_sec=-1)))[0], "unsupported_request")


class CompanionContractTests(unittest.TestCase):
    """F3: each mode is its own contract; the planner and replay check it, the oracle agrees."""

    def kinds(self, raw, kind: str, **lock):
        return {**raw, "locks": [{**raw["locks"][0], "kind": kind, **lock}]}

    def test_last_ride_without_handover_is_only_the_weak_relation(self) -> None:
        raw = FIXTURES["escort"]  # 1 leaves at X and walks 600 s; 0 rides on to D
        rep = compare(self.kinds(raw, "final_ride"))
        self.assertEqual(rep["status"], "ok")
        self.assertEqual(clean(rep), [])
        for kind in ("station_handoff", "delivery"):
            with self.subTest(kind):
                rep = compare(self.kinds(raw, kind))
                self.assertNotEqual(rep["status"], "ok")
                self.assertEqual(clean(rep), [])

    def test_delivery_with_a_return_leg_and_onward_travel(self) -> None:
        raw = fx({"t": ("OXD", 100, 300, 500), "u": ("XD", 700, 900)}, ["OD", ("O", "X", 0, None, 120)],
                 locks=(((0, 1), 120, 1),))
        rep = compare(raw)
        self.assertEqual((rep["status"], rep["found"]), ("ok", [(900, 420, -400)]))
        self.assertEqual(clean(rep), [])
        _, _, _, res = plan(raw)
        escort = res.recommended_by_category["Balanced"].journeys["0"]
        legs = [s for s in escort.steps if getattr(s, "kind", "") == "escort"]
        self.assertEqual([(l.from_stop_id, l.start_sec, l.end_sec) for l in legs], [("X", 300, 540)])
        self.assertIn("two journeys", " ".join(escort.fare.notes))

    def test_escort_needs_the_agreed_extra_allowance(self) -> None:
        # walking 1 home costs 0 240 s and makes them 400 s late on u; allowance 0 is not enough
        raw = fx({"t": ("OXD", 100, 300, 500), "u": ("XD", 700, 900)}, ["OD", ("O", "X", 0, None, 120)],
                 locks=(((0, 1), 120, 1),), slack=0)
        self.assertNotEqual(compare(raw)["status"], "ok")
        raw["locks"][0]["extra"] = 400
        rep = compare(raw)
        self.assertEqual(rep["status"], "ok")
        self.assertEqual(clean(rep), [])

    def test_station_handoff_at_the_station(self) -> None:
        raw = fx({"t": ("OXD", 100, 300, 500), "u": ("XD", 700, 900)}, ["OD", ("O", "X", 0, None, 600)], "X",
                 locks=(((0, 1), 120, 1, "station_handoff"),))
        rep = compare(raw)
        self.assertEqual((rep["status"], rep["found"]), ("ok", [(900, 900, -400)]))
        self.assertEqual(clean(rep), [])

    def test_stepping_off_and_straight_back_on_is_not_a_handover(self) -> None:
        raw = fx({"t": ("OXD", 100, 300, 500)}, ["OD", ("O", "X", 0, None, 600)], "X",
                 locks=(((0, 1), 120, 1, "station_handoff"),))
        rep = compare(raw)
        self.assertNotEqual(rep["status"], "ok")
        self.assertEqual(clean(rep), [])

    def test_continuous_measure_rejects_gaps_that_total_enough(self) -> None:
        # both ride t O-X (200 s); 1 changes to s for X-Y; both ride t again Y-D (200 s): 400 s in
        # total, at most 200 s at a stretch
        raw = fx({"t": ("OXYD", 100, 300, 500, 700), "s": ("XY", 320, 480)}, ["OD", "OD"], "XY")
        g, travellers, _ = to_production(raw)
        tr = g.trips
        from unison.models import IndividualJourney, TransferLeg
        from unison.routing.individual import build_ride_leg
        from unison.routing.collective import _satisfies_constraint
        from unison.validation import contract_problems, replay_journey
        a = IndividualJourney("0", 0, 100, 700, (build_ride_leg(g, tr["t"], 0, 3),))
        b = IndividualJourney("1", 0, 100, 700, (
            build_ride_leg(g, tr["t"], 0, 1), TransferLeg("transfer", "X", "X", 300, 300, 0, 0, "feed_transfer_rule", "published"),
            build_ride_leg(g, tr["s"], 0, 1), TransferLeg("transfer", "Y", "Y", 480, 480, 0, 0, "feed_transfer_rule", "published"),
            build_ride_leg(g, tr["t"], 2, 3)))
        reqs = {t.traveller_id: t for t in travellers}
        members = {t: replay_journey(g, reqs[t], j) for t, j in (("0", a), ("1", b))}
        self.assertTrue(all(m.ok for m in members.values()), [m.reasons for m in members.values()])
        riders, duration = {}, {}
        for t, m in members.items():
            for trip, seq, dep, arr in m.movements:
                riders.setdefault((trip, seq), set()).add(t)
                duration[(trip, seq)] = arr - dep
        total = CompanionConstraint(("0", "1"), min_shared_sec=300)
        stretch = replace(total, measure="continuous")
        self.assertTrue(_satisfies_constraint({"0": a, "1": b}, g, total))
        self.assertFalse(_satisfies_constraint({"0": a, "1": b}, g, stretch))
        self.assertEqual(contract_problems(total, members, riders, duration), [])
        self.assertTrue(contract_problems(stretch, members, riders, duration))
        # riding t throughout together satisfies both; a 700 s stretch is impossible but not proven
        res = plan_collective_journey(CompiledTimetableIndex.build(g), travellers, (stretch,))
        self.assertEqual(res.status, "ok")
        for p in res.frontier:
            self.assertGreaterEqual(p.longest_continuous_shared_sec, 300)
        res = plan_collective_journey(CompiledTimetableIndex.build(g), travellers, (replace(stretch, min_shared_sec=700),))
        self.assertEqual(res.status, "no_plan_found")


class ContinuityTests(unittest.TestCase):
    """F4: continuity per pair, across membership changes and links, interrupted by a change."""

    def journeys(self, raw):
        _, _, _, res = plan(raw)
        return res, res.recommended_by_category.get("Balanced")

    def test_pair_stays_continuous_while_a_third_joins(self) -> None:
        res, p = self.journeys(FIXTURES["join"])
        self.assertEqual(res.status, "ok", res.conflicts)
        self.assertEqual(pair_continuous_sec(p.journeys)[("0", "1")], 400)
        self.assertEqual(p.longest_continuous_shared_sec, 400)

    def test_relay_without_a_continuous_pair(self) -> None:
        # 0 and 1 share O-X, 1 and 2 share X-Y, 0 and 2 share Y-D: no pair rides 300 s in one go
        raw = fx({"t": ("OXYD", 100, 300, 500, 700)}, [("O", "X", 0, None, 0), ("O", "Y", 0, None, 0),
                                                         ("X", "D", 0, None, 0)])
        res, p = self.journeys(raw)
        self.assertLess(max(pair_continuous_sec(p.journeys).values()) if p else 0, 600)

    def test_link_keeps_and_a_change_breaks_continuity(self) -> None:
        linked = fx({"t": ("OX", 100, 500), "u": ("XD", 510, 900)}, ["OD", "OD"], links={("t", 1): [("u", 0)]})
        changed = fx({"t": ("OX", 100, 500), "u": ("XD", 510, 900)}, ["OD", "OD"], "X")
        self.assertEqual(self.journeys(linked)[1].longest_continuous_shared_sec, 790)
        self.assertEqual(self.journeys(changed)[1].longest_continuous_shared_sec, 400)

    def test_same_line_different_vehicle_is_not_continuous(self) -> None:
        raw = fx({"t": ("OXD", 100, 300, 500), "t2": ("XD", 320, 520)}, [("O", "D", 0, None, 0), ("O", "D", 0, None, 0)],
                 "X")
        res, p = self.journeys(raw)
        for q in res.frontier:
            split_vehicles = {q.journeys[t].steps[-1].trip_id for t in q.journeys}
            if len(split_vehicles) > 1:
                self.assertLessEqual(q.longest_continuous_shared_sec, 200)

    def test_oracle_and_planner_agree_on_continuity_of_returned_plans(self) -> None:
        for name in ("join", "linked", "cascade", "rejoin", "stagger"):
            with self.subTest(name):
                raw = FIXTURES[name]
                o = oracle.solve(raw)
                _, _, _, res = plan(raw)
                for p in res.frontier:
                    words = {t: None for t in p.journeys}
                    ours = pair_continuous_sec(p.journeys)
                    match = [j for j in o.admissible if j.arrivals == tuple(p.journeys[x["id"]].arrival_sec
                                                                            for x in raw["people"])
                             and -j.vector[-1] == p.accompanied_person_moving_sec]
                    self.assertTrue(match, name)
                    self.assertIn(max(ours.values(), default=0), {max(j.continuous.values(), default=0) for j in match})
                    del words


class FinalGateTests(unittest.TestCase):
    """F7: the final gate re-derives everything a person is shown."""

    def setUp(self) -> None:
        raw = fx({"t": ("OXD", 100, 500, 700), "u": ("XE", 600, 900)}, ["OD", "OE"], "X")
        self.g, travellers, self.cons, res = plan(raw)
        self.reqs = {t.traveller_id: t for t in travellers}
        self.plan = res.recommended_by_category["Balanced"]
        self.ev = {t: ComparatorEvidence(t, self.plan.baselines[t], c.baseline_tie_fares, c.baseline_ties_unpriced,
                                         c.cheaper_solo, "v") for t, c in self.plan.comparison.items()}
        self.deadlines = {t: j.arrival_sec + 900 for t, j in self.plan.baselines.items()}
        self.price = lambda j, r: _priced(self.g, j, r).fare  # noqa: E731

    def gate(self, p, ev=None) -> list[str]:
        return finalise_plan(self.g, self.reqs, p, self.cons, self.deadlines, ev or self.ev, self.price)

    def test_honest_plan_passes(self) -> None:
        self.assertEqual(self.gate(self.plan), [])

    def test_each_corrupted_comparison_field_is_rejected(self) -> None:
        comp = self.plan.comparison["0"]
        corrupt = {"alone_moving_sec": 999999, "baseline_tie_fares": (999999,), "fare_basis": "invented",
                   "baseline_ties_unpriced": 3, "cheaper_solo": (1, 1), "waiting_sec": comp.waiting_sec + 1,
                   "fare_pence": (comp.fare_pence or 0) + 10, "saving_pence": 50, "tightest_connection": (1, "X", "x"),
                   "fragile": not comp.fragile, "companions": (), "extra_time_sec": comp.extra_time_sec + 60,
                   "traveller_id": "1", "connections": ((5, "X", "published"),)}
        for name, value in corrupt.items():
            with self.subTest(name):
                bad = replace(self.plan, comparison={**self.plan.comparison, "0": replace(comp, **{name: value})})
                self.assertTrue(self.gate(bad), name)

    def test_missing_comparison_substituted_traveller_and_baseline_changes(self) -> None:
        self.assertTrue(self.gate(replace(self.plan, comparison={})))
        swapped = {"0": self.plan.comparison["1"], "1": self.plan.comparison["0"]}
        self.assertTrue(self.gate(replace(self.plan, comparison=swapped)))
        self.assertTrue(self.gate(replace(self.plan, baselines={"0": self.plan.baselines["0"]})))
        other = {**self.ev, "0": replace(self.ev["0"], baseline=self.plan.journeys["1"])}
        self.assertTrue(self.gate(self.plan, other))

    def test_attached_fare_must_match_an_independent_repricing(self) -> None:
        j = self.plan.journeys["0"]
        bad = replace(self.plan, journeys={**self.plan.journeys, "0": replace(j, fare=replace(j.fare, amount_pence=1))})
        self.assertTrue(any("repricing" in r for r in self.gate(bad)))


if __name__ == "__main__":
    unittest.main()
