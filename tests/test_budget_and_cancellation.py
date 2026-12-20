"""Engineering 4.5 P8 (review F9): deadlines, cancellation and the memory guard, with an injected
clock, in every stage the planner passes through, including after the last search step."""

from __future__ import annotations

import unittest

from oracle_fixtures import fx
from scenario_adapter import to_production
from unison.routing.budget import Budget, BudgetExceeded
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


class ExpireIn(Budget):
    """A budget whose clock jumps past the deadline when the planner enters `target`."""

    def __init__(self, target: str, clock: FakeClock) -> None:
        super().__init__(10.0, clock=clock)
        self.target, self.fake = target, clock

    def stage(self, name: str) -> None:
        super().stage(name)
        if name == self.target:
            self.fake.t += 100.0


def request():
    raw = fx({"t": ("OXD", 100, 400, 800), "u": ("XE", 520, 900), "v": ("OXE", 120, 420, 950)},
             ["OD", "OE", "OD"], "X", locks=(((0, 2), 120, None),))
    g, travellers, cons = to_production(raw)
    return CompiledTimetableIndex.build(g), travellers, cons


STAGES = ("individual", "baseline_replay", "menus", "lock_assembly", "combination", "fare_class_plans",
          "replay_gate", "final_gate", "ranking")


class DeadlineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.index, self.travellers, self.cons = request()

    def plan(self, budget: Budget):
        return plan_collective_journey(self.index, self.travellers, self.cons, budget=budget, cartesian_exact_limit=0)

    def test_expiry_in_each_stage_stops_there_and_claims_nothing(self) -> None:
        for stage in STAGES:
            with self.subTest(stage):
                res = self.plan(ExpireIn(stage, FakeClock()))
                self.assertEqual(res.status, "search_incomplete")
                self.assertEqual(res.search_diagnostics["stopped_in_stage"], stage)
                self.assertEqual((res.recommended_by_category, res.alternatives, res.frontier), ({}, (), ()))
                self.assertFalse(res.coverage["proof_eligible"])

    def test_no_result_is_published_after_expiry(self) -> None:
        # "ranking" is the last stage and has no poll of its own: only the final check catches it
        res = self.plan(ExpireIn("ranking", FakeClock()))
        self.assertEqual(res.status, "search_incomplete")

    def test_a_stop_names_the_stage_that_used_the_time(self) -> None:
        clock = FakeClock()
        budget = Budget(10.0, clock=clock)
        budget.stage("menus")
        clock.t += 100.0  # spent in menus; the next poll is the stage change
        with self.assertRaises(BudgetExceeded) as stop:
            budget.stage("combination")
        self.assertEqual(stop.exception.stage, "menus")

    def test_cancellation_stops_the_search(self) -> None:
        class CancelIn(Budget):
            def stage(self, name: str) -> None:
                super().stage(name)
                if name == "menus":
                    self.cancel()

        # the Python polls must see it: with the kernel forbidden, nothing else can stop the search
        from unison.routing import native_dp
        native_dp.FORCE = False
        try:
            res = self.plan(CancelIn())
        finally:
            native_dp.FORCE = None
        self.assertEqual((res.status, res.search_diagnostics["stopped_because"]), ("search_incomplete", "cancelled"))

    def test_memory_ceiling_stops_the_search(self) -> None:
        res = plan_collective_journey(self.index, self.travellers, self.cons, memory_mb=1.0)
        self.assertEqual((res.status, res.search_diagnostics["stopped_because"]), ("search_incomplete", "memory"))

    def test_candidate_loops_after_the_scans_poll(self) -> None:
        # merging and admission (fare_class_plans), the DP and its neighbourhood (combination) and
        # the Pareto filter (ranking) each loop over candidates: each must tick the budget (P10
        # found up to 1.7 s without a poll in ranking and 1.2 s after the neighbourhood on London)
        class Counting(Budget):
            def __init__(self) -> None:
                super().__init__(None)
                self.calls: dict[str, int] = {}

            def tick(self, every: int = 1024) -> None:
                self.calls[self.current] = self.calls.get(self.current, 0) + 1
                super().tick(every)

        b = Counting()
        self.assertEqual(self.plan(b).status, "ok")
        for stage in ("combination", "fare_class_plans", "replay_gate", "ranking"):
            self.assertGreater(b.calls.get(stage, 0), 0, stage)
        from unison.recommendations import filter_pareto_plans
        res = plan_collective_journey(self.index, self.travellers, self.cons)
        plans = list(res.frontier) * 3
        polls = []
        filter_pareto_plans(plans, poll=lambda: polls.append(1))
        self.assertGreaterEqual(len(polls), len(plans))

    def test_poll_gap_is_reported(self) -> None:
        res = plan_collective_journey(self.index, self.travellers, self.cons)
        self.assertEqual(res.status, "ok")
        self.assertIn("max_poll_gap_ms", res.search_diagnostics)

    def test_a_stopped_search_never_proves_anything(self) -> None:
        raw = fx({"t": ("OX", 100, 500), "u": ("YD", 600, 900)}, ["OX", "YD"], locks=(((0, 1), 120, None),))
        g, travellers, cons = to_production(raw)
        index = CompiledTimetableIndex.build(g)
        self.assertEqual(plan_collective_journey(index, travellers, cons).status, "constraint_conflict_proven")
        res = plan_collective_journey(index, travellers, cons, budget=ExpireIn("ranking", FakeClock()))
        self.assertEqual(res.status, "search_incomplete")


if __name__ == "__main__":
    unittest.main()
