"""Engineering 4.6: consumer views carry every companion instruction and the request (review C4).

The through fixture split B off at Y on T at 300 and joined C on U at 320, but A's view showed only
"stay seated": strict interior time checks dropped both boundary events. Views also took the
requirements as a separate argument with an empty default, so a default view omitted them."""

from __future__ import annotations

import json
import unittest

from oracle_fixtures import fx
from scenario_adapter import to_production
from unison.projection import STATUS_MEANING, fallback_view, organiser_view, traveller_view, unrendered_events
from unison.routing.budget import Budget
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex


def person(i, o, d):
    return dict(id=i, origin=o, dest=d, ready=0, slack=600, egress=0)


THROUGH = dict(
    stops={},
    trips={"T": [("X", 60, 60, 1, 1), ("Y", 300, 300, 1, 1)], "U": [("Y", 320, 320, 1, 1), ("W", 900, 900, 1, 1)]},
    links=[("T", 2, "U", 1, "continuation")],
    people=[person("A", "X", "W"), person("B", "X", "Y"), person("C", "Y", "W")],
)


def plan(raw, **kw):
    g, travellers, cons = to_production(raw)
    return plan_collective_journey(CompiledTimetableIndex.build(g), travellers, cons, **kw)


def view(res, who, category="Balanced"):
    return json.loads(json.dumps(traveller_view(res, who, category)))


class BoundaryEventTests(unittest.TestCase):
    def test_through_boundary_shows_the_split_and_the_join(self) -> None:
        res = plan(THROUGH)
        a = view(res, "A")["plan"]["actions"]
        self.assertIn({"action": "stay_aboard", "at": "Y", "time": "00:05", "leaving": ["B"]}, a)
        seated = next(x for x in a if x["action"] == "stay_seated")
        self.assertEqual(seated["companions_join_here"], ["C"])
        b = view(res, "B")["plan"]["actions"]
        self.assertEqual(next(x for x in b if x["action"] == "get_off")["staying_aboard"], ["A"])
        c = view(res, "C")["plan"]["actions"]
        self.assertEqual(next(x for x in c if x["action"] == "board")["joining"], ["A"])

    def test_every_event_about_a_person_is_shown_to_them(self) -> None:
        # every plan the planner returns on the registered regression pool: no coordination event
        # about a person may be missing from their own actions
        import importlib.util
        from pathlib import Path
        spec = importlib.util.spec_from_file_location("e17_pools", Path(__file__).resolve().parents[1]
                                                      / "experiments/17_engineering_4_5/pools.py")
        pools = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pools)  # type: ignore[union-attr]
        plans = events = 0
        for raw in pools.scenarios("regression"):
            res = plan(raw, allow_delivery=True)
            for p in (*res.frontier, *res.recommended_by_category.values()):
                plans += 1
                events += len(p.events)
                self.assertEqual(unrendered_events(p), {}, raw["id"])
        self.assertGreater(events, 50)


class BoundRequestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.locked = fx({"t": ("OXD", 100, 400, 800), "u": ("XE", 520, 900)}, ["OD", "OE"], "X",
                         locks=(((0, 1), 120, None),))

    def test_requirements_come_from_the_result_not_the_caller(self) -> None:
        res = plan(self.locked)
        v = view(res, "0")
        self.assertEqual(v["requirements"][0]["mode"], "shared_segment")
        self.assertEqual(v["requirements"][0]["measure"], "total")
        self.assertEqual(v["changes_need_approval_from"], ["0", "1"])
        org = json.loads(json.dumps(organiser_view(res)))
        self.assertEqual(org["requirements"][0]["measure"], "total")
        self.assertEqual(org["service_date"], res.service_date)
        self.assertIn("search", org)
        self.assertTrue(all("note" in c for c in org["categories"].values()))

    def test_a_separate_journey_under_a_requirement_is_never_activatable(self) -> None:
        conflict = fx({"t": ("OX", 100, 500), "u": ("YD", 600, 900)}, ["OX", "YD"], locks=(((0, 1), 120, None),))
        res = plan(conflict)
        self.assertEqual(res.status, "constraint_conflict_proven")
        sep = view(res, "0")["separate_journey"]
        self.assertFalse(sep["activatable"])
        self.assertEqual(sep["requires_agreement_from"], ["0", "1"])
        self.assertFalse(fallback_view(res)["activatable"])
        free = plan(fx({"t": ("OXD", 100, 400, 800)}, ["OD", "OD"]))
        self.assertTrue(view(free, "0")["separate_journey"]["activatable"])

    def test_distinct_responses(self) -> None:
        ok = plan(fx({"t": ("OXD", 100, 400, 800)}, ["OD", "OD"]))
        missing = view(ok, "0", "No Such Category")
        self.assertIn("category_unavailable", missing)
        self.assertNotIn("plan", missing)
        g, travellers, cons = to_production(fx({"t": ("OXD", 100, 400, 800)}, ["OD", "OD"]))
        b = Budget(None)
        b.cancel()
        stopped = plan_collective_journey(CompiledTimetableIndex.build(g), travellers, cons, budget=b)
        v = view(stopped, "0")
        self.assertEqual((v["status"], v["search"]["proof_eligible"]), ("search_incomplete", False))
        self.assertNotIn("plan", v)
        self.assertEqual(v["status_meaning"], STATUS_MEANING["search_incomplete"])
        self.assertIn("not proven", STATUS_MEANING["no_plan_found"])


if __name__ == "__main__":
    unittest.main()
