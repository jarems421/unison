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

from unison.models import AccessStop, TravellerRequest
from unison.routing import split_tree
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

    def test_equal_metrics_with_different_content_both_survive_whatever_the_input_order(self) -> None:
        # Engineering 4.5 (review F5): content is not a dominance criterion. Breaking exact ties
        # inside dominance made the relation non-transitive; equal vectors with different
        # instructions are a real choice and stay (categories then choose by content).
        a = ((600, 600), (500, 500), 0, 600, 0, 600, (310, 310), False, 0, 10**6, (("A", ()),))
        b = a[:10] + ((("A", (("M", 0, "D", 600),)),),)
        self.assertEqual(_non_dominated([a, b]), {0, 1})
        self.assertEqual(_non_dominated([b, a]), {0, 1})

    def test_content_signature_ignores_trip_identifiers(self) -> None:
        x, y = _plan(10, 30, 30, 30, tag="x"), _plan(10, 30, 30, 30, tag="y")
        self.assertNotEqual({s.trip_id for j in x.journeys.values() for s in j.steps},
                            {s.trip_id for j in y.journeys.values() for s in j.steps})
        self.assertEqual(content_signature(x), content_signature(y))
        tids = sorted(x.journeys)
        self.assertEqual(_plan_metrics(x, tids), _plan_metrics(y, tids))

    def test_filter_output_does_not_depend_on_input_order(self) -> None:
        plans = [_plan(0, 30, 30, 30, tag="solo"), _plan(10, 32, 32, 30, tag="shared"), _plan(5, 35, 35, 30, tag="w")]
        kept = filter_pareto_plans(plans)
        self.assertEqual(filter_pareto_plans(plans[::-1]), kept)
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


class _AllBits(dict):
    def get(self, key, default=None):
        return -1


class _EveryGroupReachable:
    """A future in which every station group stays reachable: the unrestricted visited sets."""
    rc = after = _AllBits()
    default = -1  # Engineering 4.5: the mask for anything the future does not list

    @staticmethod
    def next_on_trip(ti, c):
        return -1

    @staticmethod
    def reach_stop(w, t):
        return -1


class ProjectedVisitedTests(unittest.TestCase):
    def test_projecting_visited_sets_keeps_every_outcome(self) -> None:
        """Restricting each label's visited groups to those its state can still reach must give
        the same frontier as keeping every visited group (three travellers, so sub-blocks and
        their memoised frontiers are exercised)."""
        original = split_tree.SplitTreeSolver._future

        def unrestricted(self, members):
            original(self, members)  # builds the group bits
            return _EveryGroupReachable()

        nontrivial = 0
        for seed in range(40):
            g = random_graph(seed, n_stops=8, n_trips=26, rich=seed % 2 == 1)
            idx = CompiledTimetableIndex.build(g)
            rng = random.Random(seed + 11)
            o, *ds = rng.sample(sorted(g.stops), 4)
            trav = tuple(TravellerRequest(t, (AccessStop(o),), (AccessStop(d),), 0, 25 * 60)
                         for t, d in zip("ABC", ds))
            outcomes = []
            for patch in (None, unrestricted):
                if patch is not None:
                    split_tree.SplitTreeSolver._future = patch
                try:
                    res = split_tree.solve_split_tree(idx, trav, max_plans=None, forbid_backtracking=False)
                finally:
                    split_tree.SplitTreeSolver._future = original
                outcomes.append(sorted((tuple(p.journeys[t].arrival_sec for t in "ABC"),
                                        p.accompanied_person_moving_sec) for p in res.plans))
            self.assertEqual(outcomes[0], outcomes[1], f"seed {seed}")
            nontrivial += any(shared > 0 for _, shared in outcomes[0])
        self.assertGreater(nontrivial, 10)


