"""Fused Greater London multimodal timetable builder (TXC + GB Rail GTFS + NaPTAN + Directed Transfers)."""

from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import json
import math
from pathlib import Path

from unison.ingestion.gtfs import load_gtfs_into_graph
from unison.ingestion.change_times import CHANGES_FILE, ChangeTimes, line_token
from unison.ingestion.change_times import SHEET_URL as CHANGES_URL
from unison.ingestion.interchange_survey import SOURCE_URL as SURVEY_URL
from unison.ingestion.interchange_survey import SURVEY_FILE, load_allowances, norm_line as survey_line
from unison.ingestion.manifest import FeedArtifactRecord, record_artifact
from unison.ingestion.naptan import (
    PINK_VALIDATOR_STATIONS,
    load_naptan_csvs,
    load_tfl_station_hierarchy,
)
from unison.ingestion.txc import ingest_tfl_syndication_bundles
from unison.ingestion.zones import SOURCE_URL, ZONES_FILE, apply_zones, load_zone_table
from unison.models import PROVENANCE_PRECEDENCE, AccessStop, Stop, TimetableGraph, TransferEdge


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
# Bump when wire_london_transfers changes behaviour, so graph versions never collide.
# 2: platforms inherit their parent station's hub (Engineering 3).
# 3: TfL planner interchange allowances applied to platform pairs (Engineering 3).
WIRING_VERSION = 3


CALIBRATED_WALK_MPS = 1.25  # the Engineering 3 street walking speed (the typical walker)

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
    walk_speed_mps: float = 1.25  # CALIBRATED_WALK_MPS
    # Street walk = (straight line x factor + fixed) / speed. Defaults are the Engineering 3 OSM
    # fit (path = 1.2 x straight line + 30 m); ENGINEERING1_POLICY keeps x1.3 for comparisons.
    walk_detour_factor: float = 1.2
    walk_fixed_m: float = 30.0
    # Entrance to platform at a point's own station (platforms within 150 m of it). Kept 0:
    # on the Engineering 3 dev split, 120-240 s made agreement with TfL's planner collapse.
    own_station_access_sec: int = 0
    max_street_walk_m: float = 400.0
    max_rail_street_walk_m: float = 500.0
    max_rail_rail_walk_m: float = 800.0
    # Sensitivity: added to every assumed or estimated station interchange (same station, same
    # hub, assumed table); published feed rules are never shifted.
    interchange_delta_sec: int = 0
    # Engineering 4.6 (interchange reliability): every walking-based change time that is not a
    # published rule (same-stop and same-station defaults, assumed and TfL-planner station times,
    # station access) is multiplied by this, as for a slower walker. Published rules, stay-aboard
    # links and journeys' own walks to and from the street are not scaled here (street walks follow
    # `walk_speed_mps`). 1.0 is the calibrated policy.
    interchange_scale: float = 1.0

    def scaled(self, sec: int) -> int:
        return int(math.ceil(sec * self.interchange_scale))

    def walk_seconds(self, distance_m: float, rail_ends: int) -> int:
        street = (distance_m * self.walk_detour_factor + self.walk_fixed_m) / self.walk_speed_mps
        return int(math.ceil(street)) + self.scaled(rail_ends * self.station_access_sec)

    def tag(self) -> str:
        """Short, complete identity of every policy input, including the assumed interchange
        table, so two graphs built under different assumptions never share a version. A scale of
        1.0 is left out, so the calibrated policy keeps its Engineering 3-4.5 version."""
        fields = {k: v for k, v in self.__dict__.items() if not (k == "interchange_scale" and v == 1.0)}
        payload = json.dumps({"policy": fields, "wiring": WIRING_VERSION,
                              "assumed": sorted((list(k), v) for k, v in ASSUMED_INTERCHANGE_SECONDS.items())},
                             sort_keys=True, default=str)
        digest = hashlib.sha256(payload.encode()).hexdigest()[:8]
        return f"acc{self.station_access_sec}-stn{self.default_same_station_sec}-pol:{digest}"


