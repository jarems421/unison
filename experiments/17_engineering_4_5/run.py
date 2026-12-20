"""Experiment 17: registered London groups under the Engineering 4.5 evidence ledger.

One immutable ledger line per attempt (see ledger.py for the identity it carries). Beside the
Experiment 14 fields each record holds coverage, each person's comparator (tie fares and
unpriced ties), every category winner and every ranked alternative as dated actions and as
outcomes, replay of each, all numeric planner counters (menu sizes, cap losses, lock
expansion, DP transitions before and after the cap, Pareto sizes, split-tree retries) and the
process memory high-water mark.

`--trace` additionally records every stage's witnesses (raw menus, retained menus, combined,
admissible, replayed, frontier, displayed) under the ignored data/cache/exp17 folder and their
counts in the ledger. Tracing retains every candidate and perturbs timing: never use it for a
performance comparison. `--src` runs another checkout's planner (for example an Engineering 4
control at a54a64e) with this runner and snapshot; tracing needs a planner with the hook.

Usage (repository root, snapshot built):
    python experiments/17_engineering_4_5/run.py --label e45-dev --only G02,G22
    python experiments/17_engineering_4_5/run.py --label e4-control --src ../unison-e4/src
"""

from __future__ import annotations

import argparse
import ctypes
import gc
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _src_arg() -> Path:
    if "--src" in sys.argv:
        return Path(sys.argv[sys.argv.index("--src") + 1]).resolve()
    return ROOT / "src"


SRC = _src_arg()
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(HERE))

import importlib.util  # noqa: E402

from ledger import (  # noqa: E402
    Ledger, action_projection, actions, machine_identity, outcome_projection, ride_signature, runner_hash, source_identity,
)
from unison.ingestion.london import CALIBRATED_POLICY, boardable_grid  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402
from unison.validation import replay_plan  # noqa: E402
import unison  # noqa: E402

assert SRC in Path(unison.__file__).resolve().parents, f"unison imported from {unison.__file__}, not {SRC}"
sys.path.insert(0, str(ROOT / "experiments/09_tfl_comparator"))
_spec = importlib.util.spec_from_file_location("g12", ROOT / "experiments/12_group_benchmark/run.py")
g12 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g12)  # type: ignore[union-attr]

REGISTRY = ROOT / "experiments/08_benchmark/registry.json"
BLIND = HERE / "london_blind.json"
LEDGER = HERE / "results" / "ledger.jsonl"
TRACES = ROOT / "data/cache/exp17"
RUNNER_FILES = [HERE / "run.py", HERE / "ledger.py", ROOT / "experiments/12_group_benchmark/run.py"]


def memory_mb() -> dict:
    """Process working set, its high-water mark and private bytes (Windows); empty elsewhere."""
    if os.name != "nt":
        return {}

    class PMC(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                    ("PrivateUsage", ctypes.c_size_t)]
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
    if not k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        return {}
    mb = lambda x: round(x / 2**20, 1)  # noqa: E731
    return {"working_set_mb": mb(pmc.WorkingSetSize), "peak_working_set_mb": mb(pmc.PeakWorkingSetSize),
            "private_mb": mb(pmc.PrivateUsage)}


def _native_enabled() -> bool:
    try:
        from unison.routing import native_dp  # noqa: PLC0415  (absent before Engineering 4.5)
    except ImportError:
        return False
    return native_dp.enabled()


def travellers(graph, policy, grid, sc: dict):
    """Registry v1 groups through Experiment 12's builder; blind-pool groups add each person's
    readiness offset (staggered starts), the only field v1 does not have."""
    trav, locks = g12.travellers(graph, policy, grid, sc)
    offsets = {t["id"]: t.get("ready_offset_sec", 0) for t in sc["travellers"]}
    if any(offsets.values()):
        from dataclasses import replace  # noqa: PLC0415
        trav = tuple(replace(t, ready_time_sec=t.ready_time_sec + offsets[t.traveller_id]) for t in trav)
    return trav, locks


