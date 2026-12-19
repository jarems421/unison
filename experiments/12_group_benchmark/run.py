"""Experiment 12: the registered group scenarios, their comparators and their sensitivity.

For every group in the frozen benchmark (experiments/08_benchmark/registry.json):

* plan it with the product planner (endpoints as station-centred points with 800 m
  catchments, 18-minute detour allowance as in Experiment 04, strict requirements and onboard
  travellers as registered);
* replay every category winner independently with its requirements and deadlines;
* check each off-vehicle traveller's own comparator (their earliest separate journey) against
  TfL's Journey Planner, the independent reference used in Experiment 09.

Run once per policy; `compare.py` then reports which recommendations change between runs
(the ±60 s interchange sensitivity of roadmap 3B).

Usage (repository root, snapshot built):
    python experiments/12_group_benchmark/run.py --policy baseline --fetch
    python experiments/12_group_benchmark/run.py --policy calibrated --label calibrated
    python experiments/12_group_benchmark/run.py --policy calibrated --delta 60 --label plus60
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments/09_tfl_comparator"))

from run import policy_named, tfl_journeys, tfl_payload  # noqa: E402  (Experiment 09)
from unison.ingestion.london import access_stops_near, boardable_grid  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import (  # noqa: E402
    CompanionConstraint,
    OnboardState,
    RideLeg,
    TravellerRequest,
    parse_hhmmss,
)
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402
from unison.validation import replay_plan  # noqa: E402

HERE = Path(__file__).resolve().parent
REGISTRY = ROOT / "experiments/08_benchmark/registry.json"
DETOUR_SEC = 18 * 60


def point(graph, policy, grid, token: str):
    st = next(graph.stops[s] for s in graph.resolve_query_stops(token) if graph.stops[s].lat is not None)
    return access_stops_near(graph, st.lat, st.lon, policy, 800.0, grid)


def travellers(graph, policy, grid, sc: dict) -> tuple[tuple[TravellerRequest, ...], tuple[CompanionConstraint, ...]]:
    ready = parse_hhmmss(sc["time"])
    out = []
    for t in sc["travellers"]:
        dest = point(graph, policy, grid, t["destination"])
        if "onboard" in t:
            out.append(TravellerRequest(t["id"], (), dest, ready, DETOUR_SEC,
                                        onboard=OnboardState(t["onboard"]["trip_id"], t["onboard"]["next_call_seq"])))
        else:
            out.append(TravellerRequest(t["id"], point(graph, policy, grid, t["origin"]), dest, ready, DETOUR_SEC))
    locks = tuple(CompanionConstraint(tuple(lk["travellers"]), lk["mode"], lk.get("escorted"), lk["min_shared_sec"])
                  for lk in sc["locks"])
    return tuple(out), locks


def signature(plan) -> dict:
    return {t: [f"{s.trip_id}:{s.from_seq}-{s.to_seq}" for s in j.steps if isinstance(s, RideLeg)]
            for t, j in sorted(plan.journeys.items())}


CAP_SEC = 180  # per-scenario planner budget; longer runs are recorded as timeouts
_W: dict = {}


def _init_worker(policy_name: str, delta: int) -> None:
    policy = replace(policy_named(policy_name), interchange_delta_sec=delta)
    graph = load_london_graph(policy, verbose=False)
    _W.update(policy=policy, graph=graph, index=CompiledTimetableIndex.build(graph), grid=boardable_grid(graph))


def _ping() -> str:
    return _W["graph"].graph_version


def plan_scenario(sc: dict) -> dict:
    graph, index, grid, policy = _W["graph"], _W["index"], _W["grid"], _W["policy"]
    trav, locks = travellers(graph, policy, grid, sc)
    reqs = {t.traveller_id: t for t in trav}
    t0 = time.perf_counter()
    res = plan_collective_journey(index, trav, locks)
    elapsed = round(time.perf_counter() - t0, 2)
    deadlines = {t: j.arrival_sec + reqs[t].max_detour_sec for t, j in res.baselines.items()}
    cats = {}
    for cat, p in res.recommended_by_category.items():
        rep = replay_plan(graph, reqs, p, locks, deadlines, index.default_same_stop_transfer_sec)
        cats[cat] = {"replay_ok": rep.ok, "signature": signature(p),
                     "accompanied_min": round(p.accompanied_person_moving_sec / 60, 1),
                     "people": {t: {"extra_min": round(c.extra_time_sec / 60, 1), "fare_pence": c.fare_pence,
                                    "saving_pence": c.saving_pence, "shared_min": round(c.shared_moving_sec / 60, 1),
                                    "fragile": c.fragile} for t, c in sorted(p.comparison.items())}}
    return {"status": res.status, "conflicts": list(res.conflicts)[:2], "planner_seconds": elapsed,
            "replay_checked": res.search_diagnostics.get("replay_checked"),
            "replay_rejected": res.search_diagnostics.get("replay_rejected"),
            "coverage_complete": res.coverage.get("complete") if res.coverage else None,
            "categories": cats, "baselines": {t: j.arrival_sec // 60 for t, j in res.baselines.items()}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--policy", default="baseline")
    ap.add_argument("--delta", type=int, default=0, help="interchange_delta_sec for sensitivity")
    ap.add_argument("--label", default=None)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--only", default="", help="comma-separated group ids (sensitivity subsets)")
    args = ap.parse_args()
    label = args.label or args.policy
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
    date = reg["service_date"].replace("-", "")
    out = HERE / "results" / f"groups_{label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = json.loads(out.read_text(encoding="utf-8"))["rows"] if out.exists() else []  # resume
    done = {r["id"] for r in rows}
    only = set(filter(None, args.only.split(",")))

    def new_pool() -> tuple[ProcessPoolExecutor, str]:
        pool = ProcessPoolExecutor(max_workers=1, initializer=_init_worker, initargs=(args.policy, args.delta))
        return pool, pool.submit(_ping).result()  # load the graph before any timed scenario

    pool, version = new_pool()

    def save() -> None:
        out.write_text(json.dumps({"experiment": "12_group_benchmark", "label": label, "policy": args.policy,
                                   "interchange_delta_sec": args.delta, "graph_version": version,
                                   "planner_cap_sec": CAP_SEC,
                                   "executed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                   "rows": rows}, indent=1), encoding="utf-8")

    for sc in reg["groups"]:
        if sc["id"] in done or (only and sc["id"] not in only):
            continue
        future = pool.submit(plan_scenario, sc)
        try:
            row = future.result(timeout=CAP_SEC)
        except FutureTimeout:
            row = {"status": "timeout", "conflicts": [], "planner_seconds": None, "categories": {}, "baselines": {}}
            for proc in list(pool._processes.values()):  # stop the runaway search
                proc.terminate()
            pool.shutdown(wait=False, cancel_futures=True)
            pool, version = new_pool()
        comparators = {}
        for t in sc["travellers"]:
            arr = row["baselines"].get(t["id"])
            if "onboard" in t or arr is None:
                continue
            fake = {"origin": t["origin"], "destination": t["destination"], "depart": sc["time"][:5] + ":00"}
            status, tj = tfl_journeys(tfl_payload(fake, date, args.fetch), parse_hhmmss(sc["time"]) // 60)
            best = min((j["arr_min"] for j in tj), default=None)
            comparators[t["id"]] = {"unison_arr_min": arr, "tfl_status": status, "tfl_arr_min": best,
                                    "delta_min": None if best is None else arr - best}
        rows.append({"id": sc["id"], "split": sc["split"], "pattern": sc["pattern"], **row, "comparators": comparators})
        print(f"{sc['id']} {sc['pattern']:<28} {row['status']:<28} {row['planner_seconds']}s "
              f"replay {row.get('replay_checked')}/{row.get('replay_rejected')}", flush=True)
        save()
    save()
    pool.shutdown(wait=False, cancel_futures=True)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
