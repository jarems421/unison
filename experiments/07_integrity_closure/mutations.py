"""Experiment 07: mutation check of the Engineering 2.1 integrity rules.

Each mutation disables one rule in a temporary copy of `src/`, then runs the unit suite
against that copy. A mutation is "killed" when at least one test fails, i.e. the suite would
notice if the rule regressed. Survivors are either untested rules or redundant checks; each
is listed in the README with its explanation.

Usage (repository root):
    python experiments/07_integrity_closure/mutations.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent

# (id, rule, file under src/unison, original text, mutated text)
MUTATIONS = [
    ("M01", "walk legs keep the edge's boarding minimum", "validation.py",
     "max(s.end_sec, s.start_sec + e.board_after_sec)",
     "max(s.end_sec, s.start_sec + (e.walk_seconds if s.kind == \"walk\" else e.board_after_sec))"),
    ("M02", "unreported shared interval rejected", "validation.py",
     "reasons.append(f\"shared interval not reported:", "str(f\"shared interval not reported:"),
    ("M03", "invented shared interval rejected", "validation.py",
     "reasons.append(f\"shared interval not ridden together:", "str(f\"shared interval not ridden together:"),
    ("M04", "unreported coordination event rejected", "validation.py",
     "reasons.append(f\"coordination event not reported:", "str(f\"coordination event not reported:"),
    ("M05", "invented coordination event rejected", "validation.py",
     "reasons.append(f\"coordination event did not happen:", "str(f\"coordination event did not happen:"),
    ("M06", "claimed origin departure must match the first step", "validation.py",
     "if journey.leave_origin_sec != expected_leave:", "if False:"),
    ("M07", "traveller already at a destination is a valid journey", "validation.py",
     "elif state[0] == \"origin\" and not steps and", "elif False and not steps and"),
    ("M08", "leg certainty and provenance claims match the graph", "validation.py",
     "if (s.provenance, s.certainty) != (e.provenance, e.certainty):", "if False:"),
    ("M09", "listed movements match the trip's calls", "validation.py",
     "if claimed_atoms != expected_atoms or", "if False and claimed_atoms != expected_atoms or"),
    ("M10", "comparison connections match the replay", "validation.py",
     "if tuple(comp.connections) != tuple(res.connections):", "if False:"),
    ("M11", "stated saving follows from the plan's fares", "validation.py",
     "comp.saving_pence is not None and (", "False and ("),
    ("M12", "prohibited change rejected by replay (also enforced by transfer_options)", "validation.py",
     "if (s.from_stop_id, s.to_stop_id) in graph.prohibited_transfers:", "if False:"),
    ("M13", "default same-stop change respects prohibitions", "models.py",
     "if (stop_id, stop_id) not in self.prohibited_transfers and not any(", "if not any("),
    ("M14", "movement history before the request is not counted", "models.py",
     "if a.arrival_sec <= self.ready_time_sec:", "if False:"),
    ("M15", "the movement in progress is clipped at the request time", "models.py",
     "if a.departure_sec < self.ready_time_sec:", "if False:"),
    ("M16", "a masked movement cannot be ridden through", "routing/exact.py",
     "            if boarded_call.get(trip[pos], INF) <= call[pos]:\n                del boarded_call[trip[pos]]\n"
     "                del trip_bp[trip[pos]]\n",
     "            pass\n"),
    ("M17", "a linked-trip row naming two stations is quarantined", "ingestion/gtfs.py",
     "if len(named) > 1:", "if False:"),
    ("M18", "fragility examines every change", "comparison.py",
     "fragile = bool(weak)",
     "fragile = bool(tight is not None and tight[0] < FRAGILE_MARGIN_SEC "
     "and tight[2] in (\"assumed\", \"estimated\", \"uncertain\"))"),
    ("M19", "group-found tied journeys join the comparator pool", "routing/collective.py",
     "tie_pool[t] = _unique(tie_pool[t] + [j for j in found if j.arrival_sec == bounds[t].earliest_arrival])",
     "tie_pool[t] = tie_pool[t]"),
    ("M20", "compressed DP counts sharing inside a locked group", "routing/collective.py",
     "inc += sum(dur[k] * n for k, n in local.items() if n >= 2)", "inc += 0"),
    ("M21", "menu journeys of onboard travellers are not priced", "routing/collective.py",
     "merged[sig] = _priced(graph, j, req)", "merged[sig] = replace(j, fare=evaluate_journey_fare(graph, j, req))"),
    ("M22", "parting events are reported", "recommendations.py",
     "                elif not stay:", "                elif False:"),
    ("M23", "one pessimistic fare map for ranking and fallback", "recommendations.py",
     "worst_known = pessimistic_fare if pessimistic_fare is not None else pessimistic_fares(list(frontier))",
     "worst_known = pessimistic_fares([p for p in frontier if is_useful_shared_plan(p)])"),
    # Engineering 3
    ("M24", "no boarding before the recorded change leg ends", "validation.py",
     "max(s.end_sec, s.start_sec + e.board_after_sec)", "s.start_sec + e.board_after_sec"),
    ("M25", "a walk longer than its minimum still has to be walked", "models.py",
     "return max(self.min_seconds, self.walk_seconds)", "return self.min_seconds"),
    ("M26", "conflict proofs include the ride in progress", "routing/collective.py",
     "        positions.add(ct.trip_conn_pos[ct.trip_idx[st.trip_id]][st.next_call_idx - 1])\n",
     "        pass\n"),
    ("M27", "insufficient time together is proven by the shared-time bound", "routing/collective.py",
     "    if possible < c.min_shared_sec:", "    if False:"),
    ("M28", "school-term journeys follow the school calendar", "ingestion/txc.py",
     '    so = prof.find("t:ServicedOrganisationDayType", ns)', "    so = None"),
    ("M29", "rail platforms join their station's interchange complex", "ingestion/london.py",
     "        if not st.hub_id and parent is not None and parent.hub_id:", "        if False:"),
    ("M30", "a TfL upper bound never lengthens a Unison default", "ingestion/london.py",
     "                           and cur.board_after_sec > bound):", "                           ):"),
]


def run_suite(src: Path, tests: Path) -> tuple[bool, str]:
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(src), str(tests)]))
    proc = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(tests)],
                          capture_output=True, text=True, env=env, timeout=600)
    failed = [ln.split(" (")[0].split(": ", 1)[-1] for ln in proc.stderr.splitlines()
              if ln.startswith(("FAIL:", "ERROR:"))]
    return proc.returncode == 0, ", ".join(failed[:4])


def main() -> None:
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        tests = work / "tests"
        shutil.copytree(ROOT / "tests", tests)
        ok, _ = run_suite(ROOT / "src", tests)
        if not ok:
            raise SystemExit("the unmutated suite fails; fix it before mutating")
        for mid, rule, rel, old, new in MUTATIONS:
            src = work / f"src_{mid}"
            shutil.copytree(ROOT / "src", src, ignore=shutil.ignore_patterns("__pycache__"))
            target = src / "unison" / rel
            text = target.read_text(encoding="utf-8")
            if text.count(old) != 1:
                raise SystemExit(f"{mid}: target text not found exactly once in {rel}")
            target.write_text(text.replace(old, new), encoding="utf-8")
            passed, failing = run_suite(src, tests)
            results.append({"id": mid, "rule": rule, "file": rel, "killed": not passed, "failing_tests": failing})
            print(f"{mid} {'killed  ' if not passed else 'SURVIVED'} {rule}" + (f"  [{failing}]" if failing else ""),
                  flush=True)
            shutil.rmtree(src)
    out = HERE / "results/mutations.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"killed": sum(r["killed"] for r in results), "total": len(results),
                               "mutations": results}, indent=2), encoding="utf-8")
    print(f"{sum(r['killed'] for r in results)}/{len(results)} killed. Saved {out}")


if __name__ == "__main__":
    main()
