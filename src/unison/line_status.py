"""What TfL says about its lines on the travel day (docs/engineering/19-trial-web-app.md).

Two questions, asked separately because their answers age differently:

* **Planned works** for the service date, with the exact stretch TfL lists as affected. The timetable
  usually has them already; this catches a train it still runs through a closed stretch.
* **Live status**, only when the service date is today.

Information only. It never changes a plan, and it cannot say which train is late. TfL's API covers TfL
lines, so National Rail trains and buses are reported as not checked. A failed or old check is "not known",
never "no problems".
"""

from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
from typing import Callable
import urllib.error
import urllib.parse
import urllib.request

from unison.london_clock import london

LINES = ("bakerloo,central,circle,district,hammersmith-city,jubilee,metropolitan,northern,piccadilly,victoria,"
         "waterloo-city,dlr,elizabeth,tram,liberty,lioness,mildmay,suffragette,weaver,windrush")
LIVE_URL = f"https://api.tfl.gov.uk/Line/{LINES}/Status?detail=true"
PLANNED_URL = f"https://api.tfl.gov.uk/Line/{LINES}/Status/{{start}}/to/{{end}}?detail=true"
USER_AGENT = "transit-status-check/1.0"  # TfL refuses the default Python one
FINE = {10, 18}  # good service, no issues
CLOSED = {1, 2, 3, 4, 5, 11, 16, 20}  # closed, suspended, part suspended, planned or part closure, not running
UNCHECKED_MODES = {"national-rail", "bus"}


def fetch(url: str) -> list:
    if key := os.environ.get("TFL_APP_KEY"):
        url += "&app_key=" + urllib.parse.quote(key)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=20) as r:
        return json.loads(r.read())


def _overlaps(status: dict, day: dt.date) -> bool:
    """Whether a planned entry applies on the service day (04:00 to 04:00). No stated period: it does."""
    start = dt.datetime.combine(day, dt.time(4))
    end, periods = start + dt.timedelta(days=1), status.get("validityPeriods") or []

    def at(s: str) -> dt.datetime:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    return not periods or any(at(p["fromDate"]) < end and at(p["toDate"]) > start for p in periods)


def notices(payload: list, day: dt.date, planned: bool) -> list[dict]:
    """The planned (or the unplanned) problems in one TfL answer, each once, with the affected stretches."""
    out: list[dict] = []
    for line in payload:
        for s in line["lineStatuses"]:
            d = s.get("disruption") or {}
            if s["statusSeverity"] in FINE or (d.get("category") == "PlannedWork") != planned:
                continue
            if planned and not _overlaps(s, day):
                continue
            stretches = []
            for route in d.get("affectedRoutes") or []:
                calls = sorted(route.get("routeSectionNaptanEntrySequence") or [], key=lambda e: int(e["ordinal"]))
                stops = [c["stopPoint"].get("naptanId") or c["stopPoint"].get("id") for c in calls]
                if len(stops) > 1 and stops not in stretches:
                    stretches.append(stops)
            reason = " ".join((s.get("reason") or "").split())
            same = next((n for n in out if (n["line"], n["reason"]) == (line["name"], reason)), None)
            if same:
                same["stretches"] += [x for x in stretches if x not in same["stretches"]]
            else:
                out.append({"line": line["name"], "status": s["statusSeverityDescription"], "reason": reason,
                            "planned": planned, "closed": s["statusSeverity"] in CLOSED, "stretches": stretches})
    return out


def touches(notice: dict, stations: list[str]) -> bool:
    """Whether a ride calling at `stations` in this order moves along an affected stretch, in its direction."""
    for stretch in notice["stretches"]:
        at = {s: i for i, s in enumerate(stretch)}
        if any(a in at and b in at and at[a] < at[b] for a, b in zip(stations, stations[1:])):
            return True
    return False


class LineStatus:
    """The latest answers, refreshed in the background when somebody looks and they have aged."""

    PLANNED_EVERY, LIVE_EVERY, RETRY = 1800, 90, 300
    PLANNED_KEEP, LIVE_KEEP = 12 * 3600, 600  # older than this is "not known"

    def __init__(self, day: dt.date, clock: Callable[[], float] = time.time, fetch: Callable[[str], list] = fetch) -> None:
        self.day, self._clock, self._fetch = day, clock, fetch
        self._lock = threading.Lock()
        self._found: dict[str, tuple[float, list[dict]]] = {}
        self._next = {"planned": 0.0, "live": 0.0}
        self._busy = False

    def _due(self) -> list[str]:
        now = self._clock()
        today = (london(now) - dt.timedelta(hours=4)).date()  # the service day that is running now
        return [k for k in ("planned", "live") if now >= self._next[k] and (k == "planned" or today == self.day)]

    def refresh(self) -> None:
        """Ask TfL whatever is due. A failure keeps the previous answer until it is too old to use."""
        for kind in self._due():
            url = LIVE_URL if kind == "live" else PLANNED_URL.format(start=self.day, end=self.day + dt.timedelta(days=1))
            try:
                found = notices(self._fetch(url), self.day, kind == "planned")
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                self._next[kind] = self._clock() + self.RETRY
                continue
            with self._lock:
                self._found[kind] = (self._clock(), found)
            self._next[kind] = self._clock() + (self.LIVE_EVERY if kind == "live" else self.PLANNED_EVERY)

    def look(self) -> None:
        """Start a refresh if one is due; never waits for it."""
        with self._lock:
            if self._busy or not self._due():
                return
            self._busy = True

        def run() -> None:
            try:
                self.refresh()
            finally:
                self._busy = False
        threading.Thread(target=run, daemon=True).start()

    def on(self, rides: list[dict]) -> dict:
        """What is known about these rides. Planned works on a stated stretch count only where a ride passes
        it; a live problem counts for the whole line, because delays spread."""
        self.look()
        now = self._clock()
        with self._lock:
            found = {k: v for k, v in self._found.items() if now - v[0] <= (self.LIVE_KEEP if k == "live" else self.PLANNED_KEEP)}
        lines = {r["line"] for r in rides if r["mode"] not in UNCHECKED_MODES}
        out = []
        for n in [n for _, items in found.values() for n in items if n["line"] in lines]:
            passes = any(r["line"] == n["line"] and touches(n, [c["station"] for c in r["calls"]]) for r in rides)
            if passes or not n["planned"] or not n["stretches"]:  # no stated stretch: it may be this one
                out.append({**{k: n[k] for k in ("line", "status", "reason", "planned")},
                            "closed_on_route": n["closed"] and passes})
        out.sort(key=lambda n: (not n["closed_on_route"], n["planned"], n["line"]))
        return {"notices": out,
                "planned_checked_sec": round(now - found["planned"][0]) if "planned" in found else None,
                "live_checked_sec": round(now - found["live"][0]) if "live" in found else None,
                "not_checked": sorted({("bus " if r["mode"] == "bus" else "") + r["line"] for r in rides
                                       if r["mode"] in UNCHECKED_MODES})}
