"""NaPTAN and TfL StationData stop reconciliation (Area 490 + cross-border margins)."""

from __future__ import annotations

import csv
import io
from pathlib import Path
import zipfile

from unison.models import Stop


def _parse_zones(raw: str) -> tuple[int, ...]:
    if not raw:
        return ()
    zones: list[int] = []
    for part in raw.replace("/", "|").replace(",", "|").split("|"):
        part = part.strip()
        if part.isdigit():
            zones.append(int(part))
    return tuple(sorted(set(zones)))


# Stations with official TfL Pink Card Readers (Zone-1-avoidance route validators)
PINK_VALIDATOR_STATIONS = {
    "HUBZCW",       # Canada Water
    "910GCNDAW",
    "910GSURREYQ",  # Surrey Quays
    "HUBCLJ",       # Clapham Junction
    "910GCLPHMJC",
    "HUBSPB",       # Shepherd's Bush
    "910GSHPDSB",
    "HUBZWL",       # Whitechapel
    "HUBHII",       # Highbury & Islington
    "HUBWBP",       # West Brompton
    "HUBWJN",       # Willesden Junction
    "HUBGUN",       # Gunnersbury
    "HUBRMD",       # Richmond
    "HUBSRA",       # Stratford
    "HUBBHO",       # Blackhorse Road
}


