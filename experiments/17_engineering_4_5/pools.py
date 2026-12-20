"""Registered scenario pools for Engineering 4.5 (P0 step 4), fixed before any heuristic is chosen.

Synthetic scenarios are raw data with no reference to the planner's models, so the independent
oracle (tests/oracle_events.py) and the production adapter read the same facts separately:

    {"id", "stops": {stop: station group}, "trips": {trip: [[stop, arr, dep, pick, drop], ...]},
     "changes": [[from, to, min_sec, walk_sec]],      # directed; a same-stop change only if listed
     "links": [[from_trip, from_call, to_trip, to_call, kind]],   # calls numbered from 1
     "people": [{"id", "origin", "access", "dest", "egress", "ready", "onboard": [trip, next_call] | None,
                 "slack"}],
     "locks": [{"members", "min_shared", "kind": "shared_segment" | "delivery", "recipient"}]}

Families: `tiny` (2-4 people on 4-8 stops, equal clocks, zero rides, links, pick-up and set-down
restrictions, staggered and onboard starts, locks) and `dense` (2-12 people around corridors with
many near-identical departures: controlled ambiguity). Pools: `training` (develop heuristics),
`regression` (fixed checks), `blind` (evaluate once, at P10; nobody external holds the seeds,
so the safeguard is the hash below plus the commit date, not secrecy).

The London blind pool draws new public-station groups and times from the pinned snapshot by
seed, outside the frozen v1 registry, covering all four endpoint patterns, sizes 2-12,
staggered readiness, onboard joins, companion locks and delivery requests.

Usage (repository root):
    python experiments/17_engineering_4_5/pools.py            # write pools.json (synthetic)
    python experiments/17_engineering_4_5/pools.py --london   # also the London blind pool (needs snapshot)
    python experiments/17_engineering_4_5/pools.py --check    # regenerate and compare hashes
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
POOLS = HERE / "pools.json"

SYNTHETIC = {
    "training": {"tiny": range(1000, 1200), "dense": range(2000, 2040), "reach": range(7000, 7200)},
    "regression": {"tiny": range(3000, 3100), "dense": range(4000, 4020), "reach": range(7200, 7300)},
    "blind": {"tiny": range(5000, 5100), "dense": range(6000, 6020), "reach": range(7300, 7400)},
    # Engineering 4.6 (review I2): feasible parties of 5-12, a separate pool so the ones above keep
    # their registered hashes
    "large": {"group": range(8000, 8120)},
}
LONDON_SEED = 20261219


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


# --- synthetic families ---------------------------------------------------------------------


def tiny(seed: int) -> dict:
    rng = random.Random(seed)
    n_stops = rng.randint(4, 8)
    stops = [chr(65 + i) for i in range(n_stops)]
    groups = {s: s for s in stops}
    if rng.random() < 0.2 and n_stops >= 5:  # two stops form one station (hub equivalence)
        a, b = rng.sample(stops, 2)
        groups[b] = groups[a]
    trips: dict[str, list] = {}
    for li in range(rng.randint(2, 4)):
        line = rng.sample(stops, rng.randint(2, min(5, n_stops)))
        for k in range(rng.randint(1, 3)):
            t = rng.randrange(0, 600, 10) + k * rng.choice((0, 20, 60, 120))
            calls = []
            for ci, s in enumerate(line):
                arr = t
                dep = arr + (rng.choice((0, 0, 0, 30)) if 0 < ci < len(line) - 1 else 0)
                pick = int(ci < len(line) - 1 and rng.random() > 0.06)
                drop = int(ci > 0 and rng.random() > 0.06)
                calls.append([s, arr, dep, pick, drop])
                t = dep + rng.choice((0, 60, 120, 200, 300, 400)) if rng.random() < 0.1 else dep + rng.choice(
                    (60, 120, 200, 300, 400))
            trips[f"t{li}{k}"] = calls
    called = {c[0] for calls in trips.values() for c in calls}
    changes = []
    for s in sorted(called):
        if rng.random() < 0.75:
            changes.append([s, s, rng.choice((0, 0, 30, 60, 120)), 0])
    for _ in range(rng.randint(0, 3)):
        a, b = rng.sample(sorted(called), 2)
        w = rng.choice((60, 120, 180, 300))
        changes.append([a, b, w + rng.choice((0, 0, 60)), w])
    links = []
    if rng.random() < 0.3:
        ends = [(t, len(c), c[-1]) for t, c in trips.items()]
        for t, n, last in ends:
            for u, calls in trips.items():
                if u != t and calls[0][0] == last[0] and calls[0][2] >= last[1] and len(links) < 2:
                    links.append([t, n, u, 1, "continuation"])
    people = []
    for i in range(rng.randint(2, 4)):
        o, d = rng.sample(sorted(called), 2)
        onboard = None
        if rng.random() < 0.12:
            t = rng.choice(sorted(trips))
            calls = trips[t]
            if len(calls) >= 3:
                nxt = rng.randint(2, len(calls))
                onboard = [t, nxt]
        people.append({"id": f"p{i}", "origin": None if onboard else o, "access": 0 if onboard else rng.choice((0, 0, 60)),
                       "dest": d, "egress": rng.choice((0, 0, 0, 90)), "ready": rng.randrange(0, 300, 10),
                       "onboard": onboard, "slack": rng.choice((600, 900))})
    if any(p["onboard"] for p in people):
        on = [p for p in people if p["onboard"]]
        moment = trips[on[0]["onboard"][0]][on[0]["onboard"][1] - 2][2]  # departure of the movement in progress
        for p in people:
            p["ready"] = moment if p["onboard"] else max(p["ready"], moment)
        for p in on[1:]:
            p["onboard"] = None
            p["origin"] = p["origin"] or sorted(called)[0]
    locks = []
    if rng.random() < 0.3:
        a, b = rng.sample([p["id"] for p in people], 2)
        kind = rng.choice(("shared_segment", "shared_segment", "delivery"))
        locks.append({"members": [a, b], "min_shared": rng.choice((60, 120, 300)), "kind": kind,
                      "recipient": b if kind == "delivery" else None})
    return {"id": f"tiny-{seed}", "stops": groups, "trips": trips, "changes": changes, "links": links,
            "people": people, "locks": locks}


def dense(seed: int) -> dict:
    rng = random.Random(seed)
    corridor = [f"C{i}" for i in range(rng.randint(4, 7))]
    branches = {s: [f"{s}b{j}" for j in range(rng.randint(0, 2))] for s in corridor}
    stops = {s: s for s in corridor}
    for bs in branches.values():
        stops.update({b: b for b in bs})
    trips: dict[str, list] = {}
    n = rng.randint(4, 24)
    gap = rng.choice((20, 30, 60))
    for k in range(n):
        t = 100 + k * gap
        calls = []
        for ci, s in enumerate(corridor):
            calls.append([s, t, t, int(ci < len(corridor) - 1), int(ci > 0)])
            t += rng.choice((240, 300)) if k % 3 else 270
        trips[f"r{k:02d}"] = calls
    for s, bs in branches.items():
        for j, b in enumerate(bs):
            for k in range(rng.randint(1, 3)):
                t = 500 + rng.randrange(0, 1200, 30)
                trips[f"f{s}{j}{k}"] = [[s, t, t, 1, 0], [b, t + rng.randint(180, 480), 0, 0, 1]]
                trips[f"f{s}{j}{k}"][1][2] = trips[f"f{s}{j}{k}"][1][1]
    changes = [[s, s, rng.choice((0, 60, 120)), 0] for s in sorted(stops)]
    people = []
    size = rng.randint(2, 12)
    ends = [s for s in sorted(stops) if s not in corridor[:1]]
    for i in range(size):
        oi = rng.randint(0, len(corridor) - 2)
        dest = rng.choice([s for s in ends if s not in corridor[:oi + 1]] or ends)
        people.append({"id": f"p{i:02d}", "origin": corridor[oi], "access": 0, "dest": dest,
                       "egress": rng.choice((0, 0, 60)), "ready": rng.randrange(0, 600, 30), "onboard": None,
                       "slack": rng.choice((600, 900))})
    locks = []
    if rng.random() < 0.35:
        k = rng.randint(2, min(4, size))
        members = rng.sample([p["id"] for p in people], k)
        kind = rng.choice(("shared_segment", "delivery"))
        locks.append({"members": members, "min_shared": rng.choice((120, 300, 600)), "kind": kind,
                      "recipient": members[-1] if kind == "delivery" else None})
    return {"id": f"dense-{seed}", "stops": stops, "trips": trips, "changes": changes, "links": [],
            "people": people, "locks": locks}


def reach(seed: int) -> dict:
    """Like `tiny`, but each person starts and ends on actual calls of a trip (sometimes changing
    once onto another trip at a listed change), so most scenarios are reachable and share
    vehicles. Added 19 December 2026 after the first sweep: 151 of 200 `tiny` training
    scenarios had an unreachable person, leaving too few scored cases. No heuristic had been
    chosen from any pool when it was registered."""
    rng = random.Random(seed)
    stops = [chr(65 + i) for i in range(rng.randint(5, 9))]
    groups = {s: s for s in stops}
    if rng.random() < 0.2:
        a, b = rng.sample(stops, 2)
        groups[b] = groups[a]
    trips: dict[str, list] = {}
    for li in range(rng.randint(3, 5)):
        line = rng.sample(stops, rng.randint(3, min(5, len(stops))))
        start = rng.randrange(0, 400, 10)
        for k in range(rng.randint(1, 3)):
            t = start + k * rng.choice((60, 120, 240))
            calls = []
            for ci, s in enumerate(line):
                dwell = rng.choice((0, 0, 0, 30)) if 0 < ci < len(line) - 1 else 0
                calls.append([s, t, t + dwell, int(ci < len(line) - 1 and rng.random() > 0.05),
                              int(ci > 0 and rng.random() > 0.05)])
                t += dwell + (0 if rng.random() < 0.06 else rng.choice((60, 120, 180, 240, 300)))
            trips[f"t{li}{k}"] = calls
    called = sorted({c[0] for calls in trips.values() for c in calls})
    changes = {(s, s): rng.choice((0, 0, 30, 60, 120)) for s in called if rng.random() < 0.85}
    walks = []
    for _ in range(rng.randint(0, 2)):
        a, b = rng.sample(called, 2)
        if (a, b) not in {(x[0], x[1]) for x in walks}:
            w = rng.choice((60, 120, 180))
            walks.append([a, b, w + rng.choice((0, 60)), w])
    links = []
    for t, calls in sorted(trips.items()):
        for u, cu in sorted(trips.items()):
            if u != t and cu[0][0] == calls[-1][0] and cu[0][2] >= calls[-1][1] and rng.random() < 0.15:
                links.append([t, len(calls), u, 1, "continuation"])
    people = []
    names = sorted(trips)
    for i in range(rng.randint(2, 4)):
        t = rng.choice(names)
        calls = trips[t]
        a = rng.randrange(0, len(calls) - 1)
        b = rng.randrange(a + 1, len(calls))
        dest = calls[b][0]
        if rng.random() < 0.4:  # change once onto a trip leaving that stop later
            onward = [(u, j) for u in names if u != t for j, c in enumerate(trips[u][:-1])
                      if c[0] == calls[b][0] and c[2] >= calls[b][1]]
            if onward:
                u, j = rng.choice(onward)
                dest = trips[u][rng.randrange(j + 1, len(trips[u]))][0]
                changes.setdefault((calls[b][0], calls[b][0]), rng.choice((0, 60)))
        if dest == calls[a][0]:
            continue
        people.append({"id": f"p{len(people)}", "origin": calls[a][0], "access": rng.choice((0, 0, 0, 60)),
                       "dest": dest, "egress": rng.choice((0, 0, 0, 90)),
                       "ready": max(0, calls[a][2] - rng.choice((0, 30, 120, 300))), "onboard": None,
                       "slack": rng.choice((600, 900))})
    if len(people) >= 2 and rng.random() < 0.12:  # the first person is already aboard
        t = rng.choice(names)
        calls = trips[t]
        n = rng.randint(2, len(calls))
        moment = rng.randint(calls[n - 2][1], calls[n - 1][1])
        people[0].update({"origin": None, "access": 0, "onboard": [t, n], "ready": moment})
        if people[0]["dest"] == calls[n - 1][0] or all(c[0] != people[0]["dest"] for c in calls[n - 1:]):
            people[0]["dest"] = calls[-1][0] if calls[-1][0] != calls[n - 2][0] else calls[n - 1][0]
        for p in people[1:]:
            p["ready"] = max(p["ready"], moment)
    locks = []
    if len(people) >= 2 and rng.random() < 0.35:
        a, b = rng.sample([p["id"] for p in people], 2)
        kind = rng.choice(("shared_segment", "shared_segment", "final_ride", "station_handoff", "delivery"))
        locks.append({"members": [a, b], "min_shared": rng.choice((60, 120, 300)), "kind": kind,
                      "recipient": b if kind != "shared_segment" else None})
    return {"id": f"reach-{seed}", "stops": groups, "trips": trips,
            "changes": [[a, b, m, 0] for (a, b), m in sorted(changes.items())] + walks, "links": links,
            "people": people, "locks": locks}


def group(seed: int) -> dict:
    """Feasible larger parties with small known products (Engineering 4.6, review I2: no scored
    scenario had more than four people). Registered 21 December 2026 before it was evaluated; the
    pools above are unchanged.

    Two trunk vehicles T1 and T2 run S0..S6 a headway apart. People start at S0..S3; some are ready
    only after T1 has left their stop, so only T2 serves them (staggered readiness). Destinations:
    S6 (shared), E (change at S4 onto branch U, or at S5 onto a later branch U2 where that change
    is sometimes prohibited) or F (staying aboard T1 through its continuation into T1b at S6, only
    for people who can catch T1). Everyone is reachable by construction and has at most a few
    paths, so parties of 5 to 12 are enumerable. One to three companion requirements: shared riding
    (total or continuous; pairs or triples, sometimes overlapping, some impossible on purpose) or a
    final ride together."""
    rng = random.Random(seed)
    n = rng.randint(5, 12)
    stops = [f"S{i}" for i in range(7)]
    t1 = [100]
    for _ in range(6):
        t1.append(t1[-1] + rng.choice((60, 120, 180, 240)))
    headway = rng.choice((180, 300, 420))
    t2 = [x + headway for x in t1]
    trips = {"T1": [[st, t, t, 1, 1] for st, t in zip(stops, t1)],
             "T2": [[st, t, t, 1, 1] for st, t in zip(stops, t2)]}
    u = t2[4] + rng.choice((60, 120))
    trips["U"] = [["S4", u, u, 1, 0], ["E", u + 600, u + 600, 0, 1]]
    u2 = t2[5] + rng.choice((60, 120))
    trips["U2"] = [["S5", u2, u2, 1, 0], ["E", u2 + 540, u2 + 540, 0, 1]]
    trips["T1b"] = [["S6", t1[6] + 30, t1[6] + 30, 1, 1], ["F", t1[6] + 630, t1[6] + 630, 0, 1]]
    trips["T1"][-1][3] = 0  # T1 ends at S6 (riders through to F stay aboard by the link)
    changes = [["S4", "S4", 60, 0], ["S5", "S5", 60, 0], ["S6", "S6", 60, 0]]
    prohibited = [["S5", "S5"]] if rng.random() < 0.5 else []
    people = []
    for i in range(n):
        o = rng.randrange(0, 4)
        late = rng.random() < 0.35
        ready = t1[o] + 1 if late else 0
        dest = rng.choice(("S6", "S6", "E", "F") if not late else ("S6", "S6", "E"))
        people.append({"id": f"p{i:02d}", "origin": stops[o], "access": 0, "dest": dest, "egress": 0,
                       "ready": ready, "onboard": None, "slack": rng.choice((600, 900))})
    locks = []
    ids = [x["id"] for x in people]
    for _ in range(rng.randint(1, 3)):
        members = rng.sample(ids, rng.choice((2, 2, 3)))
        same_dest = len({x["dest"] for x in people if x["id"] in members}) == 1
        kind = "final_ride" if same_dest and rng.random() < 0.3 else "shared_segment"
        lk = {"members": members, "min_shared": rng.choice((60, 300, 900)), "kind": kind,
              "recipient": members[-1] if kind == "final_ride" else None}
        if kind == "shared_segment" and rng.random() < 0.5:
            lk["measure"] = "continuous"
        locks.append(lk)
    return {"id": f"group-{seed}", "stops": {st: st for st in (*stops, "E", "F")}, "trips": trips,
            "changes": changes, "prohibited": prohibited,
            "links": [["T1", 7, "T1b", 1, "continuation"]], "people": people, "locks": locks}


FAMILIES = {"tiny": tiny, "dense": dense, "reach": reach, "group": group}


def scenarios(pool: str) -> list[dict]:
    return [FAMILIES[f](s) for f, seeds in SYNTHETIC[pool].items() for s in seeds]


# --- London blind pool ------------------------------------------------------------------------


def london_pool(seed: int = LONDON_SEED) -> dict:
    """New public-station groups on the pinned snapshot, outside registry v1. Station choice uses
    the timetable (people along one line, branches after a common trunk), never the planner."""
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "experiments/08_benchmark"))
    import generate as g8  # noqa: PLC0415
    from unison.ingestion.london import CALIBRATED_POLICY  # noqa: PLC0415
    from unison.ingestion.snapshot import load_london_graph  # noqa: PLC0415
    from unison.models import format_clock_hhmm  # noqa: PLC0415

    g = load_london_graph(CALIBRATED_POLICY, verbose=False)
    st, _ = g8.stations(g)
    code_of = {}
    for code in st:
        for sid in g.resolve_query_stops(code):
            code_of[sid] = code
    rng = random.Random(seed)
    v1 = json.loads((ROOT / "experiments/08_benchmark/registry.json").read_text(encoding="utf-8"))
    used_times = {x["time"] for x in v1["groups"]}
    rail = sorted((t for t in g.trips.values() if t.mode != "bus" and len(t.calls) >= 8
                   and 17 * 3600 + 30 * 60 <= t.calls[0].departure_sec <= 22 * 3600), key=lambda t: t.trip_id)

    def stations_on(trip) -> list[tuple[str, int, int]]:
        out, seen = [], set()
        for c in trip.calls:
            code = code_of.get(c.stop_id)
            if code and code not in seen:
                seen.add(code)
                out.append((code, c.seq, c.departure_sec))
        return out

    def time_near(t: int) -> str:
        while True:
            s = format_clock_hhmm(t - rng.randrange(120, 900, 30)) + ":00"
            if s not in used_times:
                return s

    groups = []
    patterns = ["converging-same-destination", "converging-different-destinations", "common-origin-branches",
                "mixed-endpoints"]
    sizes = [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 2, 3, 4, 6, 8]
    for i, size in enumerate(sizes):
        pattern = patterns[i % 4]
        line: list = []
        while len(line) < 6:  # redraw until the trunk has enough distinct stations
            trip = rng.choice(rail)
            line = stations_on(trip)
        travellers = []
        far = line[len(line) // 2:]
        for k in range(size):
            if pattern == "common-origin-branches":
                o = line[0]
            else:
                o = line[rng.randrange(0, max(1, len(line) // 2))]
            if pattern == "converging-same-destination":
                d = line[-1]
            elif pattern == "mixed-endpoints" and k % 2:
                d = line[-1]
            else:
                d = rng.choice(far)
                if rng.random() < 0.5:  # some leave the line for another station nearby
                    d = (rng.choice([s for s in st.values() if g8.dist(s, st[d[0]]) < 4000 and s["code"] != o[0]]
                                    or [st[d[0]]])["code"], 0, 0)
            if d[0] == o[0]:
                d = line[-1] if o[0] != line[-1][0] else line[-2]
            travellers.append({"id": chr(65 + k), "origin": o[0], "destination": d[0],
                               "ready_offset_sec": rng.choice((0, 0, 60, 180, 300, 600))})
        when = time_near(line[0][2])
        locks = []
        if rng.random() < 0.3 and size >= 3:
            a, b = rng.sample([t["id"] for t in travellers], 2)
            locks.append({"travellers": [a, b], "mode": rng.choice(("shared_segment", "escort_to_destination")),
                          "escorted": b, "min_shared_sec": 600})
            if locks[0]["mode"] == "shared_segment":
                locks[0]["escorted"] = None
        if i % 5 == 4:  # someone already aboard the trunk trip at the request moment
            k = rng.randrange(0, size)
            mid = line[len(line) // 3]
            travellers[k] = {"id": travellers[k]["id"], "onboard": {"trip_id": trip.trip_id,
                                                                     "next_call_seq": mid[1]},
                             "destination": travellers[k]["destination"], "ready_offset_sec": 0}
            when = format_clock_hhmm(mid[2] - 60) + ":30"
            for t in travellers:
                t["ready_offset_sec"] = 0 if "onboard" in t else t["ready_offset_sec"]
        groups.append({"id": f"B{len(groups) + 1:02d}", "split": "blind", "pattern": pattern, "time": when,
                       "travellers": travellers, "locks": locks})
    return {"pool": "unison-london-blind-e45-v1", "seed": seed, "graph_version": g.graph_version,
            "generator": "experiments/17_engineering_4_5/pools.py", "groups": groups}


def generator_hash() -> str:
    return hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--london", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    reg = {"synthetic": {p: {"families": {f: [s.start, s.stop] for f, s in fam.items()},
                             "count": sum(len(s) for s in fam.values()), "sha256": digest(scenarios(p))}
                         for p, fam in SYNTHETIC.items()}}
    if args.check:
        old = json.loads(POOLS.read_text(encoding="utf-8"))
        for p, v in reg["synthetic"].items():
            assert old["synthetic"][p]["sha256"] == v["sha256"], f"synthetic pool {p} no longer matches its hash"
        print("synthetic pools match their registered hashes")
        return
    if args.london:
        lp = london_pool()
        (HERE / "london_blind.json").write_text(json.dumps(lp, indent=1), encoding="utf-8")
        reg["london_blind"] = {"file": "london_blind.json", "groups": len(lp["groups"]), "sha256": digest(lp)}
    elif POOLS.exists():
        old = json.loads(POOLS.read_text(encoding="utf-8"))
        if "london_blind" in old:
            reg["london_blind"] = old["london_blind"]
    reg["generator_sha256_at_registration"] = generator_hash()
    POOLS.write_text(json.dumps(reg, indent=1), encoding="utf-8")
    print(json.dumps(reg, indent=1))


if __name__ == "__main__":
    main()
