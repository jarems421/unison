"""How long it takes to change between lines at a London station, from the best evidence there is.

    python -m unison.ingestion.change_times --raw-dir data/raw/trial      # needs `pip install xlrd`

Writes `tfl_change_times.json`, a generated input like the zones and the planner survey. In order of strength:

1. **TfL's own values** (`tfl`). TfL released "LU LO DLR interchange values" under Freedom of Information
   (response to request 289110 on whatdotheyknow.com): the maximum time between lines at each station, set after
   site visits. It is about 2013, so it knows no Elizabeth line and no later rebuilding. TfL has not said it may
   be republished: it stays in gitignored `data/raw/`.
2. **Walks TfL's planner showed** in the December 2026 survey. A walk is a fact about a station, not about one
   day's trains, so it is kept for other dates. The survey's upper bounds are not: they only ever shorten a time.
3. **A prediction from the station's layout** (`predicted`), for pairs TfL's values leave out. Fitted to TfL's own
   values on TfL's published platform positions and levels, with a margin that covered nine in ten changes at
   stations held out of the fit.

A change with no evidence at all is given `unknown_sec`: nine in ten of TfL's values are no longer than that.

Changes timed by travellers (`data/run/change-times.jsonl`, see `unison.groups`) may lengthen any of these from
five timings, and replace them from twenty, always by the 85th percentile. A published National Rail minimum
connection time is never shortened by anything here (`unison.ingestion.london`).
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import io
import json
import math
from pathlib import Path
import re
import urllib.request
import zipfile

from unison.ingestion.interchange_survey import USER_AGENT

CHANGES_FILE = "tfl_change_times.json"
SHEET = "lu_lo_dlr_interchange_values.xls"
SHEET_URL = "https://www.whatdotheyknow.com/request/289110/response/709528/attach/3/LU%20LO%20DLR%20interchange%20values.xls"
TIMED = Path("data/run/change-times.jsonl")
RAISE_FROM, REPLACE_FROM = 5, 20  # timings; 20 is the field trial's own protocol (docs/engineering/17)
TUBE = ("bakerloo", "central", "circle", "district", "hammersmith & city", "jubilee", "metropolitan", "northern",
        "piccadilly", "victoria", "waterloo & city")
# Names the released sheet uses for stations TfL's station data calls something else.
STATIONS = {"Edgware Road Circle": "940GZZLUERC"}  # two stations share the name
# Rebuilt since the sheet, by TfL's press releases (Bank, 27 February 2023; Victoria, October 2018; Finsbury Park,
# January 2019). Every station with Elizabeth line platforms, which the sheet predates, is added from the data.
REBUILT = ("HUBBAN", "HUBVIC", "HUBFPK")
RENAMED = {"heathrow terminals 123": "heathrow terminals 2 & 3", "kensington olympia": "kensington (olympia)"}


def line_token(mode: str, line: str) -> str:
    """A timetable line as change times name it: Tube lines one by one, other railways by kind."""
    return line.lower().removesuffix(" line").strip() if mode == "underground" else \
        {"overground": "overground", "elizabeth-line": "elizabeth", "national-rail": "national rail"}.get(mode, mode)


def change_key(complex_: str, a: str, b: str) -> str:
    """TfL's values apply in both directions."""
    return "|".join((complex_, *sorted((a, b))))


def _sheet_tokens(text: str) -> list[str]:
    """The lines one part of a cell names; usually one ("London Overground/NR" is two)."""
    t = re.sub(r"\(.*?\)", "", text.lower().replace(" and city", " & city"))
    found = [name for name in TUBE if re.search(rf"\b{name}\b", t)]
    found += [k for k, w in (("overground", "london overground|barking branch|north london"), ("dlr", "dlr"), ("tram", "tram"))
              if re.search(w, t)]
    if re.search(r"/nr\b", t) or not found:
        found.append("national rail")
    return found


def read_sheet_cell(text: str) -> tuple[list[tuple[str, str]], int] | None:
    """One "Bakerloo to Circle: 8 minutes" cell as line pairs and seconds. "Different branches" is a line with
    itself, returned as ("", ""). None when the cell states no time."""
    m = re.search(r"([\d.]+)\s*min", text)
    if not m:
        return None
    body = re.sub(r"^(connections|interchange)\s+(between|with)\s+", "", text[:m.start()].strip(" :–-"), flags=re.I)
    if re.search(r"branches", body, re.I):
        named = _sheet_tokens(body)[0]
        return [(named, named) if named != "national rail" else ("", "")], round(float(m[1]) * 60)
    body = re.sub(r"\s*(line\s+)?trains?$|\s+services$", "", re.sub(r"(hammersmith|waterloo) & city", r"\1 and_city", body, flags=re.I), flags=re.I)
    parts = [_sheet_tokens(p.replace(" and_city", " & city")) for p in re.split(r"\s+to\s+|\s*<>\s*|\s+and\s+|,\s*", body) if p.strip()]
    pairs = {tuple(sorted((a, b))) for i, x in enumerate(parts) for y in parts[i + 1:] for a in x for b in y}
    pairs |= {tuple(sorted((a, b))) for x in parts for i, a in enumerate(x) for b in x[i + 1:] if {a, b} <= set(TUBE)}
    return sorted(pairs), round(float(m[1]) * 60)