def _reference_dp(layers, baselines, objective, beam):
    """The combination DP as it was before Engineering 4 (dense occupancy tuples), verbatim
    apart from the beam parameter and the Engineering 4.5 fare rule (decision-grade prices; an
    unknown one counts as the person's dearest known option, review F6)."""
    from collections import Counter
    from unison.models import decision_fare
    worst = {}
    for members, options in layers:
        for combo in options:
            for t, j in zip(members, combo):
                if decision_fare(j.fare) is not None:
                    worst[t] = max(worst.get(t, 0), decision_fare(j.fare))
    holders, dur = {}, {}
    for li, (_, options) in enumerate(layers):
        for combo in options:
            for j in combo:
                for a in j.ride_atoms:
                    holders.setdefault((a.trip_id, a.from_seq), set()).add(li)
                    dur[(a.trip_id, a.from_seq)] = a.duration_sec
    universe = sorted(k for k, h in holders.items() if len(h) >= 2)
    idx_of = {k: i for i, k in enumerate(universe)}
    last_layer = [max(holders[k]) for k in universe]
    states = {(): (0.0, ())}
    prev_active = []
    truncated = False
    for li, (members, options) in enumerate(layers):
        prev_slot = {a: s for s, a in enumerate(prev_active)}
        next_active = [a for a in range(len(universe)) if last_layer[a] > li]
        nxt = {}
        for occ, (score, choices) in states.items():
            for oi, combo in enumerate(options):
                used = [idx_of[(a.trip_id, a.from_seq)] for j in combo for a in j.ride_atoms
                        if (a.trip_id, a.from_seq) in idx_of]
                inc = 0
                counts = Counter(used)
                for a, n in counts.items():
                    o = occ[prev_slot[a]] if a in prev_slot else 0
                    for _ in range(n):
                        inc += (0, 2 * dur[universe[a]], dur[universe[a]])[min(o, 2)]
                        o += 1
                local = Counter((a.trip_id, a.from_seq) for j in combo for a in j.ride_atoms
                                if (a.trip_id, a.from_seq) not in idx_of)
                inc += sum(dur[k] * n for k, n in local.items() if n >= 2)
                delay = sum(max(0, j.arrival_sec - baselines[t].arrival_sec) for t, j in zip(members, combo))
                fare = sum(decision_fare(j.fare) if decision_fare(j.fare) is not None else worst.get(t, 0)
                           for t, j in zip(members, combo))
                if objective == "max_together":
                    delta = inc - 0.05 * delay
                elif objective == "fastest":
                    delta = -delay + 0.05 * inc
                elif objective == "cheapest":
                    delta = -10.0 * fare + 0.1 * inc - 0.2 * delay
                else:
                    delta = inc - 1.2 * delay - 0.5 * fare
                key = tuple(min(2, (occ[prev_slot[a]] if a in prev_slot else 0) + counts.get(a, 0))
                            for a in next_active)
                cand = (score + delta, choices + (oi,))
                if key not in nxt or cand[0] > nxt[key][0]:
                    nxt[key] = cand
        if len(nxt) > beam:
            truncated = True
            nxt = dict(sorted(nxt.items(), key=lambda kv: kv[1][0], reverse=True)[:beam])
        states, prev_active = nxt, next_active
    if not states:
        return None, truncated
    _, choices = max(states.values(), key=lambda v: v[0])
    out = {}
    for (members, options), oi in zip(layers, choices):
        out.update(zip(members, options[oi]))
    return out, truncated


class CombinationDpTests(unittest.TestCase):
    def test_sparse_dp_matches_the_reference_dp(self) -> None:
        from unison.models import FareEstimate
        from unison.routing import collective
        from unison.routing.oracle import enumerate_all_feasible_journeys
        compared = 0
        for seed in range(30):
            g = random_graph(seed, n_stops=7, n_trips=24, rich=seed % 2 == 1)
            idx = CompiledTimetableIndex.build(g)
            rng = random.Random(seed + 3)
            stops = sorted(g.stops)
            menus, baselines = {}, {}
            for t in "ABCDE":
                o, d = rng.sample(stops, 2)
                req = TravellerRequest(t, (AccessStop(o),), (AccessStop(d),), 0, 30 * 60)
                js = enumerate_all_feasible_journeys(idx, req, 3600, max_changes=3, allow_hub_revisit=True)
                if not js:
                    break
                js = sorted(js, key=lambda j: (j.arrival_sec, len(j.steps)))[:6]
                menus[t] = [replace(j, fare=FareEstimate(rng.choice((150, 280, 310)), "verified_tariff", "t"))
                            if rng.random() < 0.7 else j for j in js]
                baselines[t] = js[0]
            if len(menus) < 5:
                continue
            pair = list(itertools.product(menus["A"], menus["B"]))[:12]
            layers = [(("A", "B"), pair)] + [((t,), [(j,) for j in menus[t]]) for t in "CDE"]
            for objective in ("balanced", "fastest", "cheapest", "max_together"):
                for beam in (3, 25_000):
                    saved = collective.DP_BEAM
                    collective.DP_BEAM = beam
                    try:
                        got = collective._combine_layers_dp(layers, baselines, objective)
                    finally:
                        collective.DP_BEAM = saved
                    want = _reference_dp(layers, baselines, objective, beam)
                    self.assertEqual(got[1], want[1])
                    self.assertEqual({t: j.steps for t, j in got[0].items()},
                                     {t: j.steps for t, j in want[0].items()}, f"seed {seed} {objective} {beam}")
                    compared += 1
        self.assertGreater(compared, 40)


if __name__ == "__main__":
    unittest.main()
