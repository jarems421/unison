"""Transport for London / UK TransXChange (TXC) XML timetable parser."""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date
import io
import os
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

from unison.ingestion.naptan import build_stop_from_naptan
from unison.models import Stop, StopCall, TimetableGraph, Trip, parse_hhmmss

ISO_DUR_RE = re.compile(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?")

DAY_TAG_MATCHERS: dict[str, set[int]] = {
    "Monday": {0},
    "Tuesday": {1},
    "Wednesday": {2},
    "Thursday": {3},
    "Friday": {4},
    "Saturday": {5},
    "Sunday": {6},
    "MondayToFriday": {0, 1, 2, 3, 4},
    "MondayToSaturday": {0, 1, 2, 3, 4, 5},
    "MondayToSunday": {0, 1, 2, 3, 4, 5, 6},
    "Weekend": {5, 6},
}

# Standard UK bank holidays around Dec 2026 / Jan 2027 for BankHolidayOperation guards
UK_BANK_HOLIDAYS = {
    "2026-12-25",
    "2026-12-28",
    "2027-01-01",
}


def parse_iso_duration_sec(raw: str | None) -> int:
    if not raw:
        return 0
    m = ISO_DUR_RE.fullmatch(raw.strip())
    if not m:
        return 0
    hours = int(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    secs = float(m.group(3) or 0)
    return int(round(hours * 3600 + mins * 60 + secs))


def _serviced_organisations(root: ET.Element, ns: dict[str, str]) -> dict[str, dict[str, list[tuple[str, str]]]]:
    """Organisation code -> {"WorkingDays": [(start, end)], "Holidays": [(start, end)]}.

    TfL uses one organisation, the school calendar, to mark journeys that run only in term
    time or only in school holidays (ServicedOrganisationDayType)."""
    out: dict[str, dict[str, list[tuple[str, str]]]] = {}
    for org in root.findall("t:ServicedOrganisations/t:ServicedOrganisation", ns):
        code = org.findtext("t:OrganisationCode", default="", namespaces=ns).strip()
        if not code:
            continue
        periods: dict[str, list[tuple[str, str]]] = {}
        for period in ("WorkingDays", "Holidays"):
            for dr in org.findall(f"t:{period}/t:DateRange", ns):
                start = dr.findtext("t:StartDate", default="", namespaces=ns).strip()
                end = dr.findtext("t:EndDate", default="", namespaces=ns).strip() or start
                if start:
                    periods.setdefault(period, []).append((start, end))
        out[code] = periods
    return out


def _in_serviced_period(
    serviced: dict[str, dict[str, list[tuple[str, str]]]], ref: str, period: str, target_iso: str
) -> bool | None:
    """Whether the date falls in the organisation's working days or holidays; None if unknown.

    An organisation that lists only holidays is working on every other day (and vice versa)."""
    org = serviced.get(ref)
    if org is None:
        return None
    other = "Holidays" if period == "WorkingDays" else "WorkingDays"
    if period in org:
        return any(s <= target_iso <= e for s, e in org[period])
    if other in org:
        return not any(s <= target_iso <= e for s, e in org[other])
    return None


def _profile_operates_on(
    op_el: ET.Element | None,
    fallback_el: ET.Element | None,
    target_iso: str,
    ns: dict[str, str],
    serviced: dict[str, dict[str, list[tuple[str, str]]]] | None = None,
    counts: Counter | None = None,
) -> bool:
    prof = op_el if op_el is not None else fallback_el
    if prof is None:
        return True

    # 1. Explicit SpecialDaysOperation overrides
    for non_op in prof.findall(
        "t:SpecialDaysOperation/t:DaysOfNonOperation/t:DateRange", ns
    ):
        s = non_op.findtext("t:StartDate", default="", namespaces=ns).strip()
        e = non_op.findtext("t:EndDate", default="", namespaces=ns).strip()
        if s <= target_iso <= (e or s):
            return False

    for yes_op in prof.findall(
        "t:SpecialDaysOperation/t:DaysOfOperation/t:DateRange", ns
    ):
        s = yes_op.findtext("t:StartDate", default="", namespaces=ns).strip()
        e = yes_op.findtext("t:EndDate", default="", namespaces=ns).strip()
        if s <= target_iso <= (e or s):
            return True

    # 2. Bank holiday non-operation check
    if target_iso in UK_BANK_HOLIDAYS:
        bh_non = prof.find("t:BankHolidayOperation/t:DaysOfNonOperation", ns)
        if bh_non is not None and len(list(bh_non)) > 0:
            return False

    # 2b. School term: run only on (DaysOfOperation) or never on (DaysOfNonOperation) the
    #     referenced organisation's working days or holidays.
    so = prof.find("t:ServicedOrganisationDayType", ns)
    if so is not None:
        for kind, only in (("DaysOfOperation", True), ("DaysOfNonOperation", False)):
            for period in ("WorkingDays", "Holidays"):
                refs = [r.text.strip() for r in so.findall(f"t:{kind}/t:{period}/t:ServicedOrganisationRef", ns)
                        if r.text and r.text.strip()]
                if not refs:
                    continue
                inside = [_in_serviced_period(serviced or {}, ref, period, target_iso) for ref in refs]
                if any(x is None for x in inside):
                    # Applicability unknown: quarantine rather than run it on every matching
                    # weekday (Engineering 4, review R4). Counted as an ingestion exception.
                    if counts is not None:
                        counts["txc_serviced_organisation_unknown"] += 1
                    return False
                known = inside
                if (only and not any(known)) or (not only and any(known)):
                    if counts is not None:
                        counts["journeys_excluded_by_school_term"] += 1
                    return False

    # 3. RegularDayType days of week
    wkday = date.fromisoformat(target_iso).weekday()
    days_el = prof.find("t:RegularDayType/t:DaysOfWeek", ns)
    if days_el is None:
        if prof.find("t:RegularDayType/t:HolidaysOnly", ns) is not None:
            return target_iso in UK_BANK_HOLIDAYS
        return True

    allowed_weekdays: set[int] = set()
    for child in list(days_el):
        tag = child.tag.split("}")[-1]
        if tag in DAY_TAG_MATCHERS:
            allowed_weekdays |= DAY_TAG_MATCHERS[tag]
        elif tag == "NotSaturday":
            allowed_weekdays |= {0, 1, 2, 3, 4, 6}
    return wkday in allowed_weekdays if allowed_weekdays else False


def _activity_allows_pickup(activity: str) -> bool:
    if not activity:
        return True
    return activity in ("pickUp", "pickUpAndSetDown")


def _activity_allows_dropoff(activity: str) -> bool:
    if not activity:
        return True
    return activity in ("setDown", "pickUpAndSetDown")


@dataclass(frozen=True)
class TxcDocument:
    """Active dated trips parsed from one TransXChange file, before graph insertion."""

    source_label: str
    family: str  # line family shared by superseding versions, e.g. "1-CIR-_"
    mode: str
    period_start: str
    period_end: str
    trips: tuple[Trip, ...]
    stop_names: dict[str, str]
    counts: tuple[tuple[str, int], ...] = ()  # e.g. journeys excluded by school term, unknown references

    @property
    def period_days(self) -> int:
        start = date.fromisoformat(self.period_start) if self.period_start else date.min
        end = date.fromisoformat(self.period_end) if self.period_end else date.max
        return (end - start).days


def txc_family(source_label: str) -> str:
    """Line family from a TfL file name: `tfl_1-CIR-_-y05-400210.xml` -> `1-CIR-_`."""
    stem = Path(source_label).name
    stem = stem[4:] if stem.startswith("tfl_") else stem
    return stem.split("-y05-")[0]


def parse_txc_document(
    xml_bytes: bytes,
    source_label: str,
    service_date: str,
    time_window_sec: tuple[int, int] | None = None,
) -> TxcDocument | None:
    """Parse one TransXChange XML document into the trips active on `service_date`."""
    root = ET.fromstring(xml_bytes)
    ns_uri = root.tag.split("}")[0].strip("{")
    ns = {"t": ns_uri}

    svc = root.find("t:Services/t:Service", ns)
    if svc is None:
        return None

    start_date = svc.findtext("t:OperatingPeriod/t:StartDate", default="", namespaces=ns).strip()
    end_date = svc.findtext("t:OperatingPeriod/t:EndDate", default="", namespaces=ns).strip()
    if start_date and service_date < start_date:
        return None
    if end_date and service_date > end_date:
        return None

    raw_mode = svc.findtext("t:Mode", default="bus", namespaces=ns).strip().lower()
    line_name = svc.findtext("t:Lines/t:Line/t:LineName", default="", namespaces=ns).strip()
    service_code = svc.findtext("t:ServiceCode", default=source_label, namespaces=ns).strip()
    operator_ref = svc.findtext("t:RegisteredOperatorRef", default="TfL", namespaces=ns).strip()

    if raw_mode in ("underground", "metro"):
        mode = "underground"
    elif line_name.upper() == "DLR" or "25-DLR" in service_code:
        mode = "dlr"
    elif raw_mode == "bus":
        mode = "bus"
    elif raw_mode == "tram":
        mode = "tram"
    else:
        mode = raw_mode

    svc_profile = svc.find("t:OperatingProfile", ns)
    serviced = _serviced_organisations(root, ns)
    counts: Counter = Counter()

    # Local StopPoint names
    local_stop_names: dict[str, str] = {}
    for sp in root.findall("t:StopPoints/t:StopPoint", ns):
        code = sp.findtext("t:AtcoCode", default="", namespaces=ns).strip()
        cname = sp.findtext("t:Descriptor/t:CommonName", default="", namespaces=ns).strip()
        if code:
            local_stop_names[code] = cname
    for sp in root.findall("t:StopPoints/t:AnnotatedStopPointRef", ns):
        code = sp.findtext("t:StopPointRef", default="", namespaces=ns).strip()
        cname = sp.findtext("t:CommonName", default="", namespaces=ns).strip()
        if code:
            local_stop_names[code] = cname

    # Parse JourneyPatternSections
    jps_map: dict[str, list[tuple[str, str, str, int, int, int, str, str]]] = {}
    for sec in root.findall("t:JourneyPatternSections/t:JourneyPatternSection", ns):
        links = []
        for tl in sec.findall("t:JourneyPatternTimingLink", ns):
            tl_id = tl.attrib.get("id", "")
            frm = tl.find("t:From", ns)
            to = tl.find("t:To", ns)
            if frm is None or to is None:
                continue
            u = frm.findtext("t:StopPointRef", default="", namespaces=ns).strip()
            v = to.findtext("t:StopPointRef", default="", namespaces=ns).strip()
            rt = parse_iso_duration_sec(tl.findtext("t:RunTime", default="", namespaces=ns))
            wt_from = parse_iso_duration_sec(frm.findtext("t:WaitTime", default="", namespaces=ns))
            wt_to = parse_iso_duration_sec(to.findtext("t:WaitTime", default="", namespaces=ns))
            act_from = frm.findtext("t:Activity", default="", namespaces=ns).strip()
            act_to = to.findtext("t:Activity", default="", namespaces=ns).strip()
            links.append((tl_id, u, v, rt, wt_from, wt_to, act_from, act_to))
        jps_map[sec.attrib.get("id", "")] = links

    # Parse JourneyPatterns
    jp_sections: dict[str, list[str]] = {}
    jp_headsigns: dict[str, str] = {}
    for jp in root.findall(".//t:JourneyPattern", ns):
        jp_id = jp.attrib.get("id", "")
        jp_sections[jp_id] = [
            r.text.strip() for r in jp.findall("t:JourneyPatternSectionRefs", ns) if r.text
        ]
        jp_headsigns[jp_id] = jp.findtext("t:DestinationDisplay", default="", namespaces=ns).strip()

    # Index VehicleJourneys so journeys referencing another VJ for timing links can inherit
    vj_elements = root.findall("t:VehicleJourneys/t:VehicleJourney", ns)
    vj_by_code: dict[str, ET.Element] = {}
    for vj in vj_elements:
        vjc = vj.findtext("t:VehicleJourneyCode", default="", namespaces=ns).strip()
        if vjc:
            vj_by_code[vjc] = vj

    trips: list[Trip] = []
    for vj in vj_elements:
        vj_op = vj.find("t:OperatingProfile", ns)
        if not _profile_operates_on(vj_op, svc_profile, service_date, ns, serviced, counts):
            continue

        dep_str = vj.findtext("t:DepartureTime", default="", namespaces=ns).strip()
        if not dep_str:
            continue
        dep_sec = parse_hhmmss(dep_str)
        if vj.find("t:DepartureDayShift", ns) is not None:
            shift_txt = vj.findtext("t:DepartureDayShift", default="0", namespaces=ns).strip()
            if shift_txt.lstrip("+-").isdigit():
                dep_sec += int(shift_txt) * 86400

        vjc = vj.findtext("t:VehicleJourneyCode", default="", namespaces=ns).strip()
        jp_ref = vj.findtext("t:JourneyPatternRef", default="", namespaces=ns).strip()
        ref_vj = vj
        if not jp_ref:
            parent_vjc = vj.findtext("t:VehicleJourneyRef", default="", namespaces=ns).strip()
            if parent_vjc in vj_by_code:
                ref_vj = vj_by_code[parent_vjc]
                jp_ref = ref_vj.findtext("t:JourneyPatternRef", default="", namespaces=ns).strip()
        if not jp_ref or jp_ref not in jp_sections:
            continue

        # Check per-VJ timing overrides
        vj_overrides: dict[str, tuple[int | None, int | None, int | None]] = {}
        for vjtl in vj.findall("t:VehicleJourneyTimingLink", ns) or ref_vj.findall(
            "t:VehicleJourneyTimingLink", ns
        ):
            jptl_ref = vjtl.findtext("t:JourneyPatternTimingLinkRef", default="", namespaces=ns).strip()
            rt_el = vjtl.find("t:RunTime", ns)
            f_wt = vjtl.find("t:From/t:WaitTime", ns)
            t_wt = vjtl.find("t:To/t:WaitTime", ns)
            vj_overrides[jptl_ref] = (
                parse_iso_duration_sec(rt_el.text) if rt_el is not None else None,
                parse_iso_duration_sec(f_wt.text) if f_wt is not None else None,
                parse_iso_duration_sec(t_wt.text) if t_wt is not None else None,
            )

        # Frequency block handling (expand deterministic departures if present, flagging is_frequency_expanded)
        freq_end_str = vj.findtext("t:Frequency/t:EndTime", default="", namespaces=ns).strip()
        freq_int_str = vj.findtext(
            "t:Frequency/t:Interval/t:ScheduledFrequency", default="", namespaces=ns
        ).strip()
        departures = [dep_sec]
        is_freq = False
        if freq_end_str and freq_int_str:
            step = parse_iso_duration_sec(freq_int_str)
            end_s = parse_hhmmss(freq_end_str)
            if end_s < dep_sec:
                end_s += 86400
            if step > 0:
                is_freq = True
                departures = list(range(dep_sec, end_s + 1, step))

        for freq_idx, start_clock in enumerate(departures):
            if time_window_sec is not None:
                # Safe coarse pre-filter (no urban Tube/Bus run spans > 3.5 hours)
                if start_clock > time_window_sec[1] or start_clock + 12600 < time_window_sec[0]:
                    continue
            cur = start_clock
            raw_calls: list[StopCall] = []
            seq = 1
            for sec_id in jp_sections[jp_ref]:
                for tl_id, u, v, rt, wt_f, wt_t, act_f, act_t in jps_map.get(sec_id, []):
                    ov = vj_overrides.get(tl_id)
                    if ov:
                        if ov[0] is not None:
                            rt = ov[0]
                        if ov[1] is not None:
                            wt_f = ov[1]
                        if ov[2] is not None:
                            wt_t = ov[2]
                    if not raw_calls:
                        raw_calls.append(
                            StopCall(
                                seq=seq,
                                stop_id=u,
                                arrival_sec=cur,
                                departure_sec=cur + wt_f,
                                pickup_allowed=_activity_allows_pickup(act_f),
                                dropoff_allowed=False,
                            )
                        )
                        cur += wt_f
                        seq += 1
                    else:
                        if wt_f > 0:
                            prev = raw_calls[-1]
                            raw_calls[-1] = StopCall(
                                seq=prev.seq,
                                stop_id=prev.stop_id,
                                arrival_sec=prev.arrival_sec,
                                departure_sec=prev.departure_sec + wt_f,
                                pickup_allowed=prev.pickup_allowed,
                                dropoff_allowed=prev.dropoff_allowed,
                            )
                            cur += wt_f

                    arr_v = cur + rt
                    dep_v = arr_v + wt_t
                    raw_calls.append(
                        StopCall(
                            seq=seq,
                            stop_id=v,
                            arrival_sec=arr_v,
                            departure_sec=dep_v,
                            pickup_allowed=_activity_allows_pickup(act_t),
                            dropoff_allowed=_activity_allows_dropoff(act_t),
                        )
                    )
                    cur = dep_v
                    seq += 1

            if len(raw_calls) < 2:
                continue
            # Last call cannot pick up
            last = raw_calls[-1]
            raw_calls[-1] = StopCall(
                seq=last.seq,
                stop_id=last.stop_id,
                arrival_sec=last.arrival_sec,
                departure_sec=last.departure_sec,
                pickup_allowed=False,
                dropoff_allowed=True,
            )

            if time_window_sec is not None:
                w_lo, w_hi = time_window_sec
                if raw_calls[-1].arrival_sec < w_lo or raw_calls[0].departure_sec > w_hi:
                    continue

            tid = f"{vjc}#f{freq_idx}" if is_freq else vjc
            trips.append(
                Trip(
                    trip_id=tid,
                    service_date=service_date,
                    route_id=service_code,
                    line_name=line_name or service_code,
                    mode=mode,
                    operator=operator_ref,
                    calls=tuple(raw_calls),
                    source_feed=f"txc:{source_label}",
                    is_frequency_expanded=is_freq,
                    headsign=jp_headsigns.get(jp_ref, ""),
                )
            )

    return TxcDocument(
        source_label=source_label,
        family=txc_family(source_label),
        mode=mode,
        period_start=start_date,
        period_end=end_date,
        trips=tuple(trips),
        stop_names=local_stop_names,
        counts=tuple(sorted(counts.items())),
    )


def add_txc_document_to_graph(
    doc: TxcDocument,
    graph: TimetableGraph,
    naptan_rows: dict[str, dict[str, str]],
    tfl_stations: dict[str, dict],
    atco_to_station: dict[str, str],
) -> int:
    """Insert a parsed document's stops (resolved via NaPTAN / TfL station data) and trips."""
    added = 0
    for trip in doc.trips:
        for c in trip.calls:
            if c.stop_id not in graph.stops:
                st, ok = build_stop_from_naptan(
                    atco_code=c.stop_id,
                    fallback_name=doc.stop_names.get(c.stop_id, c.stop_id),
                    mode_hint=doc.mode,
                    naptan_rows=naptan_rows,
                    tfl_stations=tfl_stations,
                    atco_to_station=atco_to_station,
                    source=f"txc:{doc.source_label}",
                )
                graph.add_stop(st)
                if not ok:
                    graph.unresolved_stops.add(c.stop_id)
        tid = trip.trip_id
        if tid in graph.trips:
            graph.conflict_log.append(f"Duplicate trip id {tid} from {doc.source_label}; kept first")
            continue
        graph.add_trip(trip)
        added += 1
    return added


def parse_txc_xml_bytes(
    xml_bytes: bytes,
    source_label: str,
    service_date: str,
    graph: TimetableGraph,
    naptan_rows: dict[str, dict[str, str]],
    tfl_stations: dict[str, dict],
    atco_to_station: dict[str, str],
    time_window_sec: tuple[int, int] | None = None,
) -> int:
    """Parse one document and insert it directly (no cross-file supersession)."""
    doc = parse_txc_document(xml_bytes, source_label, service_date, time_window_sec)
    if doc is None:
        return 0
    return add_txc_document_to_graph(doc, graph, naptan_rows, tfl_stations, atco_to_station)


def resolve_superseded_documents(
    docs: list[TxcDocument],
) -> tuple[list[TxcDocument], list[str]]:
    """Keep one timetable version per line family on the service date.

    The TfL archive publishes a long-running base file plus date-specific variants
    for the same line (e.g. Circle `400210` valid for a year and `6266101` valid
    16-18 Dec). Both are active on the overlapping dates, and on 18 Dec 2026 they
    shared 251 of 257 Circle trips, so loading both doubles the service. Assumption,
    recorded as such: when several versions of a family yield active trips, the one
    with the narrowest operating period supersedes the others. Versions with equally
    narrow periods are all kept, because they may be complementary.
    """
    by_family: dict[str, list[TxcDocument]] = {}
    for d in docs:
        if d.trips:
            by_family.setdefault(d.family, []).append(d)
    kept: list[TxcDocument] = []
    notes: list[str] = []
    for family, group in sorted(by_family.items()):
        narrowest = min(d.period_days for d in group)
        winners = [d for d in group if d.period_days == narrowest]
        kept.extend(winners)
        winner_sigs = {
            tuple((c.stop_id, c.departure_sec) for c in t.calls) for w in winners for t in w.trips
        }
        for d in group:
            if d.period_days != narrowest:
                same = sum(
                    1 for t in d.trips
                    if tuple((c.stop_id, c.departure_sec) for c in t.calls) in winner_sigs
                )
                notes.append(
                    f"Superseded {d.source_label} ({d.period_start}..{d.period_end}, "
                    f"{len(d.trips)} trips, {same} identical in the kept version) "
                    f"by a narrower version of family {family}"
                )
    return kept, notes


# Founder scope (decision register, Round 3 Q10): river services are not needed and the
# cable car is a separately priced attraction. Trams remain tentatively in scope.
EXCLUDED_MODES = {"ferry"}
EXCLUDED_LINE_TOKENS = {"CAB"}

_WORKER_OUTER: zipfile.ZipFile | None = None
_WORKER_INNER: dict[str, zipfile.ZipFile] = {}


def _init_worker(synd_zip_path: str) -> None:
    global _WORKER_OUTER
    _WORKER_OUTER = zipfile.ZipFile(synd_zip_path)
    _WORKER_INNER.clear()


def _parse_member(
    task: tuple[str, str, str, tuple[int, int] | None],
) -> TxcDocument | None:
    bundle_name, xml_name, service_date, window = task
    assert _WORKER_OUTER is not None
    inner = _WORKER_INNER.get(bundle_name)
    if inner is None:
        inner = zipfile.ZipFile(io.BytesIO(_WORKER_OUTER.read(bundle_name)))
        _WORKER_INNER[bundle_name] = inner
    return parse_txc_document(inner.read(xml_name), xml_name, service_date, window)


def ingest_tfl_syndication_bundles(
    synd_zip_path: Path,
    service_date: str,
    graph: TimetableGraph,
    naptan_rows: dict[str, dict[str, str]],
    tfl_stations: dict[str, dict],
    atco_to_station: dict[str, str],
    lul_line_tokens: set[str] | None = None,
    bus_line_tokens: set[str] | None = None,
    time_window_sec: tuple[int, int] | None = None,
    workers: int | None = None,
) -> dict[str, int]:
    """Ingest London Underground, DLR, tram and bus timetables from `synd.zip`.

    `None` for a token set means every line in that bundle; an explicit set restricts
    to those file-name tokens (used for small, fast fixtures). Replacement-bus bundles
    are excluded: the weekly standard schedule describes normal service only.
    """
    tasks: list[tuple[str, str, str, tuple[int, int] | None]] = []
    with zipfile.ZipFile(synd_zip_path) as outer:
        for bundle_name in outer.namelist():
            is_lul = bundle_name.startswith("LULDLRTRAM")
            is_bus = bundle_name.startswith("BUSES")
            if not (is_lul or is_bus):
                continue
            with zipfile.ZipFile(io.BytesIO(outer.read(bundle_name))) as inner:
                for xml_name in inner.namelist():
                    parts = xml_name.split("-")
                    line_tok = parts[1] if len(parts) > 1 else ""
                    if line_tok in EXCLUDED_LINE_TOKENS:
                        continue
                    wanted = lul_line_tokens if is_lul else bus_line_tokens
                    if wanted is not None and line_tok not in wanted:
                        continue
                    tasks.append((bundle_name, xml_name, service_date, time_window_sec))

    n_workers = workers if workers is not None else max(1, (os.cpu_count() or 2) - 1)
    docs: list[TxcDocument] = []
    if n_workers <= 1 or len(tasks) < 8:
        _init_worker(str(synd_zip_path))
        docs = [d for d in map(_parse_member, tasks) if d is not None]
    else:
        with ProcessPoolExecutor(
            max_workers=n_workers, initializer=_init_worker, initargs=(str(synd_zip_path),)
        ) as pool:
            docs = [d for d in pool.map(_parse_member, tasks, chunksize=4) if d is not None]

    docs = [d for d in docs if d.mode not in EXCLUDED_MODES]
    kept, notes = resolve_superseded_documents(docs)
    graph.conflict_log.extend(notes)

    counts = {
        "xml_files_parsed": len(tasks),
        "documents_active": sum(1 for d in docs if d.trips),
        "documents_superseded": len(notes),
        "rail_like_trips": 0,
        "bus_trips": 0,
    }
    for doc in kept:
        added = add_txc_document_to_graph(doc, graph, naptan_rows, tfl_stations, atco_to_station)
        counts["bus_trips" if doc.mode == "bus" else "rail_like_trips"] += added
    # Counts from every contributing document, including those left with no trips at all
    # (e.g. every journey quarantined); superseded versions contribute nothing.
    for doc in [*kept, *(d for d in docs if not d.trips)]:
        for reason, n in doc.counts:
            if reason == "journeys_excluded_by_school_term":
                counts[reason] = counts.get(reason, 0) + n
            else:  # a reference that cannot be resolved is an ingestion exception, never a default
                graph.note_exception(reason, n)
    return counts
