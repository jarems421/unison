"""Engineering 4 speed-ups checked against their slow references, and the ranking order rules.

Each speed-up here must return exactly what the reference returns (AGENTS.md section 4).
"""

from __future__ import annotations

import itertools
import random
import unittest

from test_recommendation_rules import _plan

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


if __name__ == "__main__":
    unittest.main()
