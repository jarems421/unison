"""Cached, versioned London base-graph snapshots under gitignored `data/processed/`.

Parsing every TfL bus and Underground file takes minutes, so the parsed base graph
(trips, stops, published feed transfers) is pickled once per input-hash/date/window.
Policy-derived walking transfers are re-wired on load, which keeps sensitivity runs
over walking assumptions cheap. A snapshot is only reused when the SHA-256 of every
raw input, the service date, the window, the line scope and the schema all match.
"""

from __future__ import annotations

import hashlib
import json
import os
import pickle
import tempfile
from pathlib import Path
import time

from unison.ingestion.london import TransferPolicy, apply_transfer_policy, build_london_base_graph
from unison.ingestion.manifest import dump_manifest, sha256_file
from unison.models import TimetableGraph

# v6: named-call stay-aboard links, type-dispatched transfers, ingestion exception counts
# v7: a linked-trip row naming two different stations is quarantined, not applied
# v8: TransXChange school-term operation (ServicedOrganisationDayType) applied
# v9: fare zones from TfL StopPoint for stations the station export omits (tfl_zones.json)
# v10: TfL planner interchange allowances carried on the graph (tfl_interchanges.json)
# v11: unknown school calendars quarantined; zone provenance recorded; survey date-checked
SNAPSHOT_SCHEMA = "unison.base-graph.v11"
RAW_INPUTS = ("synd.zip", "gb.zip", "station.zip", "naptan.csv", "naptan940.csv", "adjacent.csv", "tfl_zones.json",
              "tfl_interchanges.json", "tfl_change_times.json")


def snapshot_key(
    raw_dir: Path,
    service_date: str,
    time_window_sec: tuple[int, int],
    lul_lines: set[str] | None,
    bus_lines: set[str] | None,
) -> str:
    parts = {
        "schema": SNAPSHOT_SCHEMA,
        "date": service_date,
        "window": list(time_window_sec),
        "lul": sorted(lul_lines) if lul_lines is not None else "all",
        "bus": sorted(bus_lines) if bus_lines is not None else "all",
        "inputs": {
            name: sha256_file(raw_dir / name) for name in RAW_INPUTS if (raw_dir / name).exists()
        },
    }
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:16]


def _upgrade_edges(graph) -> None:
    """Edges pickled before Engineering 4.6 lack `typical_seconds` (a slot added then). Their value is
    None by definition: the base graph holds published feed rules, whose time is the typical time."""
    for edges in graph.transfers_from.values():
        for e in edges:
            try:
                e.typical_seconds
            except AttributeError:
                object.__setattr__(e, "typical_seconds", None)


def load_or_build_base_graph(
    raw_dir: Path = Path("data/raw"),
    service_date: str = "2026-12-18",
    time_window_sec: tuple[int, int] = (17 * 3600, 24 * 3600),
    processed_dir: Path = Path("data/processed"),
    lul_lines: set[str] | None = None,
    bus_lines: set[str] | None = None,
    workers: int | None = None,
    verbose: bool = True,
) -> TimetableGraph:
    key = snapshot_key(raw_dir, service_date, time_window_sec, lul_lines, bus_lines)
    path = processed_dir / f"london-base-{service_date}-{key}.pkl"
    t0 = time.perf_counter()
    if path.exists():
        with path.open("rb") as fh:
            graph = pickle.load(fh)
        _upgrade_edges(graph)
        if verbose:
            print(f"[snapshot] loaded {path.name} in {time.perf_counter() - t0:.1f}s")
        return graph

    graph, manifest = build_london_base_graph(
        raw_dir, service_date, time_window_sec, lul_lines, bus_lines, workers
    )
    processed_dir.mkdir(parents=True, exist_ok=True)
    # A unique temporary file per builder, then an atomic replace: two builders racing on one key
    # can no longer write into each other's half-finished file (Engineering 4.5, research 15).
    fd, tmp_name = tempfile.mkstemp(prefix=path.stem + ".", suffix=".tmp", dir=processed_dir)
    try:
        with os.fdopen(fd, "wb") as fh:
            pickle.dump(graph, fh, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
    dump_manifest(manifest, path.with_suffix(".manifest.json"))
    if verbose:
        print(f"[snapshot] built {path.name} in {time.perf_counter() - t0:.1f}s")
    return graph


def load_london_graph(
    policy: TransferPolicy | None = None,
    raw_dir: Path = Path("data/raw"),
    service_date: str = "2026-12-18",
    time_window_sec: tuple[int, int] = (17 * 3600, 24 * 3600),
    processed_dir: Path = Path("data/processed"),
    lul_lines: set[str] | None = None,
    bus_lines: set[str] | None = None,
    workers: int | None = None,
    verbose: bool = True,
) -> TimetableGraph:
    """Load (or build once) the base graph, then wire transfers for `policy`."""
    graph = load_or_build_base_graph(
        raw_dir, service_date, time_window_sec, processed_dir, lul_lines, bus_lines, workers, verbose
    )
    graph = apply_transfer_policy(graph, policy or TransferPolicy())
    # Ingestion keeps every trip that overlaps this window, so departures inside it are complete
    # and later ones are missing; the planner uses it to qualify negative verdicts.
    graph.time_window_sec = time_window_sec
    return graph
