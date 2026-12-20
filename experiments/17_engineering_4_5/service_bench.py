"""P8 service measurements in one long-lived process: cold start, warm requests, concurrency,
bounded queueing, cancellation, budget overrun and memory.

* Cold: graph load, index build, prewarm (compact arrays and masks), each with memory after it.
* Warm serial: a light and a heavy mix of registered groups, wall and process CPU per request.
* Concurrency: 1, 2 and 4 simultaneous requests (threads sharing the read-only index), same group
  and mixed heavy plus light; process CPU over wall shows how much ran in parallel (Python holds
  the GIL; the native kernel releases it).
* Queue: a bounded pool of 2 workers given 8 requests; per-request queue age and latency.
* Cancellation: a heavy request cancelled after 1 s; seconds from cancel() to its return.
* Overrun: budgets of 1 ms, 5 s and 120 s; wall minus budget, and the longest gap between polls.

Memory: working set, peak and private MB after each phase (Windows). Full (generation 2) garbage
collections: count and longest pause per phase; such a pause holds every thread, so it bounds how
soon a budget or cancellation can be noticed. `--gc-freeze` moves the loaded graph out of the
collector's reach (`gc.freeze()` after prewarm), the runtime setting a long-lived service would use.
Results go to results/service_<label>.json. Run with the machine otherwise idle.

Usage (repository root):  python experiments/17_engineering_4_5/service_bench.py --label e45 [--src DIR] [--gc-freeze]
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import gc
import importlib.util
import json
from pathlib import Path
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = Path(sys.argv[sys.argv.index("--src") + 1]).resolve() if "--src" in sys.argv else ROOT / "src"
sys.path[:0] = [str(SRC)]
_spec = importlib.util.spec_from_file_location("e17_run", HERE / "run.py")
e17 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e17)  # type: ignore[union-attr]

from unison.ingestion.london import CALIBRATED_POLICY, boardable_grid  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402

LIGHT, HEAVY = ("G02", "G17", "G20"), ("G21", "G23")


class GCPauses:
    """Full collections since the last `take()`: how many, and the longest pause."""

    def __init__(self) -> None:
        self.t: float | None = None
        self.count, self.longest_ms = 0, 0.0

    def __call__(self, phase: str, info: dict) -> None:
        if info["generation"] != 2:
            return
        if phase == "start":
            self.t = time.perf_counter()
        elif self.t is not None:
            self.count += 1
            self.longest_ms = max(self.longest_ms, (time.perf_counter() - self.t) * 1000.0)
            self.t = None

    def take(self) -> dict:
        out = {"full_collections": self.count, "longest_ms": round(self.longest_ms, 1)}
        self.count, self.longest_ms = 0, 0.0
        return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--src", default=str(ROOT / "src"))
    ap.add_argument("--gc-freeze", action="store_true")
    args = ap.parse_args()
    out: dict = {"label": args.label, "src": str(SRC), "gc_freeze": args.gc_freeze, "gc": {}}
    mem = e17.memory_mb
    t0 = time.perf_counter()
    graph = load_london_graph(CALIBRATED_POLICY, verbose=False)
    out["cold"] = {"graph_s": round(time.perf_counter() - t0, 2), "graph_mem": mem()}
    t0 = time.perf_counter()
    index = CompiledTimetableIndex.build(graph)
    out["cold"].update({"index_s": round(time.perf_counter() - t0, 2), "index_mem": mem()})
    t0 = time.perf_counter()
    if hasattr(index, "prewarm"):
        index.prewarm()
    grid = boardable_grid(graph)
    gc.collect()
    if args.gc_freeze:
        gc.freeze()
    out["cold"].update({"prewarm_s": round(time.perf_counter() - t0, 2), "prewarm_mem": mem()})
    pauses = GCPauses()
    gc.callbacks.append(pauses)
    reg = json.loads((ROOT / "experiments/08_benchmark/registry.json").read_text(encoding="utf-8"))
    groups = {g["id"]: g for g in reg["groups"]}
    reqs = {gid: e17.travellers(graph, CALIBRATED_POLICY, grid, groups[gid]) for gid in (*LIGHT, *HEAVY, "G24")}

    def one(gid: str, **kw) -> dict:
        trav, locks = reqs[gid]
        c0, w0 = time.process_time(), time.perf_counter()
        res = plan_collective_journey(index, trav, locks, **kw)
        return {"group": gid, "status": res.status, "wall_s": round(time.perf_counter() - w0, 3),
                "thread_cpu_s": round(time.process_time() - c0, 3),
                "poll_gap_ms": res.search_diagnostics.get("max_poll_gap_ms")}

    one("G02")  # warm the request path
    out["serial"] = [one(g) for g in (*LIGHT, *HEAVY)]
    out["serial_mem"] = mem()
    out["gc"]["serial"] = pauses.take()

    def concurrent(names: list[str]) -> dict:
        results: list = [None] * len(names)
        barrier = threading.Barrier(len(names))

        def run(i: int) -> None:
            barrier.wait()
            results[i] = one(names[i])

        c0, w0 = time.process_time(), time.perf_counter()
        threads = [threading.Thread(target=run, args=(i,)) for i in range(len(names))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        wall = time.perf_counter() - w0
        return {"jobs": names, "wall_s": round(wall, 3), "process_cpu_s": round(time.process_time() - c0, 3),
                "cpu_over_wall": round((time.process_time() - c0) / wall, 2), "requests": results, "mem": mem()}

    out["concurrency"] = [concurrent(["G20"]), concurrent(["G20", "G20"]), concurrent(["G20", "G20", "G20", "G20"]),
                          concurrent(["G21", "G02"]), concurrent(["G21", "G23", "G02", "G17"])]
    out["gc"]["concurrency"] = pauses.take()
    # bounded queue: 2 workers, 8 requests
    submitted: dict = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = []
        for gid in ("G02", "G17", "G20", "G21", "G02", "G17", "G20", "G02"):
            submitted[len(futs)] = time.perf_counter()

            def job(gid=gid, k=len(futs)):
                started = time.perf_counter()
                r = one(gid, budget_sec=60)
                r["queue_s"] = round(started - submitted[k], 3)
                return r

            futs.append(pool.submit(job))
        out["queue"] = [f.result() for f in futs]
    out["gc"]["queue"] = pauses.take()
    # cancellation of a heavy request after 1 s
    from unison.routing.budget import Budget  # noqa: PLC0415

    budget = Budget(None)
    holder: dict = {}

    def heavy() -> None:
        holder["r"] = one("G24", budget=budget)
        holder["done"] = time.perf_counter()

    th = threading.Thread(target=heavy)
    th.start()
    time.sleep(1.0)
    cancelled_at = time.perf_counter()
    budget.cancel()
    th.join()
    out["cancel"] = {"status": holder["r"]["status"], "stop_s_after_cancel": round(holder["done"] - cancelled_at, 3)}
    out["overrun"] = []
    for gid, sec in (("G20", 0.001), ("G21", 5.0), ("G24", 120.0)):
        r = one(gid, budget_sec=sec)
        r["budget_s"] = sec
        r["overrun_s"] = round(max(0.0, r["wall_s"] - sec), 3) if r["status"] == "search_incomplete" else None
        out["overrun"].append(r)
    out["gc"]["cancel_and_overrun"] = pauses.take()
    out["final_mem"] = mem()
    path = HERE / "results" / f"service_{args.label}.json"
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
