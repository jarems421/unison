"""Engineering 4.5 P10: the consumer-facing projection survives serialisation, carries every required
instruction, deadline, price status, coverage limit and consent dependency, and never shows one
person another person's origin or destination."""

from __future__ import annotations

import json
import unittest

from oracle_fixtures import fx
from scenario_adapter import to_production
from unison.models import CompanionConstraint
from unison.projection import fallback_view, organiser_view, traveller_view
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex


def plan(raw, cons=(), **kw):
    g, travellers, c0 = to_production(raw)
    cons = cons or c0
    return plan_collective_journey(CompiledTimetableIndex.build(g), travellers, cons, **kw), cons


def round_trip(view: dict) -> dict:
    return json.loads(json.dumps(view))


class ProjectionTests(unittest.TestCase):
    def test_organiser_and_joiner(self) -> None:
        # 0 boards at X with a 60 s access walk; 1 joins at Y from a private origin 90 s away
        raw = fx({"t": ("XYD", 100, 300, 700)}, [("X", "D", 0, None, 0), ("Y", "D", 150, None, 0)])
        raw["people"][0]["access"] = 60
        raw["people"][1]["access"] = 90
        res, cons = plan(raw)
        org = round_trip(organiser_view(res, cons))
        self.assertEqual(org["status"], "ok")
        self.assertIn("Balanced", org["categories"])
        joiner = round_trip(traveller_view(res, "1"))
        acts = joiner["plan"]["actions"]
        board = next(a for a in acts if a["action"] == "board")
        self.assertEqual((board["at"], board["joining"]), ("Y", ["0"]))
        self.assertEqual(joiner["plan"]["leave_by"], "00:03")  # walk 90 s to make the 300 s departure
        self.assertIn("price", joiner["plan"])
        rider = round_trip(traveller_view(res, "0"))
        self.assertTrue(any(a["action"] == "companions_join" and a["who"] == ["1"] for a in rider["plan"]["actions"]))
        text = json.dumps(rider)
        self.assertNotIn("walk_sec\": 90", text)  # 1's private access walk is not shown to 0

    def test_linked_rider_is_told_to_stay_seated_and_escort_sees_the_delivery(self) -> None:
        linked = fx({"t": ("OX", 100, 500), "u": ("XD", 510, 900)}, ["OD", "OX"], links={("t", 1): [("u", 0)]})
        res, _ = plan(linked)
        v = round_trip(traveller_view(res, "0"))
        kinds = [a["action"] for a in v["plan"]["actions"]]
        self.assertIn("stay_seated", kinds)
        self.assertNotIn("get_off", kinds[:kinds.index("stay_seated")])
        escort = fx({"t": ("OXD", 100, 300, 500), "u": ("XD", 700, 900)}, ["OD", ("O", "X", 0, None, 120)],
                    locks=(((0, 1), 120, 1),))
        res, cons = plan(escort, allow_delivery=True)  # experimental: refused in the trial (C1)
        v = round_trip(traveller_view(res, "0", constraints=cons))
        self.assertTrue(any(a["action"] == "accompany_to_door_and_return" for a in v["plan"]["actions"]))
        self.assertEqual(v["requirements"][0]["mode"], "escort_to_destination")
        self.assertEqual(v["changes_need_approval_from"], ["0", "1"])
        self.assertNotIn("DESTINATION", json.dumps(v["plan"]["actions"][:-2]))

    def test_no_other_persons_origin_or_destination_in_a_traveller_view(self) -> None:
        raw = fx({"s": ("AX", 0, 90), "t": ("BXYD", 50, 100, 500, 900), "u": ("YE", 510, 830)}, ["AD", "BE"], "XY")
        res, _ = plan(raw)
        for me, other_origin, other_dest in (("0", "B", "E"), ("1", "A", "D")):
            view = round_trip(traveller_view(res, me))
            stops = {a.get("at") for a in view["plan"]["actions"]} | {a.get("to") for a in view["plan"]["actions"]} | {
                a.get("from") for a in view["plan"]["actions"]}
            self.assertNotIn(other_origin, stops)
            self.assertNotIn(other_dest, stops)

    def test_fallback_and_unpriced_status_survive(self) -> None:
        raw = fx({"t": ("OX", 100, 500), "u": ("YD", 600, 900)}, ["OX", "YD"], locks=(((0, 1), 120, None),))
        res, cons = plan(raw)
        self.assertEqual(res.status, "constraint_conflict_proven")
        v = round_trip(traveller_view(res, "0", constraints=cons))
        self.assertNotIn("plan", v)
        self.assertIn("separate_journey", v)
        self.assertTrue(v["message"])
        self.assertEqual(round_trip(fallback_view(res))["label"], "separate journeys (not a group plan)")
        ok, _ = plan(fx({"t": ("OXD", 100, 400, 800)}, ["OD", "OD"]))
        price = round_trip(traveller_view(ok, "0"))["plan"]["price"]
        self.assertIn(price["status"], ("decision-grade", "estimate", "unknown"))
        if price["pence"] is None:
            self.assertIsNone(price["saving_pence"])
        self.assertTrue(round_trip(traveller_view(ok, "0"))["coverage_limits"])


if __name__ == "__main__":
    unittest.main()