def _plain(name: str) -> str:
    n = re.sub(r"\s+(underground|dlr|rail) station$|,\s*includ.*$|\s*\(including.*$|\s+london underground$|\s+district and piccadilly lines$", "", name.strip(), flags=re.I).lower()
    return re.sub(r"[^a-z0-9]", "", RENAMED.get(n, n).replace("&", "and"))


def solve(rows: list[list[float]], y: list[float]) -> list[float]:
    """Least squares by the normal equations; the design is three columns wide."""
    n = len(rows[0])
    m = [[sum(r[i] * r[j] for r in rows) for j in range(n)] + [sum(r[i] * v for r, v in zip(rows, y))] for i in range(n)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(m[k][i]))
        m[i], m[p] = m[p], m[i]
        for k in range(n):
            if k != i:
                f = m[k][i] / m[i][i]
                m[k] = [a - f * b for a, b in zip(m[k], m[i])]
    return [m[i][n] / m[i][i] for i in range(n)]


def quantile(values: list[float], q: float) -> float:
    v = sorted(values)
    return v[min(len(v) - 1, math.ceil(q * len(v)) - 1)]


def _layout(station_zip: Path) -> tuple[dict[str, str], dict[tuple[str, str], list[tuple[float, float, float]]]]:
    """Station id by plain name, and the positions (m, m, level) of each line's platforms at a station."""
    with zipfile.ZipFile(station_zip) as z:
        read = lambda n: list(csv.DictReader(io.TextIOWrapper(z.open(n), "utf-8-sig")))  # noqa: E731
        stations, points, paths, platforms, services = map(read, (
            "Stations.csv", "StationPoints.csv", "SameLevelPaths.csv", "Platforms.csv", "PlatformServices.csv"))
    at = {p["UniqueId"]: (float(p["Lat"]) * 111_195, float(p["Lon"]) * 69_220, float(p["Level"])) for p in points}
    beside = defaultdict(set)
    for e in paths:
        beside[e["From"]].add(e["To"])
        beside[e["To"]].add(e["From"])
    station, spot = {}, {}
    for p in platforms:
        station[p["UniqueId"]] = p["StationUniqueId"]
        near = [at[x] for x in beside[p["UniqueId"]] if x in at]
        if near:
            spot[p["UniqueId"]] = tuple(sum(c) / len(near) for c in zip(*near))
    where = defaultdict(list)
    for s in services:
        raw = s["Line"].replace("-city", " & city")
        token = raw if raw in TUBE else {"national-rail": "national rail"}.get(raw, raw) if raw in ("elizabeth", "dlr", "tram", "national-rail") else "overground"
        if s["PlatformUniqueId"] in spot:
            where[station[s["PlatformUniqueId"]], token].append(spot[s["PlatformUniqueId"]])
    return {_plain(s["Name"]): s["UniqueId"] for s in stations}, where


def features(a: list, b: list) -> list[float]:
    """The farthest pair of platforms, as TfL's values are maxima: 1, metres apart, levels apart."""
    return [1.0, max(math.dist(p[:2], q[:2]) for p in a for q in b), max(abs(p[2] - q[2]) for p in a for q in b)]


def timed(path: Path = TIMED) -> dict[str, list[int]]:
    out = defaultdict(list)
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            out[r["change"]].append(r["seconds"])
    return dict(out)


def stale(changes: Path, timings: Path = TIMED) -> bool:
    """Whether the generated file is missing, or travellers have timed changes since it was made."""
    return not changes.is_file() or (timings.is_file() and timings.stat().st_mtime > changes.stat().st_mtime)


