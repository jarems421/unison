"""Engineering 4.5 P7: margins, fixed-plan stress tests and consented changes to an active plan."""

from __future__ import annotations

from dataclasses import replace
import unittest

from oracle_fixtures import fx
from scenario_adapter import to_production
from unison.models import AccessStop, CompanionConstraint, OnboardState
from unison.reliability import margins, stress
from unison.replanning import ActivePlan, StateDelta, apply_proposal, position_at, propose_change
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex


def setup(raw, *cons):
    g, travellers, c0 = to_production(raw)
    index = CompiledTimetableIndex.build(g)
    cons = cons or c0
    res = plan_collective_journey(index, travellers, cons)
    return g, index, travellers, cons, res


class MarginTests(unittest.TestCase):
    def test_every_boarding_has_its_margin_and_evidence(self) -> None:
        # both ride t O-X together; 1 changes at X (60 s minimum) onto u, 120 s after arriving
        raw = fx({"t": ("OXD", 100, 400, 700), "u": ("XE", 520, 900)}, ["OD", "OE"],
                 changes=[("X", "X", 60, 0)])
        g, index, travellers, _, res = setup(raw)
        p = res.recommended_by_category["Balanced"]
        m = margins(index, p, {t.traveller_id: t for t in travellers})
        first = [x for x in m["1"] if x.kind == "first"]
        change = [x for x in m["1"] if x.kind == "change"]
        self.assertEqual([(x.stop_id, x.evidence, x.spare_sec) for x in first], [("O", "own timing", 100)])
        self.assertEqual([(x.stop_id, x.evidence, x.spare_sec) for x in change], [("X", "published", 60)])

    def test_stay_aboard_and_riding_at_the_request_have_no_margin(self) -> None:
        raw = fx({"t": ("OX", 100, 500), "u": ("XD", 510, 900)}, ["OD", "OX"], links={("t", 1): [("u", 0)]})
        g, index, travellers, _, res = setup(raw)
        m = margins(index, res.recommended_by_category["Balanced"], {t.traveller_id: t for t in travellers})
        self.assertEqual([(x.kind, x.spare_sec) for x in m["0"]], [("first", 100), ("stay", None)])

    def test_a_join_is_attributed_to_the_dated_departure_not_the_stop(self) -> None:
        # t calls at X twice (X-Y-X-D): 0 rides from O; 1 is at X and boards on the second call there
        raw = fx({"t": ("OXYXD", 100, 200, 300, 400, 700)}, [("O", "D", 0, None, 0), ("X", "D", 350, None, 0)])
        raw["stops"]["X"] = "X"
        g, index, travellers, _, res = setup(raw)
        p = res.recommended_by_category.get("Balanced") or res.frontier[0]
        m = margins(index, p, {t.traveller_id: t for t in travellers})
        (board,) = [x for x in m["1"] if x.kind == "first"]
        self.assertEqual((board.trip_id, board.seq, board.departure_sec, board.joins), ("t", 4, 400, ("0",)))


class StressTests(unittest.TestCase):
    def setUp(self) -> None:
        raw = fx({"t": ("OXD", 100, 400, 700), "u": ("XE", 520, 900), "u2": ("XE", 640, 1020)}, ["OD", "OE"],
                 changes=[("X", "X", 60, 0)])
        self.g, self.index, travellers, _, res = setup(raw)
        self.reqs = {t.traveller_id: t for t in travellers}
        self.plan = res.recommended_by_category["Balanced"]

    def test_a_margin_equal_to_the_shock_survives(self) -> None:
        out = stress(self.index, self.plan, self.reqs, 60)
        self.assertTrue(all(o.survives for o in out.values()))

    def test_a_larger_shock_misses_the_change_and_finds_the_next_connection(self) -> None:
        out = stress(self.index, self.plan, self.reqs, 120)
        self.assertTrue(out["0"].survives)
        o = out["1"]
        self.assertFalse(o.survives)
        self.assertEqual((o.failed.stop_id, o.failed.spare_sec, o.delay_sec), ("X", 60, 120))
        self.assertIsNotNone(o.recovery)

    def test_lost_company_is_named(self) -> None:
        raw = fx({"t": ("OXD", 100, 400, 700), "u": ("XE", 520, 900), "u2": ("XE", 640, 1020)},
                 ["OE", "OE"], changes=[("X", "X", 60, 0)])
        g, index, travellers, _, res = setup(raw)
        p = res.recommended_by_category["Balanced"]
        out = stress(index, p, {t.traveller_id: t for t in travellers}, 120)
        self.assertEqual({t: (o.survives, o.lost_company) for t, o in out.items()},
                         {"0": (False, ("1",)), "1": (False, ("0",))})


