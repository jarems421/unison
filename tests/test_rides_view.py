"""The app draws "together" stretches from `rides`. They must say exactly what the plan's checked
shared time says, and must not show anyone a companion they do not ride with."""

from __future__ import annotations

import json
import unittest

from oracle_fixtures import fx
from test_projection import plan, round_trip
from unison.projection import organiser_view, traveller_view


class RidesViewTests(unittest.TestCase):
    def check(self, res) -> int:
        seen = 0
        for cat, p in organiser_view(res)["categories"].items():
            for t, mine in round_trip(p)["travellers"].items():
                together = sum(run["moving_sec"] for r in mine["rides"] for run in r["with"])
                self.assertAlmostEqual(together / 60, mine["shared_minutes"], delta=0.051, msg=f"{cat} {t}")
                self.assertEqual({u for r in mine["rides"] for run in r["with"] for u in run["who"]}, set(mine["companions"]))
                self.assertNotIn(t, mine["companions"])
                for r in mine["rides"]:
                    for run in r["with"]:
                        self.assertTrue(r["from_seq"] <= run["from_seq"] < run["to_seq"] <= r["to_seq"])
                seen += 1
        return seen

    def test_split_join_and_stay_seated(self) -> None:
        cases = (
            fx({"t": ("OXD", 100, 400, 800), "u": ("XE", 520, 900)}, ["OD", "OE"], "X"),  # split at X
            fx({"t": ("XYD", 100, 300, 700)}, [("X", "D", 0, None, 0), ("Y", "D", 150, None, 0)]),  # joins at Y
            fx({"t": ("OX", 100, 500), "u": ("XD", 510, 900)}, ["OD", "OX"], links={("t", 1): [("u", 0)]}),  # linked
        )
        for raw in cases:
            with self.subTest(trips=raw["trips"]):
                res, _ = plan(raw)
                self.assertGreater(self.check(res), 0)

    def test_company_changes_along_one_vehicle(self) -> None:
        res, _ = plan(fx({"t": ("OXYD", 100, 300, 600, 900)}, ["OD", "OX", "OY"]))
        (ride,) = organiser_view(res)["categories"]["Balanced"]["travellers"]["0"]["rides"]
        self.assertEqual([(r["who"], r["moving_sec"]) for r in ride["with"]], [(["1", "2"], 200), (["2"], 300)])

    def test_both_views_carry_the_same_part(self) -> None:
        res, _ = plan(fx({"t": ("OXD", 100, 400, 800), "u": ("XE", 520, 900)}, ["OD", "OE"], "X"))
        org = organiser_view(res)["categories"]["Balanced"]["travellers"]
        for t in ("0", "1"):
            mine = traveller_view(res, t)["plan"]
            self.assertEqual({k: v for k, v in mine.items()}, {k: org[t][k] for k in mine})
        self.assertNotIn('"E"', json.dumps(traveller_view(res, "0")))  # the companion's destination stays private


if __name__ == "__main__":
    unittest.main()
