"""Engineering 4.6: consent to a changed plan (review C3).

In the earlier-split probe A stays on T while B changes destination from Z to Y, so their split moves
from 1,200 to 600. Only B was asked: company was compared as a set of names and the future as the
rider's own vehicles. B's approval applied a change that cost A ten minutes of company and a
different instruction."""

from __future__ import annotations

import unittest

from scenario_adapter import to_production
from unison.models import AccessStop
from unison.replanning import ActivePlan, StateDelta, apply_proposal, propose_change
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex


def person(i, o, d):
    return dict(id=i, origin=o, dest=d, ready=0, slack=600, egress=0)


PAIR = dict(
    stops={},
    trips={"T": [(s, t, t, 1, 1) for s, t in zip("XYZW", [60, 600, 1200, 1800])]},
    people=[person("A", "X", "W"), person("B", "X", "Z")],
    locks=[dict(kind="shared_segment", members=["A", "B"], min_shared=60)],
)


class ConsentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.g, t, c = to_production(PAIR)
        self.index = CompiledTimetableIndex.build(self.g)
        plan = plan_collective_journey(self.index, t, c).recommended_by_category["Balanced"]
        self.active = ActivePlan(1, self.g.graph_version, t, c, plan)
        self.prop = propose_change(self.index, self.active, StateDelta(0, destinations={"B": (AccessStop("Y"),)}))

    def test_an_earlier_split_needs_the_person_who_stays_too(self) -> None:
        self.assertEqual(self.prop.status, "proposed")
        self.assertEqual(self.prop.pending, frozenset({"A", "B"}))
        self.assertTrue(any("company with B" in w for w in self.prop.affected["A"]))
        self.assertIn("different meeting or parting", self.prop.affected["A"])
        same, why = apply_proposal(self.active, self.prop, {"B": self.prop.proposal_id})
        self.assertIs(same, self.active)
        self.assertEqual(why, "awaiting A")

    def test_an_approval_counts_only_for_the_exact_proposal(self) -> None:
        for answer in (True, "another-proposal", None):
            same, why = apply_proposal(self.active, self.prop, {"A": answer, "B": self.prop.proposal_id})
            self.assertIs(same, self.active, answer)  # a bare yes, another proposal or silence is not consent
        new, why = apply_proposal(self.active, self.prop, {t: self.prop.proposal_id for t in "AB"})
        self.assertEqual((why, new.version), ("applied", 2))

    def test_a_changed_timetable_or_a_competing_proposal_makes_it_stale(self) -> None:
        both = {t: self.prop.proposal_id for t in "AB"}
        same, why = apply_proposal(self.active, self.prop, both, generation="another-snapshot")
        self.assertIs(same, self.active)
        self.assertIn("timetable changed", why)
        # two proposals from one version: once one is applied, the other is stale
        other = propose_change(self.index, self.active, StateDelta(0, destinations={"B": (AccessStop("W"),)}))
        new, _ = apply_proposal(self.active, self.prop, both)
        late, why = apply_proposal(new, other, {t: other.proposal_id for t in other.pending})
        self.assertIs(late, new)
        self.assertIn("stale", why)

    def test_a_refusal_keeps_the_plan_and_offers_manual_recovery(self) -> None:
        same, why = apply_proposal(self.active, self.prop, {"A": False, "B": self.prop.proposal_id})
        self.assertIs(same, self.active)
        self.assertEqual(why, "declined by A")
        self.assertEqual(set(self.prop.fallback), {"A", "B"})  # each person's separate journey

    def test_proposal_ids_follow_content(self) -> None:
        again = propose_change(self.index, self.active, StateDelta(0, destinations={"B": (AccessStop("Y"),)}))
        self.assertEqual(again.proposal_id, self.prop.proposal_id)
        other = propose_change(self.index, self.active, StateDelta(0, destinations={"B": (AccessStop("W"),)}))
        self.assertNotEqual(other.proposal_id, self.prop.proposal_id)


if __name__ == "__main__":
    unittest.main()
