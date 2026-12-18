"""Fused Greater London multimodal timetable builder (TXC + GB Rail GTFS + NaPTAN + Directed Transfers)."""

from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import json
import math
from pathlib import Path

from unison.ingestion.gtfs import load_gtfs_into_graph
from unison.ingestion.manifest import FeedArtifactRecord, record_artifact
from unison.ingestion.naptan import (
    PINK_VALIDATOR_STATIONS,
    load_naptan_csvs,
    load_tfl_station_hierarchy,
)
from unison.ingestion.txc import ingest_tfl_syndication_bundles
from unison.models import AccessStop, Stop, TimetableGraph, TransferEdge


# Parent-to-hub grouping bridging TfL 940GZZLU*/940GZZDL* and National Rail/Overground 910G*
LONDON_MULTIMODAL_HUBS: dict[str, tuple[str, ...]] = {
    "HUBZCW": ("940GZZLUCWR", "910GCNDAW"),                     # Canada Water (Jubilee <-> Windrush)
    "HUBLBG": ("940GZZLULNB", "910GLNDNBDE"),                   # London Bridge (Jubilee/Northern <-> Mainline)
    "HUBBDS": ("940GZZLUBND", "910GBONDST"),                    # Bond Street (Central/Jubilee <-> Elizabeth)
    "HUBSPB": ("940GZZLUSBC", "910GSHPDSB"),                    # Shepherd's Bush (Central <-> Mildmay Overground)
    "HUBCLJ": ("910GCLPHMJC",),                                 # Clapham Junction (Mildmay <-> Windrush <-> SWR/Southern)
    "HUBKGX": ("940GZZLUKSX", "910GKNGX", "910GSTPX"),          # King's Cross St Pancras
    "HUBZFD": ("940GZZLUFCN", "910GFARRGND"),                   # Farringdon (Met/Circle/H&C <-> Thameslink/Elizabeth)
    "HUBBRX": ("940GZZLUBXN", "910GBRIXTON"),                   # Brixton (Victoria <-> Southeastern)
    "HUBVXH": ("940GZZLUVXL", "910GVAUXHLM"),                   # Vauxhall (Victoria <-> SWR)
    "HUBWAT": ("940GZZLUWLO", "910GWATRLMN", "910GWLOE"),       # Waterloo & Waterloo East
    "HUBBAN": ("940GZZLUBNK", "940GZZDLBNK", "940GZZLUMMT"),    # Bank / Monument
    "HUBZWL": ("940GZZLUWPL", "910GWCHAPEL"),                   # Whitechapel (District/H&C <-> Windrush <-> Elizabeth)
    "HUBSRA": ("940GZZLUSTD", "940GZZDLSTD", "910GSTFD"),       # Stratford
    "HUBNWX": ("910GNWCROSS",),                                 # New Cross
    "HUBNXG": ("910GNEWXGTE",),                                 # New Cross Gate
}

# Hand-entered interchange times for movements that no inspected feed publishes
# (mostly Underground <-> rail within one complex). Every value here is an ASSUMPTION:
# none has been measured. Values that conflicted with a published National Rail minimum
# connection time in gb.zip (Clapham Junction 600 s, London Bridge 600 s, Surrey Quays
# 300 s) were removed so the published rule applies; see docs/engineering/01-routing-foundation.md.
ASSUMED_INTERCHANGE_SECONDS: dict[tuple[str, str], tuple[int, str]] = {
    ("940GZZLUSKW", "940GZZLUSKW"): (90, "Stockwell Victoria/Northern cross-platform"),
    ("940GZZLUBND", "940GZZLUBND"): (240, "Bond Street Central <-> Jubilee"),
    ("HUBBDS", "HUBBDS"): (300, "Bond Street Elizabeth <-> Underground"),
    # 180 s is what TfL's own planner accepted (Jubilee 20:02 -> Windrush 20:05) in Experiment 01;
    # that is planner behaviour, not a measured walk. At 240 s the 20:05 connection is lost.
    ("HUBZCW", "HUBZCW"): (180, "Canada Water Jubilee <-> Overground (TfL planner accepted 3 min)"),
    ("940GZZLULNB", "910GLNDNBDE"): (420, "London Bridge Underground -> mainline"),
    ("910GLNDNBDE", "940GZZLULNB"): (420, "London Bridge mainline -> Underground"),
    ("940GZZLULNB", "940GZZLULNB"): (210, "London Bridge Jubilee <-> Northern"),
    ("940GZZLUSBC", "910GSHPDSB"): (510, "Shepherd's Bush Central -> Overground street walk"),
    ("910GSHPDSB", "940GZZLUSBC"): (510, "Shepherd's Bush Overground -> Central street walk"),
    ("910GWATRLMN", "940GZZLUWLO"): (360, "Waterloo mainline -> Underground"),
    ("940GZZLUWLO", "910GWATRLMN"): (360, "Waterloo Underground -> mainline"),
    ("HUBKGX", "HUBKGX"): (360, "King's Cross St Pancras multi-line interchange"),
    ("940GZZLUKSX", "940GZZLUKSX"): (210, "King's Cross Underground interchange"),
    ("HUBZFD", "HUBZFD"): (240, "Farringdon sub-surface <-> Thameslink/Elizabeth"),
}

