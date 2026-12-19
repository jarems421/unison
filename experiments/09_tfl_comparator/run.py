"""Experiment 09: Unison's individual journeys against TfL's Journey Planner (roadmap 3A).

For every request in the frozen benchmark (experiments/08_benchmark/registry.json):

* **TfL**: `JourneyResults` for the same ATCO endpoints, date and departure time, restricted to
  the modes Unison models (no river bus, cable car or coach), earliest arrival preferred.
  Raw responses are cached under gitignored `data/cache/e3_tfl_jp/`; only derived numbers
  are committed (TfL Open Data terms; research README on provider payloads).
* **Unison**, three endpoint models:
  * `station`: the endpoint station's own stops, no walking (strict endpoint identity);
  * `complex`: every stop of the station's interchange complex (TfL hub) plus any stop within
    200 m, no walking. This matches what TfL's station codes mean (Engineering 3 found that
    TfL boards the Jubilee line for "London Waterloo" and the K3 bus for "Hinchley Wood");
  * `point`: every stop within 800 m of the endpoint, with estimated walks (the product model).

It reports the signed arrival difference, whether both use the same lines, Unison's fare and
TfL's fare, and every interchange TfL allows (for the interchange study in Experiment 11).

Usage (repository root, snapshot built):
    python experiments/09_tfl_comparator/run.py --fetch           # query TfL (40/min), then compare
    python experiments/09_tfl_comparator/run.py --label baseline  # compare from the cache only
    python experiments/09_tfl_comparator/run.py --label calibrated --policy calibrated
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from unison.ingestion.london import TransferPolicy, access_stops_near, boardable_grid  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import AccessStop, RideLeg, TransferLeg, TravellerRequest, parse_hhmmss  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402

HERE = Path(__file__).resolve().parent
REGISTRY = ROOT / "experiments/08_benchmark/registry.json"
CACHE = ROOT / "data/cache/e3_tfl_jp"
USER_AGENT = "UnisonTransitResearch/0.4 (+https://github.com/jarems421/unison)"
TFL_MODES = "tube,bus,overground,national-rail,dlr,elizabeth-line,tram,walking"
AGREE_MIN = 1


def policy_named(name: str) -> TransferPolicy:
    if name == "baseline":  # Engineering 1-2 walking, as in the original baseline runs
        from unison.ingestion.london import ENGINEERING1_POLICY
        return ENGINEERING1_POLICY
    from unison.ingestion.london import CALIBRATED_POLICY  # defined after calibration (Experiment 11)
    return CALIBRATED_POLICY


# ---------------------------------------------------------------------------
# TfL
# ---------------------------------------------------------------------------


def tfl_payload(req: dict, date: str, fetch: bool) -> dict | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    hhmm = req["depart"][:5].replace(":", "")
    path = CACHE / f"{req['origin']}_{req['destination']}_{date}_{hhmm}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    if not fetch:
        return None
    url = (f"https://api.tfl.gov.uk/Journey/JourneyResults/{req['origin']}/to/{req['destination']}"
           f"?date={date}&time={hhmm}&timeIs=Departing&journeyPreference=LeastTime&mode={TFL_MODES}")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
            payload = json.loads(r.read())
    except urllib.error.HTTPError as e:
        payload = {"_http_error": e.code}
    except (urllib.error.URLError, TimeoutError) as e:
        return {"_network_error": str(e)}  # not cached: retry next run
    path.write_text(json.dumps(payload), encoding="utf-8")
    time.sleep(1.5)  # at most 40 requests a minute (anonymous limit is 50)
    return payload


def minute_of(iso: str) -> int:
    d = datetime.fromisoformat(iso[:16])
    return (d - d.replace(hour=0, minute=0)).seconds // 60 + (d.date().toordinal() - datetime(2026, 12, 18).toordinal()) * 1440


def tfl_journeys(payload: dict | None, depart_min: int) -> tuple[str, list[dict]]:
    if payload is None:
        return "not_fetched", []
    if "_http_error" in payload or "_network_error" in payload:
        return f"error_{payload.get('_http_error', 'network')}", []
    out = []
    for j in payload.get("journeys", []):
        if minute_of(j["startDateTime"]) < depart_min:
            continue
        legs = []
        for leg in j.get("legs", []):
            mode = leg.get("mode", {}).get("name", "")
            legs.append({
                "mode": mode,
                "lines": [o.get("name", "") for o in leg.get("routeOptions", []) if o.get("name")],
                "from": leg.get("departurePoint", {}).get("naptanId") or leg.get("departurePoint", {}).get("icsCode"),
                "from_name": leg.get("departurePoint", {}).get("commonName", ""),
                "to": leg.get("arrivalPoint", {}).get("naptanId") or leg.get("arrivalPoint", {}).get("icsCode"),
                "to_name": leg.get("arrivalPoint", {}).get("commonName", ""),
                "dep_min": minute_of(leg["departureTime"]), "arr_min": minute_of(leg["arrivalTime"]),
                "duration_min": leg.get("duration"),
            })
        out.append({"start_min": minute_of(j["startDateTime"]), "arr_min": minute_of(j["arrivalDateTime"]),
                    "fare_pence": (j.get("fare") or {}).get("totalCost"), "legs": legs})
    return ("ok" if out else "no_journey"), out


def tfl_interchanges(journeys: list[dict]) -> list[dict]:
    """Each change between two vehicle legs: where, between which lines, TfL's walking allowance
    (sum of walking legs, minutes) and the scheduled gap (arrival to next departure)."""
    out = []
    for j in journeys:
        vehicle = [i for i, leg in enumerate(j["legs"]) if leg["mode"] != "walking"]
        for a, b in zip(vehicle, vehicle[1:]):
            la, lb = j["legs"][a], j["legs"][b]
            walk = sum((j["legs"][k]["duration_min"] or 0) for k in range(a + 1, b))
            out.append({"from": la["to"], "from_name": la["to_name"], "to": lb["from"], "to_name": lb["from_name"],
                        "from_lines": la["lines"], "to_lines": lb["lines"], "from_mode": la["mode"],
                        "to_mode": lb["mode"], "walk_min": walk, "gap_min": lb["dep_min"] - la["arr_min"]})
    return out


# ---------------------------------------------------------------------------
# Unison
# ---------------------------------------------------------------------------


def norm_line(name: str) -> str:
    n = name.lower().replace(" line", "").replace("london overground", "overground").strip()
    return {"elizabeth": "elizabeth", "hammersmith & city": "hammersmith-city",
            "waterloo & city": "waterloo-city"}.get(n, n)


def unison_journey(index, graph, req: dict, endpoint: str, policy: TransferPolicy, grid) -> dict:
    ready = parse_hhmmss(req["depart"])
    if endpoint == "station":
        origins = tuple(AccessStop(s, 0) for s in graph.resolve_query_stops(req["origin"]))
        dests = tuple(AccessStop(s, 0) for s in graph.resolve_query_stops(req["destination"]))
    elif endpoint == "complex":
        def complex_(tok):
            own = graph.resolve_query_stops(tok)
            hubs = {graph.stops[s].hub_id for s in own if graph.stops[s].hub_id}
            members = set(own) | {sid for sid, st in graph.stops.items() if st.hub_id in hubs and st.mode_hint != "hub"}
            st = next(graph.stops[s] for s in own if graph.stops[s].lat is not None)
            members |= {x.stop_id for x, _ in grid.near(st.lat, st.lon, 200.0)}
            return tuple(AccessStop(s, 0) for s in sorted(members))
        origins, dests = complex_(req["origin"]), complex_(req["destination"])
    else:
        def point(tok):
            st = next(graph.stops[s] for s in graph.resolve_query_stops(tok) if graph.stops[s].lat is not None)
            return access_stops_near(graph, st.lat, st.lon, policy, 800.0, grid)
        origins, dests = point(req["origin"]), point(req["destination"])
    if not origins or not dests:
        return {"status": "endpoint_not_in_graph"}
    res = plan_collective_journey(index, (TravellerRequest("X", origins, dests, ready, 900),))
    j = res.baselines.get("X")
    if res.status != "ok" or j is None:
        return {"status": res.status, "conflicts": list(res.conflicts)[:2]}
    rides = [s for s in j.steps if isinstance(s, RideLeg)]
    changes = [{"from": s.from_stop_id, "to": s.to_stop_id, "allow_sec": s.end_sec - s.start_sec,
                "walk_sec": s.walk_seconds, "provenance": s.provenance, "certainty": s.certainty}
               for s in j.steps if isinstance(s, TransferLeg) and s.kind == "transfer"]
    return {
        "status": "ok", "leave_min": j.leave_origin_sec // 60, "arr_sec": j.arrival_sec,
        "arr_min": j.arrival_sec // 60, "fare_pence": j.fare.amount_pence if j.fare else None,
        "fare_basis": j.fare.tariff_basis if j.fare else None,
        "lines": [s.line_name for s in rides], "modes": [s.mode for s in rides],
        "legs": [f"{s.line_name} {graph.stops[s.from_stop_id].name} -> {graph.stops[s.to_stop_id].name}" for s in rides],
        "first_stop": rides[0].from_stop_id if rides else None, "last_stop": rides[-1].to_stop_id if rides else None,
        "changes": changes, "walking_sec": j.walking_sec,
        "comparison_fragile": bool(res.recommended_by_category["Balanced"].comparison["X"].fragile),
    }


def classify(u: dict, t_status: str, t_best: dict | None) -> str:
    if t_status != "ok":
        return "tfl_" + t_status
    if u["status"] != "ok":
        return "unison_" + u["status"]
    d = u["arr_min"] - t_best["arr_min"]
    return "agree" if abs(d) <= AGREE_MIN else ("unison_earlier" if d < 0 else "unison_later")


def summarise(rows: list[dict], key: str) -> dict:
    out = {}
    for split in ("dev", "heldout", "all"):
        sel = [r for r in rows if split == "all" or r["split"] == split]
        cls = Counter(r[key]["class"] for r in sel)
        diffs = [r[key]["delta_min"] for r in sel if r[key].get("delta_min") is not None]
        out[split] = {"n": len(sel), "classes": dict(cls),
                      "agree_share": round(cls["agree"] / max(1, sum(cls[c] for c in ("agree", "unison_earlier", "unison_later"))), 3),
                      "delta_min_median": statistics.median(diffs) if diffs else None,
                      "delta_min_mean": round(statistics.mean(diffs), 2) if diffs else None,
                      "abs_delta_p90": sorted(abs(d) for d in diffs)[int(0.9 * (len(diffs) - 1))] if diffs else None,
                      "same_lines_share": round(sum(r[key].get("same_lines", False) for r in sel) / max(1, len(diffs)), 3)}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--label", default="baseline")
    ap.add_argument("--policy", default="baseline")
    args = ap.parse_args()
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
    date = reg["service_date"].replace("-", "")
    policy = policy_named(args.policy)
    graph = load_london_graph(policy, verbose=False)
    index = CompiledTimetableIndex.build(graph)
    grid = boardable_grid(graph)
    rows, interchanges = [], []
    t0 = time.perf_counter()
    for n, req in enumerate(reg["individual"], 1):
        depart_min = parse_hhmmss(req["depart"]) // 60
        t_status, tj = tfl_journeys(tfl_payload(req, date, args.fetch), depart_min)
        t_best = min(tj, key=lambda j: (j["arr_min"], len(j["legs"]))) if tj else None
        for ic in tfl_interchanges(tj):
            interchanges.append({"request": req["id"], "split": req["split"], **ic})
        row = {"id": req["id"], "split": req["split"], "kind": req["kind"], "distance_band": req["distance_band"],
               "tfl_status": t_status,
               "tfl": None if t_best is None else {
                   "arr_min": t_best["arr_min"], "start_min": t_best["start_min"], "fare_pence": t_best["fare_pence"],
                   "lines": [ln for leg in t_best["legs"] if leg["mode"] != "walking" for ln in leg["lines"][:1]],
                   "modes": [leg["mode"] for leg in t_best["legs"] if leg["mode"] != "walking"],
                   "legs": [f"{(leg['lines'] or [leg['mode']])[0]} {leg['from_name']} -> {leg['to_name']}"
                            for leg in t_best["legs"]],
                   "walk_min": sum((leg["duration_min"] or 0) for leg in t_best["legs"] if leg["mode"] == "walking"),
                   "alternatives": len(tj)}}
        for endpoint in ("station", "complex", "point"):
            u = unison_journey(index, graph, req, endpoint, policy, grid)
            u["class"] = classify(u, t_status, t_best)
            if u["status"] == "ok" and t_best is not None:
                u["delta_min"] = u["arr_min"] - t_best["arr_min"]
                u["same_lines"] = [norm_line(x) for x in u["lines"]] == [norm_line(x) for x in row["tfl"]["lines"]]
            row[endpoint] = u
        rows.append(row)
        if n % 10 == 0:
            print(f"  {n}/{len(reg['individual'])} ({time.perf_counter() - t0:.0f}s)", flush=True)
    report = {"experiment": "09_tfl_comparator", "label": args.label, "policy": args.policy,
              "graph_version": graph.graph_version, "registry": reg["registry"],
              "executed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "agreement_threshold_min": AGREE_MIN,
              "summary": {ep: summarise(rows, ep) for ep in ("station", "complex", "point")},
              "by_kind": {k: {ep: summarise([r for r in rows if r["kind"] == k], ep)["all"]
                              for ep in ("complex", "point")} for k in sorted({r["kind"] for r in rows})},
              "rows": rows}
    out = HERE / "results" / f"comparison_{args.label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    if args.label == "baseline":
        (HERE / "results" / "tfl_interchanges.json").write_text(json.dumps(interchanges, indent=1), encoding="utf-8")
    for endpoint in ("station", "complex", "point"):
        print(endpoint, json.dumps(report["summary"][endpoint]["all"]))
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
