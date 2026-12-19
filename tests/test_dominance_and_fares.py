"""Engineering 4.5 P4: dominance, fare evidence and stable selection (review F5, F6, F10).

F5: the accelerated Pareto filter disagreed with all-pairs because dominance was not transitive
(changes and full-party time were missing from strict improvement, and content broke ties inside
dominance). F6: approximate prices changed which options the DP and the menus kept. F10: plans and
ties were identified by rides alone, so different walks or exits collided.
"""

from __future__ import annotations

from dataclasses import replace
from itertools import permutations, product
import random
import unittest

from oracle_fixtures import fx
from scenario_adapter import to_production
from unison.models import CollectivePlan, FareEstimate, IndividualJourney, TransferLeg
from unison.recommendations import _non_dominated, _plan_dominates
from unison.routing.collective import _combine_layers_dp, _merge_identical_plans, _unique, plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex


def metric(arr, dur, chg, acc, full, long, fares, unc, frag, spare, sig=()):
    return (arr, dur, chg, acc, full, long, fares, unc, frag, spare, sig)


def alphabet(n: int, seed: int) -> list[tuple]:
    rng = random.Random(seed)
    out = set()
    while len(out) < n:
        out.add(metric((rng.choice((0, 1)), rng.choice((0, 1))), (rng.choice((0, 1)), 0), rng.choice((0, 1)),
                       rng.choice((0, 1)), rng.choice((0, 1)), rng.choice((0, 1)),
                       (rng.choice((None, 100, 200)), rng.choice((None, 100))), rng.choice((False, True)),
                       rng.choice((0, 1)), rng.choice((0, 1)), (rng.choice("ab"),)))
    return sorted(out, key=repr)


class DominanceOrderTests(unittest.TestCase):
    def test_strict_partial_order_on_an_exhaustive_alphabet(self) -> None:
        xs = alphabet(36, 1)
        for a in xs:
            self.assertFalse(_plan_dominates(a, a))
        for a, b in product(xs, repeat=2):
            if _plan_dominates(a, b):
                self.assertFalse(_plan_dominates(b, a), (a, b))
        for a, b, c in product(xs, repeat=3):
            if _plan_dominates(a, b) and _plan_dominates(b, c):
                self.assertTrue(_plan_dominates(a, c), (a, b, c))

    def test_incremental_filter_equals_all_pairs_under_any_order(self) -> None:
        rng = random.Random(2)
        for trial in range(200):
            xs = rng.sample(alphabet(60, trial), rng.randint(2, 12))
            pairwise = {i for i, x in enumerate(xs) if not any(_plan_dominates(y, x) for y in xs)}
            for _ in range(4):
                order = list(range(len(xs)))
                rng.shuffle(order)
                got = _non_dominated([xs[i] for i in order])
                self.assertEqual({order[i] for i in got}, pairwise)

    def test_review_counterexample(self) -> None:
        # A, B, C: changes 0, 1, 1; fares 100, 200, unknown; equal otherwise (contracts.py)
        m = {k: metric((0,), (0,), int(k != "A"), 0, 0, 0, (f,), False, 0, 0, (s,))
             for k, f, s in (("A", 100, "z"), ("B", 200, "a"), ("C", None, "b"))}
        pairwise = {k for k in m if not any(_plan_dominates(v, m[k]) for v in m.values())}
        self.assertEqual(pairwise, {"A", "C"})  # an unknown price is never beaten by a known one
        for order in permutations(m):
            self.assertEqual({order[i] for i in _non_dominated([m[k] for k in order])}, pairwise)

    def test_changes_and_full_party_time_are_components(self) -> None:
        base = metric((0,), (0,), 1, 0, 0, 0, (100,), False, 0, 0)
        self.assertTrue(_plan_dominates(replace_metric(base, 2, 0), base))
        self.assertTrue(_plan_dominates(replace_metric(base, 4, 60), base))

    def test_content_never_decides_dominance(self) -> None:
        a = metric((0,), (0,), 0, 0, 0, 0, (100,), False, 0, 0, ("a",))
        self.assertFalse(_plan_dominates(a, replace_metric(a, 10, ("b",))))
        self.assertFalse(_plan_dominates(replace_metric(a, 10, ("b",)), a))


def replace_metric(m: tuple, i: int, v) -> tuple:
    return m[:i] + (v,) + m[i + 1:]


