"""Experiment 09b: every Unison vehicle leg against TfL's published timetable.

TfL's Journey Planner returns up to three journeys it considers good, not the exact earliest
arrival: for I123 it skipped H12 departures at 21:35 and 21:47 that TfL's own timetable for
that stop lists (no disruption recorded). So "Unison arrives earlier than TfL" is not by itself
evidence of a Unison error. This check is independent of both planners: for each TfL-operated
leg of each Unison journey (complex endpoints, Experiment 09), it asks TfL's Line Timetable API
whether that line departs that stop at that minute (±1) on the schedule for the snapshot day
(Friday 18 December 2026, a school day). National Rail legs have no TfL timetable and are
skipped.

Raw responses are cached under gitignored `data/cache/e3_tfl_timetable/`.
Usage: python experiments/09_tfl_comparator/verify_legs.py --fetch [--label fixed]
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from run import USER_AGENT, policy_named  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import AccessStop, RideLeg, TravellerRequest, parse_hhmmss  # noqa: E402
from unison.routing.collective import plan_collective_journey  # noqa: E402
from unison.routing.individual import CompiledTimetableIndex  # noqa: E402

HERE = Path(__file__).resolve().parent
CACHE = ROOT / "data/cache/e3_tfl_timetable"
TFL_MODES = {"underground", "overground", "dlr", "elizabeth-line", "tram", "bus"}
SCHEDULE_PREFERENCE = ("Mon-Fri Schooldays", "Monday - Friday", "Mon-Fri", "Friday", "Monday to Friday")


def line_id(name: str) -> str:
    n = name.lower().replace(" line", "").strip()
    return {"hammersmith & city": "hammersmith-city", "waterloo & city": "waterloo-city"}.get(n, n.replace(" ", "-"))


def timetable(line: str, stop: str, fetch: bool) -> dict | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{line}_{stop}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    if not fetch:
        return None
    url = f"https://api.tfl.gov.uk/Line/{line}/Timetable/{stop}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
            payload = json.loads(r.read())
    except urllib.error.HTTPError as e:
        payload = {"_http_error": e.code}
    except ValueError:
        payload = {"_http_error": "not_json"}
    except (urllib.error.URLError, TimeoutError) as e:
        return {"_network_error": str(e)}
    path.write_text(json.dumps(payload), encoding="utf-8")
    time.sleep(1.5)
    return payload


def departures(payload: dict) -> tuple[str | None, set[int]]:
    """Minutes after midnight on the schedule that applies to a Friday school day."""
    scheds = {}
    for route in (payload.get("timetable") or {}).get("routes", []):
        for s in route.get("schedules", []):
            mins = {int(j["hour"]) * 60 + int(j["minute"]) for j in s.get("knownJourneys", [])}
            scheds.setdefault(s.get("name", ""), set()).update(mins)
    for pref in SCHEDULE_PREFERENCE:
        for name, mins in scheds.items():
            if name.lower().startswith(pref.lower()) and "non" not in name.lower():
                return name, mins
    return None, set()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--policy", default="baseline")
    args = ap.parse_args()
    reg = json.loads((ROOT / "experiments/08_benchmark/registry.json").read_text(encoding="utf-8"))
    graph = load_london_graph(policy_named(args.policy), verbose=False)
    index = CompiledTimetableIndex.build(graph)
    from unison.ingestion.london import boardable_grid  # noqa: E402
    grid = boardable_grid(graph)
    rows, verdicts = [], Counter()
    for req in reg["individual"]:
        ready = parse_hhmmss(req["depart"])
        res = plan_collective_journey(index, (TravellerRequest(
            "X", tuple(AccessStop(s, 0) for s in _complex(graph, grid, req["origin"])),
            tuple(AccessStop(s, 0) for s in _complex(graph, grid, req["destination"])), ready, 900),))
        j = res.baselines.get("X")
        if res.status != "ok" or j is None:
            continue
        for leg in (s for s in j.steps if isinstance(s, RideLeg)):
            if leg.mode not in TFL_MODES:
                verdicts["skipped_national_rail"] += 1
                continue
            st = graph.stops[leg.from_stop_id]
            stop = leg.from_stop_id if leg.mode == "bus" else (st.parent_station or leg.from_stop_id)
            line = line_id(leg.line_name if leg.mode != "dlr" else "dlr")
            payload = timetable(line, stop, args.fetch)
            if payload is None or "_http_error" in payload or "_network_error" in payload:
                verdict, sched = "no_tfl_timetable", None
            else:
                sched, mins = departures(payload)
                dep = leg.departure_sec // 60
                verdict = ("no_matching_schedule" if not mins else
                           "confirmed" if any(abs(dep - m) <= 1 for m in mins) else "not_in_tfl_timetable")
            verdicts[verdict] += 1
            rows.append({"request": req["id"], "split": req["split"], "mode": leg.mode, "line": line, "stop": stop,
                         "departure": f"{leg.departure_sec // 3600:02d}:{leg.departure_sec % 3600 // 60:02d}",
                         "schedule": sched, "verdict": verdict})
    by_mode = {}
    for r in rows:
        by_mode.setdefault(r["mode"], Counter())[r["verdict"]] += 1
    out = HERE / "results" / "leg_verification.json"
    out.write_text(json.dumps({"experiment": "09b_leg_verification", "graph_version": graph.graph_version,
                               "verdicts": dict(verdicts), "by_mode": {k: dict(v) for k, v in by_mode.items()},
                               "rows": rows}, indent=1), encoding="utf-8")
    print(dict(verdicts))
    for k, v in by_mode.items():
        print(k, dict(v))
    for r in rows:
        if r["verdict"] == "not_in_tfl_timetable":
            print("  ", r)
    print(f"Saved {out}")


def _complex(graph, grid, tok):
    own = graph.resolve_query_stops(tok)
    hubs = {graph.stops[s].hub_id for s in own if graph.stops[s].hub_id}
    members = set(own) | {sid for sid, st in graph.stops.items() if st.hub_id in hubs and st.mode_hint != "hub"}
    st = next(graph.stops[s] for s in own if graph.stops[s].lat is not None)
    members |= {x.stop_id for x, _ in grid.near(st.lat, st.lon, 200.0)}
    return sorted(members)


if __name__ == "__main__":
    main()
