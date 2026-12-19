"""Experiment 14: reproducible performance and quality runs on the registered groups.

Each attempt is one immutable JSON line in `results/attempts.jsonl` carrying everything needed
to compare it with another: code revision (and whether the tree was dirty), graph version,
policy tag, registry hash, planner budget, the process phase (first plan in the process pays
lazy index setup), wall and CPU time, peak working set, per-stage milliseconds, how it ended,
and quality (status, every category's plan signature, per-person outcomes, replay of winners).

Resume skips an attempt only when an identical configuration already has a record; nothing
is rewritten. `summarise.py` reports completion within budget and censored percentiles.

Usage (repository root, snapshot built):
    python experiments/14_performance/run.py --label baseline --budget 120
    python experiments/14_performance/run.py --label baseline --budget 120 --only G01,G02
    python experiments/14_performance/run.py --label base --src ../wt_base/src   # another source tree

`--src` benchmarks another checkout's planner with this runner and this snapshot (the revision
recorded is that checkout's). `--gc-freeze` moves the loaded graph out of Python's cyclic
garbage collector before planning (a runtime setting a long-lived service would use; full
collections otherwise walk ~5.5 million graph objects and pause for seconds).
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
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def _src_arg() -> Path:
    """The planner source tree, chosen before anything imports `unison`."""
    if "--src" in sys.argv:
        return Path(sys.argv[sys.argv.index("--src") + 1]).resolve()
    return ROOT / "src"


SRC = _src_arg()
sys.path.insert(0, str(SRC))

import importlib.util  # noqa: E402

from unison.ingestion.london import CALIBRATED_POLICY, boardable_grid  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402
from unison.validation import replay_journey, replay_plan  # noqa: E402
import unison  # noqa: E402

assert SRC in Path(unison.__file__).resolve().parents, f"unison imported from {unison.__file__}, not {SRC}"
sys.path.insert(0, str(ROOT / "experiments/09_tfl_comparator"))
_spec = importlib.util.spec_from_file_location("g12", ROOT / "experiments/12_group_benchmark/run.py")
g12 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g12)  # type: ignore[union-attr]  (its own `unison` imports reuse the loaded modules)

HERE = Path(__file__).resolve().parent
REGISTRY = ROOT / "experiments/08_benchmark/registry.json"
OUT = HERE / "results" / "attempts.jsonl"


def peak_working_set_mb() -> float | None:
    """Peak working set of this process (Windows); None elsewhere."""
    if os.name != "nt":
        return None

    class PMC(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p  # a pseudo-handle; truncating it to int fails
    k32.K32GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), ctypes.c_ulong]
    ok = k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
    return round(pmc.PeakWorkingSetSize / 2**20, 1) if ok else None


def code_revision() -> tuple[str, bool]:
    """Revision of the checkout holding the planner source, and whether its `src` is modified."""
    tree = SRC.parent
    rev = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tree, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", "src"], cwd=tree, capture_output=True,
                                text=True).stdout.strip())
    return rev, dirty


def config_key(cfg: dict) -> str:
    keep = {k: cfg.get(k) for k in ("code_revision", "code_dirty", "graph_version", "policy_tag", "registry_sha256",
                                    "budget_sec", "group", "variant", "menu_search", "gc_freeze")}
    return hashlib.sha256(json.dumps(keep, sort_keys=True).encode()).hexdigest()[:16]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--budget", type=float, default=120.0)
    ap.add_argument("--only", default="")
    ap.add_argument("--variant", default="default", help="free-form tag for an experimental planner setting")
    ap.add_argument("--menu-search", default="runs", help="planner menu_search mode (runs, auto or always)")
    ap.add_argument("--src", default=str(ROOT / "src"), help="planner source tree (default: this checkout)")
    ap.add_argument("--gc-freeze", action="store_true", help="freeze the loaded graph out of the cyclic GC")
    args = ap.parse_args()
    rev, dirty = code_revision()
    reg_bytes = REGISTRY.read_bytes()
    reg = json.loads(reg_bytes)
    policy = CALIBRATED_POLICY
    t0 = time.perf_counter()
    graph = load_london_graph(policy, verbose=False)
    load_ms = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    index = CompiledTimetableIndex.build(graph)
    grid = boardable_grid(graph)
    index_ms = (time.perf_counter() - t0) * 1000
    if args.gc_freeze:
        gc.collect()
        gc.freeze()
    base = {"label": args.label, "code_revision": rev, "code_dirty": dirty, "graph_version": graph.graph_version,
            "policy_tag": policy.tag(), "registry_sha256": hashlib.sha256(reg_bytes).hexdigest()[:16],
            "budget_sec": args.budget, "variant": args.variant, "menu_search": args.menu_search,
            "gc_freeze": args.gc_freeze, "python": sys.version.split()[0],
            "machine": os.environ.get("COMPUTERNAME", "unknown"), "process_load_ms": round(load_ms),
            "process_index_ms": round(index_ms)}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            done.add(rec["config_key"])
    only = set(filter(None, args.only.split(",")))
    first = True
    for sc in reg["groups"]:
        if only and sc["id"] not in only:
            continue
        cfg = {**base, "group": sc["id"]}
        key = config_key(cfg)
        if key in done:
            continue
        trav, locks = g12.travellers(graph, policy, grid, sc)
        reqs = {t.traveller_id: t for t in trav}
        c0, w0 = time.process_time(), time.perf_counter()
        res = plan_collective_journey(index, trav, locks, budget_sec=args.budget, menu_search=args.menu_search)
        wall, cpu = (time.perf_counter() - w0) * 1000, (time.process_time() - c0) * 1000
        deadlines = {t: j.arrival_sec + reqs[t].max_detour_sec for t, j in res.baselines.items()}
        cats = {}
        for cat, p in res.recommended_by_category.items():
            rep = replay_plan(graph, reqs, p, locks, deadlines, index.default_same_stop_transfer_sec)
            # Spare seconds at every change (replayed), and at the changes where someone joins a
            # companion: the inputs of the fixed-ride robustness check (Experiment 15).
            joins = [c[0] for ev in p.events if ev.kind == "join" for t in ev.joining_or_alighting
                     for c in getattr(p.comparison.get(t), "connections", ()) if c[1] == ev.stop_id]
            cats[cat] = {"replay_ok": rep.ok, "signature": g12.signature(p),
                         "accompanied_min": round(p.accompanied_person_moving_sec / 60, 1),
                         "join_spares": joins,
                         "people": {t: {"extra_min": round(c.extra_time_sec / 60, 1), "saving_pence": c.saving_pence,
                                        "fragile": c.fragile,
                                        "spares": [[x[0], x[2]] for x in getattr(c, "connections", ())]}
                                    for t, c in sorted(p.comparison.items())}}
        base_spares = {t: [[x[0], x[2]] for x in replay_journey(graph, reqs[t], j, None,
                                                                 index.default_same_stop_transfer_sec).connections]
                       for t, j in sorted(res.baselines.items())}
        diag = res.search_diagnostics
        rec = {**cfg, "config_key": key, "phase": "first_in_process" if first else "warm",
               "executed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "pattern": sc["pattern"], "split": sc["split"], "travellers": len(trav), "status": res.status,
               "ended": "budget" if res.status == "search_incomplete" else "completed",
               "stopped_in_stage": diag.get("stopped_in_stage"), "wall_ms": round(wall), "cpu_ms": round(cpu),
               "peak_working_set_mb": peak_working_set_mb(),
               "stage_ms": {k[9:]: v for k, v in diag.items() if k.startswith("stage_ms_")},
               "counters": {k: diag[k] for k in ("menu_product_size", "replay_checked", "replay_rejected",
                                                 "split_tree_pareto_outcomes", "split_tree_banned_splits",
                                                 "split_tree_backtrack_iterations", "replay_journeys_unique")
                            if k in diag},
               "categories": cats, "baseline_spares": base_spares}
        with OUT.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        first = False
        print(f"{sc['id']} {sc['pattern']:<28} {res.status:<28} wall {wall / 1000:7.1f}s cpu {cpu / 1000:7.1f}s "
              f"peak {rec['peak_working_set_mb']} MB", flush=True)
    print(f"Appended to {OUT}")


if __name__ == "__main__":
    main()
