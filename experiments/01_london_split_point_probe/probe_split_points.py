"""
Experiment 01: London Split-Point Feasibility & TfL Unified API Probe.

Evaluates candidate intermediate separation stations ("split hubs") for small
groups departing a shared London origin for distinct destinations, using live
Transport for London (TfL) Unified API `/Journey/JourneyResults` queries.

Goals:
1. Test whether non-obvious split points (including orbital routes, downstream
   local interchanges, and asymmetric en-route drop-offs) outperform both
   naive overlap of individually optimal routes and common human heuristics.
2. Measure operational properties of external HTTP journey-planner stitching:
   latency, request multiplication, missing multi-modal fare data, and
   artificial interchange/re-boarding penalties when splitting on a through-train.

Usage:
    python experiments/01_london_split_point_probe/probe_split_points.py
Optional environment variable:
    TFL_APP_KEY   TfL Unified API key (falls back to polite anonymous rate limit)
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
import urllib.parse
import urllib.request

BASE_URL = "https://api.tfl.gov.uk"
USER_AGENT = "UnisonTransitResearch/0.1 (+https://github.com/jarems421/unison)"
QUERY_DATE = "20261218"  # Friday evening weekday timetable
QUERY_TIME = "1930"      # 19:30 off-peak evening departure

RESULTS_PATH = Path(__file__).resolve().parent / "results" / "latest_summary.json"


class TflClient:
    def __init__(self, app_key: str | None = None, min_interval_sec: float = 1.25) -> None:
        self.app_key = app_key
        self.min_interval_sec = 0.25 if app_key else min_interval_sec
        self._last_call = 0.0
        self.request_count = 0
        self.latencies_sec: list[float] = []
        self.missing_fare_journeys = 0
        self.total_journeys_parsed = 0
        self._cache: dict[tuple[str, str, str, str], dict] = {}

    def journey_results(self, origin: str, destination: str, date: str, hhmm: str) -> dict:
        cache_key = (origin, destination, date, hhmm)
        if cache_key in self._cache:
            return self._cache[cache_key]

        if origin == destination:
            empty = {"journeys": [], "_synthetic_zero_leg": True}
            self._cache[cache_key] = empty
            return empty

        elapsed = time.perf_counter() - self._last_call
        if elapsed < self.min_interval_sec:
            time.sleep(self.min_interval_sec - elapsed)

        params = {"date": date, "time": hhmm, "timeIs": "Departing"}
        if self.app_key:
            params["app_key"] = self.app_key
        query = urllib.parse.urlencode(params)
        url = f"{BASE_URL}/Journey/JourneyResults/{urllib.parse.quote(origin)}/to/{urllib.parse.quote(destination)}?{query}"

        req = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read())
        dt = time.perf_counter() - t0
        self._last_call = time.perf_counter()

        self.request_count += 1
        self.latencies_sec.append(round(dt, 3))
        for j in payload.get("journeys", []):
            self.total_journeys_parsed += 1
            if j.get("fare", {}).get("totalCost") is None:
                self.missing_fare_journeys += 1

        self._cache[cache_key] = payload
        return payload


def parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def minutes_between(start_iso: str, end_iso: str) -> int:
    return int(round((parse_iso(end_iso) - parse_iso(start_iso)).total_seconds() / 60.0))


def summarize_legs(journey: dict) -> list[dict]:
    summary = []
    for leg in journey.get("legs", []):
        route_opts = leg.get("routeOptions") or [{}]
        line_name = route_opts[0].get("name") or leg.get("mode", {}).get("id", "unknown")
        summary.append(
            {
                "mode": leg.get("mode", {}).get("id"),
                "line": line_name,
                "from": leg.get("departurePoint", {}).get("commonName"),
                "to": leg.get("arrivalPoint", {}).get("commonName"),
                "departure": leg.get("departureTime", "")[11:16],
                "arrival": leg.get("arrivalTime", "")[11:16],
                "duration_min": leg.get("duration"),
            }
        )
    return summary


def compute_shared_prefix_minutes(journeys: list[dict]) -> tuple[int, str | None]:
    """Compute exact shared prefix duration across individually optimal journeys."""
    if not journeys:
        return 0, None
    first_legs = journeys[0].get("legs", [])
    shared_end_iso: str | None = None
    last_common_stop: str | None = None

    for idx, leg0 in enumerate(first_legs):
        mode0 = leg0.get("mode", {}).get("id")
        line0 = (leg0.get("routeOptions") or [{}])[0].get("name")
        dep0 = leg0.get("departurePoint", {}).get("commonName")
        arr0 = leg0.get("arrivalPoint", {}).get("commonName")

        all_match_full_leg = True
        earliest_diverge_stop = None
        earliest_diverge_iso = None

        for other in journeys[1:]:
            other_legs = other.get("legs", [])
            if idx >= len(other_legs):
                all_match_full_leg = False
                break
            lego = other_legs[idx]
            modeo = lego.get("mode", {}).get("id")
            lineo = (lego.get("routeOptions") or [{}])[0].get("name")
            depo = lego.get("departurePoint", {}).get("commonName")
            arro = lego.get("arrivalPoint", {}).get("commonName")

            if mode0 != modeo or line0 != lineo or dep0 != depo:
                all_match_full_leg = False
                break

            if arr0 != arro:
                all_match_full_leg = False
                # Same line & boarding station, different alighting station along same line!
                stops0 = {
                    s.get("name"): i for i, s in enumerate(leg0.get("path", {}).get("stopPoints", []))
                }
                stopso = {
                    s.get("name"): i for i, s in enumerate(lego.get("path", {}).get("stopPoints", []))
                }
                if arr0 in stopso:
                    earliest_diverge_stop = arr0
                    earliest_diverge_iso = leg0.get("arrivalTime")
                elif arro in stops0:
                    earliest_diverge_stop = arro
                    earliest_diverge_iso = lego.get("arrivalTime")

        if all_match_full_leg:
            shared_end_iso = leg0.get("arrivalTime")
            last_common_stop = arr0
        else:
            if earliest_diverge_iso and len(journeys) == 2:
                shared_end_iso = earliest_diverge_iso
                last_common_stop = earliest_diverge_stop
            break

    if not shared_end_iso:
        return 0, None
    start_iso = journeys[0]["startDateTime"]
    return minutes_between(start_iso, shared_end_iso), last_common_stop


def evaluate_scenario(client: TflClient, scenario: dict) -> dict:
    origin_id = scenario["origin"]["id"]
    travellers = scenario["travellers"]

    print(f"\n=== Scenario: {scenario['id']} ({scenario['origin']['name']}) ===")

    # 1. Individual baselines
    baselines = {}
    all_individual_options = {}
    fastest_journeys = []

    for t in travellers:
        res = client.journey_results(origin_id, t["id"], QUERY_DATE, QUERY_TIME)
        journeys = res.get("journeys", [])
        best = min(journeys, key=lambda j: j["duration"])
        fastest_journeys.append(best)
        all_individual_options[t["label"]] = [
            {
                "duration_min": j["duration"],
                "departure": j["startDateTime"][11:16],
                "arrival": j["arrivalDateTime"][11:16],
                "fare_pence": j.get("fare", {}).get("totalCost"),
                "legs": summarize_legs(j),
            }
            for j in journeys
        ]
        baselines[t["label"]] = {
            "destination_id": t["id"],
            "destination_name": t["name"],
            "fastest_duration_min": best["duration"],
            "departure": best["startDateTime"][11:16],
            "arrival": best["arrivalDateTime"][11:16],
            "fare_pence": best.get("fare", {}).get("totalCost"),
            "legs": summarize_legs(best),
        }
        print(
            f"  Baseline {t['label']} ({t['name']}): {best['duration']}m "
            f"({best['startDateTime'][11:16]}->{best['arrivalDateTime'][11:16]}), "
            f"fare={best.get('fare', {}).get('totalCost')}p"
        )

    naive_shared_min, naive_split_stop = compute_shared_prefix_minutes(fastest_journeys)
    print(f"  Naive individual overlap: {naive_shared_min}m together (diverging at {naive_split_stop})")

    # 2. Candidate split hubs
    split_evaluations = []
    for hub in scenario["candidate_splits"]:
        hub_id = hub["id"]
        hub_name = hub["name"]
        shared_res = client.journey_results(origin_id, hub_id, QUERY_DATE, QUERY_TIME)
        shared_journeys = shared_res.get("journeys", [])

        # Deduplicate distinct route structures for O -> S (up to 2 distinct options: fastest + lowest-fare/orbital)
        seen_signatures: set[tuple[str, ...]] = set()
        selected_shared = []
        for sj in sorted(shared_journeys, key=lambda j: j["duration"]):
            sig = tuple(
                f"{l.get('mode', {}).get('id')}:{(l.get('routeOptions') or [{}])[0].get('name', '')}"
                for l in sj.get("legs", [])
            )
            if sig not in seen_signatures:
                seen_signatures.add(sig)
                selected_shared.append(sj)
            if len(selected_shared) >= 2:
                break

        for variant_idx, sj in enumerate(selected_shared):
            arr_dt = parse_iso(sj["arrivalDateTime"])
            arr_hhmm = arr_dt.strftime("%H%M")
            shared_min = sj["duration"]
            shared_fare = sj.get("fare", {}).get("totalCost")

            per_traveller = {}
            feasible = True
            same_line_reboard_artifact = False

            last_shared_line = (
                (sj["legs"][-1].get("routeOptions") or [{}])[0].get("name")
                if sj.get("legs")
                else None
            )

            for t in travellers:
                if t["id"] == hub_id:
                    total_min = shared_min
                    detour_min = total_min - baselines[t["label"]]["fastest_duration_min"]
                    per_traveller[t["label"]] = {
                        "total_duration_min": total_min,
                        "detour_vs_fastest_min": detour_min,
                        "solo_onward_duration_min": 0,
                        "shared_fraction": 1.0,
                        "stitched_onward_fare_pence": 0,
                        "onward_legs": [],
                    }
                    continue

                onward_res = client.journey_results(hub_id, t["id"], QUERY_DATE, arr_hhmm)
                # Filter onward journeys that actually depart >= arrival at hub
                valid_onward = [
                    oj
                    for oj in onward_res.get("journeys", [])
                    if parse_iso(oj["startDateTime"]) >= arr_dt
                ]
                if not valid_onward:
                    valid_onward = onward_res.get("journeys", [])
                if not valid_onward:
                    feasible = False
                    break

                best_onward = min(
                    valid_onward,
                    key=lambda oj: minutes_between(sj["startDateTime"], oj["arrivalDateTime"]),
                )
                first_onward_line = (
                    (best_onward["legs"][0].get("routeOptions") or [{}])[0].get("name")
                    if best_onward.get("legs")
                    else None
                )
                if last_shared_line and first_onward_line and last_shared_line == first_onward_line:
                    same_line_reboard_artifact = True

                total_min = minutes_between(sj["startDateTime"], best_onward["arrivalDateTime"])
                detour_min = total_min - baselines[t["label"]]["fastest_duration_min"]
                per_traveller[t["label"]] = {
                    "total_duration_min": total_min,
                    "detour_vs_fastest_min": detour_min,
                    "solo_onward_duration_min": best_onward["duration"],
                    "wait_at_split_min": max(
                        0, minutes_between(sj["arrivalDateTime"], best_onward["startDateTime"])
                    ),
                    "shared_fraction": round(shared_min / total_min, 3) if total_min > 0 else 0.0,
                    "stitched_onward_fare_pence": best_onward.get("fare", {}).get("totalCost"),
                    "onward_legs": summarize_legs(best_onward),
                }

            if not feasible:
                continue

            max_detour = max(v["detour_vs_fastest_min"] for v in per_traveller.values())
            sum_detour = sum(v["detour_vs_fastest_min"] for v in per_traveller.values())
            mean_shared_frac = round(
                sum(v["shared_fraction"] for v in per_traveller.values()) / len(per_traveller), 3
            )

            record = {
                "split_hub_id": hub_id,
                "split_hub_name": hub_name,
                "route_variant": variant_idx + 1,
                "shared_duration_min": shared_min,
                "shared_departure": sj["startDateTime"][11:16],
                "shared_arrival_at_split": sj["arrivalDateTime"][11:16],
                "shared_leg_fare_pence": shared_fare,
                "shared_legs": summarize_legs(sj),
                "mean_shared_fraction": mean_shared_frac,
                "max_individual_detour_min": max_detour,
                "total_group_detour_min": sum_detour,
                "same_line_reboard_artifact_detected": same_line_reboard_artifact,
                "travellers": per_traveller,
            }
            split_evaluations.append(record)
            detour_str = ", ".join(
                f"{lbl}:{v['total_duration_min']}m ({v['detour_vs_fastest_min']:+d}m)"
                for lbl, v in per_traveller.items()
            )
            artifact_tag = " [THROUGH-TRAIN REBOARD ARTIFACT]" if same_line_reboard_artifact else ""
            print(
                f"  Split @ {hub_name} (v{variant_idx+1}): shared={shared_min}m "
                f"({mean_shared_frac*100:.0f}% avg), fare_to_split={shared_fare}p | {detour_str}{artifact_tag}"
            )

    return {
        "id": scenario["id"],
        "description": scenario["description"],
        "origin": scenario["origin"],
        "query_date": QUERY_DATE,
        "query_time": QUERY_TIME,
        "baselines": baselines,
        "all_individual_options": all_individual_options,
        "naive_individual_overlap": {
            "shared_duration_min": naive_shared_min,
            "diverging_stop": naive_split_stop,
        },
        "candidate_split_results": split_evaluations,
    }


SCENARIOS = [
    {
        "id": "west_to_southeast_pair",
        "description": "Two travellers departing White City for Peckham Rye and Deptford Rail.",
        "origin": {"id": "1000269", "name": "White City Underground Station"},
        "travellers": [
            {"label": "A", "id": "1001223", "name": "Peckham Rye Rail Station"},
            {"label": "B", "id": "1001084", "name": "Deptford Rail Station"},
        ],
        "candidate_splits": [
            {"id": "1000139", "name": "London Bridge"},
            {"id": "1000037", "name": "Canada Water"},
            {"id": "1000229", "name": "Surrey Quays"},
            {"id": "1001233", "name": "Queens Road Peckham"},
            {"id": "1001223", "name": "Peckham Rye (Accompany A Home)"},
            {"id": "1000155", "name": "New Cross"},
            {"id": "1001069", "name": "Clapham Junction (Orbital Overground)"},
            {"id": "1000268", "name": "Whitechapel"},
        ],
    },
    {
        "id": "west_to_southeast_dlr_sensitivity",
        "description": "Sensitivity test shifting Traveller B 650m south from Deptford Rail to Deptford Bridge DLR.",
        "origin": {"id": "1000269", "name": "White City Underground Station"},
        "travellers": [
            {"label": "A", "id": "1001223", "name": "Peckham Rye Rail Station"},
            {"label": "B", "id": "1002029", "name": "Deptford Bridge DLR Station"},
        ],
        "candidate_splits": [
            {"id": "1000139", "name": "London Bridge"},
            {"id": "1000037", "name": "Canada Water"},
            {"id": "1000229", "name": "Surrey Quays"},
            {"id": "1000155", "name": "New Cross"},
            {"id": "1000013", "name": "Bank"},
        ],
    },
    {
        "id": "north_to_south_trio",
        "description": "Three travellers departing King's Cross St Pancras for Brixton, Clapham Common, and Herne Hill.",
        "origin": {"id": "1000129", "name": "King's Cross & St Pancras"},
        "travellers": [
            {"label": "A", "id": "1000031", "name": "Brixton"},
            {"label": "B", "id": "1000050", "name": "Clapham Common Underground Station"},
            {"label": "C", "id": "1001149", "name": "Herne Hill Rail Station"},
        ],
        "candidate_splits": [
            {"id": "1000223", "name": "Stockwell"},
            {"id": "1000247", "name": "Vauxhall"},
            {"id": "1000031", "name": "Brixton (Accompany A Home)"},
        ],
    },
]


def main() -> None:
    app_key = os.environ.get("TFL_APP_KEY")
    client = TflClient(app_key=app_key)
    t_start = time.perf_counter()

    scenario_outputs = [evaluate_scenario(client, sc) for sc in SCENARIOS]
    wall_sec = round(time.perf_counter() - t_start, 2)

    lat_sorted = sorted(client.latencies_sec)
    n = len(lat_sorted)
    median_lat = lat_sorted[n // 2] if n else 0.0
    p95_lat = lat_sorted[min(n - 1, int(n * 0.95))] if n else 0.0

    summary = {
        "experiment": "01_london_split_point_probe",
        "executed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "api_telemetry": {
            "authenticated": bool(app_key),
            "http_requests_made": client.request_count,
            "total_wall_time_sec": wall_sec,
            "sum_http_latency_sec": round(sum(client.latencies_sec), 2),
            "median_request_latency_sec": median_lat,
            "p95_request_latency_sec": p95_lat,
            "total_journeys_parsed": client.total_journeys_parsed,
            "journeys_missing_fare_data": client.missing_fare_journeys,
            "missing_fare_rate": round(
                client.missing_fare_journeys / client.total_journeys_parsed, 3
            )
            if client.total_journeys_parsed
            else 0.0,
        },
        "scenarios": scenario_outputs,
    }

    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nSaved results to {RESULTS_PATH}")
    print("Telemetry:", json.dumps(summary["api_telemetry"], indent=2))


if __name__ == "__main__":
    main()
