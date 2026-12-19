"""Engineering 4 speed-ups checked against their slow references, and the ranking order rules.

Each speed-up here must return exactly what the reference returns (AGENTS.md section 4).
"""

from __future__ import annotations

from dataclasses import replace
import itertools
import random
import unittest

from test_exact_and_split_tree import random_graph
from test_recommendation_rules import _plan

from unison.models import AccessStop
from unison.routing.exact import (
    INF,
    Alighted,
    compact,
    earliest_tie_alternatives,
    fewest_rides_journey,
    forward_earliest,
    origin_states,
    traveller_bounds,
)
from unison.routing.individual import CompiledTimetableIndex
from unison.recommendations import (
    _non_dominated,
    _plan_dominates,
    _plan_metrics,
    content_signature,
    filter_pareto_plans,
)


def _random_metrics(rng: random.Random, k: int = 2) -> tuple:
    """Plan metrics from small ranges, so ties, unknown fares and robustness trade-offs are common."""
    return (tuple(rng.choice((600, 660, 720)) for _ in range(k)), tuple(rng.choice((500, 560)) for _ in range(k)),
            rng.randint(0, 2), rng.choice((0, 300, 600)), rng.choice((0, 300)), rng.choice((0, 300)),
            tuple(rng.choice((None, 280, 310)) for _ in range(k)), rng.random() < 0.3,
            rng.randint(0, 1), rng.choice((60, 10**6)), (rng.randint(0, 3),))


class ParetoFrontierTests(unittest.TestCase):
    def test_frontier_filter_equals_pairwise_filter(self) -> None:
        rng = random.Random(4)
        for trial in range(300):
            m = [_random_metrics(rng) for _ in range(rng.randint(1, 40))]
            pairwise = {i for i in range(len(m)) if not any(_plan_dominates(m[j], m[i])
                                                             for j in range(len(m)) if j != i)}
            self.assertEqual(_non_dominated(m), pairwise, f"trial {trial}")

    def test_dominance_is_a_strict_partial_order(self) -> None:
        """The frontier filter is exact only for an irreflexive, transitive relation."""
        rng = random.Random(5)
        pool = [_random_metrics(rng) for _ in range(70)]
        for a in pool:
            self.assertFalse(_plan_dominates(a, a))
        for a, b, c in itertools.permutations(pool, 3):
            if _plan_dominates(a, b) and _plan_dominates(b, c):
                self.assertTrue(_plan_dominates(a, c))

    def test_a_more_fragile_plan_never_removes_a_sturdier_one(self) -> None:
        sturdy = ((720, 720), (560, 560), 1, 300, 0, 300, (310, 310), False, 0, 10**6, (1,))
        quick_but_fragile = ((600, 600), (500, 500), 0, 600, 300, 600, (280, 280), False, 1, 60, (0,))
        self.assertFalse(_plan_dominates(quick_but_fragile, sturdy))
        self.assertEqual(_non_dominated([quick_but_fragile, sturdy]), {0, 1})

    def test_unknown_fare_never_dominates_a_known_one(self) -> None:
        known = ((720, 720), (560, 560), 1, 300, 0, 300, (310, 310), False, 0, 10**6, (1,))
        unknown = ((600, 600), (500, 500), 0, 600, 300, 600, (None, 280), False, 0, 10**6, (0,))
        self.assertFalse(_plan_dominates(unknown, known))

    def test_exact_ties_are_broken_by_content_whatever_the_input_order(self) -> None:
        a = ((600, 600), (500, 500), 0, 600, 0, 600, (310, 310), False, 0, 10**6, (("A", ()),))
        b = a[:10] + ((("A", (("M", 0, "D", 600),)),),)
        self.assertEqual(_non_dominated([a, b]), {0})
        self.assertEqual(_non_dominated([b, a]), {1})

    def test_content_signature_ignores_trip_identifiers(self) -> None:
        x, y = _plan(10, 30, 30, 30, tag="x"), _plan(10, 30, 30, 30, tag="y")
        self.assertNotEqual({s.trip_id for j in x.journeys.values() for s in j.steps},
                            {s.trip_id for j in y.journeys.values() for s in j.steps})
        self.assertEqual(content_signature(x), content_signature(y))
        tids = sorted(x.journeys)
        self.assertEqual(_plan_metrics(x, tids), _plan_metrics(y, tids))

    def test_filter_keeps_plans_in_input_order(self) -> None:
        plans = [_plan(0, 30, 30, 30, tag="solo"), _plan(10, 32, 32, 30, tag="shared"), _plan(5, 35, 35, 30, tag="w")]
        kept = filter_pareto_plans(plans)
        self.assertEqual([p for p in plans if p in kept], kept)
        self.assertNotIn(plans[2], kept)  # later and less shared than the shared plan