class FareEvidenceTests(unittest.TestCase):
    def test_approximate_prices_never_change_the_dp_choice(self) -> None:
        for prices in ((1, 999), (999, 1), (500, 500)):
            rows = [IndividualJourney("a", 0, 0, t, (), FareEstimate(x, "rule_estimated", "test"))
                    for t, x in zip((100, 120), prices)]
            for objective in ("balanced", "fastest", "cheapest", "max_together"):
                sol, _ = _combine_layers_dp([(("a",), [(j,) for j in rows])], {"a": rows[0]}, objective)
                self.assertEqual(sol["a"].arrival_sec, 100, (prices, objective))

    def test_unknown_price_never_looks_cheaper_than_a_known_one(self) -> None:
        known = IndividualJourney("a", 0, 0, 100, (), FareEstimate(400, "verified_tariff", "t"))
        unknown = IndividualJourney("a", 0, 0, 100, (), FareEstimate(None, "partial_or_unknown", "t"))
        dearer = replace(known, fare=FareEstimate(900, "verified_tariff", "t"))
        sol, _ = _combine_layers_dp([(("a",), [(unknown,), (known,), (dearer,)])], {"a": known}, "cheapest")
        self.assertEqual(sol["a"].fare.amount_pence, 400)  # unknown is imputed at 900, the dearest known

    def test_planner_result_is_invariant_to_approximate_prices(self) -> None:
        raw = fx({"t": ("OXD", 100, 500, 700), "s": ("OXD", 120, 520, 720), "u": ("XE", 600, 900)}, ["OD", "OE"], "X")
        g, travellers, _ = to_production(raw)
        index = CompiledTimetableIndex.build(g)
        import unison.routing.collective as col
        real = col.evaluate_journey_fare
        signatures = []
        for approx in (1, 999):
            col.evaluate_journey_fare = lambda g_, j, r, a=approx: FareEstimate(  # noqa: E731
                a * (1 + len(j.steps)), "rule_estimated", "approximation only")
            try:
                res = plan_collective_journey(index, travellers)
            finally:
                col.evaluate_journey_fare = real
            signatures.append({c: tuple((t, j.arrival_sec, tuple(getattr(s, "trip_id", "") for s in j.steps))
                                        for t, j in sorted(p.journeys.items()))
                               for c, p in res.recommended_by_category.items()})
        self.assertEqual(signatures[0], signatures[1])
        self.assertNotIn("Cheapest", signatures[0])  # nothing is decision-grade: no Cheapest claim


class IdentityTests(unittest.TestCase):
    def journeys(self):
        walk_a = TransferLeg("walk", "X", "Y", 500, 560, 60, 60, "street_walk_estimate", "estimated")
        walk_b = TransferLeg("walk", "X", "Z", 500, 560, 60, 60, "street_walk_estimate", "estimated")
        a = IndividualJourney("a", 0, 0, 560, (walk_a,), FareEstimate(None, "partial_or_unknown", "t"))
        b = IndividualJourney("a", 0, 0, 560, (walk_b,), FareEstimate(300, "verified_tariff", "t"))
        return a, b

    def test_ties_with_the_same_rides_but_different_walks_are_kept_apart(self) -> None:
        a, b = self.journeys()
        self.assertEqual(len(_unique([a, b])), 2)  # dropping the unpriced one would invent a saving

    def test_plans_differing_only_in_a_walk_are_not_merged(self) -> None:
        a, b = self.journeys()
        p = CollectivePlan({"a": a}, {"a": a}, (), (), source="menu")
        q = CollectivePlan({"a": b}, {"a": a}, (), (), source="split_tree")
        self.assertEqual(len(_merge_identical_plans([p, q])), 2)
        self.assertEqual(len(_merge_identical_plans([p, replace(p, source="split_tree")])), 1)


class SavingsTests(unittest.TestCase):
    def test_widening_the_tie_pool_never_manufactures_a_saving(self) -> None:
        from unison.models import TravellerRequest, AccessStop
        from unison.routing.collective import _comparator
        req = TravellerRequest("a", (AccessStop("O"),), (AccessStop("D"),), 0)
        base = IndividualJourney("a", 0, 0, 500, (), FareEstimate(400, "verified_tariff", "t"))
        cheaper = replace(base, steps=(TransferLeg("walk", "O", "Q", 0, 10, 10, 10, "street_walk_estimate", "estimated"),),
                          fare=FareEstimate(250, "verified_tariff", "t"))
        unpriced = replace(base, steps=(TransferLeg("walk", "O", "R", 0, 10, 10, 10, "street_walk_estimate", "estimated"),),
                           fare=FareEstimate(None, "partial_or_unknown", "t"))
        plan_fare = 300
        savings = []
        for pool in ([base], [base, cheaper], [base, cheaper, unpriced]):
            best, fares, unpriced_n = _comparator(_unique(pool), req)
            from unison.models import decision_fare
            savings.append(None if unpriced_n else decision_fare(best.fare) - plan_fare)
        self.assertEqual(savings, [100, -50, None])  # each wider pool states less, never more


if __name__ == "__main__":
    unittest.main()