def plan_record(p, reqs, locks, deadlines, graph, default_sec) -> dict:
    rep = replay_plan(graph, reqs, p, locks, deadlines, default_sec)
    return {"replay_ok": rep.ok, "replay_reasons": rep.reasons[:3], "signature": ride_signature(p),
            "actions": action_projection(p), "outcome": outcome_projection(p), "source": p.source,
            "events": sorted([e.kind, e.stop_id, e.time_sec, sorted(e.staying_aboard), sorted(e.joining_or_alighting)]
                             for e in p.events)}


def project_trace(trace: dict) -> dict:
    def journey(j):
        return {"actions": actions(j), "arrive": j.arrival_sec,
                "fare": j.fare.amount_pence if j.fare else None, "grade": j.fare.confidence if j.fare else None}

    out: dict = {}
    for stage in ("raw", "menus"):
        if stage in trace:
            out[stage] = {t: [journey(j) for j in js] for t, js in trace[stage].items()}
    for stage in ("combined", "admissible", "valid", "frontier"):
        if stage in trace:
            out[stage] = [{"actions": action_projection(p), "accompanied": p.accompanied_person_moving_sec,
                           "arrivals": {t: j.arrival_sec for t, j in sorted(p.journeys.items())}}
                          for p in trace[stage]]
    if "displayed" in trace:
        out["displayed"] = {c: action_projection(p) for c, p in trace["displayed"].items()}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--budget", type=float, default=120.0)
    ap.add_argument("--only", default="")
    ap.add_argument("--variant", default="default")
    ap.add_argument("--repeat", type=int, default=1, help="repeat index recorded with the attempt")
    ap.add_argument("--menu-search", default="runs")
    ap.add_argument("--src", default=str(ROOT / "src"))
    ap.add_argument("--gc-freeze", action="store_true")
    ap.add_argument("--trace", action="store_true", help="record stage witnesses (diagnosis only)")
    ap.add_argument("--seed", type=int, default=0, help="recorded; the planner itself is deterministic")
    ap.add_argument("--pool", default="v1", choices=("v1", "blind"),
                    help="v1: the frozen Experiment 08 registry; blind: the Engineering 4.5 London blind pool")
    ap.add_argument("--planner-kw", default="{}", help="JSON of extra planner keyword arguments (recorded)")
    ap.add_argument("--warmup", default="", help="plan this group first, unrecorded, so measured requests are warm")
    args = ap.parse_args()
    reg_bytes = (REGISTRY if args.pool == "v1" else BLIND).read_bytes()
    reg = json.loads(reg_bytes)
    policy = CALIBRATED_POLICY
    m0 = memory_mb()
    t0 = time.perf_counter()
    graph = load_london_graph(policy, verbose=False)
    load_ms = (time.perf_counter() - t0) * 1000
    m_graph = memory_mb()
    t0 = time.perf_counter()
    index = CompiledTimetableIndex.build(graph)
    grid = boardable_grid(graph)
    index_ms = (time.perf_counter() - t0) * 1000
    m_index = memory_mb()
    if args.gc_freeze:
        gc.collect()
        gc.freeze()
    extra_kw = json.loads(args.planner_kw)
    base = {"label": args.label, **source_identity(SRC), "runner_sha256": runner_hash(RUNNER_FILES),
            **machine_identity(), "graph_version": graph.graph_version, "policy_tag": policy.tag(),
            "registry_sha256": hashlib.sha256(reg_bytes).hexdigest()[:16], "budget_sec": args.budget,
            "variant": args.variant, "repeat": args.repeat, "menu_search": args.menu_search,
            "gc_freeze": args.gc_freeze, "trace": args.trace, "seed": args.seed, "planner_kw": extra_kw,
            "native_dp": _native_enabled(),
            "process_load_ms": round(load_ms), "process_index_ms": round(index_ms),
            "process_memory": {"start": m0, "graph": m_graph, "index": m_index}}
    ledger = Ledger(LEDGER)
    only = set(filter(None, args.only.split(",")))
    first = True
    base["warmup"] = args.warmup or None
    if args.warmup:
        sc = next(x for x in reg["groups"] if x["id"] == args.warmup)
        trav, locks = travellers(graph, policy, grid, sc)
        plan_collective_journey(index, trav, locks, budget_sec=args.budget, menu_search=args.menu_search,
                                **extra_kw)
        first = False
    for sc in reg["groups"]:
        if only and sc["id"] not in only:
            continue
        cfg = {**base, "group": sc["id"]}
        if ledger.has(cfg):
            print(f"{sc['id']} already recorded for this configuration; skipped")
            continue
        trav, locks = travellers(graph, policy, grid, sc)
        reqs = {t.traveller_id: t for t in trav}
        trace: dict | None = {} if args.trace else None
        kw = dict(extra_kw)
        if trace is not None:
            kw["trace"] = trace
        m_before = memory_mb()
        c0, w0 = time.process_time(), time.perf_counter()
        res = plan_collective_journey(index, trav, locks, budget_sec=args.budget, menu_search=args.menu_search, **kw)
        wall, cpu = (time.perf_counter() - w0) * 1000, (time.process_time() - c0) * 1000
        m_after = memory_mb()
        deadlines = {t: j.arrival_sec + reqs[t].max_detour_sec for t, j in res.baselines.items()}
        dsec = index.default_same_stop_transfer_sec
        cats = {c: plan_record(p, reqs, locks, deadlines, graph, dsec) for c, p in res.recommended_by_category.items()}
        alts = [plan_record(p, reqs, locks, deadlines, graph, dsec) for p in res.alternatives]
        diag = res.search_diagnostics
        comparators = {}
        for p in list(res.recommended_by_category.values())[:1]:
            comparators = {t: {"baseline_arrive": c.baseline_arrive_sec, "tie_fares": list(c.baseline_tie_fares),
                               "ties_unpriced": c.baseline_ties_unpriced, "baseline_fare": c.baseline_fare_pence}
                           for t, c in sorted(p.comparison.items())}
        rec = {**cfg, "phase": "first_in_process" if first else "warm",
               "executed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "pattern": sc["pattern"], "split": sc["split"], "travellers": len(trav), "status": res.status,
               "ended": "budget" if res.status == "search_incomplete" else "completed",
               "stopped_in_stage": diag.get("stopped_in_stage"), "wall_ms": round(wall), "cpu_ms": round(cpu),
               "memory_before": m_before, "memory_after": m_after,
               "stage_ms": {k[9:]: v for k, v in diag.items() if k.startswith("stage_ms_")},
               "counters": {k: v for k, v in diag.items() if isinstance(v, (int, float)) and not k.startswith("stage_ms_")},
               "coverage": {k: v for k, v in res.coverage.items() if k != "category_notes"},
               "conflicts": list(res.conflicts), "comparators": comparators,
               "baselines": {t: {"actions": actions(j), "arrive": j.arrival_sec}
                             for t, j in sorted(res.baselines.items())},
               "categories": cats, "alternatives": alts, "frontier_size": len(res.frontier)}
        if trace is not None:
            projected = project_trace(trace)
            rec["trace_counts"] = {k: (sum(len(v) for v in x.values()) if isinstance(x, dict) and k in ("raw", "menus")
                                       else len(x)) for k, x in projected.items()}
            TRACES.mkdir(parents=True, exist_ok=True)
            path = TRACES / f"{sc['id']}_{args.label}_{args.variant}.json"
            path.write_text(json.dumps(projected), encoding="utf-8")
            rec["trace_file"] = str(path.relative_to(ROOT)).replace("\\", "/")
        ledger.append(rec)
        first = False
        print(f"{sc['id']} {sc['pattern']:<28} {res.status:<28} wall {wall / 1000:7.2f}s cpu {cpu / 1000:7.2f}s "
              f"peak {m_after.get('peak_working_set_mb')} MB", flush=True)
    print(f"Appended to {LEDGER}")


if __name__ == "__main__":
    main()
