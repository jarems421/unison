"""Engineering 4.6: the request boundary (review C1, C2).

C1: one escort was promised to two doors at once, because delivery was checked by walk duration
alone. Delivery is refused in the trial; when enabled experimentally, an escort may serve one door,
and the oracle binds each delivery action to its door independently of the planner.
C2: a stop listed twice with different walks made the answer depend on list order (reachable or a
proof of the opposite). Duplicates and out-of-range values are refused at the boundary, never
reinterpreted."""

from __future__ import annotations

from dataclasses import replace
import unittest

import oracle_events as oracle
from scenario_adapter import compare, to_production
from unison.models import AccessStop, CompanionConstraint, OnboardState
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex


def person(i, o, d, egress=0):
    return dict(id=i, origin=o, dest=d, ready=0, slack=600, egress=egress)


def two_doors(egress_z=120, egress_v=120, dest_c="V"):
    """The review's fixture: A, B and C alight at Y at 300; B and C must be walked to Z and V."""
    return dict(
        stops={},
        trips={"T": [("X", 60, 60, 1, 1), ("Y", 300, 300, 1, 1)], "U": [("Y", 600, 600, 1, 1), ("W", 900, 900, 1, 1)]},
        changes=[("Y", "Z", egress_z, egress_z), ("Y", "V", egress_v, egress_v), ("Y", "Y", 0, 0)],
        people=[person("A", "X", "W"), person("B", "X", "Z"), person("C", "X", dest_c)],
        locks=[dict(kind="delivery", members=["A", i], recipient=i, min_shared=60) for i in "BC"],
    )


def plan(raw, **kw):
    g, travellers, cons = to_production(raw)
    return plan_collective_journey(CompiledTimetableIndex.build(g), travellers, cons, **kw)


class DeliveryTests(unittest.TestCase):
    def test_delivery_is_refused_in_the_trial(self) -> None:
        res = plan(two_doors())
        self.assertEqual(res.status, "unsupported_request")
        self.assertIn("door is not offered", res.conflicts[0])
        self.assertEqual((res.recommended_by_category, res.frontier), ({}, ()))

    def test_one_escort_cannot_serve_two_doors_even_with_equal_walks(self) -> None:
        res = plan(two_doors(), allow_delivery=True)
        self.assertEqual(res.status, "unsupported_request")
        self.assertIn("two different doors", res.conflicts[0])

    def test_the_oracle_rejects_two_doors_on_its_own(self) -> None:
        o = oracle.solve(two_doors())
        self.assertTrue(o.complete)
        self.assertEqual(len(o.admissible), 0)

    def test_two_recipients_at_one_door_and_a_single_delivery_still_work(self) -> None:
        same = two_doors(dest_c="Z")
        o = oracle.solve(same)
        self.assertGreater(len(o.admissible), 0)
        rep = compare(same)
        for c in ("invalid", "inadmissible", "false_proof", "wrong_instructions"):
            self.assertFalse(rep[c], c)
        single = two_doors()
        single["locks"] = single["locks"][:1]
        rep = compare(single)
        self.assertEqual(rep["status"], "ok")
        for c in ("invalid", "inadmissible", "false_proof", "wrong_instructions"):
            self.assertFalse(rep[c], c)


def linked():
    return dict(
        stops={},
        trips={"T": [("X", 60, 60, 1, 1), ("Y", 300, 300, 1, 1)], "U": [("Y", 320, 320, 1, 1), ("W", 900, 900, 1, 1)]},
        links=[("T", 2, "U", 1, "continuation")],
        people=[person("A", "X", "W")],
    )


class RequestBoundaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.g, (self.a,), _ = to_production(linked())
        self.index = CompiledTimetableIndex.build(self.g)

    def status(self, *travellers, constraints=()):
        res = plan_collective_journey(self.index, tuple(travellers), constraints)
        return res.status, res.conflicts

    def test_a_stop_listed_twice_is_refused_in_either_order(self) -> None:
        for walks in ((0, 600), (600, 0)):
            dup = replace(self.a, destinations=tuple(AccessStop("W", w) for w in walks))
            status, why = self.status(dup)
            self.assertEqual(status, "unsupported_request")
            self.assertIn("listed twice", why[0])
        dup_origin = replace(self.a, origins=(AccessStop("X", 0), AccessStop("X", 30)))
        self.assertEqual(self.status(dup_origin)[0], "unsupported_request")
        self.assertEqual(self.status(self.a)[0], "ok")

    def test_bad_values_are_refused_never_reinterpreted(self) -> None:
        bad = {
            "unknown stop": replace(self.a, destinations=(AccessStop("NOWHERE"),)),
            "empty stop id": replace(self.a, origins=(AccessStop(""),)),
            "empty traveller id": replace(self.a, traveller_id=""),
            "boolean ready": replace(self.a, ready_time_sec=True),
            "negative ready": replace(self.a, ready_time_sec=-1),
            "ready past two days": replace(self.a, ready_time_sec=49 * 3600),
            "huge detour": replace(self.a, max_detour_sec=5 * 3600),
            "negative walk": replace(self.a, origins=(AccessStop("X", -5),)),
            "walk over an hour": replace(self.a, destinations=(AccessStop("W", 7000),)),
            "aboard and at a stop": replace(self.a, onboard=OnboardState("T", 2)),
        }
        for name, t in bad.items():
            with self.subTest(name):
                self.assertEqual(self.status(t)[0], "unsupported_request")

    def test_requirement_values_are_bounded(self) -> None:
        b = replace(self.a, traveller_id="B")
        for c in (CompanionConstraint(("A", "B"), min_shared_sec=10**9), CompanionConstraint(("A", "B"), min_shared_sec=-1),
                  CompanionConstraint(("A", "B"), min_shared_sec=True)):
            with self.subTest(c.min_shared_sec):
                self.assertEqual(self.status(self.a, b, constraints=(c,))[0], "unsupported_request")

    def test_window_endpoints(self) -> None:
        self.g.time_window_sec = lo, hi = (0, 600)  # a snapshot covering ready times 00:00-00:10
        self.index = CompiledTimetableIndex.build(self.g)
        self.assertNotEqual(self.status(replace(self.a, ready_time_sec=lo))[0], "unsupported_request")
        self.assertNotEqual(self.status(replace(self.a, ready_time_sec=hi))[0], "unsupported_request")
        self.assertEqual(self.status(replace(self.a, ready_time_sec=hi + 1))[0], "unsupported_request")


if __name__ == "__main__":
    unittest.main()
