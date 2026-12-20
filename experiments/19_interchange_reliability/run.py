"""Experiment 19: interchange reliability (Engineering 4.6).

Plans every registered group under two transfer policies on the same snapshot:

* `calibrated`: the Engineering 3-4.5 minimums (TfL planner model, assumed and default station times,
  street walks at 1.25 m/s, published National Rail rules);
* `reliable`: the slower-walker policy (`unison.ingestion.london.RELIABLE_POLICY`): street walks at
  0.97 m/s and other walking-based change times scaled by 1.11 / 0.97; published rules and
  stay-aboard links unchanged.

Every recommended plan, and each person's separate journey, from either policy is then judged on
the calibrated timetable (the common reference), change by change:

* spare: the next departure minus (arrival + the calibrated minimum for that change);
* slow-walker allowance: what the slower-walker policy adds to that change;
* evidence: the calibrated edge's certainty and provenance.

Scenarios (deterministic what-ifs, no probabilities): `slow`, where each change needs its own
slow-walker allowance on top of the calibrated minimum (true of the slower-walker plans by
construction, so a consistency check for them, not evidence); and `+60`, `+120`, `+180`, where every
change needs that many seconds more. A person keeps the plan when every change has at least that much
spare; a group when everyone does. For the first change a person would miss, the consequence is
exact: the earliest arrival from that boarding stop once the planned vehicle has gone, minus the
planned arrival (the next service, or another route). Quality: arrival after each person's calibrated
separate earliest, accompanied time, changes, availability of categories; planner time.

Usage (repository root):  python experiments/19_interchange_reliability/run.py [--only G21,G24] [--label NAME]
Writes experiments/19_interchange_reliability/results/<label>.json and prints the summary.
"""

from __future__ import annotations

import argparse
from collections import Counter
import gc
import importlib.util
import json
from pathlib import Path
import statistics
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "src")]
_spec = importlib.util.spec_from_file_location("e17_run", ROOT / "experiments/17_engineering_4_5/run.py")
e17 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e17)  # type: ignore[union-attr]

from unison.ingestion.london import CALIBRATED_POLICY, RELIABLE_POLICY, boardable_grid  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import RideLeg, TransferLeg  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.exact import INF, ReadyAt, forward_earliest  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402

SCENARIOS = ("slow", "+60", "+120", "+180")


def edge_board_after(index: CompiledTimetableIndex, u: str, v: str) -> tuple[int | None, str]:
    for e in index.graph.transfer_options(u, index.default_same_stop_transfer_sec):
        if e.to_stop_id == v:
            return e.board_after_sec, f"{e.certainty}/{e.provenance}"
    return None, "missing"


def changes(journey) -> list[tuple[str, str, int, int]]:
    """(from stop, to stop, arrival at the change, next departure) for every change of vehicle."""
    out = []
    steps = list(journey.steps)
    prev_ride = None
    pending = None
    for s in steps:
        if isinstance(s, RideLeg):
            if prev_ride is not None and not s.in_seat_from_previous:
                u, v = (pending.from_stop_id, pending.to_stop_id) if pending else (prev_ride.to_stop_id, s.from_stop_id)
                out.append((u, v, prev_ride.arrival_sec, s.departure_sec))
            prev_ride, pending = s, None
        elif isinstance(s, TransferLeg) and s.kind == "transfer" and prev_ride is not None:
            pending = s
    return out


def judge(cal: CompiledTimetableIndex, rel: CompiledTimetableIndex, journey, req) -> dict:
    out = {"changes": [], "arrival": journey.arrival_sec, "changes_n": 0}
    for u, v, arr, dep in changes(journey):
        b_cal, ev = edge_board_after(cal, u, v)
        b_rel, _ = edge_board_after(rel, u, v)
        if b_cal is None:
            out["changes"].append({"at": f"{u}->{v}", "spare": None, "allowance": None, "evidence": ev})
            continue
        out["changes"].append({"at": f"{u}->{v}", "u": u, "v": v, "arr": arr, "dep": dep, "spare": dep - arr - b_cal,
                               "allowance": max(0, (b_rel if b_rel is not None else b_cal) - b_cal), "evidence": ev,
                               "board_after": b_cal})
    out["changes_n"] = len(out["changes"])
    return out


def consequence(cal: CompiledTimetableIndex, req, ch: dict, planned_arrival: int) -> int | None:
    """Arrival delay if this change's departure is missed: the earliest journey from the boarding
    stop once that vehicle has gone (the same for any delay that misses it, to within the wait)."""
    dest = {d.stop_id: d.walk_seconds for d in req.destinations}
    ready = ch["dep"] + 1
    res = forward_earliest(cal, req.traveller_id, [ReadyAt(ch["v"], ready, 0, "late")], dest, ready,
                           ready_time_sec=req.ready_time_sec, scan_until_sec=ready + 7200, reconstruct=False)
    return None if res.arrival_sec >= INF else res.arrival_sec - planned_arrival