def load_naptan_csvs(paths: list[Path]) -> dict[str, dict[str, str]]:
    """Load DfT NaPTAN CSV extracts keyed by ATCOCode, retaining active & inactive status."""
    records: dict[str, dict[str, str]] = {}
    for p in paths:
        if not p.exists():
            continue
        with p.open(encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                code = row.get("ATCOCode", "").strip()
                if code:
                    records[code] = row
    return records


# Hand-entered London National Rail CRS -> fare zone fallback, used only when TfL station
# data has no record. UNVERIFIED: typed from memory in an earlier session, not checked
# against an official zone list; a wrong entry changes a quoted fare. National Rail-only
# stations not listed here get no zone, so fares touching them are reported as unknown.
LONDON_RAIL_CRS_ZONES: dict[str, tuple[int, ...]] = {
    "LBG": (1,), "WAT": (1,), "WAE": (1,), "VIC": (1,), "BFR": (1,),
    "CST": (1,), "CHX": (1,), "FDN": (1,), "STP": (1,), "KGX": (1,),
    "EUS": (1,), "PAD": (1,), "MYB": (1,), "LST": (1,), "FST": (1,),
    "CTK": (1,), "ZFD": (1,), "BDS": (1,), "TCR": (1,), "ZLW": (1,),
    "VXH": (1, 2), "EPC": (1, 2),
    "SPB": (2,), "KPA": (2,), "WBP": (2,), "IMW": (2,), "CLJ": (2,),
    "WWR": (2,), "CLH": (2,), "BRX": (2,), "DMK": (2,), "PMR": (2,),
    "QRP": (2,), "SQE": (2,), "ZCW": (2,), "DEP": (2,), "NWX": (2,),
    "NXG": (2,), "BCY": (2,), "BAK": (2,), "EDW": (2,), "LHD": (2,),
    "CWX": (2,), "HII": (2,), "DLJ": (2,), "HKC": (2,),
    "LEW": (2, 3), "GNW": (2, 3), "HNH": (2, 3), "NDL": (2, 3), "SRA": (2, 3),
    "FOH": (3,), "HOP": (3,), "SYD": (3,), "BKH": (3,), "CFB": (3,),
    "CTF": (3,), "BAL": (3,), "SRH": (3,), "WIM": (3,),
    "CYP": (3, 4), "RMD": (4,), "BKY": (4,),
}


def normalize_station_name(name: str) -> str:
    s = name.lower()
    for token in ("(elizabeth line)", "(central line)", "rail station", "underground station", "dlr station", "station", "london ", "'", "(", ")"):
        s = s.replace(token, " ")
    s = s.replace("&", " and ")
    return " ".join(s.split())


def load_tfl_station_hierarchy(station_zip_path: Path) -> tuple[dict[str, dict], dict[str, str]]:
    """Return `(stations_by_id, platform_atco_to_station_id)` from `tfl-stationdata-detailed.zip`."""
    stations_by_id: dict[str, dict] = {}
    atco_to_station: dict[str, str] = {}
    if not station_zip_path.exists():
        return stations_by_id, atco_to_station

    with zipfile.ZipFile(station_zip_path) as zf:
        with zf.open("Stations.csv") as fh:
            for row in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                uid = row["UniqueId"].strip()
                nm = row["Name"].strip()
                meta = {
                    "name": nm,
                    "norm_name": normalize_station_name(nm),
                    "zones": _parse_zones(row.get("FareZones", "")),
                    "hub_id": row.get("HubNaptanCode", "").strip() or None,
                }
                stations_by_id[uid] = meta
        with zf.open("Platforms.csv") as fh:
            for row in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig")):
                atco = row.get("PlatformNaptanCode", "").strip()
                suid = row.get("StationUniqueId", "").strip()
                if atco and suid:
                    atco_to_station[atco] = suid
                    if atco.startswith("9100") and atco[-1].isdigit():
                        atco_to_station.setdefault(atco[:-1], suid)
                    # Interchange stations are keyed HUBxxx; map the station-level code
                    # (e.g. 940GZZLUBLM) too, so platforms absent from this file still
                    # resolve to the station's fare zones.
                    parent = infer_parent_atco(atco)
                    if parent:
                        atco_to_station.setdefault(parent, suid)
    return stations_by_id, atco_to_station


def infer_parent_atco(atco_code: str) -> str | None:
    """Infer parent station ATCO code from platform-level TfL/Rail ATCO identifiers."""
    if atco_code.startswith("9400ZZLU") and len(atco_code) >= 11:
        return "940GZZLU" + atco_code[8:11]
    if atco_code.startswith("9400ZZDL") and len(atco_code) >= 11:
        return "940GZZDL" + atco_code[8:11]
    if atco_code.startswith("9100") and len(atco_code) > 4:
        base = atco_code.rstrip("0123456789")
        return "910G" + base[4:]
    return None


def build_stop_from_naptan(
    atco_code: str,
    fallback_name: str,
    mode_hint: str,
    naptan_rows: dict[str, dict[str, str]],
    tfl_stations: dict[str, dict],
    atco_to_station: dict[str, str],
    source: str,
) -> tuple[Stop, bool]:
    """Resolve an ATCO stop against NaPTAN and TfL station metadata.

    Returns `(Stop, resolved_in_naptan_or_tfl)`.
    """
    nrow = naptan_rows.get(atco_code)
    parent = infer_parent_atco(atco_code)
    station_uid = (
        atco_to_station.get(atco_code)
        or atco_to_station.get(parent or "")
        or (parent if parent in tfl_stations else None)
    )
    stn_meta = tfl_stations.get(station_uid or "", {})
    hub_id = stn_meta.get("hub_id") or (
        station_uid if station_uid and station_uid.startswith("HUB") else None
    )
    zones = stn_meta.get("zones", ())

    lat: float | None = None
    lon: float | None = None
    name = fallback_name
    resolved = bool(nrow or stn_meta)

    if nrow:
        name = nrow.get("CommonName", "").strip() or name
        if nrow.get("Latitude") and nrow.get("Longitude"):
            lat = float(nrow["Latitude"])
            lon = float(nrow["Longitude"])
        if nrow.get("Status", "active").lower() != "active":
            resolved = False
    elif parent and parent in naptan_rows:
        prow = naptan_rows[parent]
        name = prow.get("CommonName", "").strip() or name
        if prow.get("Latitude") and prow.get("Longitude"):
            lat = float(prow["Latitude"])
            lon = float(prow["Longitude"])
        resolved = True

    has_pink = any(
        k in PINK_VALIDATOR_STATIONS
        for k in (atco_code, parent or "", station_uid or "", hub_id or "")
    )
    return (
        Stop(
            stop_id=atco_code,
            name=name or atco_code,
            lat=lat,
            lon=lon,
            mode_hint=mode_hint,
            parent_station=parent or station_uid,
            hub_id=hub_id,
            fare_zones=zones,
            has_pink_validator=has_pink,
            source=source,
        ),
        resolved,
    )
