"""Experiment 11a: Unison's straight-line walking estimates against OpenStreetMap paths (roadmap 3B).

Unison times a walk between two stops as straight-line distance x 1.3 / 1.25 m/s. This
samples those edges and measures the shortest walkable OSM path between the same two points:

* 12 tiles centred on a seeded random sample of rail stations, plus 4 purposive tiles beside
  the Thames where river and railway barriers are the obvious risk (reported separately);
* every 1.6 km tile's walkable ways fetched once from Overpass (cached under gitignored
  `data/cache/e3_osm/`; OSM data is ODbL and is not committed);
* up to 60 street-walk edges per tile with both ends inside it: each end is snapped to the
  nearest walkable OSM node and the path length found with Dijkstra.

Circuity is (path + snapping) / straight line. An edge with no path within 3x its straight
line plus 300 m inside the tile is reported as a possible barrier crossing.

Usage (repository root):  python experiments/11_walking_interchange/osm_circuity.py --fetch
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
from pathlib import Path
import random
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from unison.ingestion.london import TransferPolicy, haversine_m  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402

HERE = Path(__file__).resolve().parent
CACHE = ROOT / "data/cache/e3_osm"
USER_AGENT = "UnisonTransitResearch/0.4 (+https://github.com/jarems421/unison)"
OVERPASS = "https://overpass-api.de/api/interpreter"
OVERPASS_FALLBACK = "https://overpass.kumi.systems/api/interpreter"
SEED = 20261218
HALF_M = 800.0
MARGIN_M = 300.0
PER_TILE = 60
WALKABLE = {"footway", "pedestrian", "path", "steps", "living_street", "residential", "service", "unclassified",
            "tertiary", "tertiary_link", "secondary", "secondary_link", "primary", "primary_link", "trunk",
            "trunk_link", "cycleway", "track", "corridor", "crossing", "bridleway", "road"}
PURPOSIVE = {"910GLNDNBDE": "London Bridge", "940GZZLUWLO": "Waterloo", "940GZZLUPYB": "Putney Bridge",
             "940GZZDLCUT": "Cutty Sark"}


def bbox(lat: float, lon: float, half: float) -> tuple[float, float, float, float]:
    dlat = half / 111_320.0
    dlon = half / (111_320.0 * math.cos(math.radians(lat)))
    return lat - dlat, lon - dlon, lat + dlat, lon + dlon


def overpass(name: str, box: tuple[float, float, float, float], fetch: bool) -> dict | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{name}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    if not fetch:
        return None
    s, w, n, e = box
    query = f'[out:json][timeout:120];way["highway"]({s:.6f},{w:.6f},{n:.6f},{e:.6f});(._;>;);out body qt;'
    data = urllib.parse.urlencode({"data": query}).encode()
    for attempt, endpoint in enumerate([OVERPASS] * 3 + [OVERPASS_FALLBACK] * 2):
        try:
            req = urllib.request.Request(endpoint, data=data, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=180) as r:
                payload = json.loads(r.read())
            break
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as e:  # overloaded instance
            print(f"  {name}: {endpoint} failed ({e}); retrying", flush=True)
            time.sleep(45 * (attempt + 1))
    else:
        return None
    path.write_text(json.dumps(payload), encoding="utf-8")
    time.sleep(10)  # one query at a time, well inside the usage policy
    return payload


def walk_graph(payload: dict) -> tuple[dict[int, tuple[float, float]], dict[int, list[tuple[int, float]]]]:
    nodes = {el["id"]: (el["lat"], el["lon"]) for el in payload["elements"] if el["type"] == "node"}
    adj: dict[int, list[tuple[int, float]]] = {}
    for el in payload["elements"]:
        if el["type"] != "way":
            continue
        tags = el.get("tags", {})
        if tags.get("highway") not in WALKABLE or tags.get("foot") in ("no", "private") or \
                (tags.get("access") in ("no", "private") and tags.get("foot") not in ("yes", "designated", "permissive")):
            continue
        ns = [n for n in el["nodes"] if n in nodes]
        for a, b in zip(ns, ns[1:]):
            d = haversine_m(*nodes[a], *nodes[b])
            adj.setdefault(a, []).append((b, d))
            adj.setdefault(b, []).append((a, d))
    return nodes, adj


def nearest(nodes, adj, lat: float, lon: float) -> tuple[int, float]:
    best, bd = -1, float("inf")
    for nid in adj:
        d = haversine_m(lat, lon, *nodes[nid])
        if d < bd:
            best, bd = nid, d
    return best, bd


def dijkstra(adj, src: int, dst: int, cutoff: float) -> float | None:
    dist = {src: 0.0}
    heap = [(0.0, src)]
    while heap:
        d, u = heapq.heappop(heap)
        if u == dst:
            return d
        if d > cutoff or d > dist.get(u, float("inf")):
            continue
        for v, w in adj.get(u, ()):
            nd = d + w
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                heapq.heappush(heap, (nd, v))
    return None


def pct(xs: list[float], q: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * (len(xs) - 1)))], 3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    policy = TransferPolicy()
    graph = load_london_graph(policy, verbose=False)
    rng = random.Random(SEED)
    registry = json.loads((ROOT / "experiments/08_benchmark/registry.json").read_text(encoding="utf-8"))
    rail_codes = sorted({r[k] for r in registry["individual"] for k in ("origin", "destination")
                         if not r[k].startswith("490")})
    tiles = [(c, "random") for c in rng.sample(rail_codes, 12)] + [(c, "purposive_river") for c in PURPOSIVE]
    edges = [e for es in graph.transfers_from.values() for e in es
             if e.provenance in ("street_walk_estimate", "rail_to_street_estimate") and e.distance_m]
    rows = []
    for code, kind in tiles:
        st = next((graph.stops[s] for s in graph.resolve_query_stops(code) if graph.stops[s].lat is not None), None)
        if st is None:
            print("not in graph", code)
            continue
        core = bbox(st.lat, st.lon, HALF_M)
        payload = overpass(f"{code}_{int(HALF_M)}", bbox(st.lat, st.lon, HALF_M + MARGIN_M), args.fetch)
        if payload is None:
            print("not fetched", code)
            continue
        nodes, adj = walk_graph(payload)
        inside = [e for e in edges
                  if all(core[0] <= graph.stops[s].lat <= core[2] and core[1] <= graph.stops[s].lon <= core[3]
                         for s in (e.from_stop_id, e.to_stop_id))]
        pairs = {}
        for e in inside:  # one direction per pair; walking is symmetric here
            pairs.setdefault(tuple(sorted((e.from_stop_id, e.to_stop_id))), e)
        sample = rng.sample(sorted(pairs.values(), key=lambda e: (e.from_stop_id, e.to_stop_id)),
                            min(PER_TILE, len(pairs)))
        for e in sample:
            a, b = graph.stops[e.from_stop_id], graph.stops[e.to_stop_id]
            na, da = nearest(nodes, adj, a.lat, a.lon)
            nb, db = nearest(nodes, adj, b.lat, b.lon)
            straight = e.distance_m
            path = dijkstra(adj, na, nb, 3 * straight + MARGIN_M)
            total = None if path is None else path + da + db
            rows.append({"tile": code, "tile_kind": kind, "provenance": e.provenance,
                         "from": e.from_stop_id, "to": e.to_stop_id, "straight_m": round(straight, 1),
                         "snap_m": round(da + db, 1), "path_m": None if total is None else round(total, 1),
                         "circuity": None if total is None else round(total / straight, 3),
                         "unison_walk_sec": e.walk_seconds,
                         "osm_walk_sec_at_1_25": None if total is None else round(total / 1.25)})
        print(f"{code} ({kind}): {len(pairs)} pairs in tile, {len(sample)} sampled, "
              f"{len(adj)} walkable nodes", flush=True)

    summary = {}
    for kind in ("random", "purposive_river", "all"):
        for prov in ("street_walk_estimate", "rail_to_street_estimate", "all"):
            sel = [r for r in rows if (kind == "all" or r["tile_kind"] == kind) and (prov == "all" or r["provenance"] == prov)]
            c = [r["circuity"] for r in sel if r["circuity"] is not None]
            if not sel:
                continue
            summary[f"{kind}/{prov}"] = {
                "n": len(sel), "no_path_in_window": sum(r["circuity"] is None for r in sel),
                "circuity_p10": pct(c, 0.1), "circuity_median": pct(c, 0.5), "circuity_p75": pct(c, 0.75),
                "circuity_p90": pct(c, 0.9), "share_over_1_3": round(sum(x > 1.3 for x in c) / max(1, len(c)), 3),
                "share_over_2": round(sum(x > 2 for x in c) / max(1, len(c)), 3),
                "mean_snap_m": round(statistics.mean(r["snap_m"] for r in sel), 1)}
    by_band = {}
    for lo, hi in ((0, 100), (100, 200), (200, 400), (400, 800)):
        c = [r["circuity"] for r in rows if r["tile_kind"] == "random" and r["circuity"] and lo <= r["straight_m"] < hi]
        by_band[f"{lo}-{hi} m"] = {"n": len(c), "median": pct(c, 0.5), "p90": pct(c, 0.9)}
    report = {"experiment": "11a_osm_circuity", "graph_version": graph.graph_version, "seed": SEED,
              "tiles": [{"code": c, "kind": k} for c, k in tiles], "summary": summary,
              "random_street_walks_by_distance": by_band, "rows": rows,
              "attribution": "Map data (c) OpenStreetMap contributors, ODbL"}
    out = HERE / "results" / "osm_circuity.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    for k, v in summary.items():
        print(k, v)
    print(by_band)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
