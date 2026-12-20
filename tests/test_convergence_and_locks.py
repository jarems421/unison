"""Engineering 4.5 P6: different origins, staged boarding, cascades and locks (GRP-01-15).

Each case runs the planner and the independent oracle on the same raw facts. A returned plan must
be physically possible, keep every requirement, carry correct instructions and, where the oracle
can enumerate the whole product, match its outcomes. Larger parties (the registered `dense` pool,
sizes 2-12) are checked for validity person by person.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

from oracle_fixtures import FIXTURES, fx
from scenario_adapter import compare, to_production
from unison.models import CompanionConstraint, IndividualJourney
from unison.routing.collective import _assemble_lock_component, plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex, build_ride_leg

ROOT = Path(__file__).resolve().parents[1]


def clean(rep: dict) -> list:
    return [k for k in ("invalid", "inadmissible", "false_proof", "false_unreachable", "wrong_instructions",
                        "dismissed_useful") if rep[k]]


class EndpointShapeTests(unittest.TestCase):
    SHAPES = {
        "same origin, same destination": fx({"t": ("OXD", 100, 400, 800)}, ["OD", "OD"]),
        "same origin, different destinations": FIXTURES["cascade"],
        "different origins, same destination": fx({"t": ("AXBD", 100, 300, 500, 900)},
                                                  [("A", "D", 0, None, 0), ("B", "D", 200, None, 0),
                                                   ("X", "D", 100, None, 0)]),
        "different origins, different destinations": FIXTURES["mixed"],
    }

    def test_each_endpoint_shape_finds_the_oracle_outcome(self) -> None:
        for name, raw in self.SHAPES.items():
            with self.subTest(name):
                rep = compare(raw)
                self.assertEqual(rep["status"], "ok", rep["conflicts"])
                self.assertEqual(clean(rep), [])
                self.assertEqual(rep["missing"], [])


class CoordinationTests(unittest.TestCase):
    def test_two_members_both_deviate_to_share(self) -> None:
        # A's fastest is f1 (arrive 600), B's is f2 (610); sharing needs both on the slower s
        raw = fx({"f1": ("PD", 100, 600), "f2": ("QD", 150, 610), "s": ("PQD", 100, 250, 700)}, ["PD", "QD"],
                 locks=(((0, 1), 300, None),))
        rep = compare(raw)
        self.assertEqual((rep["status"], clean(rep), rep["missing"]), ("ok", [], []))
        self.assertEqual(rep["found"], [(700, 700, -900)])

    def test_staged_three_member_join(self) -> None:
        raw = fx({"t": ("XYZD", 100, 300, 500, 900)}, [("X", "D", 0, None, 0), ("Y", "D", 200, None, 0),
                                                         ("Z", "D", 400, None, 0)])
        rep = compare(raw)
        self.assertEqual((rep["status"], clean(rep), rep["missing"]), ("ok", [], []))
        g, travellers, cons = to_production(raw)
        res = plan_collective_journey(CompiledTimetableIndex.build(g), travellers, cons)
        joins = sorted((e.stop_id, e.joining_or_alighting, e.staying_aboard)
                       for e in res.recommended_by_category["Balanced"].events if e.kind == "join")
        self.assertEqual(joins, [("Y", ("1",), ("0",)), ("Z", ("2",), ("0", "1"))])

    def test_overlapping_pairwise_locks_on_different_sections(self) -> None:
        # A-B share t O-X; B-C share u X-Y: two pairwise locks, no movement all three ride
        raw = fx({"t": ("OX", 100, 400), "u": ("XY", 500, 800)}, ["OX", "OY", "XY"], "X",
                 locks=(((0, 1), 120, None), ((1, 2), 120, None)))
        rep = compare(raw)
        self.assertEqual((rep["status"], clean(rep)), ("ok", []))
        three = {**raw, "locks": [{"members": ["0", "1", "2"], "min_shared": 120, "kind": "shared_segment",
                                   "recipient": None}]}
        rep = compare(three)
        self.assertEqual(clean(rep), [])
        self.assertEqual(rep["status"], "constraint_conflict_proven")  # truly impossible: proven

    def test_cascade_with_escort_return_and_a_third_traveller(self) -> None:
        raw = fx({"t": ("OXD", 100, 300, 500), "u": ("XD", 700, 900), "v": ("OXE", 110, 310, 600)},
                 ["OD", ("O", "X", 0, None, 120), "OE"], locks=(((0, 1), 120, 1),))
        rep = compare(raw)
        self.assertEqual((rep["status"], clean(rep)), ("ok", []))


class LockAssemblyTests(unittest.TestCase):
    def test_finds_the_one_combination_past_the_old_product_budget(self) -> None:
        g, _, _ = to_production(fx({f"a{i}": ("PQ", i, i + 600) for i in range(500)}
                                   | {f"b{i}": ("RQ", i, i + 600) for i in range(500)}
                                   | {"s": ("PRQ", 1000, 1100, 1700)}, ["PQ", "RQ"]))
        tr = g.trips
        a = [IndividualJourney("0", 0, 0, i + 600, (build_ride_leg(g, tr[f"a{i}"], 0, 1),)) for i in range(500)]
        b = [IndividualJourney("1", 0, 0, i + 600, (build_ride_leg(g, tr[f"b{i}"], 0, 1),)) for i in range(500)]
        a.append(IndividualJourney("0", 0, 1000, 1700, (build_ride_leg(g, tr["s"], 0, 2),)))
        b.append(IndividualJourney("1", 0, 1100, 1700, (build_ride_leg(g, tr["s"], 1, 2),)))
        lock = CompanionConstraint(("0", "1"), min_shared_sec=300)
        found, hit, nodes = _assemble_lock_component(("0", "1"), (lock,), {"0": a, "1": b}, g, 200_000)
        self.assertEqual([(x.arrival_sec, y.arrival_sec) for x, y in found], [(1700, 1700)])
        self.assertFalse(hit)
        self.assertLess(nodes, 2_000)  # the bound prunes every option that cannot share

    def test_running_out_is_reported_not_proved(self) -> None:
        g, _, _ = to_production(fx({"s": ("PQ", 0, 600)}, ["PQ", "PQ"]))
        js = [IndividualJourney(t, 0, 0, 600, (build_ride_leg(g, g.trips["s"], 0, 1),)) for t in "01"]
        lock = CompanionConstraint(("0", "1"), min_shared_sec=60)
        found, hit, _ = _assemble_lock_component(("0", "1"), (lock,), {"0": js[:1] * 50, "1": js[1:] * 50}, g, 10)
        self.assertTrue(hit)


class LargerPartyValidityTests(unittest.TestCase):
    def test_dense_pool_sizes_two_to_twelve_return_only_valid_plans(self) -> None:
        spec = importlib.util.spec_from_file_location("e17_pools", ROOT / "experiments/17_engineering_4_5/pools.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        sizes = set()
        for raw in mod.scenarios("regression"):
            if not raw["id"].startswith("dense"):
                continue
            rep = compare(raw, budget_sec=60)
            if rep["status"] == "search_incomplete":
                continue
            self.assertEqual(clean(rep), [], raw["id"])
            sizes.add(len(raw["people"]))
        self.assertGreaterEqual(len(sizes), 6)


if __name__ == "__main__":
    unittest.main()
