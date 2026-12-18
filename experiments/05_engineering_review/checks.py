"""Read-only probes for the engineering review. Run from the root with PYTHONPATH=src."""

import argparse
import csv
import io
import json
import pickle
import zipfile
from collections import Counter
from pathlib import Path

from unison.models import (
    AccessStop, CompanionConstraint, IndividualJourney, OnboardState, Stop,
    StopCall, TimetableGraph, TravellerRequest, Trip,
)
from unison.routing.collective import plan_collective_journey
from unison.routing.individual import CompiledTimetableIndex, build_ride_leg
from unison.validation import replay_journey


def reported():
    folder = Path("experiments/04_london_collective_validation")
    config = json.loads((folder / "scenarios.json").read_text(encoding="utf8"))
    results = json.loads((folder / "results/validation_summary.json").read_text(encoding="utf8"))
    queries = {}
    sums = Counter()
    for case, row in zip(config["scenarios"], results["scenarios"], strict=True):
        assert case["id"] == row["id"]
        for i, dest in enumerate(case["destinations"]):
            member = chr(65 + i)
            other = row["tfl"][member]
            assert other["status"] == "ok"
            delta = other["ours_minus_tfl_min"]
            key = case["origin"], dest, config["service_date"], case["time"]
            assert queries.setdefault(key, delta) == delta
            ours = row["baselines"][member]["fare_pence"]
            sums.update(rows=1, same_minute=int(delta == 0),
                        numeric=int(ours is not None and other["fare_pence"] is not None),
                        same_amount=int(ours is not None and ours == other["fare_pence"]))
        sums.update(checked=row["audit"]["plans_checked"], plans=row["exact_pareto_points"],
                    menu_misses=len(row["menu_misses_vs_exact"]),
                    tree_misses=len(row["exact_misses_vs_menu"]))
    print(dict(sums), "distinct queries", len(queries), "same minute", list(queries.values()).count(0))


def synthetic():
    graph = TimetableGraph("review", "2026-12-18")
    for stop in "OXYD":
        graph.add_stop(Stop(stop, stop, fare_zones=(2,)))

    def add(name, a, b, start, end, mode="underground"):
        trip = Trip(name, graph.service_date, name, name, mode, "test",
                    (StopCall(1, a, start, start), StopCall(2, b, end, end)))
        graph.add_trip(trip)
        return build_ride_leg(graph, trip, 0, 1)

    legs = (add("first", "O", "X", 0, 100), add("second", "Y", "D", 101, 200))
    probe = TravellerRequest("A", (AccessStop("O"),), (AccessStop("D"),), 0)
    print("missing X to Y transfer violations", replay_journey(graph, probe, IndividualJourney("A", 0, 0, 200, legs)).reasons)
    req = TravellerRequest("A", (), (AccessStop("X"),), 50, onboard=OnboardState("first", 2))
    print("on board O to X at t=50", plan_collective_journey(CompiledTimetableIndex.build(graph), (req,)).status)

    def pair():
        return tuple(TravellerRequest(t, (AccessStop("O"),), (AccessStop("D"),), 0) for t in "AB")

    add("rail", "O", "D", 0, 600)
    add("bus", "O", "D", 60, 660, "bus")
    index = CompiledTimetableIndex.build(graph)
    for mode in ("auto", "always"):
        result = plan_collective_journey(index, pair(), menu_search=mode)
        print(mode, "Cheapest pence", result.recommended_by_category["Cheapest"].total_known_fare_pence)
    # C can only take early. B can only take late. A must ride with B.
    graph = TimetableGraph("lock", "2026-12-18")
    for stop in "OD":
        graph.add_stop(Stop(stop, stop, fare_zones=(2,)))
    add("early", "O", "D", 0, 600)
    add("late", "O", "D", 360, 660)
    index = CompiledTimetableIndex.build(graph)
    a, _ = pair()
    b = TravellerRequest("B", a.origins, a.destinations, 1)
    c = TravellerRequest("C", a.origins, a.destinations, 0, max_detour_sec=0)
    lock = CompanionConstraint(("A", "B"))
    for limit in (12000, 0):
        result = plan_collective_journey(index, (a, b, c), (lock,), cartesian_exact_limit=limit)
        print("Cartesian limit", limit, result.status, result.conflicts)


def inspect_base(path):
    # Only use a trusted, locally built base graph. Never download a pickle.
    with path.open("rb") as stream:
        graph = pickle.load(stream)
    print(graph.graph_version)
    with zipfile.ZipFile("data/raw/gb.zip") as archive:
        with archive.open("transfers.txt") as stream:
            rows = list(csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig")))
    unmatched = Counter((r["from_stop_id"], r["to_stop_id"]) for r in rows
                        if r["transfer_type"] == "4"
                        and (r["from_trip_id"] not in graph.trips or r["to_trip_id"] not in graph.trips)
                        and r["from_stop_id"] in graph.stops and r["to_stop_id"] in graph.stops)
    edges = {(e.from_stop_id, e.to_stop_id): e for group in graph.transfers_from.values() for e in group}
    print("unmatched type 4 rows with retained stops", unmatched.total())
    for u, v in sorted(unmatched):
        parent = graph.stops[u].parent_station
        print(u, v, edges.get((u, v)), "parent rules",
              [r["min_transfer_time"] for r in rows if r["transfer_type"] == "2"
               and r["from_stop_id"] == parent == r["to_stop_id"]])
    # Engineering 2 model: stay-aboard links between named calls (InSeatLink) plus exception counts
    links = getattr(graph, "in_seat_links", {})
    print("stay-aboard links by kind", Counter(l.kind for group in links.values() for l in group))
    checks = Counter()
    for (tid, seq), group in links.items():
        a = next(c for c in graph.trips[tid].calls if c.seq == seq)
        for link in group:
            b = next(c for c in graph.trips[link.to_trip_id].calls if c.seq == link.to_seq)
            checks[graph.stops[a.stop_id].parent_station == graph.stops[b.stop_id].parent_station,
                   a.arrival_sec <= b.departure_sec] += 1
    print("links (same station, chronological)", checks)
    print("ingestion exceptions", getattr(graph, "ingestion_exceptions", {}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--trusted-base", type=Path)
    args = parser.parse_args()
    reported()
    synthetic()
    if args.trusted_base:
        inspect_base(args.trusted_base)
