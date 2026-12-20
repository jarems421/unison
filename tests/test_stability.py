"""Engineering 4.5 validation (quality and stability): results do not depend on the order travellers
are given, on trip names (a renaming that keeps every physical action), or on the hash seed."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from scenario_adapter import to_production
import unison
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex

ROOT = Path(__file__).resolve().parents[1]


def pools():
    spec = importlib.util.spec_from_file_location("e17_pools", ROOT / "experiments/17_engineering_4_5/pools.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def outcome(raw: dict, reverse: bool = False) -> dict:
    """Every category's outcome per person and its physical actions (stops and clocks, no trip
    names), so a renaming that keeps physical actions must give the same value."""
    g, travellers, cons = to_production(raw)
    if reverse:
        travellers = tuple(reversed(travellers))
    res = plan_collective_journey(CompiledTimetableIndex.build(g), travellers, cons)
    out = {"status": res.status}
    for cat, p in res.recommended_by_category.items():
        out[cat] = {t: (j.arrival_sec, j.leave_origin_sec,
                        [(getattr(s, "from_stop_id", ""), getattr(s, "to_stop_id", ""),
                          getattr(s, "departure_sec", getattr(s, "start_sec", 0))) for s in j.steps])
                    for t, j in sorted(p.journeys.items())}
        out[cat]["accompanied"] = p.accompanied_person_moving_sec
    return out


def renamed(raw: dict) -> dict:
    names = sorted(raw["trips"])
    new = {t: f"x{len(names) - i:03d}" for i, t in enumerate(names)}  # reverses the name order
    out = dict(raw)
    out["trips"] = {new[t]: c for t, c in raw["trips"].items()}
    out["links"] = [[new[a], i, new[b], j, k] for a, i, b, j, k in raw.get("links", ())]
    out["people"] = [{**p, "onboard": [new[p["onboard"][0]], p["onboard"][1]] if p.get("onboard") else None}
                     for p in raw["people"]]
    return out


class StabilityTests(unittest.TestCase):
    def scenarios(self, n: int = 120):
        mod = pools()
        return [r for r in mod.scenarios("regression") if r["id"].startswith(("reach", "dense"))][:n]

    def test_traveller_order_and_trip_names_do_not_change_outcomes(self) -> None:
        checked = 0
        for raw in self.scenarios():
            base = outcome(raw)
            self.assertEqual(outcome(raw, reverse=True), base, raw["id"])
            self.assertEqual(outcome(renamed(raw)), base, raw["id"])
            checked += base["status"] == "ok"
        self.assertGreater(checked, 5)

    def test_hash_seed_does_not_change_outcomes(self) -> None:
        ids = [r["id"] for r in self.scenarios(12)]
        code = ("import json,sys; sys.path[:0]=sys.argv[1:3]; import test_stability as T; "
                "S={r['id']: r for r in T.pools().scenarios('regression')}; "
                f"print(json.dumps({{i: T.outcome(S[i]) for i in {ids!r}}}, sort_keys=True))")
        outs = []
        for seed in ("1", "2"):
            env = dict(os.environ, PYTHONHASHSEED=seed)
            # the package under test, wherever it was imported from (the mutation check copies it)
            here = Path(__file__).resolve().parent
            proc = subprocess.run([sys.executable, "-c", code, str(Path(unison.__file__).resolve().parents[1]), str(here)],
                                  capture_output=True, text=True, env=env, cwd=here)
            self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
            outs.append(json.loads(proc.stdout))
        self.assertEqual(outs[0], outs[1])


if __name__ == "__main__":
    unittest.main()
