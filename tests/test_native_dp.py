"""Engineering 4.5 P9: the optional native combination kernel against the Python reference.

Skipped when the kernel is not built (`python native/build.py`). Every comparison runs the same
prepared rows through both implementations and requires identical choices, truncation and
counters, on every objective, small and large beams (heavy truncation and none), many movement
classes (several 64-bit words), locked layers, empty layers, invalid input, cancellation and two
concurrent calls.
"""

from __future__ import annotations

import itertools
import random
import threading
import unittest
from dataclasses import replace

from test_collective_scale import random_graph
from unison.models import AccessStop, FareEstimate, TravellerRequest
from unison.routing import collective, native_dp
from unison.routing.budget import Budget, BudgetExceeded
from unison.routing.individual import CompiledTimetableIndex
from unison.routing.oracle import enumerate_all_feasible_journeys


def layers_for(seed: int, people: str = "ABCDE", locked: bool = True, n_stops: int = 9, n_trips: int = 30):
    g = random_graph(seed, n_stops=n_stops, n_trips=n_trips, rich=True)
    idx = CompiledTimetableIndex.build(g)
    rng = random.Random(seed)
    stops = sorted(g.stops)
    menus, baselines = {}, {}
    for t in people:
        o, d = rng.sample(stops, 2)
        req = TravellerRequest(t, (AccessStop(o),), (AccessStop(d),), 0, 30 * 60)
        js = enumerate_all_feasible_journeys(idx, req, 3600, max_changes=3, allow_hub_revisit=True)
        if not js:
            return None
        js = sorted(js, key=lambda j: (j.arrival_sec, len(j.steps)))[:7]
        menus[t] = [replace(j, fare=FareEstimate(rng.choice((150, 280, 310)), "verified_tariff", "t"))
                    if rng.random() < 0.7 else j for j in js]
        baselines[t] = js[0]
    if locked:
        pair = list(itertools.product(menus[people[0]], menus[people[1]]))[:12]
        layers = [((people[0], people[1]), pair)] + [((t,), [(j,) for j in menus[t]]) for t in people[2:]]
    else:
        layers = [((t,), [(j,) for j in menus[t]]) for t in people]
    return layers, baselines


def run(layers, baselines, objective, beam, native: bool):
    native_dp.FORCE = native
    old = collective.DP_BEAM
    collective.DP_BEAM = beam
    try:
        stats: dict = {}
        sol, truncated = collective._combine_layers_dp(layers, baselines, objective, None, stats)
    finally:
        native_dp.FORCE = None
        collective.DP_BEAM = old
    picks = None if sol is None else tuple(sorted((t, id(j)) for t, j in sol.items()))
    return picks, truncated, {k: stats.get(k) for k in ("dp_transitions", "dp_states_max", "dp_states_cut")}, stats