def build(sheet_rows: list[list[str]], station_zip: Path, survey: Path | None = None, timings: dict[str, list[int]] | None = None) -> dict:
    ids, where = _layout(station_zip)
    values: dict[str, int] = {}
    unread, unknown, station = [], [], ""
    for name, _, cell in sheet_rows[1:]:
        station = name.strip() or station
        if not cell.strip():
            continue
        entry, sid = read_sheet_cell(cell), STATIONS.get(station) or ids.get(_plain(station))
        if entry is None or sid is None:
            (unread if entry is None else unknown).append(f"{station}: {cell}")
            continue
        for a, b in entry[0]:
            here = sorted({t for s, t in where if s == sid}) if not a else [a]
            for t in here:
                k = change_key(sid, t, t if not a else b)
                values[k] = max(values.get(k, 0), entry[1])  # variants of one pair: the longest

    known = [(k.split("|")[0], features(where[s, a], where[s, b]), v / 60) for k, v in sorted(values.items())
             for s, a, b in [k.split("|")] if a != b and where.get((s, a)) and where.get((s, b))]
    fit = solve([x for _, x, _ in known], [y for *_, y in known])
    guess = lambda c, x: sum(p * q for p, q in zip(c, x))  # noqa: E731
    left = []
    for held in sorted({s for s, *_ in known}):  # each station predicted by a model that never saw it
        c = solve([x for s, x, _ in known if s != held], [y for s, _, y in known if s != held])
        left += [y - guess(c, x) for s, x, y in known if s == held]
    margin = quantile(left, 0.9)
    rebuilt = sorted({*REBUILT, *(s for s, t in where if t == "elizabeth")})
    predicted = {}
    for sid in sorted({s for s, _ in where}):
        lines = sorted(t for s, t in where if s == sid)
        for i, a in enumerate(lines):
            for b in lines[i + 1:]:
                if sid in rebuilt or change_key(sid, a, b) not in values:
                    predicted[change_key(sid, a, b)] = round(guess(fit, features(where[sid, a], where[sid, b])) * 60)

    old = json.loads(survey.read_text(encoding="utf-8")) if survey and survey.is_file() else {}
    return {"source": SHEET_URL, "licence": "Released under FOI; not cleared for republishing. Station layout: OGL v3.0 / TfL",
            "tfl": dict(sorted(values.items())), "predicted": predicted, "walks": old.get("allowance_sec", old.get("walks", {})), "walks_date": old.get("date", old.get("walks_date")),
            "unknown_sec": round(quantile([float(v) for k, v in values.items() if len(set(k.split("|"))) == 3], 0.9)),
            "timed": {k: [len(v), round(quantile(v, 0.85))] for k, v in sorted((timings or {}).items()) if len(v) >= RAISE_FROM},
            "model": {"minutes": [round(c, 4) for c in fit], "margin_sec": round(margin * 60), "changes": len(known),
                      "stations": len({s for s, *_ in known}), "held_out_mean_error_min": round(sum(map(abs, left)) / len(left), 2)},
            "rebuilt": rebuilt, "unread": unread, "unknown_stations": unknown}


class ChangeTimes:
    """What the generated file says about one change, strongest evidence first."""

    def __init__(self, data: dict) -> None:
        self.tfl, self.predicted, self.timed = data["tfl"], data["predicted"], data["timed"]
        self.unknown = data["unknown_sec"]  # for a change nothing describes: as long as nine in ten of TfL's values
        self.margin, self.rebuilt = data["model"]["margin_sec"], set(data["rebuilt"])

    def _lookup(self, table: dict, complex_: str, a: str, b: str) -> list:
        """This pair's value, or the one for National Rail: lines TfL took over since the sheet are listed there so."""
        exact = table.get(change_key(complex_, a, b))
        if exact is not None or a == b:
            return [exact]
        return [table.get(change_key(complex_, *("national rail" if t in ("overground", "elizabeth") else t for t in (a, b))))]

    def find(self, complex_: str, a: str, b: str) -> tuple[int, int, str] | None:
        """(typical seconds, margin to add, evidence) or None."""
        found = [(s, 0, "tfl_station_values") for s in self._lookup(self.tfl, complex_, a, b) if s is not None]
        exact = self.tfl.get(change_key(complex_, a, b))
        p = self.predicted.get(change_key(complex_, a, b))
        if p is not None and (exact is None or complex_ in self.rebuilt):
            found.append((p, self.margin, "station_layout_model"))
        best = max(found, key=lambda f: f[0] + f[1], default=None)  # the longest claim is the safe one
        n, sec = self.timed.get(change_key(complex_, a, b), (0, 0))
        if n >= REPLACE_FROM or (n >= RAISE_FROM and (best is None or sec > sum(best[:2]))):
            return sec, 0, "traveller_timed"
        return best


def main(argv: list[str] | None = None) -> None:
    import xlrd

    ap = argparse.ArgumentParser(description="Build the station change times.")
    ap.add_argument("--raw-dir", type=Path, default=Path("data/raw/trial"))
    ap.add_argument("--survey", type=Path, default=Path("data/raw/tfl_interchanges.json"))
    args = ap.parse_args(argv)
    sheet = args.raw_dir / SHEET
    if not sheet.is_file():
        with urllib.request.urlopen(urllib.request.Request(SHEET_URL, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
            sheet.write_bytes(r.read())
    made = args.raw_dir / CHANGES_FILE
    survey = args.survey if args.survey.is_file() else made  # a host without the survey keeps the walks it was given
    page = xlrd.open_workbook(sheet).sheet_by_index(0)
    data = build([[str(c) for c in page.row_values(i)] for i in range(page.nrows)], args.raw_dir / "station.zip", survey, timed())
    made.write_text(json.dumps(data, indent=1), encoding="utf-8")
    print(f"{len(data['tfl'])} changes from TfL's values, {len(data['walks'])} walks from its planner, "
          f"{len(data['predicted'])} predicted (typically {data['model']['held_out_mean_error_min']} min out at a station not seen), "
          f"{len(data['timed'])} timed by travellers. {data['model']}")
    print("Not read:", data["unread"], "Unknown stations:", data["unknown_stations"])


if __name__ == "__main__":
    main()
