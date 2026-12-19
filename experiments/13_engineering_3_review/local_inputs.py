"""Optional read-only probes. Requires the original local inputs and trusted v10 base."""
from collections import Counter, defaultdict
from pathlib import Path
import io
import csv
import pickle
import re
import json
import sys
import zipfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from unison.ingestion.london import CALIBRATED_POLICY, apply_transfer_policy
from unison.ingestion.snapshot import load_or_build_base_graph, snapshot_key
from unison.ingestion.zones import load_zone_table, stations_needing_zones
from unison.ingestion.interchange_survey import norm_line


def check_sources():
    raw = ROOT / "data/raw"
    key = snapshot_key(raw, "2026-12-18", (61200, 86400), None, None)
    assert key == "e004c47f72ad7b9d"
    processed = ROOT / "data/processed"
    assert (processed / f"london-base-2026-12-18-{key}.pkl").is_file()
    old = processed / "london-base-2026-12-18-c0a1efe099e96d6e.pkl"
    if old.exists():
        with old.open("rb") as f:
            v7 = pickle.load(f)
        previous = {k: t.source_feed for k, t in v7.trips.items() if t.mode == "bus"}
        del v7
    g = load_or_build_base_graph(raw, processed_dir=processed)
    if old.exists():
        current = {k for k, t in g.trips.items() if t.mode == "bus"}
        removed = previous.keys() - current
        sources = {previous[k].split(":")[-1] for k in removed}
        print("v7 to v10 bus IDs", len(previous), len(current), len(removed), len(current - previous.keys()),
              len(sources), sorted(sources)[0])
        holiday_only = set()
        with zipfile.ZipFile(raw / "synd.zip") as z:
            for name in z.namelist():
                if not name.startswith("BUSES PART"):
                    continue
                with zipfile.ZipFile(io.BytesIO(z.read(name))) as archive:
                    for file in sources.intersection(archive.namelist()):
                        for block in re.findall(rb"<VehicleJourney>(.*?)</VehicleJourney>", archive.read(file), re.S):
                            if re.search(rb"<ServicedOrganisationDayType>\s*<DaysOfOperation>\s*<Holidays>\s*"
                                         rb"<ServicedOrganisationRef>SOId_XX-school</ServicedOrganisationRef>", block):
                                holiday_only.add(re.search(rb"<VehicleJourneyCode>([^<]+)", block)[1].decode())
        print("removed with raw holiday-only tag", len(removed & holiday_only))
    print("base", g.graph_version, g.manifest_summary, g.ingestion_exceptions)
    print("119", [x for x in g.conflict_log if "21-119-" in x])
    z = load_zone_table(raw / "tfl_zones.json")
    h = {s.stop_id for s in g.stops.values() if not s.hub_id and s.parent_station in g.stops
         and g.stops[s.parent_station].hub_id}
    apply_transfer_policy(g, CALIBRATED_POLICY)
    regen = set(stations_needing_zones(g))
    print("existing zones, refresh targets, intersection", len(z), len(regen), len(regen & z.keys()))
    print("missing parent hubs before, remaining", len(h), sum(not g.stops[s].hub_id for s in h))
    lines = defaultdict(set)
    for trip in g.trips.values():
        for c in trip.calls:
            lines[c.stop_id].add(norm_line(trip.line_name))
    edges = [e for es in g.transfers_from.values() for e in es if e.provenance == "tfl_planner_model"]
    print("effective planner edges", len(edges), Counter(e.notes.split()[1] for e in edges))
    print("distinct rules", Counter(n.split()[1] for n in {e.notes for e in edges}))
    ambiguous = [e for e in edges if len(lines[e.from_stop_id]) > 1 or len(lines[e.to_stop_id]) > 1]
    print("multiple lines", len(ambiguous))
    groups = ROOT / "experiments/12_group_benchmark/results/groups_calibrated.json"
    data = json.loads(groups.read_text(encoding="utf8"))
    assert data["graph_version"] == g.graph_version
    for row in data["rows"]:
        for category, winner in row["categories"].items():
            for person, rides in winner["signature"].items():
                modes = {g.trips[r.rsplit(":", 1)[0]].mode for r in rides}
                stats = winner["people"][person]
                if "national-rail" in modes and stats["fare_pence"] is not None:
                    print("priced NR", row["id"], category, person, sorted(modes), stats)
    for e in ambiguous[:2]:
        print(e.notes, e.from_stop_id, e.to_stop_id, sorted(lines[e.from_stop_id]), sorted(lines[e.to_stop_id]))
    print("zero durations", Counter(t.mode for t in g.trips.values()
          for a, b in zip(t.calls, t.calls[1:]) if a.departure_sec == b.arrival_sec))
    with zipfile.ZipFile(raw / "gb.zip") as rail:
        rules = {(r["from_trip_id"], r["to_trip_id"]): (r["from_stop_id"], r["to_stop_id"])
                 for r in csv.DictReader(io.TextIOWrapper(rail.open("transfers.txt"))) if r["transfer_type"] == "4"}
        named = Counter()
        for links in g.in_seat_links.values():
            for link in links:
                pair = link.from_trip_id, link.to_trip_id
                actual = tuple(next(c.stop_id for c in g.trips[t].calls if c.seq == seq)
                               for t, seq in zip(pair, (link.from_seq, link.to_seq)))
                named[actual == rules[pair]] += 1
                if actual != rules[pair]:
                    print("link", pair, rules[pair], actual)
        print("exact stop match by linked trip pair", named)
    for t in g.trips.values():
        if t.line_name == "H12":
            for c in t.calls:
                if c.stop_id == "490012953W1" and 77400 <= c.departure_sec < 79200:
                    print(t.trip_id, c, t.calls[0], t.calls[-1])
    with zipfile.ZipFile(raw / "synd.zip") as archive:
        inner = archive.read("BUSES PART FOUR 14122026.zip")
    with zipfile.ZipFile(io.BytesIO(inner)) as buses:
        root = ET.fromstring(buses.read("tfl_61-H12-_-y05-60557.xml"))
    for el in root.iter():
        el.tag = el.tag.split("}")[-1]
    print("H12 December holidays", [(r.findtext("StartDate"), r.findtext("EndDate"))
          for r in root.findall(".//ServicedOrganisation/Holidays/DateRange")
          if r.findtext("StartDate").startswith("2026-12")])
    tid = "VJ_61-H12-_-y05-60557-130-MFSc"
    vj = next(v for v in root.findall(".//VehicleJourney") if v.findtext("VehicleJourneyCode") == tid)
    assert vj.findtext("DepartureTime") == "21:17:00" and not vj.findall("VehicleJourneyTimingLink")
    jp = root.find(f".//JourneyPattern[@id='{vj.findtext('JourneyPatternRef')}']")
    section = root.find(f".//JourneyPatternSection[@id='{jp.findtext('JourneyPatternSectionRefs')}']")
    assert not section.findall(".//WaitTime")
    t = 21*3600 + 17*60
    calls = g.trips[tid].calls
    for link, call in zip(section.findall("JourneyPatternTimingLink"), calls[1:], strict=True):
        m, s = re.fullmatch(r"PT(?:(\d+)M)?(?:(\d+)S)?", link.findtext("RunTime")).groups()
        t += int(m or 0)*60 + int(s or 0)
        assert (call.stop_id, call.arrival_sec, call.departure_sec) == (link.findtext("To/StopPointRef"), t, t)
    print("H12 checked links", len(calls)-1)
    print("H12 Friday restrictions, in graph", Counter(
        (k, v.findtext("VehicleJourneyCode") in g.trips)
        for v in root.findall(".//VehicleJourney") for k in ("DaysOfOperation", "DaysOfNonOperation")
        if v.find(f"OperatingProfile/ServicedOrganisationDayType/{k}/Holidays") is not None
        and v.find(".//MondayToFriday") is not None))
    for p in sorted((ROOT / "data/cache/e3_fareto").glob("940GZZLUCND_940GZZLUMYB.json")):
        row = json.loads(p.read_text(encoding="utf8"))[0]["rows"][0]
        print("I059", [(t["ticketTime"]["type"], t["ticketTime"]["description"], t["cost"])
                       for t in row["ticketsAvailable"] if t["ticketType"]["type"] == "Pay as you go"])


if __name__ == "__main__":
    check_sources()