class ProposalTests(unittest.TestCase):
    def setUp(self) -> None:
        # 0, 1 and 2 ride t together from O; 0 and 2 must ride together (a plain pair requirement)
        self.raw = fx({"t": ("OXD", 100, 400, 700), "t2": ("OXD", 400, 700, 1000), "u": ("XE", 520, 900),
                       "u2": ("XE", 820, 1200)}, ["OD", "OE", "OD"], changes=[("X", "X", 60, 0)])
        self.g, self.index, travellers, self.cons, res = setup(self.raw, CompanionConstraint(("0", "2"), min_shared_sec=120))
        self.active = ActivePlan(1, self.g.graph_version, travellers, self.cons, res.recommended_by_category["Balanced"])

    def test_a_late_member_gets_a_proposal_others_affected_must_accept(self) -> None:
        # at 150, 1 reports still being at O (missed t): replan from there
        delta = StateDelta(150, positions={"1": AccessStop("O")})
        prop = propose_change(self.index, self.active, delta)
        self.assertEqual(prop.status, "proposed")
        self.assertIn("1", prop.affected)
        self.assertIn("different connection", prop.affected["1"])
        self.assertTrue({"1"} <= prop.pending)
        same, why = apply_proposal(self.active, prop, {t: prop.proposal_id for t in prop.pending if t != "1"})
        self.assertIs(same, self.active)
        self.assertIn("awaiting 1", why)
        new, why = apply_proposal(self.active, prop, {t: prop.proposal_id for t in prop.pending})
        self.assertEqual((why, new.version), ("applied", 2))

    def test_a_decline_or_a_stale_acceptance_changes_nothing(self) -> None:
        prop = propose_change(self.index, self.active, StateDelta(150, positions={"1": AccessStop("O")}))
        declined, why = apply_proposal(self.active, prop, {t: (prop.proposal_id if t != "1" else False) for t in prop.pending})
        self.assertIs(declined, self.active)
        self.assertIn("declined by 1", why)
        moved = replace(self.active, version=2)
        stale, why = apply_proposal(moved, prop, {t: prop.proposal_id for t in prop.pending})
        self.assertIs(stale, moved)
        self.assertIn("stale", why)

    def test_newly_affected_companions_need_to_accept(self) -> None:
        # 0 is now late: 2, who must ride with 0, is affected although nothing happened to them
        prop = propose_change(self.index, self.active, StateDelta(150, positions={"0": AccessStop("O")}))
        self.assertEqual(prop.status, "proposed")
        self.assertIn("2", prop.affected)
        self.assertIn("2", prop.pending)

    def test_uncertain_position_asks_for_confirmation(self) -> None:
        prop = propose_change(self.index, self.active, StateDelta(150, uncertain=("1",)))
        self.assertEqual((prop.status, prop.plan), ("needs_confirmation", None))
        same, why = apply_proposal(self.active, prop, {"1": True})
        self.assertIs(same, self.active)

    def test_withdrawal_drops_the_requirement_and_says_so(self) -> None:
        prop = propose_change(self.index, self.active, StateDelta(50, withdrawn=("2",)))
        self.assertEqual(prop.status, "proposed")
        self.assertIn("2", prop.affected)  # left the group
        self.assertTrue(any("no longer applies" in w for w in prop.affected["0"]))
        self.assertNotIn("2", prop.pending)  # someone who left is not asked

    def test_a_joining_member_and_their_new_companions_must_accept(self) -> None:
        # 3 joins at 50 from O for D: they ride t with 0 and 2, whose company changes
        joiner = replace(self.active.requests[0], traveller_id="3")
        prop = propose_change(self.index, self.active, StateDelta(50, added=(joiner,)))
        self.assertEqual(prop.status, "proposed")
        self.assertIn("joins the group", prop.affected["3"])
        self.assertEqual(prop.plan.journeys["3"].arrival_sec, 700)
        self.assertTrue(any(w.startswith("different company") for t in ("0", "2") for w in prop.affected.get(t, ())))
        self.assertTrue({"3"} <= prop.pending)
        same, why = apply_proposal(self.active, prop, {t: prop.proposal_id for t in prop.pending if t != "3"})
        self.assertIs(same, self.active)
        new, why = apply_proposal(self.active, prop, {t: prop.proposal_id for t in prop.pending})
        self.assertEqual((why, len(new.requests)), ("applied", 4))

    def test_changed_destination_is_planned_jointly(self) -> None:
        prop = propose_change(self.index, self.active, StateDelta(50, destinations={"1": (AccessStop("D"),)}))
        self.assertEqual(prop.status, "proposed")
        self.assertEqual(prop.plan.journeys["1"].arrival_sec, 700)

    def test_position_from_the_plan(self) -> None:
        j = self.active.plan.journeys["0"]
        self.assertIsNone(position_at(j, 50))
        self.assertEqual(position_at(j, 200), OnboardState("t", 2))
        self.assertIsNone(position_at(j, j.arrival_sec))


if __name__ == "__main__":
    unittest.main()
