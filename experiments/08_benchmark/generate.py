"""Engineering 3 benchmark registry (roadmap 3D): stratified requests, generated once.

Writes `registry.json` from the v7 London snapshot with a fixed seed. The registry was
committed before any comparison was run, and no request was chosen or dropped by looking at
a result. Calibration may only use the `dev` split; `heldout` is for evaluation.

* Individual requests (`individual`): station-to-station requests stratified by straight-line
  distance band and departure-time band, plus requests with bus-stop endpoints. Endpoints are
  ATCO codes that TfL's Journey Planner accepts, so both planners answer the same question.
* Group scenarios (`groups`): common origin (2-4 people), different origins meeting at one
  destination, large groups (6-12), strict companion requirements, and travellers already
  aboard a train (the cases Engineering 2.1 found missing from the London scenarios).

Usage (repository root, snapshot built):
    python experiments/08_benchmark/generate.py
"""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from unison.fares import _stop_zones  # noqa: E402
from unison.ingestion.london import TransferPolicy, haversine_m  # noqa: E402
from unison.ingestion.snapshot import load_london_graph  # noqa: E402
from unison.models import format_clock_hhmm  # noqa: E402

SEED = 20261218
CENTRE = (51.5073, -0.1276)  # Charing Cross
RADIUS_M = 22_000
DISTANCE_BANDS = ((1500, 4000), (4000, 8000), (8000, 15000), (15000, 25000))
TIME_BANDS = ((17 * 3600 + 15 * 60, 19 * 3600), (19 * 3600, 21 * 3600), (21 * 3600, 22 * 3600 + 15 * 60))
PER_CELL = 9
BUS_REQUESTS = 40
HERE = Path(__file__).resolve().parent


def split_of(item_id: str) -> str:
    return "dev" if int(hashlib.sha1(item_id.encode()).hexdigest(), 16) % 3 == 0 else "heldout"


def stations(g):
    """Parent stations with boardable stops: name, position, zones and the modes serving them."""
    modes: dict[str, set[str]] = defaultdict(set)
    for tr in g.trips.values():
        for c in tr.calls:
            modes[c.stop_id].add(tr.mode)
    kids: dict[str, list[str]] = defaultdict(list)
    for sid in modes:
        st = g.stops.get(sid)
        if st and st.parent_station and st.mode_hint != "bus":
            kids[st.parent_station].append(sid)
    out = {}
    for code, children in kids.items():
        pts = [(g.stops[k].lat, g.stops[k].lon) for k in children if g.stops[k].lat is not None]
        if not pts:
            continue
        lat, lon = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        if haversine_m(lat, lon, *CENTRE) > RADIUS_M:
            continue
        parent = g.stops.get(code)
        name = (parent.name if parent else g.stops[children[0]].name)
        zones = next((z for z in (_stop_zones(g, k) for k in children) if z), ())
        out[code] = {"code": code, "name": name, "lat": round(lat, 6), "lon": round(lon, 6),
                     "zones": list(zones), "modes": sorted(set().union(*(modes[k] for k in children)))}
    return out, modes


def bus_stops(g, modes):
    out = []
    for sid, ms in modes.items():
        st = g.stops.get(sid)
        if ms == {"bus"} and st and st.lat is not None and haversine_m(st.lat, st.lon, *CENTRE) <= RADIUS_M:
            out.append({"code": sid, "name": st.name, "lat": st.lat, "lon": st.lon, "zones": [], "modes": ["bus"]})
    return sorted(out, key=lambda s: s["code"])


def dist(a, b) -> float:
    return haversine_m(a["lat"], a["lon"], b["lat"], b["lon"])


def pick_pair(rng, pool_o, pool_d, band):
    for _ in range(5000):
        o = rng.choice(pool_o)
        cands = [d for d in pool_d if band[0] <= dist(o, d) < band[1] and d["code"] != o["code"]]
        if cands:
            return o, rng.choice(cands)
    raise RuntimeError("no pair in band")


def request(rid, o, d, t, kind, band) -> dict:
    return {"id": rid, "split": split_of(rid), "kind": kind, "origin": o["code"], "origin_name": o["name"],
            "destination": d["code"], "destination_name": d["name"], "depart": format_clock_hhmm(t) + ":00",
            "distance_m": round(dist(o, d)), "distance_band": f"{band[0] // 1000}-{band[1] // 1000} km",
            "origin_zones": o["zones"], "destination_zones": d["zones"],
            "origin_modes": o["modes"], "destination_modes": d["modes"]}


