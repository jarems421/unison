"""P7 robustness on the registered London groups (beside Experiment 15).

Plans every group with the current planner, then for each category winner and for each person's
separate earliest journey: every boarding's margin from replay, by kind (first boarding from the
origin, change, join) and evidence level; and fixed-plan stress tests adding 60 and 120 s to every
change, and separately to every first boarding (access). A margin equal to the shock survives.
For each person who no longer makes a boarding: the recovery journey's delay (the earliest onward
journey from that point) and whose company is lost. These are deterministic what-ifs: no
missed-connection probability is claimed without field observations.

Usage (repository root):  python experiments/17_engineering_4_5/robustness.py [--only G21,G22]
"""

from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "src")]
_spec = importlib.util.spec_from_file_location("e17_run", HERE / "run.py")
e17 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e17)  # type: ignore[union-attr]

from unison.ingestion.london import CALIBRATED_POLICY, boardable_grid  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import CollectivePlan  # noqa: E402
from unison.reliability import margins, stress  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402

OUT = HERE / "results" / "robustness.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    graph = load_london_graph(CALIBRATED_POLICY, verbose=False)
    index = CompiledTimetableIndex.build(graph).prewarm()
    grid = boardable_grid(graph)
    reg = json.loads((ROOT / "experiments/08_benchmark/registry.json").read_text(encoding="utf-8"))
    only = set(filter(None, args.only.split(",")))
    rows = []
    for sc in reg["groups"]:
        if only and sc["id"] not in only:
            continue
        trav, locks = e17.travellers(graph, CALIBRATED_POLICY, grid, sc)
        reqs = {t.traveller_id: t for t in trav}
        res = plan_collective_journey(index, trav, locks, budget_sec=180)
        if res.status not in ("ok",):
            rows.append({"group": sc["id"], "status": res.status})
            continue
        solo = CollectivePlan(dict(res.baselines), dict(res.baselines), (), ())
        for cat, plan in [*res.recommended_by_category.items(), ("separate", solo)]:
            m = margins(index, plan, reqs)
            entry = {"group": sc["id"], "category": cat, "people": len(plan.journeys), "margins": [], "stress": {}}
            for t, ms in m.items():
                for x in ms:
                    entry["margins"].append({"person": t, "kind": "join" if x.joins else x.kind, "spare": x.spare_sec,
                                             "evidence": x.evidence})
            for scope in (("change",), ("first",)):
                for added in (60, 120):
                    out = stress(index, plan, reqs, added, scope)
                    entry["stress"][f"{scope[0]}+{added}"] = {
                        t: {"survives": o.survives, "delay": o.delay_sec, "lost_company": list(o.lost_company)}
                        for t, o in out.items()}
            rows.append(entry)
        print(sc["id"], res.status, flush=True)
    OUT.write_text(json.dumps(rows, indent=0), encoding="utf-8")
    summarise(rows)


def summarise(rows: list[dict]) -> None:
    by = Counter()
    for r in rows:
        for x in r.get("margins", []):
            if x["spare"] is None:
                continue
            band = "<60" if x["spare"] < 60 else "<120" if x["spare"] < 120 else ">=120"
            by[(r["category"] == "separate", x["kind"], x["evidence"], band)] += 1
    print("margins (separate?, kind, evidence, spare band): count")
    for k in sorted(by):
        print(" ", k, by[k])
    for label in ("change+60", "change+120", "first+60", "first+120"):
        for solo in (False, True):
            people = [o for r in rows if "stress" in r and (r["category"] == "separate") == solo
                      and r["category"] in ("Balanced", "separate") for o in r["stress"][label].values()]
            groups = [r for r in rows if "stress" in r and (r["category"] == "separate") == solo
                      and r["category"] in ("Balanced", "separate")]
            whole = sum(all(o["survives"] for o in r["stress"][label].values()) for r in groups)
            delays = sorted(o["delay"] for o in people if not o["survives"] and o["delay"] is not None)
            print(f"{label:<11} {'separate' if solo else 'Balanced'}: {sum(o['survives'] for o in people)}/{len(people)} "
                  f"people keep every boarding; whole parties {whole}/{len(groups)}; recovery delays (s) {delays[:12]}"
                  f"{'...' if len(delays) > 12 else ''}; company lost by "
                  f"{sum(bool(o['lost_company']) for o in people)}")


if __name__ == "__main__":
    main()
