"""Fare zones for stations the TfL station export does not cover (Engineering 3, roadmap 3C).

TfL's detailed station export lists zones only for its own 510 stations, so National Rail
stations inside London (Peckham Rye, Deptford, ...) had none and every fare touching them was
unknown. TfL's StopPoint API publishes a "Zone" property for those stations too.

`python -m unison.ingestion.zones` writes the table to `data/raw/tfl_zones.json`. It is then an
input like any other: recorded in the manifest, hashed into the graph version, and applied by
the build only to stops that have no zone. A station outside the zones keeps none.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.request

from unison.models import TimetableGraph

ZONES_FILE = "tfl_zones.json"
SOURCE_URL = "https://api.tfl.gov.uk/StopPoint/{ids}"
USER_AGENT = "UnisonTransitResearch/0.4 (+https://github.com/jarems421/unison)"


def parse_zone(value: str | None) -> tuple[int, ...]:
    """'2' -> (2,); '2/3' or '2+3' -> (2, 3); anything without a zone number -> ()."""
    return tuple(sorted({int(z) for z in re.findall(r"\d+", value or "") if 1 <= int(z) <= 9}))


def load_zone_table(path: Path) -> dict[str, tuple[int, ...]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: tuple(v) for k, v in data["zones"].items() if v}


def apply_zones(graph: TimetableGraph, table: dict[str, tuple[int, ...]]) -> int:
    """Fill fare zones on stops that have none, from their own code or their station's."""
    filled = 0
    for sid, st in list(graph.stops.items()):
        if st.fare_zones:
            continue
        zones = table.get(sid) or table.get(st.parent_station or "")
        if zones:
            graph.stops[sid] = replace(st, fare_zones=zones)
            filled += 1
    return filled


def stations_needing_zones(graph: TimetableGraph) -> list[str]:
    """Codes of rail, Underground, DLR and tram stations with boardable stops but no zone."""
    codes = set()
    for trip in graph.trips.values():
        if trip.mode == "bus":
            continue
        for c in trip.calls:
            st = graph.stops.get(c.stop_id)
            if st is None or st.fare_zones:
                continue
            parent = graph.stops.get(st.parent_station or "")
            if parent is not None and parent.fare_zones:
                continue
            codes.add(st.parent_station or st.stop_id)
    return sorted(codes)


def fetch(codes: list[str], out_path: Path, batch: int = 20) -> dict[str, list[int]]:
    """Query StopPoint for `codes` (20 per request, at most 40 requests a minute)."""
    zones: dict[str, list[int]] = {}
    for i in range(0, len(codes), batch):
        ids = codes[i:i + batch]
        url = SOURCE_URL.format(ids=",".join(ids))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
                payload = json.loads(r.read())
        except urllib.error.HTTPError as e:
            print(f"  batch {i // batch}: HTTP {e.code}; recorded as unknown", flush=True)
            payload = []
        if isinstance(payload, dict):
            payload = [payload]
        found = {}
        for sp in payload:
            zone = next((p.get("value") for p in sp.get("additionalProperties", []) if p.get("key") == "Zone"), None)
            found[sp.get("naptanId") or sp.get("id")] = list(parse_zone(zone))
        for code in ids:
            zones[code] = found.get(code, [])
        time.sleep(1.5)
    out_path.write_text(json.dumps({
        "source": SOURCE_URL, "licence": "OGL-v3.0 / TfL Open Data",
        "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "zones": dict(sorted(zones.items()))}, indent=1), encoding="utf-8")
    return zones


def main() -> None:
    from unison.ingestion.london import TransferPolicy
    from unison.ingestion.snapshot import load_london_graph

    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/raw")
    graph = load_london_graph(TransferPolicy(), raw_dir=raw)
    codes = stations_needing_zones(graph)
    print(f"{len(codes)} stations without zones; querying TfL StopPoint", flush=True)
    zones = fetch(codes, raw / ZONES_FILE)
    print(f"{sum(bool(v) for v in zones.values())} of {len(zones)} have a zone. Wrote {raw / ZONES_FILE}")


if __name__ == "__main__":
    main()
