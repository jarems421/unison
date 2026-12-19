"""Engineering 4.5 P0: the Experiment 17 evidence ledger refuses to reuse or compare attempts
made under a different runner, policy or other controlled setting, refuses duplicate attempts
and never writes to historic records."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("e17_ledger", ROOT / "experiments/17_engineering_4_5/ledger.py")
ledger = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ledger)  # type: ignore[union-attr]


def attempt(**kw) -> dict:
    rec = {"label": "t", "graph_version": "g1", "policy_tag": "pol:1", "registry_sha256": "r1", "budget_sec": 120.0,
           "runner_sha256": "run1", "python": "3.13.15", "os": "Windows", "cpu": "cpu", "logical_cores": 12,
           "memory_gb": 16, "gc_freeze": False, "menu_search": "runs", "source_sha256": "s1",
           "code_revision": "abc", "code_dirty": False, "dirty_sha256": None, "group": "G01", "variant": "default",
           "repeat": 1, "seed": 0, "trace": False}
    rec.update(kw)
    return rec


class EvidenceLedgerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.path = ledger.RESULTS / f"test-{uuid.uuid4().hex}.jsonl"

    def tearDown(self) -> None:
        self.path.unlink(missing_ok=True)

    def test_duplicate_attempt_is_refused(self) -> None:
        book = ledger.Ledger(self.path)
        book.append(attempt())
        with self.assertRaises(ledger.DuplicateAttempt):
            book.append(attempt())
        with self.assertRaises(ledger.DuplicateAttempt):
            ledger.Ledger(self.path).append(attempt())  # also after reloading the file

    def test_altered_runner_or_policy_cannot_reuse_an_attempt(self) -> None:
        book = ledger.Ledger(self.path)
        book.append(attempt())
        for change in ({"runner_sha256": "run2"}, {"policy_tag": "pol:2"}, {"graph_version": "g2"},
                       {"budget_sec": 60.0}, {"gc_freeze": True}, {"source_sha256": "s2"}, {"cpu": "other"}):
            with self.subTest(change=change):
                self.assertFalse(book.has(attempt(**change)))  # a resume would rerun it, never reuse
                with self.assertRaises(ledger.Incomparable):
                    ledger.pair(attempt(), attempt(**change))

    def test_named_variation_is_allowed_and_nothing_else(self) -> None:
        ledger.pair(attempt(), attempt(source_sha256="s2", code_revision="def"), vary=("source_sha256",))
        with self.assertRaises(ledger.Incomparable):
            ledger.pair(attempt(), attempt(source_sha256="s2", policy_tag="pol:2"), vary=("source_sha256",))

    def test_historic_records_are_read_only(self) -> None:
        with self.assertRaises(PermissionError):
            ledger.Ledger(ROOT / "experiments/14_performance/results/attempts.jsonl")

    def test_censored_quantile_is_nearest_rank(self) -> None:
        xs = [float(i) for i in range(1, 31)]
        self.assertEqual(ledger.censored_quantile(xs, 0.5, 120), "15.00 s")
        self.assertEqual(ledger.censored_quantile(xs, 0.9, 120), "27.00 s")
        self.assertEqual(ledger.censored_quantile(xs[:-1] + [None], 1.0, 120), "> 120 s")


if __name__ == "__main__":
    unittest.main()