STREET_MODES = {"bus", "tram"}


@dataclass(frozen=True)
class TransferPolicy:
    """Walking and interchange assumptions, parameterised for sensitivity runs.

    Walking between distinct stops is a straight-line estimate (there is no OSM path
    network yet): distance x detour factor / speed, plus `station_access_sec` for every
    end that is a rail/Underground platform rather than a street stop. All such edges
    are marked `uncertain` so recommendations can flag them.
    """

    default_same_station_sec: int = 180
    same_stop_sec: int = 60
    station_access_sec: int = 180
    walk_speed_mps: float = 1.25
    walk_detour_factor: float = 1.3
    max_street_walk_m: float = 400.0
    max_rail_street_walk_m: float = 500.0
    max_rail_rail_walk_m: float = 800.0

    def walk_seconds(self, distance_m: float, rail_ends: int) -> int:
        street = distance_m * self.walk_detour_factor / self.walk_speed_mps
        return int(math.ceil(street)) + rail_ends * self.station_access_sec

    def tag(self) -> str:
        """Short, complete identity of every policy input, including the assumed interchange
        table, so two graphs built under different assumptions never share a version."""
        payload = json.dumps({"policy": self.__dict__,
                              "assumed": sorted((list(k), v) for k, v in ASSUMED_INTERCHANGE_SECONDS.items())},
                             sort_keys=True, default=str)
        digest = hashlib.sha256(payload.encode()).hexdigest()[:8]
        return f"acc{self.station_access_sec}-stn{self.default_same_station_sec}-pol:{digest}"


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(math.sqrt(a))


class StopGrid:
    """Uniform lat/lon grid for radius queries over boardable stops."""

    def __init__(self, stops: list[Stop], cell_m: float = 400.0) -> None:
        self.cell_m = cell_m
        self.cell_lat = cell_m / 111_320.0
        self.cell_lon = cell_m / 69_300.0  # metres per degree of longitude at ~51.5N
        self.cells: dict[tuple[int, int], list[Stop]] = {}
        for st in stops:
            self.cells.setdefault(self._key(st.lat, st.lon), []).append(st)  # type: ignore[arg-type]

    def _key(self, lat: float, lon: float) -> tuple[int, int]:
        return (int(math.floor(lat / self.cell_lat)), int(math.floor(lon / self.cell_lon)))

    def near(self, lat: float, lon: float, radius_m: float) -> list[tuple[Stop, float]]:
        ci, cj = self._key(lat, lon)
        span = int(math.ceil(radius_m / self.cell_m))
        out: list[tuple[Stop, float]] = []
        for di in range(-span, span + 1):
            for dj in range(-span, span + 1):
                for st in self.cells.get((ci + di, cj + dj), ()):
                    d = haversine_m(lat, lon, st.lat, st.lon)  # type: ignore[arg-type]
                    if d <= radius_m:
                        out.append((st, d))
        return out


def boardable_grid(graph: TimetableGraph) -> StopGrid:
    return StopGrid(
        [st for st in graph.stops.values()
         if st.mode_hint != "hub" and st.lat is not None and st.lon is not None]
    )


def _station_group(st: Stop) -> str:
    return st.hub_id or st.parent_station or st.stop_id


