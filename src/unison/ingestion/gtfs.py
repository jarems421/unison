"""Canonical GTFS Schedule importer and round-trip exporter (docs/research/03-london-data.md)."""

from __future__ import annotations

import csv
from datetime import date
import io
from pathlib import Path
import zipfile

from unison.ingestion.naptan import (
    LONDON_RAIL_CRS_ZONES,
    PINK_VALIDATOR_STATIONS,
    normalize_station_name,
)
from unison.models import (
    InSeatLink,
    Stop,
    StopCall,
    TimetableGraph,
    TransferEdge,
    Trip,
    format_hhmmss,
    parse_hhmmss,
)

OVERGROUND_ROUTE_NAMES = {
    "LIB": "Liberty",
    "LIO": "Lioness",
    "MIL": "Mildmay",
    "SUF": "Suffragette",
    "WEA": "Weaver",
    "WIN": "Windrush",
    "LO": "London Overground",
}

GTFS_MODE_TO_TYPE = {
    "tram": "0",
    "underground": "1",
    "dlr": "1",
    "national-rail": "2",
    "overground": "2",
    "elizabeth-line": "2",
    "rail": "2",
    "bus": "3",
}


def _csv_rows(zf: zipfile.ZipFile, member: str) -> list[dict[str, str]]:
    if member not in zf.namelist():
        return []
    with zf.open(member) as fh:
        return list(csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig", newline="")))


def active_gtfs_service_ids(zf: zipfile.ZipFile, service_date: str) -> set[str]:
    """Compute active GTFS `service_id` set on `YYYY-MM-DD` including `calendar_dates.txt`."""
    compact = service_date.replace("-", "")
    weekday_name = date.fromisoformat(service_date).strftime("%A").lower()
    active: set[str] = set()
    for row in _csv_rows(zf, "calendar.txt"):
        if (
            row.get(weekday_name) == "1"
            and row.get("start_date", "") <= compact <= row.get("end_date", "")
        ):
            active.add(row["service_id"])
    for row in _csv_rows(zf, "calendar_dates.txt"):
        if row.get("date") == compact:
            if row.get("exception_type") == "1":
                active.add(row["service_id"])
            elif row.get("exception_type") == "2":
                active.discard(row["service_id"])
    return active


def load_gtfs_into_graph(
    gtfs_zip_path: Path,
    service_date: str,
    graph: TimetableGraph,
    source_tag: str = "gtfs",
    allowed_route_types: set[str] | None = None,
    bbox: tuple[float, float, float, float] | None = None,
    time_window_sec: tuple[int, int] | None = None,
    reject_fixed_tube_links: bool = True,
    tfl_stations: dict[str, dict] | None = None,
    atco_to_station: dict[str, str] | None = None,
) -> dict[str, int]:
    """Load dated trips, stops, footpaths, and `transfer_type=4` continuations from GTFS."""
    tfl_stations = tfl_stations or {}
    atco_to_station = atco_to_station or {}

    with zipfile.ZipFile(gtfs_zip_path) as zf:
        active_services = active_gtfs_service_ids(zf, service_date)
        agencies = {
            r["agency_id"]: r.get("agency_name", r["agency_id"])
            for r in _csv_rows(zf, "agency.txt")
        }

        routes_meta: dict[str, tuple[str, str, str]] = {}
        for r in _csv_rows(zf, "routes.txt"):
            rtype = r.get("route_type", "2").strip()
            if allowed_route_types is not None and rtype not in allowed_route_types:
                continue
            rid = r["route_id"].strip()
            short = r.get("route_short_name", "").strip()
            long_name = r.get("route_long_name", "").strip()
            agency_name = agencies.get(r.get("agency_id", ""), "Rail")

            if rid in OVERGROUND_ROUTE_NAMES:
                mode = "overground"
                lname = OVERGROUND_ROUTE_NAMES[rid]
            elif rid == "XR" or "elizabeth" in long_name.lower():
                mode = "elizabeth-line"
                lname = "Elizabeth line"
            elif rtype == "1":
                mode = "underground"
                lname = short or long_name or rid
            elif rtype == "3":
                mode = "bus"
                lname = short or long_name or rid
            elif rtype == "0":
                mode = "tram"
                lname = short or long_name or rid
            else:
                mode = "national-rail"
                lname = long_name or short or agency_name or rid

            routes_meta[rid] = (mode, lname, agency_name)

        # Stops dictionary (optionally filtered by bounding box with parent preservation)
        raw_stops: dict[str, dict[str, str]] = {}
        in_bbox_ids: set[str] = set()
        for s in _csv_rows(zf, "stops.txt"):
            sid = s["stop_id"].strip()
            raw_stops[sid] = s
            if bbox is None:
                in_bbox_ids.add(sid)
            elif s.get("stop_lat") and s.get("stop_lon"):
                lat = float(s["stop_lat"])
                lon = float(s["stop_lon"])
                min_lat, max_lat, min_lon, max_lon = bbox
                if min_lat <= lat <= max_lat and min_lon <= lon <= max_lon:
                    in_bbox_ids.add(sid)
                    if s.get("parent_station"):
                        in_bbox_ids.add(s["parent_station"].strip())

        candidate_trips: dict[str, dict[str, str]] = {}
        for t in _csv_rows(zf, "trips.txt"):
            if (
                t.get("service_id") in active_services
                and t.get("route_id", "").strip() in routes_meta
            ):
                candidate_trips[t["trip_id"].strip()] = t

        calls_by_trip: dict[str, list[StopCall]] = {}
        with zf.open("stop_times.txt") as fh:
            reader = csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig", newline=""))
            for row in reader:
                tid = row["trip_id"].strip()
                if tid not in candidate_trips:
                    continue
                sid = row["stop_id"].strip()
                if bbox is not None and sid not in in_bbox_ids:
                    continue
                arr_s = row.get("arrival_time", "").strip()
                dep_s = row.get("departure_time", "").strip()
                if not arr_s or not dep_s:
                    continue
                arr = parse_hhmmss(arr_s)
                dep = parse_hhmmss(dep_s)
                pu = row.get("pickup_type", "").strip() in ("", "0")
                do = row.get("drop_off_type", "").strip() in ("", "0")
                calls_by_trip.setdefault(tid, []).append(
                    StopCall(
                        seq=int(row["stop_sequence"]),
                        stop_id=sid,
                        arrival_sec=arr,
                        departure_sec=dep,
                        pickup_allowed=pu,
                        dropoff_allowed=do,
                    )
                )

        used_stops: set[str] = set()
        added_trips = 0
        for tid, calls in calls_by_trip.items():
            calls.sort(key=lambda c: c.seq)
            if len(calls) < 2:
                continue
            # Validate non-decreasing travel timestamps
            monotonic = all(
                calls[idx].arrival_sec >= calls[idx - 1].departure_sec
                for idx in range(1, len(calls))
            )
            if not monotonic:
                continue
            if time_window_sec is not None:
                w_lo, w_hi = time_window_sec
                if calls[-1].arrival_sec < w_lo or calls[0].departure_sec > w_hi:
                    continue

            tmeta = candidate_trips[tid]
            rid = tmeta["route_id"].strip()
            mode, lname, operator = routes_meta[rid]
            graph.add_trip(
                Trip(
                    trip_id=tid,
                    service_date=service_date,
                    route_id=rid,
                    line_name=lname,
                    mode=mode,
                    operator=operator,
                    calls=tuple(calls),
                    source_feed=source_tag,
                    headsign=tmeta.get("trip_headsign", "").strip(),
                )
            )
            added_trips += 1
            for c in calls:
                used_stops.add(c.stop_id)
                p = raw_stops.get(c.stop_id, {}).get("parent_station", "").strip()
                if p:
                    used_stops.add(p)

        # If bbox is None (e.g. small fixture feed), include all declared stops
        if bbox is None:
            used_stops |= set(raw_stops.keys())

        norm_name_to_tfl = {
            meta["norm_name"]: (uid, meta)
            for uid, meta in tfl_stations.items()
            if meta.get("norm_name")
        }

        for sid in used_stops:
            if sid in graph.stops or sid not in raw_stops:
                continue
            s = raw_stops[sid]
            parent = s.get("parent_station", "").strip() or None
            crs = s.get("stop_code", "").strip() or None
            if not crs and parent and parent in raw_stops:
                crs = raw_stops[parent].get("stop_code", "").strip() or None
            suid = atco_to_station.get(sid) or atco_to_station.get(parent or "") or (
                parent if parent and parent in tfl_stations else None
            )
            smeta = tfl_stations.get(suid or "", {})
            if not smeta:
                norm_nm = normalize_station_name(s.get("stop_name", ""))
                if norm_nm in norm_name_to_tfl:
                    suid, smeta = norm_name_to_tfl[norm_nm]
            hub_id = smeta.get("hub_id") or (
                suid if suid and suid.startswith("HUB") else None
            )
            zones = smeta.get("zones", ())
            if not zones and crs and crs in LONDON_RAIL_CRS_ZONES:
                zones = LONDON_RAIL_CRS_ZONES[crs]
            if not zones and s.get("zone_id", "").strip().isdigit():
                zones = (int(s["zone_id"].strip()),)
            has_pink = any(
                k in PINK_VALIDATOR_STATIONS
                for k in (sid, parent or "", suid or "", hub_id or "")
            )
            graph.add_stop(
                Stop(
                    stop_id=sid,
                    name=s.get("stop_name", sid).strip(),
                    lat=float(s["stop_lat"]) if s.get("stop_lat") else None,
                    lon=float(s["stop_lon"]) if s.get("stop_lon") else None,
                    mode_hint="hub" if s.get("location_type") == "1" else "rail",
                    parent_station=parent,
                    hub_id=hub_id,
                    crs_code=crs,
                    fare_zones=zones,
                    has_pink_validator=has_pink,
                    source=source_tag,
                )
            )

        # Transfers & in-seat links. Every row is dispatched by type; a row that cannot be
        # applied is counted in graph.ingestion_exceptions and never becomes a default edge.
        children_of: dict[str, list[str]] = {}
        for sid, st in graph.stops.items():
            if st.parent_station and st.parent_station != sid:
                children_of.setdefault(st.parent_station, []).append(sid)
        rows = _csv_rows(zf, "transfers.txt")
        added_xfers = 0
        rejected_fixed_links = 0
        added_in_seat = 0
        weekday_col = date.fromisoformat(service_date).strftime("%A").lower()

        def expand(stop: str) -> list[str]:
            return [stop] + children_of.get(stop, [])

        def active_today(row: dict[str, str]) -> bool:
            s_date, e_date = row.get("start_date", "").strip(), row.get("end_date", "").strip()
            if (s_date and compact_date < s_date.replace("-", "")) or (e_date and compact_date > e_date.replace("-", "")):
                return False
            return row.get(weekday_col, "").strip() != "0"

        compact_date = service_date.replace("-", "")

        # 1. Prohibitions first, so nothing later (feed rows or synthesised walks) can override them
        for row in rows:
            if row.get("transfer_type", "").strip() != "3":
                continue
            if row.get("from_trip_id", "").strip() or row.get("to_trip_id", "").strip():
                graph.note_exception("gtfs_trip_specific_prohibition_unsupported")
                continue
            u, v = row.get("from_stop_id", "").strip(), row.get("to_stop_id", "").strip()
            for us in expand(u):
                for vs in expand(v):
                    graph.prohibited_transfers.add((us, vs))

        for row in rows:
            ttype = row.get("transfer_type", "0").strip()
            u = row.get("from_stop_id", "").strip()
            v = row.get("to_stop_id", "").strip()
            from_tid = row.get("from_trip_id", "").strip()
            to_tid = row.get("to_trip_id", "").strip()

            if ttype == "3":
                continue
            if ttype == "4":
                reason = _apply_in_seat_link(graph, row, raw_stops)
                if reason is None:
                    added_in_seat += 1
                else:
                    graph.note_exception(reason)
                continue
            if ttype in ("0", "1", ""):
                graph.note_exception(f"gtfs_transfer_type_{ttype or 'blank'}_not_modelled")
                continue
            if ttype != "2":
                graph.note_exception(f"gtfs_transfer_type_{ttype}_unknown")
                continue
            if from_tid or to_tid:
                graph.note_exception("gtfs_trip_specific_minimum_unsupported")
                continue
            if u not in graph.stops or v not in graph.stops:
                graph.note_exception("gtfs_transfer_stop_outside_graph")
                continue

            # ATOC fixed links that stand for a Tube/bus/ferry journey are not walks
            xfer_mode = row.get("mode", "").strip().upper()
            if reject_fixed_tube_links and any(
                tok in xfer_mode for tok in ("TUBE", "METRO", "BUS", "COACH", "FERRY")
            ):
                rejected_fixed_links += 1
                continue
            if not active_today(row):
                graph.note_exception("gtfs_transfer_not_valid_on_date")
                continue
            if not _window_covers(row, time_window_sec):
                graph.note_exception("gtfs_transfer_time_window_partial")
                continue
            raw_min = row.get("min_transfer_time", "").strip()
            if not raw_min.isdigit():
                graph.note_exception("gtfs_minimum_missing")
                continue
            min_sec = int(raw_min)

            # A row between two different stations is an industry "fixed link": its time is
            # the walk between stations, not platform to platform (Waterloo -> Waterloo East
            # is listed as 60 s). Only same-station rows are minimum connection times.
            inter_station = u != v
            for us in expand(u):
                for vs in expand(v):
                    graph.add_transfer(
                        TransferEdge(
                            from_stop_id=us,
                            to_stop_id=vs,
                            min_seconds=min_sec,
                            walk_seconds=min_sec,
                            provenance="feed_transfer_rule",
                            certainty="uncertain" if inter_station else "published",
                            notes=(
                                f"{source_tag}:transfers.txt fixed link ({xfer_mode or 'unspecified'}), "
                                "station access not included"
                                if inter_station
                                else f"{source_tag}:transfers.txt station minimum connection time"
                            ),
                        )
                    )
                    added_xfers += 1

    return {
        "gtfs_trips": added_trips,
        "gtfs_transfers": added_xfers,
        "gtfs_in_seat_continuations": added_in_seat,
        "rejected_fixed_tube_links": rejected_fixed_links,
    }


def _window_covers(row: dict[str, str], window: tuple[int, int] | None) -> bool:
    """A time-limited transfer row is kept only if it is valid across the whole snapshot window.

    Transfers are not time-dependent in the routing model, so a partial window cannot be
    represented; dropping the row is conservative (it never invents a connection). The
    common 23:59 end is treated as running to the end of the service day.
    """
    st, et = row.get("start_time", "").strip(), row.get("end_time", "").strip()
    if not st and not et:
        return True
    if window is None:
        return False
    lo, hi = window
    start = parse_hhmmss(st) if st else 0
    end = parse_hhmmss(et) if et else 24 * 3600
    if end >= 23 * 3600 + 59 * 60:
        end = max(end, 48 * 3600)
    return start <= lo and end >= hi


def _apply_in_seat_link(
    graph: TimetableGraph, row: dict[str, str], raw_stops: dict[str, dict[str, str]]
) -> str | None:
    """Resolve a `transfer_type=4` row to named calls on both trips; return a reason if not.

    The link station is the row's stop (or its parent); both stops must name the same station.
    The from-call is the last call of the
    first trip at that station; the to-call is the first call of the second trip there that
    departs no earlier than that arrival. Boundary continuations, divisions (first trip carries
    on) and joins (second trip already running) are supported. Anything else is quarantined.
    """
    from_tid = row.get("from_trip_id", "").strip()
    to_tid = row.get("to_trip_id", "").strip()
    a, b = graph.trips.get(from_tid), graph.trips.get(to_tid)
    if a is None or b is None:
        return "in_seat_link_trip_not_in_graph"

    def station(stop_id: str) -> str:
        parent = raw_stops.get(stop_id, {}).get("parent_station", "").strip()
        return parent or stop_id

    # One link station: staying seated cannot move a rider between stations, so a row whose
    # two stops belong to different stations is incoherent and quarantined.
    named = {station(x) for x in (row.get("from_stop_id", "").strip(), row.get("to_stop_id", "").strip()) if x}
    if len(named) > 1:
        return "in_seat_link_stations_differ"
    link_stations = named or {station(a.calls[-1].stop_id)}
    from_idx = [i for i, c in enumerate(a.calls) if station(c.stop_id) in link_stations]
    if not from_idx:
        return "in_seat_link_call_missing_from_trip"
    j = from_idx[-1]
    arrive = a.calls[j].arrival_sec
    to_idx = [k for k, c in enumerate(b.calls) if station(c.stop_id) in link_stations and c.departure_sec >= arrive]
    if not to_idx:
        if any(station(c.stop_id) in link_stations for c in b.calls):
            return "in_seat_link_not_chronological"
        return "in_seat_link_call_missing_to_trip"
    k = to_idx[0]
    if k == len(b.calls) - 1:
        return "in_seat_link_nothing_after_link"
    a_last, b_first = j == len(a.calls) - 1, k == 0
    if a_last and b_first:
        kind = "continuation"
    elif b_first:
        kind = "division"
    elif a_last:
        kind = "join"
    else:
        return "in_seat_link_mid_to_mid_unsupported"
    graph.add_in_seat_link(InSeatLink(from_tid, a.calls[j].seq, to_tid, b.calls[k].seq, kind))
    return None


def export_graph_to_gtfs(graph: TimetableGraph, output_zip_path: Path) -> None:
    """Export a `TimetableGraph` to a standard GTFS `.zip` archive.

    Used both for round-trip lossless checks (03-london-data.md §3.4) and for
    running external C++/Java engines (MOTIS, OpenTripPlanner) on the exact
    same fused London multimodal network.
    """
    output_zip_path.parent.mkdir(parents=True, exist_ok=True)
    compact_date = graph.service_date.replace("-", "")

    def write_csv(headers: list[str], rows: list[list[str]]) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(headers)
        writer.writerows(rows)
        return buf.getvalue()

    agency_txt = write_csv(
        ["agency_id", "agency_name", "agency_url", "agency_timezone"],
        [["UNISON", "Unison Fused Transit", "https://github.com/jarems421/unison", "Europe/London"]],
    )

    stops_rows = []
    for sid, st in sorted(graph.stops.items()):
        lat = f"{st.lat:.6f}" if st.lat is not None else "51.507400"
        lon = f"{st.lon:.6f}" if st.lon is not None else "-0.127800"
        loc_type = "1" if st.mode_hint == "hub" else "0"
        parent = st.parent_station if (st.parent_station in graph.stops and loc_type == "0" and st.parent_station != sid) else ""
        zone = str(st.fare_zones[0]) if st.fare_zones else ""
        stops_rows.append([sid, st.crs_code or "", st.name, lat, lon, loc_type, parent, zone])
    stops_txt = write_csv(
        ["stop_id", "stop_code", "stop_name", "stop_lat", "stop_lon", "location_type", "parent_station", "zone_id"],
        stops_rows,
    )

    calendar_txt = write_csv(
        ["service_id", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "start_date", "end_date"],
        [["SVC_ACTIVE", "1", "1", "1", "1", "1", "1", "1", compact_date, compact_date]],
    )

    seen_routes: dict[str, tuple[str, str]] = {}
    trips_rows = []
    stop_times_rows = []
    for tid, tr in sorted(graph.trips.items()):
        seen_routes.setdefault(tr.route_id, (tr.line_name, GTFS_MODE_TO_TYPE.get(tr.mode, "2")))
        trips_rows.append([tr.route_id, "SVC_ACTIVE", tid, tr.headsign])
        for c in tr.calls:
            pu = "0" if c.pickup_allowed else "1"
            do = "0" if c.dropoff_allowed else "1"
            stop_times_rows.append(
                [tid, format_hhmmss(c.arrival_sec), format_hhmmss(c.departure_sec), c.stop_id, str(c.seq), pu, do]
            )

    routes_rows = [
        [rid, "UNISON", lname, lname, rtype]
        for rid, (lname, rtype) in sorted(seen_routes.items())
    ]
    routes_txt = write_csv(
        ["route_id", "agency_id", "route_short_name", "route_long_name", "route_type"],
        routes_rows,
    )
    trips_txt = write_csv(
        ["route_id", "service_id", "trip_id", "trip_headsign"],
        trips_rows,
    )
    stop_times_txt = write_csv(
        ["trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence", "pickup_type", "drop_off_type"],
        stop_times_rows,
    )

    xfer_rows = []
    for u, edges in sorted(graph.transfers_from.items()):
        for e in sorted(edges, key=lambda x: x.to_stop_id):
            xfer_rows.append([e.from_stop_id, e.to_stop_id, "", "", "2", str(e.min_seconds)])
    for (from_tid, from_seq), links in sorted(graph.in_seat_links.items()):
        for link in links:
            u = next(c.stop_id for c in graph.trips[from_tid].calls if c.seq == from_seq)
            v = next(c.stop_id for c in graph.trips[link.to_trip_id].calls if c.seq == link.to_seq)
            xfer_rows.append([u, v, from_tid, link.to_trip_id, "4", ""])
    transfers_txt = write_csv(
        ["from_stop_id", "to_stop_id", "from_trip_id", "to_trip_id", "transfer_type", "min_transfer_time"],
        xfer_rows,
    )

    with zipfile.ZipFile(output_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("agency.txt", agency_txt)
        zf.writestr("stops.txt", stops_txt)
        zf.writestr("calendar.txt", calendar_txt)
        zf.writestr("routes.txt", routes_txt)
        zf.writestr("trips.txt", trips_txt)
        zf.writestr("stop_times.txt", stop_times_txt)
        zf.writestr("transfers.txt", transfers_txt)
