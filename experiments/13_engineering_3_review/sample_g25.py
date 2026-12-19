"""Optional bounded stack sample of the beginning of G25. Run as a standalone process."""
import collections
import os
from pathlib import Path
import runpy
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]


def sample(tid, done, start):
    leaves, stages = collections.Counter(), collections.Counter()
    while not done.wait(0.03):
        f = sys._current_frames()[tid]
        stack = []
        while f is not None:
            if "unison" in f.f_code.co_filename:
                stack.append(f.f_code.co_name)
            f = f.f_back
        if stack:
            leaves[stack[0]] += 1
            stages[stack[-2] if len(stack) >= 2 else stack[-1]] += 1
        if time.perf_counter() - start >= 20:
            print("20s cutoff", sum(stages.values()), "stages", stages, "leaves", leaves.most_common(12), flush=True)
            os._exit(0)


if __name__ == "__main__":
    os.chdir(ROOT)
    bench = runpy.run_path("experiments/12_group_benchmark/run.py")
    from unison.ingestion.snapshot import snapshot_key
    key = snapshot_key(Path("data/raw"), "2026-12-18", (61200, 86400), None, None)
    assert key == "e004c47f72ad7b9d" and Path(f"data/processed/london-base-2026-12-18-{key}.pkl").is_file()
    bench["_init_worker"]("calibrated", 0)
    sc = next(r for r in bench["json"].loads(bench["REGISTRY"].read_text(encoding="utf8"))["groups"]
              if r["id"] == "G25")
    w = bench["_W"]
    trav, locks = bench["travellers"](w["graph"], w["policy"], w["grid"], sc)
    print(bench["_ping"](), [(len(t.origins), len(t.destinations)) for t in trav], flush=True)
    done = threading.Event()
    threading.Thread(target=sample, args=(threading.get_ident(), done, time.perf_counter()), daemon=True).start()
    try:
        print(bench["plan_collective_journey"](w["index"], trav, locks).status)
    finally:
        done.set()