def wire_london_transfers(graph: TimetableGraph, policy: TransferPolicy) -> dict[str, int]:
    """Construct directed same-stop, same-station, same-hub and street-walk transfers."""
    parent_to_hub = {
        parent: hub for hub, parents in LONDON_MULTIMODAL_HUBS.items() for parent in parents
    }
    for sid, st in list(graph.stops.items()):
        inferred_hub = parent_to_hub.get(st.parent_station or "") or parent_to_hub.get(sid)
        if inferred_hub and st.hub_id != inferred_hub:
            graph.stops[sid] = replace(
                st,
                hub_id=inferred_hub,
                has_pink_validator=st.has_pink_validator or inferred_hub in PINK_VALIDATOR_STATIONS,
            )

    # Backfill missing platform coordinates from a sibling in the same station/hub
    group_coords: dict[str, tuple[float, float]] = {}
    for st in graph.stops.values():
        if st.lat is not None and st.lon is not None:
            for key in (st.parent_station, st.hub_id):
                if key and key not in group_coords:
                    group_coords[key] = (st.lat, st.lon)
    for sid, st in list(graph.stops.items()):
        if st.lat is None or st.lon is None:
            coords = group_coords.get(st.parent_station or "") or group_coords.get(st.hub_id or "")
            if coords:
                graph.stops[sid] = replace(st, lat=coords[0], lon=coords[1])

    boardable = [st for st in graph.stops.values() if st.mode_hint != "hub"]
    by_parent: dict[str, list[str]] = {}
    by_hub: dict[str, list[str]] = {}
    for st in boardable:
        if st.parent_station:
            by_parent.setdefault(st.parent_station, []).append(st.stop_id)
        if st.hub_id:
            by_hub.setdefault(st.hub_id, []).append(st.stop_id)

    counts = {"same_stop": 0, "same_station": 0, "same_hub": 0, "street_walk": 0}

    def add(u: str, v: str, sec: int, prov, cert, note: str, dist: float | None = None) -> None:
        graph.add_transfer(
            TransferEdge(
                from_stop_id=u,
                to_stop_id=v,
                min_seconds=sec,
                walk_seconds=sec,
                provenance=prov,
                certainty=cert,
                distance_m=None if dist is None else round(dist, 1),
                notes=note,
            )
        )

    # 1. Same stop. At National Rail stations the published station minimum connection
    #    time (loaded from gb.zip transfers.txt) outranks this default via precedence.
    for st in boardable:
        add(st.stop_id, st.stop_id, policy.same_stop_sec, "same_platform", "estimated",
            "Default same-stop change buffer")
        counts["same_stop"] += 1

    # 2. Platforms of the same station
    for parent, members in by_parent.items():
        assumed = ASSUMED_INTERCHANGE_SECONDS.get((parent, parent))
        sec = assumed[0] if assumed else policy.default_same_station_sec
        cert = "assumed" if assumed else "estimated"
        note = assumed[1] if assumed else f"Default same-station change ({parent})"
        for u in members:
            for v in members:
                if u != v:
                    add(u, v, sec, "hub_interchange_policy", cert, note)
                    counts["same_station"] += 1

    # 3. Different stations within one interchange complex (e.g. Underground <-> rail)
    for hub_id, members in by_hub.items():
        for u in members:
            pu = graph.stops[u].parent_station or u
            for v in members:
                pv = graph.stops[v].parent_station or v
                if pu == pv:
                    continue
                assumed = (
                    ASSUMED_INTERCHANGE_SECONDS.get((pu, pv))
                    or ASSUMED_INTERCHANGE_SECONDS.get((hub_id, hub_id))
                )
                sec = assumed[0] if assumed else 300
                cert = "assumed" if assumed else "estimated"
                note = assumed[1] if assumed else f"Default interchange within {hub_id}"
                add(u, v, sec, "hub_interchange_policy", cert, note)
                counts["same_hub"] += 1

    # 4. Straight-line street walks between stops of different stations
    geo = [st for st in boardable if st.lat is not None and st.lon is not None]
    grid = StopGrid(geo)
    radius = max(policy.max_street_walk_m, policy.max_rail_street_walk_m, policy.max_rail_rail_walk_m)
    limits = (policy.max_street_walk_m, policy.max_rail_street_walk_m, policy.max_rail_rail_walk_m)
    for a in geo:
        a_rail = a.mode_hint not in STREET_MODES
        ga = _station_group(a)
        for b, dist in grid.near(a.lat, a.lon, radius):  # type: ignore[arg-type]
            if b.stop_id == a.stop_id or _station_group(b) == ga:
                continue
            rail_ends = int(a_rail) + int(b.mode_hint not in STREET_MODES)
            if dist > limits[rail_ends]:
                continue
            add(
                a.stop_id,
                b.stop_id,
                policy.walk_seconds(dist, rail_ends),
                "rail_to_street_estimate" if rail_ends else "street_walk_estimate",
                "uncertain",
                f"{int(dist)} m straight line x{policy.walk_detour_factor:g} + {rail_ends} station access",
                dist,
            )
            counts["street_walk"] += 1

    # 5. Feed fixed links between different stations give walk time only; never let one be
    #    faster than the platform-to-platform estimate for the same pair.
    for u, edges in graph.transfers_from.items():
        su = graph.stops.get(u)
        for i, e in enumerate(edges):
            if e.provenance != "feed_transfer_rule" or e.certainty != "uncertain":
                continue
            sv = graph.stops.get(e.to_stop_id)
            if not su or not sv or None in (su.lat, su.lon, sv.lat, sv.lon):
                continue
            rail_ends = int(su.mode_hint not in STREET_MODES) + int(sv.mode_hint not in STREET_MODES)
            floor = policy.walk_seconds(haversine_m(su.lat, su.lon, sv.lat, sv.lon), rail_ends)
            if floor > e.min_seconds:
                edges[i] = replace(e, min_seconds=floor, walk_seconds=floor,
                                   notes=f"{e.notes}; raised from {e.min_seconds}s to platform estimate")
                counts["fixed_links_raised"] = counts.get("fixed_links_raised", 0) + 1

    return counts