# Engineering 3 policy. Street walks follow the OSM path-length fit (path = 1.2 x straight line
# + 30 m; experiments/11_walking_interchange, validated on river tiles not used in the fit).
# Own-station access stays 0: on the dev split, any 120-240 s made agreement with TfL collapse
# (46% -> 13-17%). Interchange evidence (TfL planner survey), school terms, hubs and zones are
# graph inputs and apply under every policy.
CALIBRATED_POLICY = TransferPolicy()

# Engineering 4.6: the slower-walker policy (docs/research/16-interchange-reliability.md). Street
# walks at 0.97 m/s, the 15th-percentile walking speed of pedestrians aged 65 and over (Knoblauch et
# al. 1996, via FHWA-RD-98-107), instead of 1.25 m/s; every other walking-based change time scaled by
# the ratio of TfL's planner default speed (about 1.11 m/s, TfL tech forum) to 0.97 m/s. Published
# minimum connection times and stay-aboard links are unchanged. An assumption about whom a change
# should suit, not a measured London distribution.
SLOW_WALKER_MPS = 0.97
TFL_PLANNER_MPS = 1.11  # CALIBRATED_WALK_MPS (1.25) is defined with TransferPolicy
RELIABLE_POLICY = TransferPolicy(walk_speed_mps=SLOW_WALKER_MPS, interchange_scale=TFL_PLANNER_MPS / SLOW_WALKER_MPS)
# Engineering 1-2 walking (straight line x 1.3), named so historical comparisons stay explicit.
# The CLI and the product use the default policy (review: CLI and experiments had diverged).
ENGINEERING1_POLICY = TransferPolicy(walk_detour_factor=1.3, walk_fixed_m=0.0)