@unittest.skipUnless(native_dp._load() is not None, "native kernel not built (python native/build.py)")
class NativeKernelTests(unittest.TestCase):
    def test_matches_the_python_loop_on_every_objective_and_beam(self) -> None:
        compared = 0
        for seed in range(60):
            built = layers_for(seed, locked=seed % 2 == 0)
            if built is None:
                continue
            layers, baselines = built
            for objective in ("balanced", "fastest", "cheapest", "max_together"):
                for beam in (1, 3, 17, 25_000):
                    py = run(layers, baselines, objective, beam, False)
                    nat = run(layers, baselines, objective, beam, True)
                    self.assertEqual(py[:3], nat[:3], (seed, objective, beam))
                    self.assertEqual(nat[3].get("dp_native"), 1)
                    compared += 1
        self.assertGreater(compared, 300)

    def test_many_classes_across_word_boundaries(self) -> None:
        compared = 0
        for seed in range(100, 130):
            built = layers_for(seed, people="ABCDEFGH", locked=False, n_stops=12, n_trips=60)
            if built is None:
                continue
            layers, baselines = built
            py = run(layers, baselines, "max_together", 25_000, False)
            nat = run(layers, baselines, "max_together", 25_000, True)
            self.assertEqual(py[:3], nat[:3], seed)
            compared += 1
        self.assertGreater(compared, 5)

    def test_empty_layer_gives_no_plan(self) -> None:
        built = layers_for(3)
        layers, baselines = built
        empty = layers[:1] + [(layers[1][0], [])] + layers[2:]
        self.assertEqual(run(empty, baselines, "balanced", 25_000, False)[0], None)
        self.assertEqual(run(empty, baselines, "balanced", 25_000, True)[0], None)

    def test_invalid_input_is_rejected_not_trusted(self) -> None:
        with self.assertRaises(native_dp.NativeRejected):
            native_dp.combine([[(0, ((5, 1),), 0, 0, 0)]], [10], [0], "balanced", 10)  # class 5 of 1

    def test_cancellation_stops_the_kernel(self) -> None:
        layers, baselines = layers_for(3)
        budget = Budget(None)
        budget.cancel()
        native_dp.FORCE = True
        try:
            with self.assertRaises(BudgetExceeded) as stop:
                # enough rows that the kernel polls before finishing
                big = [(m, opts * 200) for m, opts in layers]
                collective._combine_layers_dp(big, baselines, "balanced", budget, {})
            self.assertEqual(stop.exception.cause, "cancelled")
        finally:
            native_dp.FORCE = None

    def test_the_kernel_stops_at_the_deadline_it_is_given(self) -> None:
        # The Python side sees a frozen clock and never expires; the kernel gets 1 ms of wall time,
        # so only its own deadline check can stop the call (it polls between Budget checks).
        rng = random.Random(7)
        nc, nl = 24, 10
        rows = [[(oi, tuple((c, 1) for c in sorted(rng.sample(range(nc), 4))), rng.randrange(600), 0, 0)
                 for oi in range(60)] for _ in range(nl)]
        args = (rows, [300] * nc, [nl - 1] * nc, "balanced", 25_000)
        choices, _, st, _ = native_dp.combine(*args)  # unlimited: finishes, and takes real work
        self.assertIsNotNone(choices)
        self.assertGreater(st["dp_native_kernel_ms"], 20)
        with self.assertRaises(BudgetExceeded) as stop:
            native_dp.combine(*args, Budget(0.001, clock=lambda: 0.0))
        self.assertEqual(stop.exception.cause, "time")

    def test_two_concurrent_calls_give_the_same_answers(self) -> None:
        layers, baselines = layers_for(5)
        want = run(layers, baselines, "balanced", 25_000, False)[:3]
        got = []

        def go():
            got.append(run(layers, baselines, "balanced", 25_000, True)[:3])

        threads = [threading.Thread(target=go) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(got, [want, want])

    def test_planner_results_are_identical_with_and_without_the_kernel(self) -> None:
        from oracle_fixtures import fx
        from scenario_adapter import to_production
        from unison.routing.collective import plan_collective_journey
        raw = fx({"t": ("OXD", 100, 400, 800), "u": ("XE", 520, 900), "v": ("OXE", 120, 420, 950)},
                 ["OD", "OE", "OD"], "X", locks=(((0, 2), 120, None),))
        g, travellers, cons = to_production(raw)
        index = CompiledTimetableIndex.build(g)
        out = []
        for flag in (False, True):
            native_dp.FORCE = flag
            try:
                res = plan_collective_journey(index, travellers, cons, cartesian_exact_limit=0)
            finally:
                native_dp.FORCE = None
            out.append({c: collective_key(p) for c, p in res.recommended_by_category.items()})
        self.assertEqual(out[0], out[1])


def collective_key(p) -> tuple:
    return tuple((t, collective._action_key(j)) for t, j in sorted(p.journeys.items()))


if __name__ == "__main__":
    unittest.main()