def evaluate(cal, rel, plan_journeys: dict, reqs: dict, memo: dict) -> dict:
    people = {}
    for t, j in plan_journeys.items():
        p = judge(cal, rel, j, reqs[t])
        for sc in SCENARIOS:
            miss = None
            for ch in p["changes"]:
                if ch["spare"] is None:
                    continue
                need = ch["allowance"] if sc == "slow" else int(sc[1:])
                if ch["spare"] < need:
                    miss = (ch, need)
                    break
            if miss is None:
                p[sc] = {"keeps": True}
            else:
                ch, need = miss
                key = (t, ch["v"], ch["dep"], j.arrival_sec)
                if key not in memo:
                    memo[key] = consequence(cal, reqs[t], ch, j.arrival_sec)
                p[sc] = {"keeps": False, "at": ch["at"], "delay": memo[key]}
        people[t] = p
    return people


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--label", default="e46")
    ap.add_argument("--budget", type=float, default=120.0)
    args = ap.parse_args()
    graphs = {}
    for name, policy in (("calibrated", CALIBRATED_POLICY), ("reliable", RELIABLE_POLICY)):
        g = load_london_graph(policy, verbose=False)
        idx = CompiledTimetableIndex.build(g)
        idx.prewarm()
        graphs[name] = (g, idx)
    grid = boardable_grid(graphs["calibrated"][0])
    gc.collect()
    gc.freeze()
    cal = graphs["calibrated"][1]
    rel = graphs["reliable"][1]
    reg = json.loads((ROOT / "experiments/08_benchmark/registry.json").read_text(encoding="utf-8"))
    only = set(filter(None, args.only.split(",")))
    rows = []
    memo: dict = {}
    for sc_def in reg["groups"]:
        if only and sc_def["id"] not in only:
            continue
        row = {"group": sc_def["id"], "pattern": sc_def["pattern"], "split": sc_def["split"], "policies": {}}
        # identical requests under both policies: only change times differ, never access walks
        trav, locks = e17.travellers(graphs["calibrated"][0], CALIBRATED_POLICY, grid, sc_def)
        reqs = {t.traveller_id: t for t in trav}
        for name, (g, idx) in graphs.items():
            t0 = time.perf_counter()
            res = plan_collective_journey(idx, trav, locks, budget_sec=args.budget)
            wall = time.perf_counter() - t0
            entry = {"status": res.status, "wall_s": round(wall, 3), "categories": {}, "separate": None}
            for cat, p in res.recommended_by_category.items():
                entry["categories"][cat] = {"accompanied": p.accompanied_person_moving_sec,
                                            "people": evaluate(cal, rel, p.journeys, reqs, memo)}
            if res.baselines:
                entry["separate"] = {"people": evaluate(cal, rel, res.baselines, reqs, memo)}
            row["policies"][name] = entry
        # each person's calibrated separate earliest arrival: the reference for extra time
        row["reference_arrival"] = {t: p["arrival"] for t, p in
                                    (row["policies"]["calibrated"]["separate"] or {"people": {}})["people"].items()}
        rows.append(row)
        print(row["group"], {n: (e["status"], e["wall_s"], sorted(e["categories"])) for n, e in row["policies"].items()},
              flush=True)
    out = HERE / "results" / f"{args.label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"label": args.label, "graph": {n: g.graph_version for n, (g, _) in graphs.items()},
                               "rows": rows}, indent=0), encoding="utf-8")
    summarise(rows)


def summarise(rows: list) -> None:
    for kind in ("Balanced", "Fastest", "Maximum Time Together", "Cheapest", "separate"):
        print(f"\n== {kind}")
        for name in ("calibrated", "reliable"):
            people = groups = 0
            keeps = Counter()
            gkeeps = Counter()
            extra, acc, nchg, spares, delays = [], 0, 0, [], {sc: [] for sc in SCENARIOS}
            avail = 0
            for r in rows:
                e = r["policies"][name]
                block = e["separate"] if kind == "separate" else e["categories"].get(kind)
                if not block:
                    continue
                avail += 1
                groups += 1
                if kind != "separate":
                    acc += block["accompanied"]
                ps = block["people"]
                for sc in SCENARIOS:
                    gkeeps[sc] += all(p[sc]["keeps"] for p in ps.values())
                for t, p in ps.items():
                    people += 1
                    nchg += p["changes_n"]
                    ref = r["reference_arrival"].get(t)
                    if ref is not None:
                        extra.append(p["arrival"] - ref)
                    spares += [c["spare"] for c in p["changes"] if c["spare"] is not None]
                    for sc in SCENARIOS:
                        keeps[sc] += p[sc]["keeps"]
                        if not p[sc]["keeps"] and p[sc]["delay"] is not None:
                            delays[sc].append(p[sc]["delay"])
            if not people:
                continue
            sp = sorted(spares)
            print(f"  {name:<10} groups {groups} people {people} changes {nchg} | keep every change: "
                  + ", ".join(f"{sc} {keeps[sc]}/{people} ({gkeeps[sc]}/{groups} groups)" for sc in SCENARIOS))
            print(f"  {'':<10} spare p10/p50/p90 {sp[len(sp) // 10] if sp else '-'}/{sp[len(sp) // 2] if sp else '-'}/"
                  f"{sp[len(sp) * 9 // 10] if sp else '-'} s, under 60 s {sum(x < 60 for x in sp)}/{len(sp)} | "
                  f"extra vs calibrated separate: mean {statistics.mean(extra) if extra else 0:.0f} s, "
                  f"median {statistics.median(extra) if extra else 0:.0f} s | accompanied {acc / 60:.0f} min | "
                  + "miss delay median " + ", ".join(f"{sc} {statistics.median(d) if d else '-'}" for sc, d in delays.items()))
    for name in ("calibrated", "reliable"):
        walls = sorted(r["policies"][name]["wall_s"] for r in rows)
        print(f"\n{name}: planner wall p50 {walls[len(walls) // 2]:.2f} s, max {walls[-1]:.2f} s, total {sum(walls):.1f} s; "
              f"statuses {dict(Counter(r['policies'][name]['status'] for r in rows))}")


if __name__ == "__main__":
    main()