def walk_policy_note(policy: TransferPolicy) -> str:
    return (f"x{policy.walk_detour_factor:g}" + (f" + {policy.walk_fixed_m:g} m" if policy.walk_fixed_m else ""))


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
    # A platform belongs to its station's interchange complex: rail platforms (9100...) carry
    # no hub of their own, while their parent station (910G...) has TfL's hub code. Without
    # this, changes between rail and Underground at 287 platforms (West Brompton, Clapham
    # Junction, Liverpool Street, Waterloo...) fell back to street walks (Engineering 3).
    for sid, st in list(graph.stops.items()):
        parent = graph.stops.get(st.parent_station or "")
        if not st.hub_id and parent is not None and parent.hub_id:
            graph.stops[sid] = replace(
                st,
                hub_id=parent.hub_id,
                has_pink_validator=st.has_pink_validator or parent.hub_id in PINK_VALIDATOR_STATIONS,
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

    def add(u: str, v: str, sec: int, prov, cert, note: str, dist: float | None = None,
            typical: int | None = None) -> None:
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
                typical_seconds=typical if typical is not None and typical != sec else None,
            )
        )

    calm = replace(policy, walk_speed_mps=CALIBRATED_WALK_MPS, interchange_scale=1.0)  # the typical walker

    # 1. Same stop. At National Rail stations the published station minimum connection
    #    time (loaded from gb.zip transfers.txt) outranks this default via precedence.
    for st in boardable:
        add(st.stop_id, st.stop_id, policy.scaled(policy.same_stop_sec), "same_platform", "estimated",
            "Default same-stop change buffer", typical=policy.same_stop_sec)
        counts["same_stop"] += 1

    # 2. Platforms of the same station
    for parent, members in by_parent.items():
        assumed = ASSUMED_INTERCHANGE_SECONDS.get((parent, parent))
        base = assumed[0] if assumed else policy.default_same_station_sec
        sec = max(0, policy.scaled(base) + policy.interchange_delta_sec)
        typ = max(0, base + policy.interchange_delta_sec)
        cert = "assumed" if assumed else "estimated"
        note = assumed[1] if assumed else f"Default same-station change ({parent})"
        for u in members:
            for v in members:
                if u != v:
                    add(u, v, sec, "hub_interchange_policy", cert, note, typical=typ)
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
                base = assumed[0] if assumed else 300
                sec = max(0, policy.scaled(base) + policy.interchange_delta_sec)
                cert = "assumed" if assumed else "estimated"
                note = assumed[1] if assumed else f"Default interchange within {hub_id}"
                add(u, v, sec, "hub_interchange_policy", cert, note, typical=max(0, base + policy.interchange_delta_sec))
                counts["same_hub"] += 1

    # 3b. TfL planner evidence for observed changes, between the platforms serving the observed
    #     lines (interchange_survey). A walk TfL showed is its allowance: it outranks every
    #     Unison default and assumption, never a published rule, and is shifted by the
    #     sensitivity delta like other estimates. Upper bounds are applied in step 6.
    planner_pairs: list[tuple[str, str, str, str, int]] = []
    if graph.planner_interchanges:
        serves: dict[str, set[str]] = {}
        for trip in graph.trips.values():
            line = survey_line(trip.line_name)
            for c in trip.calls:
                serves.setdefault(c.stop_id, set()).add(line)
        kids: dict[str, set[str]] = {}
        for sid, st in graph.stops.items():
            if sid in serves:
                kids.setdefault(st.parent_station or sid, set()).add(sid)
                kids.setdefault(sid, set()).add(sid)
        for (kind, fa, fb, la, lb), sec in graph.planner_interchanges.items():
            for u in sorted(u for u in kids.get(fa, ()) if la in serves.get(u, ())):
                for v in sorted(v for v in kids.get(fb, ()) if lb in serves.get(v, ())):
                    if u != v:
                        planner_pairs.append((kind, u, v, f"{fa}->{fb} {la}->{lb}", sec))
    for kind, u, v, label, sec in planner_pairs:
        if kind == "walk":
            add(u, v, max(0, policy.scaled(sec) + policy.interchange_delta_sec), "tfl_planner_model", "estimated",
                f"TfL planner walk {label}", typical=max(0, sec + policy.interchange_delta_sec))
            counts["planner_walk"] = counts.get("planner_walk", 0) + 1

    # 3c. Station change times (change_times): between platforms of one interchange complex. They
    #     replace Unison's defaults and assumptions, and lengthen anything stronger that is shorter.
    #     They never create a change, never shorten a published rule or a TfL planner walk, and never
    #     touch a change on one platform.
    if getattr(graph, "change_times", None):
        times = ChangeTimes(graph.change_times)
        lines_at: dict[str, set[tuple[str, str]]] = {}
        for trip in graph.trips.values():
            if trip.mode != "bus":
                for c in trip.calls:
                    lines_at.setdefault(c.stop_id, set()).add((line_token(trip.mode, trip.line_name), trip.line_name))
        for u, edges in graph.transfers_from.items():
            for i, e in enumerate(edges):
                v = e.to_stop_id
                if u == v or u not in lines_at or v not in lines_at or _station_group(graph.stops[u]) != _station_group(graph.stops[v]):
                    continue
                # Two National Rail (or Overground) lines share one entry; a line with itself does not use it.
                found = [f for a, x in lines_at[u] for b, y in lines_at[v]
                         if (a != b or (x == y) == (a not in ("national rail", "overground")))
                         and (f := times.find(_station_group(graph.stops[u]), a, b))]
                if not found:
                    apart = {a for a, _ in lines_at[u]}.isdisjoint(a for a, _ in lines_at[v])
                    if apart and e.provenance == "hub_interchange_policy":
                        sec = policy.scaled(times.unknown) + policy.interchange_delta_sec
                        edges[i] = replace(e, min_seconds=sec, walk_seconds=sec, certainty="estimated", typical_seconds=None,
                                           notes="No evidence for this change: nine in ten of TfL's values are no longer")
                        counts["change_unknown"] = counts.get("change_unknown", 0) + 1
                    continue
                typical, margin, source = max(found, key=lambda f: f[0] + f[1])
                sec = max(policy.scaled(policy.same_stop_sec), policy.scaled(typical) + margin + policy.interchange_delta_sec)
                if PROVENANCE_PRECEDENCE[e.provenance] < PROVENANCE_PRECEDENCE["tfl_station_values"] and e.board_after_sec >= sec:
                    continue
                edges[i] = TransferEdge(u, v, sec, sec, source, "estimated", notes={
                    "tfl_station_values": "TfL's released maximum for this change (about 2013)",
                    "traveller_timed": "Timed by travellers, 85th percentile",
                    "station_layout_model": f"Predicted from the station layout, plus {margin} s"}[source],
                    typical_seconds=min(sec, max(0, typical + policy.interchange_delta_sec)))
                counts[source] = counts.get(source, 0) + 1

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
                f"{int(dist)} m straight line {walk_policy_note(policy)} + {rail_ends} station access",
                dist,
                typical=calm.walk_seconds(dist, rail_ends),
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

    # 6. TfL made these changes without showing a walk, within the scheduled gap: a Unison
    #    default, assumption or estimate longer than that gap is shortened to it (never a
    #    published rule, never lengthened). A bound never creates a connection Unison lacks:
    #    a gap is not evidence that a path exists (review R4); unmatched bounds are counted.
    for kind, u, v, label, sec in planner_pairs:
        if kind != "bound":
            continue
        bound = max(0, policy.scaled(sec) + policy.interchange_delta_sec)
        cur = next((e for e in graph.transfers_from.get(u, ()) if e.to_stop_id == v), None)
        if cur is None:
            counts["planner_bound_unmatched"] = counts.get("planner_bound_unmatched", 0) + 1
            continue
        if (PROVENANCE_PRECEDENCE[cur.provenance] > PROVENANCE_PRECEDENCE["station_layout_model"]  # only Unison's own defaults
                and cur.board_after_sec > bound):
            add(u, v, bound, "tfl_planner_model", "estimated", f"TfL made {label} within {sec} s (upper bound)",
                typical=max(0, sec + policy.interchange_delta_sec))
            counts["planner_bound"] = counts.get("planner_bound", 0) + 1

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
        walk = policy.own_station_access_sec if (rail and dist <= 150.0) else policy.walk_seconds(dist, 1 if rail else 0)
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
    zones_path = raw_dir / ZONES_FILE
    survey_path = raw_dir / SURVEY_FILE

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

    if zones_path.exists():
        manifest.append(record_artifact("tfl_stoppoint_zones", zones_path, SOURCE_URL, "OGL-v3.0 / TfL"))
    if survey_path.exists():
        manifest.append(record_artifact("tfl_planner_interchanges", survey_path, SURVEY_URL, "OGL-v3.0 / TfL"))

    changes_path = raw_dir / CHANGES_FILE
    if changes_path.exists():
        manifest.append(record_artifact("station_change_times", changes_path, CHANGES_URL, "FOI release, not cleared for republishing"))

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

    # 3. Zones for stations the TfL station export omits (National Rail stations in London)
    zone_counts = {"stops_zoned_from_stoppoint": apply_zones(graph, load_zone_table(zones_path))} \
        if zones_path.exists() else {}
    # 4. TfL planner interchange allowances (applied to platforms when transfers are wired),
    #    only when surveyed for this service date
    if survey_path.exists():
        survey_date = json.loads(survey_path.read_text(encoding="utf-8")).get("date", "")
        if survey_date == service_date.replace("-", ""):
            graph.planner_interchanges = load_allowances(survey_path)
            zone_counts["planner_interchange_observations"] = len(graph.planner_interchanges)
        else:
            graph.note_exception("planner_survey_date_mismatch")
    # 5. Station change times. The walks among them stand in for a survey of this date.
    if changes_path.exists():
        graph.change_times = json.loads(changes_path.read_text(encoding="utf-8"))
        for k, v in graph.change_times["walks"].items():
            graph.planner_interchanges.setdefault(("walk", *k.split("|")), v)
    missing = [n for n, p in ((ZONES_FILE, zones_path), (SURVEY_FILE, survey_path)) if not p.exists()]
    graph.manifest_summary["optional_inputs_missing"] = ",".join(missing) or "none"

    graph.manifest_summary.update(
        {f"count_{k}": str(v) for k, v in {**rail_counts, **txc_counts, **zone_counts}.items()}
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