class RestrictedScanTests(unittest.TestCase):
    """Scans whose journeys must arrive by the deadline may visit only the traveller's viable
    connections; they must return exactly the journeys of the full scans."""

    def test_restricted_scans_return_the_full_scans_journeys(self) -> None:
        cases = restricted = 0
        for seed in range(60):
            rich = seed % 2 == 1
            g = random_graph(seed, n_stops=9, n_trips=30, rich=rich)
            idx = CompiledTimetableIndex.build(g)
            ct = compact(idx)
            rng = random.Random(seed + 7)
            o, d = rng.sample(sorted(g.stops), 2)
            starts = origin_states((AccessStop(o, 0), AccessStop(rng.choice(sorted(g.stops)), 90)), 0)
            dest = {d: 0, rng.choice(sorted(g.stops)): 120}
            b = traveller_bounds(idx, "X", starts, dest, 0, rng.choice((300, 600, 1200)))
            if b.baseline is None:
                continue
            cases += 1
            window = [p for p in range(len(ct.dep)) if ct.dep[p] <= b.deadline]
            restricted += len(b.viable_sorted) < len(window)

            # One scan to the deadline replaces the arrival scan plus the reachability scan
            fwd = forward_earliest(idx, "X", starts, dest, 0, ready_time_sec=0)
            reach = forward_earliest(idx, "X", starts, dest, 0, scan_until_sec=b.deadline, reconstruct=False)
            self.assertEqual((b.earliest_arrival, b.baseline.steps), (fwd.arrival_sec, fwd.journey.steps))
            self.assertEqual(b.reach.boarded_call, reach.boarded_call, f"seed {seed}")

            full = replace(b, viable_sorted=None)
            self.assertEqual([j.steps for j in earliest_tie_alternatives(idx, "X", (AccessStop(o, 0),), 0, b, dest)],
                             [j.steps for j in earliest_tie_alternatives(idx, "X", (AccessStop(o, 0),), 0, full, dest)])
            a = fewest_rides_journey(idx, "X", starts, dest, 0, b.earliest_arrival, positions=b.viable_sorted)
            f = fewest_rides_journey(idx, "X", starts, dest, 0, b.earliest_arrival)
            self.assertEqual(a.steps if a else None, f.steps if f else None, f"seed {seed}")

            for _ in range(3):  # masked scans with a cutoff, like the fare classes
                mask = bytearray(rng.random() < 0.75 for _ in ct.dep)
                a = forward_earliest(idx, "X", starts, dest, 0, ready_time_sec=0, mask=mask, cutoff_sec=b.deadline,
                                     positions=b.viable_sorted)
                f = forward_earliest(idx, "X", starts, dest, 0, ready_time_sec=0, mask=mask, cutoff_sec=b.deadline)
                if f.arrival_sec <= b.deadline:
                    self.assertEqual((a.arrival_sec, a.journey.steps), (f.arrival_sec, f.journey.steps))
                else:
                    self.assertTrue(a.arrival_sec > b.deadline or a.arrival_sec >= INF)
            for pos in b.viable_sorted[::3]:  # suffixes after alighting, like run-anchored menus
                if not ct.drop[pos]:
                    continue
                st = [Alighted(ct.stop_ids[ct.to[pos]], ct.arr[pos])]
                a = forward_earliest(idx, "X", st, dest, ct.arr[pos], ready_time_sec=0, positions=b.viable_sorted)
                f = forward_earliest(idx, "X", st, dest, ct.arr[pos], ready_time_sec=0)
                if f.arrival_sec <= b.deadline:
                    self.assertEqual((a.arrival_sec, a.journey.steps), (f.arrival_sec, f.journey.steps))
        self.assertGreater(cases, 30)
        self.assertGreater(restricted, cases // 2)  # the restriction must actually bite


if __name__ == "__main__":
    unittest.main()
