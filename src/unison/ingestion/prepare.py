"""Prepare the dated timetable a trial session needs, in one step (Engineering 4.6 review, S6 and S7).

    python -m unison.cli prepare --date YYYY-MM-DD

1. Refuses a day whose timetable Unison does not read correctly: a bank holiday in England, or
   Christmas Eve, Christmas Day, Boxing Day or New Year's Eve. Bus files name each of these days
   separately and ingestion applies only an approximation of those rules, so the day is refused rather
   than planned on a wrong timetable.
2. Downloads the feeds into `data/raw/trial` (never the frozen benchmark inputs in `data/raw`), taking
   the newest National Rail release, and checks that release covers the date.
3. Builds the base graph, fills the fare zones, surveys TfL's planner for that date and builds again
   with both. The survey is dated, so without this step a new snapshot silently lost that evidence.
   TfL's planner refuses anonymous programs at times: set `TFL_APP_KEY` (free, from
   https://api-portal.tfl.gov.uk). `--without-tfl-changes` builds without the survey, for practice
   only: Unison's own defaults are too short at some large stations, so nobody should travel on them.
4. Records what was prepared in `data/processed/trial-current.json`, which the web service reads.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
import time
import urllib.request

from unison.ingestion import acquire, interchange_survey, zones
from unison.ingestion.london import TransferPolicy
from unison.ingestion.snapshot import load_london_graph, load_or_build_base_graph, snapshot_key
from unison.london_clock import london

TRIAL_RAW = Path("data/raw/trial")
CURRENT = Path("data/processed/trial-current.json")
BANK_HOLIDAYS_URL = "https://www.gov.uk/bank-holidays.json"
SPECIAL_DAYS = {(12, 24): "Christmas Eve", (12, 25): "Christmas Day", (12, 26): "Boxing Day", (12, 31): "New Year's Eve"}


class PrepareError(ValueError):
    """The date cannot be prepared; nothing was built."""


def special_day(day: dt.date, holidays: dict) -> str | None:
    """Why this day's timetable is not an ordinary one, or None. `holidays` is GOV.UK's published list;
    a day beyond its last entry is refused, because it cannot be checked."""
    if (day.month, day.day) in SPECIAL_DAYS:
        return SPECIAL_DAYS[(day.month, day.day)]
    events = {e["date"]: e["title"] for e in holidays["england-and-wales"]["events"]}
    if day.isoformat() in events:
        return f"a bank holiday ({events[day.isoformat()]})"
    if day.isoformat() > max(events):
        return "later than the published bank holidays"
    return None


def rail_feed_problem(day: dt.date, meta: dict) -> str | None:
    """Why the National Rail release cannot plan this day, or None."""
    compact = day.strftime("%Y%m%d")
    if not meta["feed_start_date"] <= compact <= meta["feed_end_date"]:
        return f"the National Rail release covers {meta['feed_start_date']} to {meta['feed_end_date']}"
    return None


def prepare(service_date: str, window: tuple[int, int], raw: Path = TRIAL_RAW, refresh: bool = False,
            today: dt.date | None = None, tfl_changes: bool = True) -> dict:
    day = dt.date.fromisoformat(service_date)
    if day < (today or london(time.time()).date()):
        raise PrepareError(f"{day} has passed")
    request = urllib.request.Request(BANK_HOLIDAYS_URL, headers={"User-Agent": acquire.USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as r:
        why = special_day(day, json.loads(r.read()))
    if why:
        raise PrepareError(f"{day} is {why}; Unison only plans ordinary timetable days")

    acquire.main(["--raw-dir", str(raw), "--latest-rail", *(["--refresh"] if refresh else [])])
    meta = json.loads((raw / "meta.json").read_text(encoding="utf-8"))
    why = rail_feed_problem(day, meta)
    if why:
        raise PrepareError(f"{day}: {why}")

    survey = raw / interchange_survey.SURVEY_FILE
    surveyed = survey.exists() and json.loads(survey.read_text(encoding="utf-8"))["date"] == service_date.replace("-", "")
    if (tfl_changes and not surveyed) or not (raw / zones.ZONES_FILE).exists():
        first = Path("data/processed") / f"london-base-{service_date}-{snapshot_key(raw, service_date, window, None, None)}.pkl"
        graph = load_london_graph(TransferPolicy(), raw, service_date, window)
        table = raw / zones.ZONES_FILE
        # A station without a train on this date keeps being asked about: no service is not "no zone".
        known = set(zones.load_zone_table(table)) if table.exists() else set()
        zones.fetch(sorted(known | set(zones.stations_needing_zones(graph))), table)
        del graph
        if tfl_changes and not surveyed:
            try:
                interchange_survey.survey(raw, service_date, window)
            except interchange_survey.SurveyRefused as exc:
                raise PrepareError(f"{exc}. Set TFL_APP_KEY to a free key from https://api-portal.tfl.gov.uk and run "
                                   "this again, or add --without-tfl-changes for a practice-only timetable") from None
        final = Path("data/processed") / f"london-base-{service_date}-{snapshot_key(raw, service_date, window, None, None)}.pkl"
        if first != final:  # the first pass is only a step towards the final snapshot
            first.unlink(missing_ok=True)
            first.with_suffix(".manifest.json").unlink(missing_ok=True)

    graph = load_or_build_base_graph(raw, service_date, window)
    summary = {
        "service_date": service_date, "window": list(window), "raw_dir": raw.as_posix(),
        "prepared_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generation": graph.graph_version, "trips": len(graph.trips), "stops": len(graph.stops),
        "rail_release_built": meta.get("built"), "tfl_change_observations": len(graph.planner_interchanges),
        "ingestion_exceptions": dict(sorted(graph.ingestion_exceptions.items())),
    }
    summary["practice_only"] = not graph.planner_interchanges
    if tfl_changes and not graph.planner_interchanges:
        raise PrepareError("TfL's interchange evidence is missing from the finished snapshot")
    CURRENT.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary
