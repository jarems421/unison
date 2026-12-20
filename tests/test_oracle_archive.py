"""Engineering 4.5 validation (deterministic CI subset): the registered regression pool against the
oracle's archived expected results (`tests/fixtures/oracle_regression.json`, written by
`experiments/17_engineering_4_5/oracle_sweep.py --archive`).

The oracle must still produce exactly the archived results (it never imports the planner, so a
change here is a change to the reference itself and needs a new archive with a reason). The
planner must show no mismatch of any class on any scenario, and recall may only improve: the
scenarios listed in KNOWN_RECALL_MISSES are the bounded losses recorded at P10 (Engineering 4.5
report, section 9)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import unittest

import oracle_events as oracle
from scenario_adapter import compare

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "tests/fixtures/oracle_regression.json"
CLASSES = ("invalid", "inadmissible", "false_proof", "false_unreachable", "wrong_instructions", "dismissed_useful")
KNOWN_RECALL_MISSES = {"tiny-3028", "tiny-3043", "reach-7219", "reach-7286"}


def _module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


class OracleArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.archive = json.loads(ARCHIVE.read_text(encoding="utf-8"))
        cls.sweep = _module("e17_oracle_sweep", ROOT / "experiments/17_engineering_4_5/oracle_sweep.py")
        pools = cls.sweep.pools
        cls.raws = {r["id"]: r for r in pools.scenarios(cls.archive["pool"])}

    def test_archive_covers_every_family_of_the_regression_pool(self) -> None:
        self.assertEqual(self.archive["pool"], "regression")
        held = {i for fam in self.archive["families"].values() for i in fam}
        self.assertEqual(held, set(self.raws))

    def test_oracle_reproduces_its_archived_results(self) -> None:
        for fam in self.archive["families"].values():
            for sid, expected in fam.items():
                got = json.loads(json.dumps(self.sweep.summary_of(oracle.solve(self.raws[sid]))))
                self.assertEqual(got, expected, sid)

    def test_planner_has_no_mismatch_and_recall_only_improves(self) -> None:
        scored = 0
        for sid, raw in sorted(self.raws.items()):
            rep = compare(raw)
            for c in CLASSES:
                self.assertFalse(rep.get(c), f"{sid}: {c} {rep.get(c)}")
            if rep.get("missing"):
                self.assertIn(sid, KNOWN_RECALL_MISSES, f"{sid}: new recall loss {rep['missing']}")
            scored += rep["oracle_complete"] and not rep["oracle_unsupported"]
        self.assertGreater(scored, 90)


if __name__ == "__main__":
    unittest.main()
