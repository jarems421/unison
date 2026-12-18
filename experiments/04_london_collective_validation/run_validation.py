"""Experiment 04: collective routing on the full London snapshot, checked four ways.

For every scenario in scenarios.json:
  1. Exact earliest-arrival baselines vs TfL's own Journey Planner (independent planner,
     independent timetable build) for the same station pair and departure time.
  2. Menu solver alone vs exact split-tree solver alone: which Pareto-optimal plans
     (per-person arrival, accompanied passenger-minutes) each one fails to reach.
  3. Physical audit of every frontier plan against the timetable.
  4. Sensitivity of baselines and recommendations to walking / interchange assumptions.

Usage (repository root, raw inputs in data/raw):
    python experiments/04_london_collective_validation/run_validation.py [--fetch-tfl]

`--fetch-tfl` queries the TfL Unified API (anonymous, polite, explicit User-Agent) and
caches raw responses under gitignored data/cache/exp04_tfl/; without it only cached
responses are used. Results are written to results/ (summary JSON + report).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gc
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from unison.ingestion import london  # noqa: E402
from unison.ingestion.london import TransferPolicy, access_stops_near, boardable_grid  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import (  # noqa: E402
    AccessStop,
    CollectivePlan,
    IndividualJourney,
    RideLeg,
    TimetableGraph,
    TransferLeg,
    TravellerRequest,
    format_clock_hhmm,
    parse_hhmmss,
)
from unison.routing.collective import _split_tree_eligible, plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402
from unison.routing.split_tree import SplitTreeSolver  # noqa: E402
from unison.validation import PlanPoint, audit_plan, lost_alternatives, pareto_points  # noqa: E402

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
TFL_CACHE = ROOT / "data/cache/exp04_tfl"
USER_AGENT = "UnisonTransitResearch/0.3 (+https://github.com/jarems421/unison)"


# ---------------------------------------------------------------------------
# Scenario set-up
# ---------------------------------------------------------------------------


def station_point(graph: TimetableGraph, token: str) -> tuple[float, float]:
    for sid in graph.resolve_query_stops(token):
        st = graph.stops[sid]
        if st.lat is not None and st.lon is not None:
            return st.lat, st.lon
    raise KeyError(f"No coordinates for {token}")


def travellers_for(graph: TimetableGraph, sc: dict, max_detour_min: int, policy: TransferPolicy):
    grid = boardable_grid(graph)
    ready = parse_hhmmss(sc["time"])
    origins = tuple(AccessStop(s, 0) for s in graph.resolve_query_stops(sc["origin"]))
    out = []
    for i, tok in enumerate(sc["destinations"]):
        lat, lon = station_point(graph, tok)
        dest = access_stops_near(graph, lat, lon, policy, 800.0, grid)
        out.append(TravellerRequest(chr(ord("A") + i), origins, dest, ready, max_detour_min * 60))
    return tuple(out)


# ---------------------------------------------------------------------------
# Summaries
# ---------------------------------------------------------------------------


def hm(t: int) -> str:
    return format_clock_hhmm(t)


def journey_summary(graph: TimetableGraph, j: IndividualJourney) -> dict:
    legs = []
    for s in j.steps:
        if isinstance(s, RideLeg):
            legs.append(f"{s.line_name} {graph.stops[s.from_stop_id].name} {hm(s.departure_sec)} -> "
                        f"{graph.stops[s.to_stop_id].name} {hm(s.arrival_sec)}")
        elif isinstance(s, TransferLeg) and s.walk_seconds:
            legs.append(f"[{s.kind} {s.walk_seconds // 60}m{s.walk_seconds % 60:02d}s {s.certainty}]")
    return {
        "leave": hm(j.leave_origin_sec),
        "arrive": hm(j.arrival_sec),
        "arrival_sec": j.arrival_sec,
        "changes": j.vehicle_changes,
        "fare_pence": j.fare.amount_pence if j.fare else None,
        "fare_basis": j.fare.tariff_basis if j.fare else None,
        "pink_reader": list(j.fare.pink_validator_stops) if j.fare else [],
        "legs": legs,
    }


def plan_summary(graph: TimetableGraph, p: CollectivePlan) -> dict:
    order = sorted(p.journeys)
    return {
        "source": p.source,
        "categories": list(p.categories),
        "accompanied_min": round(p.accompanied_person_moving_sec / 60, 1),
        "longest_shared_min": round(p.longest_continuous_shared_sec / 60, 1),
        "delays_min": {t: round(p.delay_vs_earliest_sec(t) / 60, 1) for t in order},
        "total_fare_pence": p.total_known_fare_pence,
        "uncertain_transfer": any(j.has_uncertain_transfer for j in p.journeys.values()),
        "events": [f"{hm(e.time_sec)} {e.description}" for e in p.events],
        "journeys": {t: journey_summary(graph, p.journeys[t]) for t in order},
    }


def plan_signature(p: CollectivePlan) -> str:
    parts = []
    for t in sorted(p.journeys):
        rides = [f"{s.line_name}@{s.departure_sec // 60}" for s in p.journeys[t].steps if isinstance(s, RideLeg)]
        parts.append(f"{t}:{'/'.join(rides)}={p.journeys[t].arrival_sec // 60}")
    return " | ".join(parts)


# ---------------------------------------------------------------------------
# TfL comparison
# ---------------------------------------------------------------------------


def tfl_journeys(origin: str, dest: str, date: str, hhmm: str, fetch: bool) -> dict | None:
    TFL_CACHE.mkdir(parents=True, exist_ok=True)
    path = TFL_CACHE / f"{origin}_{dest}_{date}_{hhmm}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    if not fetch:
        return None
    url = (f"https://api.tfl.gov.uk/Journey/JourneyResults/{origin}/to/{dest}"
           f"?date={date}&time={hhmm}&timeIs=Departing&journeyPreference=leasttime")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            payload = json.loads(r.read())
    except urllib.error.HTTPError as e:
        payload = {"_http_error": e.code}
    path.write_text(json.dumps(payload), encoding="utf-8")
    time.sleep(1.5)
    return payload


def tfl_earliest(payload: dict | None, ready_hhmm: str) -> dict:
    if payload is None:
        return {"status": "not_fetched"}
    if "_http_error" in payload:
        return {"status": f"http_{payload['_http_error']}"}
    best = None
    for j in payload.get("journeys", []):
        # Compare full timestamps: slicing HH:MM loses the date and reverses order across midnight
        start_full, arr_full = j["startDateTime"][:16], j["arrivalDateTime"][:16]
        start = start_full[11:16]
        if start_full < f"{start_full[:10]}T{ready_hhmm}" and start_full[:10] == arr_full[:10]:
            continue
        arr = arr_full[11:16]
        if best is None or arr_full < best["arrive_full"]:
            legs = []
            for leg in j.get("legs", []):
                mode = leg.get("mode", {}).get("name", "")
                if mode == "walking":
                    continue
                names = ",".join(o.get("name", "") for o in leg.get("routeOptions", []) if o.get("name"))
                legs.append(f"{names or mode} {leg.get('departurePoint', {}).get('commonName', '')} "
                            f"{leg.get('departureTime', '')[11:16]} -> "
                            f"{leg.get('arrivalPoint', {}).get('commonName', '')} {leg.get('arrivalTime', '')[11:16]}")
            fare = (j.get("fare") or {}).get("totalCost")
            best = {"status": "ok", "start": start, "arrive": arr, "arrive_full": arr_full,
                    "fare_pence": fare, "legs": legs}
    return best or {"status": "no_journey_after_ready"}


def minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------


def load(policy: TransferPolicy):
    graph = load_london_graph(policy)
    index = CompiledTimetableIndex.build(graph)
    return graph, index


def full_analysis(graph, index, sc, max_detour, policy, fetch_tfl, date) -> dict:
    trav = travellers_for(graph, sc, max_detour, policy)
    order = tuple(t.traveller_id for t in trav)
    out: dict = {"id": sc["id"], "why": sc["why"], "time": sc["time"]}

    t0 = time.perf_counter()
    merged = plan_collective_journey(index, trav)  # product configuration (menu_search="auto")
    out["planner_seconds"] = round(time.perf_counter() - t0, 2)
    out["status"] = merged.status
    out["diagnostics"] = merged.search_diagnostics
    out["baselines"] = {t: journey_summary(graph, j) for t, j in merged.baselines.items()}
    out["recommended"] = {cat: plan_summary(graph, p) for cat, p in merged.recommended_by_category.items()}
    out["conflicts"] = list(merged.conflicts)

    reqs = {t.traveller_id: t for t in trav}
    audits = [audit_plan(graph, p, reqs) for p in merged.frontier]
    out["audit"] = {
        "plans_checked": len(audits),
        "violations": sorted({v for a in audits for v in a.violations}),
        "transfers_by_certainty": {
            k: sum(a.transfers_by_certainty.get(k, 0) for a in audits)
            for k in ("verified", "published", "assumed", "estimated", "uncertain")
        },
    }

    t0 = time.perf_counter()
    menu = plan_collective_journey(index, trav, use_split_tree=False, menu_search="always")
    out["menu_seconds"] = round(time.perf_counter() - t0, 2)
    menu_plans = list(menu.frontier)
    if _split_tree_eligible(trav):
        t0 = time.perf_counter()
        exact = SplitTreeSolver(index, trav).solve(max_plans=200)
        out["split_tree_seconds"] = round(time.perf_counter() - t0, 2)
        out["split_tree_diagnostics"] = exact.diagnostics
        out["split_tree_consistency_errors"] = exact.consistency_errors
        exact_audits = [audit_plan(graph, p, reqs) for p in exact.plans]
        out["split_tree_audit_violations"] = sorted({v for a in exact_audits for v in a.violations})
        out["menu_misses_vs_exact"] = lost_alternatives(exact.plans, menu_plans, order)
        out["exact_misses_vs_menu"] = lost_alternatives(menu_plans, exact.plans, order)
        out["exact_pareto_points"] = len(pareto_points([PlanPoint.of(p, order) for p in exact.plans]))
        out["exact_plans_returned"] = len(exact.plans)
        # Store both projected frontiers so recall can be recomputed independently (review)
        out["projected_frontier_exact"] = [[list(x.arrivals), x.accompanied_sec]
                                           for x in pareto_points([PlanPoint.of(p, order) for p in exact.plans])]
        out["projected_frontier_menu"] = [[list(x.arrivals), x.accompanied_sec]
                                          for x in pareto_points([PlanPoint.of(p, order) for p in menu_plans])]
    else:
        out["split_tree"] = "not applicable"

    out["tfl"] = {}
    for t, dest_tok in zip(order, sc["destinations"]):
        payload = tfl_journeys(sc["origin"], dest_tok, date.replace("-", ""), sc["time"].replace(":", ""), fetch_tfl)
        tfl = tfl_earliest(payload, sc["time"])
        ours = out["baselines"][t]
        if tfl.get("status") == "ok":
            tfl["ours_minus_tfl_min"] = minutes(ours["arrive"][:5]) - minutes(tfl["arrive"])
        out["tfl"][t] = tfl
    return out


def recommendation_fingerprint(graph, index, sc, max_detour, policy) -> dict:
    trav = travellers_for(graph, sc, max_detour, policy)
    res = plan_collective_journey(index, trav)
    return {
        "status": res.status,
        "baseline_arrivals": {t: hm(j.arrival_sec) for t, j in res.baselines.items()},
        "categories": {
            cat: {
                "signature": plan_signature(p),
                "delays_min": {t: round(p.delay_vs_earliest_sec(t) / 60, 1) for t in sorted(p.journeys)},
                "accompanied_min": round(p.accompanied_person_moving_sec / 60, 1),
            }
            for cat, p in res.recommended_by_category.items()
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch-tfl", action="store_true")
    ap.add_argument("--only", nargs="*", help="Scenario ids to run")
    args = ap.parse_args()

    spec = json.loads((HERE / "scenarios.json").read_text(encoding="utf-8"))
    scenarios = [s for s in spec["scenarios"] if not args.only or s["id"] in args.only]
    max_detour = spec["max_detour_min"]
    date = spec["service_date"]
    report: dict = {
        "experiment": "04_london_collective_validation",
        "executed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "max_detour_min": max_detour,
        "scenarios": [],
        "sensitivity": {},
    }

    base_policy = TransferPolicy()
    graph, index = load(base_policy)
    report["graph_version"] = graph.graph_version
    report["graph"] = {
        "stops": len(graph.stops),
        "trips": len(graph.trips),
        "connections": len(index.connections_fwd),
        "transfers": sum(len(v) for v in graph.transfers_from.values()),
        "superseded_timetable_files": graph.conflict_log,
    }
    for sc in scenarios:
        print(f"== {sc['id']}", flush=True)
        report["scenarios"].append(full_analysis(graph, index, sc, max_detour, base_policy, args.fetch_tfl, date))
        report["sensitivity"].setdefault(sc["id"], {})["access180_cw180"] = recommendation_fingerprint(
            graph, index, sc, max_detour, base_policy)
    del graph, index
    gc.collect()
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / "validation_summary.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")  # base results survive a crash below

    # Sensitivity reruns only S1, S4, S6 and S8: for S2 (late evening) and the 3-4 traveller cases
    # the no-doubling-back re-solve exceeded 40 minutes under some walking assumptions.
    sens_scenarios = [sc for sc in scenarios if sc["id"][:2] in ("S1", "S4", "S6", "S8")]
    report["sensitivity_note"] = (
        "Sensitivity variants rerun for S1, S4, S6 and S8 only. S2-S3, S5 and S7 were not rerun: "
        "under some walking assumptions the no-doubling-back re-solve exceeded 40 minutes."
    )
    variants = [("access120_cw180", TransferPolicy(station_access_sec=120), 180),
                ("access300_cw180", TransferPolicy(station_access_sec=300), 180),
                ("samestation240_cw180", TransferPolicy(default_same_station_sec=240), 180),
                ("access180_cw240", base_policy, 240)]
    for name, policy, cw in variants:
        print(f"== sensitivity {name}", flush=True)
        original = london.ASSUMED_INTERCHANGE_SECONDS[("HUBZCW", "HUBZCW")]
        london.ASSUMED_INTERCHANGE_SECONDS[("HUBZCW", "HUBZCW")] = (cw, original[1])
        try:
            graph, index = load(policy)
            for sc in sens_scenarios:
                report["sensitivity"][sc["id"]][name] = recommendation_fingerprint(
                    graph, index, sc, max_detour, policy)
        finally:
            london.ASSUMED_INTERCHANGE_SECONDS[("HUBZCW", "HUBZCW")] = original
            del graph, index
            gc.collect()

    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