def main() -> None:
    g = load_london_graph(TransferPolicy(), verbose=False)
    rng = random.Random(SEED)
    st, modes = stations(g)
    pool = sorted(st.values(), key=lambda s: s["code"])
    buses = bus_stops(g, modes)

    individual = []
    n = 0
    for band in DISTANCE_BANDS:
        for lo, hi in TIME_BANDS:
            for _ in range(PER_CELL):
                o, d = pick_pair(rng, pool, pool, band)
                n += 1
                individual.append(request(f"I{n:03d}", o, d, rng.randrange(lo, hi, 60), "station-station", band))
    for i in range(BUS_REQUESTS):
        band = (1000, 5000) if i % 2 == 0 else (2000, 8000)
        pools = (buses, buses) if i % 2 == 0 else (pool, buses)
        o, d = pick_pair(rng, pools[0], pools[1], band)
        lo, hi = TIME_BANDS[i % 3]
        n += 1
        individual.append(request(f"I{n:03d}", o, d, rng.randrange(lo, hi, 60),
                                  "bus-bus" if i % 2 == 0 else "station-bus", band))

    groups = []

    def add(gid, pattern, travellers, time, locks=()):
        groups.append({"id": gid, "split": split_of(gid), "pattern": pattern, "time": format_clock_hhmm(time) + ":00",
                       "travellers": travellers, "locks": [dict(lk) for lk in locks]})

    def near(o, lo, hi, k, exclude=()):
        cands = [d for d in pool if lo <= dist(o, d) < hi and d["code"] not in exclude and d["code"] != o["code"]]
        return rng.sample(cands, k)

    gid = 0
    for k in (2, 2, 3, 3, 4, 2, 3, 4, 2, 3, 4, 3, 2, 4):  # common origin
        o = rng.choice(pool)
        dests = near(o, 3000, 15000, k)
        gid += 1
        add(f"G{gid:02d}", "common-origin", [{"id": chr(65 + i), "origin": o["code"], "destination": d["code"]}
                                             for i, d in enumerate(dests)], rng.randrange(17 * 3600 + 30 * 60, 21 * 3600 + 30 * 60, 60))
    for k in (2, 2, 3, 2, 3, 3):  # different origins, one destination
        d = rng.choice(pool)
        origins = near(d, 3000, 12000, k)
        gid += 1
        add(f"G{gid:02d}", "meet-at-destination", [{"id": chr(65 + i), "origin": o["code"], "destination": d["code"]}
                                                   for i, o in enumerate(origins)], rng.randrange(17 * 3600 + 30 * 60, 21 * 3600 + 30 * 60, 60))
    for k in (6, 8, 10, 12):  # large common-origin groups
        o = rng.choice(pool)
        dests = near(o, 3000, 15000, k)
        gid += 1
        add(f"G{gid:02d}", "large-group", [{"id": chr(65 + i), "origin": o["code"], "destination": d["code"]}
                                           for i, d in enumerate(dests)], rng.randrange(17 * 3600 + 30 * 60, 21 * 3600, 60))
    for mode in ("shared_segment", "shared_segment", "escort_to_destination"):  # strict requirements
        o = rng.choice(pool)
        dests = near(o, 4000, 12000, 3)
        gid += 1
        lock = {"travellers": ["A", "B"], "mode": mode, "min_shared_sec": 600}
        if mode == "escort_to_destination":
            lock["escorted"] = "B"
        add(f"G{gid:02d}", f"strict-{mode}", [{"id": chr(65 + i), "origin": o["code"], "destination": d["code"]}
                                             for i, d in enumerate(dests)], rng.randrange(17 * 3600 + 30 * 60, 21 * 3600, 60),
            locks=[lock])
    # Already aboard: A rides a real Underground train at the request time; B waits at a later
    # call of that train, so B could join A.
    tube = sorted((t for t in g.trips.values() if t.mode == "underground" and len(t.calls) >= 8), key=lambda t: t.trip_id)
    made = 0
    while made < 3:
        tr = rng.choice(tube)
        i = rng.randrange(1, len(tr.calls) - 5)
        ask = tr.calls[i - 1].departure_sec + 30
        if not (17 * 3600 + 30 * 60 <= ask <= 21 * 3600 + 30 * 60) or tr.calls[i].arrival_sec <= ask:
            continue
        stops_after = [c.stop_id for c in tr.calls[i + 1:]]
        par = [g.stops[s].parent_station for s in stops_after if g.stops[s].parent_station in st]
        if len(par) < 3:
            continue
        b_origin = par[0]
        a_dest, b_dest = rng.sample([d["code"] for d in near(st[par[-1]], 2000, 12000, 6)], 2)
        gid += 1
        made += 1
        groups.append({"id": f"G{gid:02d}", "split": split_of(f"G{gid:02d}"), "pattern": "onboard-join",
                       "time": format_clock_hhmm(ask) + ":" + f"{ask % 60:02d}",
                       "travellers": [{"id": "A", "onboard": {"trip_id": tr.trip_id, "next_call_seq": tr.calls[i].seq},
                                       "destination": a_dest},
                                      {"id": "B", "origin": b_origin, "destination": b_dest}],
                       "locks": []})

    out = {"registry": "unison-london-benchmark-v1", "graph_version": g.graph_version, "service_date": g.service_date,
           "seed": SEED, "generator": "experiments/08_benchmark/generate.py",
           "notes": "Generated once before any comparison. Calibrate on 'dev' only.",
           "individual": individual, "groups": groups}
    (HERE / "registry.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"{len(individual)} requests ({sum(r['split'] == 'dev' for r in individual)} dev), "
          f"{len(groups)} groups ({sum(x['split'] == 'dev' for x in groups)} dev), {len(pool)} stations, {len(buses)} bus stops")


if __name__ == "__main__":
    main()
