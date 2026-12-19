"""Planner time budget and stage clock (Engineering 4).

A budget is cooperative: stage boundaries call `stage()`, long loops call `tick()`, and both
raise `BudgetExceeded` once the deadline has passed. The planner turns that into an explicit
`search_incomplete` result, never a claim that nothing worthwhile or feasible exists. The
same object records wall time per stage, so every result says where its time went.
"""

from __future__ import annotations

import time


class BudgetExceeded(Exception):
    def __init__(self, stage: str) -> None:
        super().__init__(stage)
        self.stage = stage


class Budget:
    def __init__(self, seconds: float | None = None) -> None:
        self.start = time.perf_counter()
        self.seconds = seconds
        self.deadline = None if seconds is None else self.start + seconds
        self.ms: dict[str, float] = {}
        self.current = "start"
        self._t = self.start
        self._ticks = 0

    def stage(self, name: str) -> None:
        now = time.perf_counter()
        self.ms[self.current] = self.ms.get(self.current, 0.0) + (now - self._t) * 1000.0
        self.current, self._t = name, now
        self.check()

    def check(self) -> None:
        if self.deadline is not None and time.perf_counter() > self.deadline:
            raise BudgetExceeded(self.current)

    def tick(self, every: int = 1024) -> None:
        self._ticks += 1
        if self._ticks % every == 0:
            self.check()

    def finish(self) -> dict[str, float]:
        """Close the current stage and return wall milliseconds per stage."""
        now = time.perf_counter()
        self.ms[self.current] = self.ms.get(self.current, 0.0) + (now - self._t) * 1000.0
        self._t = now
        return {k: round(v, 1) for k, v in self.ms.items() if k != "start" or v >= 0.1}
