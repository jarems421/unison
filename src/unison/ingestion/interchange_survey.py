"""Interchange allowances from TfL's Journey Planner (Engineering 3, roadmap 3B).

Unison's station changes were flat defaults (180 s within a station, 300 s within an
interchange complex) plus 13 hand-entered values. Engineering 3 compared them with the changes
TfL's planner makes: the defaults were wrong in both directions (7-11 minutes at West
Hampstead, Vauxhall and Balham; 3 minutes or less at Highbury & Islington, Whitechapel and
Canning Town). TfL recalibrated its allowances against Wi-Fi movement data (PN-132, 2019), so
they are the best available evidence, though still a planner's model.

`python -m unison.ingestion.interchange_survey` asks the planner, for each multi-line station
or complex, for a journey that should change there (two calls before on one line, two after
on another) and records the walking allowance TfL shows for every change it makes. The result
is written to `data/raw/tfl_interchanges.json`, an input like any other. The survey never uses
the benchmark requests, which stay for evaluation.

Each observation is (from station, to station, from line, to line, walk minutes, gap minutes).
Two kinds of evidence are kept, and nothing else is inferred:

* `allowance_sec`: TfL showed a walking leg for the change, so its allowance is that walk (the
  largest when observed more than once);
* `upper_bound_sec`: TfL made the change without showing a walk (it never does inside one
  station), so its allowance is hidden but is at most the scheduled gap (the smallest gap
  observed, plus 59 s for minute rounding). A bound can only shorten a longer Unison default.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from unison.models import TimetableGraph

SURVEY_FILE = "tfl_interchanges.json"
SOURCE_URL = "https://api.tfl.gov.uk/Journey/JourneyResults/{from}/to/{to}"
USER_AGENT = "UnisonTransitResearch/0.4 (+https://github.com/jarems421/unison)"
TFL_MODES = "tube,overground,national-rail,dlr,elizabeth-line,tram,walking"
RAIL = {"underground", "overground", "dlr", "elizabeth-line", "national-rail", "tram"}


DEFINITE = {300, 404}  # TfL read the request and has no single answer: worth remembering
REFUSED = {401, 403, 429}  # TfL would not answer this client: says nothing about any station


class SurveyRefused(RuntimeError):
    """TfL turned the client away, so there is no evidence to record."""


def norm_line(name: str) -> str:
    return name.lower().replace(" line", "").strip()


def station_of(graph: TimetableGraph, stop_id: str) -> str:
    st = graph.stops[stop_id]
    return st.parent_station or stop_id


def survey_targets(graph: TimetableGraph, per_complex: int = 2, seed: int = 20261218) -> list[dict]:
    """Journeys that should change at each multi-line complex: on line A two calls before it,
    then line B to two calls after it, at 19:00."""
    rng = random.Random(seed)
    around: dict[str, dict[str, list[tuple[str, str]]]] = defaultdict(lambda: defaultdict(list))
    for trip in graph.trips.values():
        if trip.mode not in RAIL:
            continue
        calls = trip.calls
        for i in range(2, len(calls) - 2):
            st = graph.stops[calls[i].stop_id]
            complex_ = st.hub_id or st.parent_station or calls[i].stop_id
            around[complex_][trip.line_name].append(
                (station_of(graph, calls[i - 2].stop_id), station_of(graph, calls[i + 2].stop_id)))
    targets = []
    for complex_, lines in sorted(around.items()):
        names = sorted(lines)
        pairs = [(a, b) for a in names for b in names if a != b]
        for a, b in rng.sample(pairs, min(per_complex, len(pairs))):
            before = rng.choice(lines[a])[0]
            after = rng.choice(lines[b])[1]
            if before != after:
                targets.append({"complex": complex_, "from_line": a, "to_line": b, "origin": before, "destination": after})
    return targets


def harvest(payload: dict) -> list[dict]:
    out = []
    for j in payload.get("journeys", []):
        legs = j.get("legs", [])
        vehicle = [i for i, leg in enumerate(legs) if leg.get("mode", {}).get("name") != "walking"]
        for a, b in zip(vehicle, vehicle[1:]):
            la, lb = legs[a], legs[b]
            walk = sum(legs[k].get("duration") or 0 for k in range(a + 1, b))
            fa = la.get("arrivalPoint", {}).get("naptanId")
            fb = lb.get("departurePoint", {}).get("naptanId")
            if not fa or not fb:
                continue
            delta = (datetime.fromisoformat(lb["departureTime"]) - datetime.fromisoformat(la["arrivalTime"]))
            if delta.total_seconds() < 0:
                continue  # reversed times: not evidence of anything (review R4)
            gap = int(delta.total_seconds()) // 60
            out.append({"from": fa, "to": fb, "from_line": norm_line((la.get("routeOptions") or [{}])[0].get("name", "")),
                        "to_line": norm_line((lb.get("routeOptions") or [{}])[0].get("name", "")),
                        "walk_min": walk, "gap_min": gap})
    return out


def allowances(observations: list[dict]) -> tuple[dict[str, int], dict[str, int]]:
    """('from|to|from_line|to_line' -> stated walk seconds, same key -> upper bound seconds)."""
    walks: dict[str, int] = {}
    bounds: dict[str, int] = {}
    for o in observations:
        key = f"{o['from']}|{o['to']}|{o['from_line']}|{o['to_line']}"
        if o["walk_min"] > 0:
            walks[key] = max(walks.get(key, 0), o["walk_min"] * 60)
        else:
            bounds[key] = min(bounds.get(key, 10**6), o["gap_min"] * 60 + 59)
    return dict(sorted(walks.items())), dict(sorted((k, v) for k, v in bounds.items() if k not in walks))


def fetch(targets: list[dict], date: str, out_path: Path, cache: Path) -> dict:
    """Ask TfL for each journey. `TFL_APP_KEY` is sent when the environment has one: TfL turns
    anonymous programs away from its planner at times. A refusal stops the survey and writes nothing;
    it is never cached, because it is not an answer about the station."""
    app_key = os.environ.get("TFL_APP_KEY")
    unanswered = 0
    cache.mkdir(parents=True, exist_ok=True)
    observations = []
    for t in targets:
        path = cache / f"{t['origin']}_{t['destination']}_{date}_1900.json"
        if path.exists():
            payload = json.loads(path.read_text(encoding="utf-8"))
        else:
            url = (f"https://api.tfl.gov.uk/Journey/JourneyResults/{t['origin']}/to/{t['destination']}"
                   f"?date={date}&time=1900&timeIs=Departing&journeyPreference=LeastTime&mode={TFL_MODES}")
            if app_key:
                url += f"&app_key={urllib.parse.quote(app_key)}"
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}),
                                            timeout=60) as r:
                    payload = json.loads(r.read())
            except urllib.error.HTTPError as e:
                if e.code in REFUSED:
                    raise SurveyRefused(f"TfL's journey planner refused the request (HTTP {e.code})") from None
                if e.code not in DEFINITE:
                    unanswered += 1
                    continue
                payload = {"_error": str(e)}
            except (urllib.error.URLError, TimeoutError, ValueError):
                unanswered += 1
                continue
            path.write_text(json.dumps(payload), encoding="utf-8")
            time.sleep(1.5)
        observations += harvest(payload)
    data = {"source": SOURCE_URL, "licence": "OGL-v3.0 / TfL Open Data", "date": date,
            "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "targets": len(targets), "unanswered": unanswered, "observations": observations}
    data["allowance_sec"], data["upper_bound_sec"] = allowances(observations)
    out_path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return data


def load_allowances(path: Path) -> dict[tuple[str, str, str, str, str], int]:
    """(kind, from, to, from line, to line) -> seconds, kind 'walk' or 'bound'."""
    data = json.loads(path.read_text(encoding="utf-8"))
    out = {("walk", *k.split("|")): v for k, v in data["allowance_sec"].items()}
    out.update({("bound", *k.split("|")): v for k, v in data.get("upper_bound_sec", {}).items()})
    return out  # type: ignore[return-value]


def survey(raw: Path, service_date: str, time_window_sec: tuple[int, int] = (17 * 3600, 24 * 3600)) -> dict:
    """Survey the changes for one service date. The evidence is dated: a build for another date ignores
    it, so a trial snapshot needs its own survey (Engineering 4.6 review, S6)."""
    from unison.ingestion.london import TransferPolicy
    from unison.ingestion.snapshot import load_london_graph

    graph = load_london_graph(TransferPolicy(), raw, service_date, time_window_sec)
    targets = survey_targets(graph)
    print(f"{len(targets)} survey journeys", flush=True)
    data = fetch(targets, service_date.replace("-", ""), raw / SURVEY_FILE, Path("data/cache/e3_interchange_survey"))
    print(f"{len(data['observations'])} changes observed: {len(data['allowance_sec'])} stated walks, "
          f"{len(data['upper_bound_sec'])} upper bounds. Wrote {raw / SURVEY_FILE}", flush=True)
    return data


def main() -> None:
    survey(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/raw"),
           sys.argv[2] if len(sys.argv) > 2 else "2026-12-18")


if __name__ == "__main__":
    main()
