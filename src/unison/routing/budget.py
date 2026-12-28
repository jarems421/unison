"""Planner time budget, cancellation, memory guard and stage clock (Engineering 4, 4.5).

A budget is cooperative: stage boundaries call `stage()`, long loops call `tick()`, and both
raise `BudgetExceeded` once the deadline has passed, the request was cancelled or the process
grew past its memory ceiling. The planner turns that into an explicit `search_incomplete` result,
never a claim that nothing worthwhile or feasible exists. The same object records wall time per
stage (each stop names the stage that was actually running), and the longest gap between two
polls, so a too-coarse loop shows up in the diagnostics.
"""

from __future__ import annotations

import ctypes
import os
import threading
import time


class BudgetExceeded(Exception):
    def __init__(self, stage: str, cause: str = "time") -> None:
        super().__init__(stage)
        self.stage = stage
        self.cause = cause  # time | cancelled | memory


# Set up once. The function object is shared by every thread, so building the structure inside each call let a
# request arriving while another was planned swap the type under it, and that plan failed (docs/engineering/20).
if os.name == "nt":
    class _Memory(ctypes.Structure):  # PROCESS_MEMORY_COUNTERS_EX
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                    ("PrivateUsage", ctypes.c_size_t)]
    _k32 = ctypes.WinDLL("kernel32")  # our own handle: other code cannot change these signatures
    _k32.GetCurrentProcess.restype = ctypes.c_void_p
    _k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Memory), ctypes.c_ulong]


def process_private_mb() -> float | None:
    """This process's memory now: private committed memory (Windows) or current resident size
    (Linux, from /proc/self/statm). Never a high-water mark: a peak reached once would refuse every
    later request (review I3). Safe to call from several threads."""
    if os.name == "nt":
        m = _Memory(cb=ctypes.sizeof(_Memory))
        if _k32.K32GetProcessMemoryInfo(_k32.GetCurrentProcess(), ctypes.byref(m), m.cb):
            return m.PrivateUsage / 2**20
        return None
    try:
        with open("/proc/self/statm", encoding="ascii") as f:
            resident_pages = int(f.read().split()[1])
        return resident_pages * os.sysconf("SC_PAGE_SIZE") / 2**20
    except (OSError, ValueError, IndexError, AttributeError):
        return None  # no current measure here: the memory guard is then inactive, never guessed


class Budget:
    def __init__(self, seconds: float | None = None, clock=time.perf_counter, memory_mb: float | None = None) -> None:
        """`seconds`: wall budget from now. `clock`: a monotonic clock (injectable for tests).
        `memory_mb`: stop when this process's memory passes it (checked every few hundred polls)."""
        self.clock = clock
        self.start = clock()
        self.seconds = seconds
        self.deadline = None if seconds is None else self.start + seconds
        self.memory_mb = memory_mb
        self.ms: dict[str, float] = {}
        self.current = "start"
        self._t = self.start
        self._ticks = 0
        self._checks = 0
        self._last_poll = self.start
        self.max_poll_gap_ms = 0.0
        self.cancelled = False
        # Cancellers of running native kernels (routing.native_dp): each sets that call's atomic
        # token. Registration, removal and cancel() share one lock, so a token is never set after
        # it was freed (review C5).
        self._native_lock = threading.Lock()
        self._native: list = []

    def register_native(self, canceller) -> None:
        with self._native_lock:
            self._native.append(canceller)
            if self.cancelled:
                canceller()

    def unregister_native(self, canceller) -> None:
        with self._native_lock:
            self._native.remove(canceller)

    def cancel(self) -> None:
        """Ask the search to stop at its next poll (from another thread, a caller or a service)."""
        with self._native_lock:
            self.cancelled = True
            for canceller in self._native:
                canceller()

    def stage(self, name: str) -> None:
        # Check first, under the stage that was running: a stop then names the stage that used the
        # time, not the next one (review F9).
        self.check()
        now = self.clock()
        self.ms[self.current] = self.ms.get(self.current, 0.0) + (now - self._t) * 1000.0
        self.current, self._t = name, now

    def check(self) -> None:
        now = self.clock()
        gap = (now - self._last_poll) * 1000.0
        if gap > self.max_poll_gap_ms:
            self.max_poll_gap_ms = gap
        self._last_poll = now
        if self.cancelled:
            raise BudgetExceeded(self.current, "cancelled")
        if self.deadline is not None and now > self.deadline:
            raise BudgetExceeded(self.current, "time")
        if self.memory_mb is not None:
            self._checks += 1
            if self._checks % 256 == 1:
                used = process_private_mb()
                if used is not None and used > self.memory_mb:
                    raise BudgetExceeded(self.current, "memory")

    def tick(self, every: int = 1024) -> None:
        self._ticks += 1
        if self._ticks % every == 0:
            self.check()

    def finish(self) -> dict[str, float]:
        """Close the current stage and return wall milliseconds per stage."""
        now = self.clock()
        self.ms[self.current] = self.ms.get(self.current, 0.0) + (now - self._t) * 1000.0
        self._t = now
        return {k: round(v, 1) for k, v in self.ms.items() if k != "start" or v >= 0.1}