def access_stops_near(
    graph: TimetableGraph,
    lat: float,
    lon: float,
    policy: TransferPolicy,
    radius_m: float = 800.0,
    grid: StopGrid | None = None,
) -> tuple[AccessStop, ...]:
    """Every boardable stop within `radius_m` of a point, with an estimated walk.

    Used for origins/destinations given as coordinates (public stations or synthetic
    points, never personal addresses). Platforms within 150 m are treated as the
    point's own station (no access penalty), so a station-centred point reproduces
    a station-to-station query while still exposing nearby buses and stations.
    """
    grid = grid or boardable_grid(graph)
    out: list[AccessStop] = []
    for st, dist in grid.near(lat, lon, radius_m):
        rail = st.mode_hint not in STREET_MODES
        walk = 0 if (rail and dist <= 150.0) else policy.walk_seconds(dist, 1 if rail else 0)
        out.append(AccessStop(st.stop_id, walk, f"{int(dist)} m"))
    return tuple(sorted(out, key=lambda a: (a.walk_seconds, a.stop_id)))


GREATER_LONDON_BBOX = (51.25, 51.72, -0.56, 0.34)


def build_london_base_graph(
    raw_dir: Path,
    service_date: str = "2026-12-18",
    time_window_sec: tuple[int, int] = (17 * 3600, 24 * 3600),
    lul_lines: set[str] | None = None,
    bus_lines: set[str] | None = None,
    workers: int | None = None,
) -> tuple[TimetableGraph, list[FeedArtifactRecord]]:
    """Parse dated trips, stops and published feed transfers, without policy-derived walks.

    `lul_lines` / `bus_lines` default to every line in the TfL archive. Pass explicit
    file-name tokens only for small fixtures; a restricted build is tagged in its version.
    """
    synd_path = raw_dir / "synd.zip"
    gb_path = raw_dir / "gb.zip"
    station_path = raw_dir / "station.zip"
    naptan_path = raw_dir / "naptan.csv"
    metro_path = raw_dir / "naptan940.csv"
    adjacent_path = raw_dir / "adjacent.csv"

    manifest = [
        record_artifact(
            "tfl_syndication_timetables",
            synd_path,
            "https://tfl.gov.uk/tfl/syndication/feeds/journey-planner-timetables.zip",
            "OGL-v3.0 / TfL Transport Data Service",
            valid_from="2026-12-14",
        ),
        record_artifact(
            "gb_rail_gtfs",
            gb_path,
            "https://github.com/planarnetwork/gb-transit/releases/download/feed-2026-12-17/gtfs.zip",
            "OGL-v3.0 / RDG / RSP attribution",
            valid_from="2026-12-17",
        ),
        record_artifact(
            "tfl_station_detailed",
            station_path,
            "https://api.tfl.gov.uk/stationdata/tfl-stationdata-detailed.zip",
            "OGL-v3.0 / TfL",
        ),
        record_artifact(
            "dft_naptan_490",
            naptan_path,
            "https://naptan.api.dft.gov.uk/v1/access-nodes?dataFormat=csv&atcoAreaCodes=490",
            "OGL-v3.0 / DfT",
        ),
    ]
    if metro_path.exists():
        manifest.append(
            record_artifact(
                "dft_naptan_940_metro",
                metro_path,
                "https://naptan.api.dft.gov.uk/v1/access-nodes?dataFormat=csv&atcoAreaCodes=940",
                "OGL-v3.0 / DfT",
            )
        )
    if adjacent_path.exists():
        manifest.append(
            record_artifact(
                "dft_naptan_adjacent",
                adjacent_path,
                "https://naptan.api.dft.gov.uk/v1/access-nodes?dataFormat=csv&atcoAreaCodes=400,150,240,210,159,037,040",
                "OGL-v3.0 / DfT",
            )
        )

    # Area 490 holds London bus stops; Underground, DLR and tram platforms are in area 940.
    naptan_rows = load_naptan_csvs([naptan_path, metro_path, adjacent_path])
    tfl_stations, atco_to_station = load_tfl_station_hierarchy(station_path)

    scope = "full" if lul_lines is None and bus_lines is None else "restricted"
    from unison.ingestion.snapshot import SNAPSHOT_SCHEMA

    inputs = hashlib.sha256("".join(r.sha256 for r in manifest).encode()).hexdigest()[:8]
    version = (
        f"london-{service_date}-synd:{manifest[0].sha256[:8]}-gb:{manifest[1].sha256[:8]}-in:{inputs}"
        f"-{scope}-w{time_window_sec[0]//60}-{time_window_sec[1]//60}-{SNAPSHOT_SCHEMA.rsplit('.', 1)[-1]}"
    )
    graph = TimetableGraph(
        graph_version=version,
        service_date=service_date,
        manifest_summary={r.logical_name: r.sha256[:12] for r in manifest},
    )

    # 1. National Rail, London Overground and Elizabeth line from gb.zip (fixed Tube/bus links rejected)
    rail_counts = load_gtfs_into_graph(
        gtfs_zip_path=gb_path,
        service_date=service_date,
        graph=graph,
        source_tag="gb_rail_gtfs",
        allowed_route_types={"2"},
        bbox=GREATER_LONDON_BBOX,
        time_window_sec=time_window_sec,
        reject_fixed_tube_links=True,
        tfl_stations=tfl_stations,
        atco_to_station=atco_to_station,
    )

    # 2. Underground, DLR, tram and buses from the official TfL TransXChange archive
    txc_counts = ingest_tfl_syndication_bundles(
        synd_zip_path=synd_path,
        service_date=service_date,
        graph=graph,
        naptan_rows=naptan_rows,
        tfl_stations=tfl_stations,
        atco_to_station=atco_to_station,
        lul_line_tokens=lul_lines,
        bus_line_tokens=bus_lines,
        time_window_sec=time_window_sec,
        workers=workers,
    )

    graph.manifest_summary.update(
        {f"count_{k}": str(v) for k, v in {**rail_counts, **txc_counts}.items()}
    )
    return graph, manifest


def apply_transfer_policy(graph: TimetableGraph, policy: TransferPolicy) -> TimetableGraph:
    """Wire policy-derived transfers into a base graph (mutates and returns it)."""
    counts = wire_london_transfers(graph, policy)
    graph.graph_version = f"{graph.graph_version}-{policy.tag()}"
    graph.manifest_summary.update({f"count_{k}": str(v) for k, v in counts.items()})
    return graph


def build_london_multimodal_graph(
    raw_dir: Path,
    service_date: str = "2026-12-18",
    time_window_sec: tuple[int, int] = (17 * 3600, 24 * 3600),
    lul_lines: set[str] | None = None,
    bus_lines: set[str] | None = None,
    transfer_policy: TransferPolicy | None = None,
    workers: int | None = None,
) -> tuple[TimetableGraph, list[FeedArtifactRecord]]:
    """Build the dated multimodal London graph from `data/raw/` without caching."""
    graph, manifest = build_london_base_graph(
        raw_dir, service_date, time_window_sec, lul_lines, bus_lines, workers
    )
    return apply_transfer_policy(graph, transfer_policy or TransferPolicy()), manifest
