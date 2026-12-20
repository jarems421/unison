"""Engineering 4.6: the native kernel's boundary (review C5, I3).

A missing, malformed or foreign library falls back to Python with a recorded reason and never
escapes on first use. Out-of-range rows are refused before crossing the interface (2**63 used to
wrap and choose the wrong row). Cancellation from another thread uses the kernel's own atomic token,
registered and released under the budget's lock, and stops a running call promptly. The startup
parity check agrees with the Python loop."""

from __future__ import annotations

import os
from pathlib import Path
import random
import sys
import tempfile
import threading
import time
import unittest

from unison.routing import collective, native_dp
from unison.routing.budget import Budget, BudgetExceeded

BUILT = native_dp.library_path()


def heavy_rows(seed: int = 7, nc: int = 24, nl: int = 12, n: int = 60):
    rng = random.Random(seed)
    rows = [[(oi, tuple((c, 1) for c in sorted(rng.sample(range(nc), 4))), rng.randrange(600), 0, 0)
             for oi in range(n)] for _ in range(nl)]
    return rows, [300] * nc, [nl - 1] * nc


class LoaderTests(unittest.TestCase):
    def tearDown(self) -> None:
        os.environ.pop("UNISON_NATIVE_DP_PATH", None)
        native_dp._reset()

    def load(self, path: str):
        os.environ["UNISON_NATIVE_DP_PATH"] = path
        native_dp._reset()
        return native_dp._load()

    def test_missing_malformed_and_foreign_libraries_fall_back(self) -> None:
        self.assertIsNone(self.load(str(Path(tempfile.gettempdir()) / "no-such-unison-kernel.dll")))
        self.assertIn("no library", native_dp.load_error)
        with tempfile.NamedTemporaryFile("wb", suffix=".dll", delete=False) as f:
            f.write(b"this is not a shared library")
        try:
            self.assertIsNone(self.load(f.name))
            self.assertIn("cannot use", native_dp.load_error)
        finally:
            os.unlink(f.name)
        foreign = "kernel32.dll" if sys.platform == "win32" else "libc.so.6"
        if sys.platform == "win32":
            foreign = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / foreign)
        self.assertIsNone(self.load(foreign))  # a real library without the kernel's symbols
        self.assertIn("cannot use", native_dp.load_error)
        self.assertFalse(native_dp.enabled())

    def test_the_planner_falls_back_when_the_kernel_is_unusable(self) -> None:
        self.load(str(Path(tempfile.gettempdir()) / "no-such-unison-kernel.dll"))
        self.assertFalse(native_dp.enabled())  # the DP then runs the Python reference
        self.assertEqual(collective._reference_transitions([[(0, (), 0, 0, 0), (1, (), 5, 0, 0)]], [], [], "balanced", 2),
                         ([1], False))


@unittest.skipUnless(BUILT.exists() and native_dp._load() is not None, "native kernel not built")
class KernelBoundaryTests(unittest.TestCase):
    def test_out_of_range_rows_are_refused_and_python_decides(self) -> None:
        rows = [[(0, (), 0, 0, 0), (1, (), 2**63, 0, 0)]]
        with self.assertRaisesRegex(native_dp.NativeRejected, "bounds"):  # refused before the kernel is called
            native_dp.combine(rows, [], [], "balanced", 2)
        self.assertEqual(collective._reference_transitions(rows, [], [], "balanced", 2)[0], [1])

    def test_cancel_from_another_thread_stops_a_running_call(self) -> None:
        rows, dur, last = heavy_rows()
        start = time.perf_counter()
        native_dp.combine(rows, dur, last, "balanced", 25_000)
        whole = time.perf_counter() - start
        self.assertGreater(whole, 0.05)  # real work, so the cancellation lands mid-call
        budget = Budget(None)
        out: dict = {}

        def run() -> None:
            try:
                native_dp.combine(rows, dur, last, "balanced", 25_000, budget)
            except BudgetExceeded as stop:
                out["cause"] = stop.cause
            out["done"] = time.perf_counter()

        th = threading.Thread(target=run)
        th.start()
        time.sleep(min(0.02, whole / 4))
        t0 = time.perf_counter()
        budget.cancel()
        th.join()
        self.assertEqual(out.get("cause"), "cancelled")
        self.assertLess(out["done"] - t0, 0.25)
        self.assertEqual(budget._native, [])  # the token was released

    def test_cancellation_before_registration_is_seen(self) -> None:
        rows, dur, last = heavy_rows(nl=3)
        budget = Budget(None)
        budget.cancel()
        with self.assertRaises(BudgetExceeded):
            native_dp.combine(rows, dur, last, "balanced", 25_000, budget)

    def test_startup_parity_check(self) -> None:
        self.assertTrue(native_dp.self_test())


if __name__ == "__main__":
    unittest.main()
