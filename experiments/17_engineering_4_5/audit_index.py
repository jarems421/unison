"""P2 audit of the compiled index on the pinned London snapshot.

Reports what the Engineering 4.5 index validation finds and costs: trips left out for
inconsistent clocks, stay-aboard links refused (by reason), zero-second connections and the
equal-clock blocks they form, how many connections the dependency order moved relative to the
plain (departure, arrival, trip, call) sort, dependency cycles, and build time with and without
the ordering. Read-only; nothing is written to the ledger.

Usage (repository root):  python experiments/17_engineering_4_5/audit_index.py
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from unison.ingestion.london import CALIBRATED_POLICY  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.routing import individual  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402


def main() -> None:
    graph = load_london_graph(CALIBRATED_POLICY, verbose=False)
    t0 = time.perf_counter()
    index = CompiledTimetableIndex.build(graph)
    with_order = time.perf_counter() - t0
    plain = sorted(index.connections_fwd, key=lambda c: (c.departure_sec, c.arrival_sec, c.trip_id, c.call_idx))
    moved = sum(a is not b for a, b in zip(plain, index.connections_fwd))
    zero = [c for c in index.connections_fwd if c.arrival_sec == c.departure_sec]
    blocks: dict[int, int] = {}
    for c in zero:
        blocks[c.departure_sec] = blocks.get(c.departure_sec, 0) + 1
    real = individual._order_equal_clock_blocks
    individual._order_equal_clock_blocks = lambda g, fwd, d, links: (fwd, [])  # the Engineering 4 order
    try:
        t0 = time.perf_counter()
        CompiledTimetableIndex.build(graph)
        without = time.perf_counter() - t0
    finally:
        individual._order_equal_clock_blocks = real
    t0 = time.perf_counter()
    real(graph, plain, index.default_same_stop_transfer_sec, index.valid_links)
    order_only = time.perf_counter() - t0
    print(json.dumps({
        "graph": graph.graph_version, "connections": len(index.connections_fwd), "zero_second_connections": len(zero),
        "clocks_with_two_or_more_zero_second": sum(n >= 2 for n in blocks.values()),
        "largest_zero_second_block": max(blocks.values(), default=0),
        "connections_moved_by_dependency_order": moved, "equal_clock_cycles": list(index.equal_clock_cycles),
        "validation_exceptions": index.validation_exceptions, "time_window_sec": graph.time_window_sec,
        "build_s_with_order": round(with_order, 2), "build_s_without_order": round(without, 2),
        "ordering_pass_s": round(order_only, 2)}, indent=1))


if __name__ == "__main__":
    main()
