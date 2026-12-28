"""The real path of each hop between two stops, for drawing only. Planning never reads it.

    python -m unison.ingestion.track_shapes        # after `unison.cli prepare`

The timetable feeds hold no geometry (the National Rail feed's `shapes.txt` only joins stops with straight
lines). This follows OpenStreetMap: a Tube, DLR, tram, Overground or Elizabeth line hop along the ways of that
line's own route relations, a bus along its own route's roads, and National Rail along the railway. A hop that
cannot be followed (outside the extract, or an implausible detour) is left out, and the map draws it straight.

Needs `pip install osmium` and `data/raw/greater-london.osm.pbf` (Geofabrik). The server needs neither: it only
reads the finished file. Data © OpenStreetMap contributors, ODbL 1.0: the map says so.
"""

from __future__ import annotations

from collections import defaultdict
import heapq
import json
import math
from pathlib import Path

OSM = Path("data/raw/greater-london.osm.pbf")
SHAPES = Path("data/processed/track-shapes.json")
LAT_M, LON_M = 111_195.0, 111_195.0 * math.cos(math.radians(51.5))
CELL = 200.0
Point = tuple[float, float]


def key(mode: str, line: str, a: str, b: str) -> str:
    return f"{mode}|{'' if mode == 'national-rail' else line}|{a}|{b}"


def load(path: Path = SHAPES) -> dict[str, str]:
    """Hop key -> encoded path. Without the file every hop is drawn straight."""
    return json.loads(path.read_text(encoding="utf-8"))["paths"] if path.is_file() else {}


def encode(points: list[Point]) -> str:
    """Google's encoded polyline format, latitude first, five decimals."""
    out, last = [], (0, 0)
    for lat, lon in points:
        now = (round(lat * 1e5), round(lon * 1e5))
        for v in (now[0] - last[0], now[1] - last[1]):
            v = ~(v << 1) if v < 0 else v << 1
            while v >= 32:
                out.append(chr((32 | (v & 31)) + 63))
                v >>= 5
            out.append(chr(v + 63))
        last = now
    return "".join(out)


def simplify(points: list[Point], tolerance: float) -> list[Point]:
    """Douglas-Peucker in metres."""
    keep, stack = {0, len(points) - 1}, [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        (ax, ay), (bx, by) = points[i], points[j]
        dx, dy = bx - ax, by - ay
        length, far, at = dx * dx + dy * dy, tolerance, -1
        for k in range(i + 1, j):
            px, py = points[k]
            t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length)) if length else 0.0
            d = math.hypot(px - ax - t * dx, py - ay - t * dy)
            if d > far:
                far, at = d, k
        if at >= 0:
            keep.add(at)
            stack += [(i, at), (at, j)]
    return [points[k] for k in sorted(keep)]


class Network:
    """Ways as a graph in metres. Long stretches get extra nodes, so a stop can join between bends."""

    def __init__(self, step: float) -> None:
        self.step, self.at, self.edges = step, [], []
        self._ids: dict[int, int] = {}
        self._cells: dict[tuple[int, int], list[int]] = defaultdict(list)

    def _node(self, p: Point) -> int:
        self.at.append(p)
        self.edges.append([])
        self._cells[int(p[0] // CELL), int(p[1] // CELL)].append(len(self.at) - 1)
        return len(self.at) - 1

    def add(self, way: list[tuple[int, Point]], weight: float = 1.0, forward: bool = True, back: bool = True) -> None:
        last = None
        for ref, p in way:
            if ref not in self._ids:
                self._ids[ref] = self._node(p)
            here = self._ids[ref]
            if last is not None and last != here:
                a = self.at[last]
                pieces = max(1, math.ceil(math.dist(a, p) / self.step))
                for i in range(1, pieces + 1):
                    n = here if i == pieces else self._node((a[0] + (p[0] - a[0]) * i / pieces, a[1] + (p[1] - a[1]) * i / pieces))
                    cost = math.dist(self.at[last], self.at[n]) * weight
                    if forward:
                        self.edges[last].append((n, cost))
                    if back:
                        self.edges[n].append((last, cost))
                    last = n
            last = here

    def near(self, p: Point, reach: float) -> dict[int, float]:
        """Nodes a stop at `p` may join at: those about as close as the closest one."""
        n, cx, cy = math.ceil(reach / CELL), int(p[0] // CELL), int(p[1] // CELL)
        found = {i: d for x in range(cx - n, cx + n + 1) for y in range(cy - n, cy + n + 1)
                 for i in self._cells.get((x, y), ()) if (d := math.dist(p, self.at[i])) <= reach}
        closest = min(found.values(), default=0.0)
        return {i: d for i, d in found.items() if d <= closest + 2 * self.step}

    def path(self, a: Point, b: Point, reach: float, longest: float) -> list[Point] | None:
        """The shortest way from near `a` to near `b`, or None when it is longer than `longest`."""
        starts, ends = self.near(a, reach), self.near(b, reach)
        if not starts or not ends:
            return None
        ahead = lambda i: max(0.0, math.dist(self.at[i], b) - reach)  # noqa: E731 - never more than what is left
        cost = {i: 3 * d for i, d in starts.items()}
        before: dict[int, int] = {}
        queue = [(c + ahead(i), i) for i, c in cost.items()]
        heapq.heapify(queue)
        best, finish, done = math.inf, -1, set()
        while queue and queue[0][0] < best:
            _, i = heapq.heappop(queue)
            if i in done:
                continue
            done.add(i)
            if i in ends and cost[i] + 3 * ends[i] < best:
                best, finish = cost[i] + 3 * ends[i], i
            for j, d in self.edges[i]:
                c = cost[i] + d
                if c < cost.get(j, math.inf) and c <= 2 * longest + 6 * reach:
                    cost[j], before[j] = c, i
                    heapq.heappush(queue, (c + ahead(j), j))
        if finish < 0:
            return None
        nodes = [finish]
        while nodes[-1] in before:
            nodes.append(before[nodes[-1]])
        points = [self.at[i] for i in reversed(nodes)]
        return points if length(points) <= longest else None


def length(points: list[Point]) -> float:
    return sum(math.dist(p, q) for p, q in zip(points, points[1:]))


def _oneway(tags: dict[str, str]) -> tuple[bool, bool]:
    """Which ways a bus may go along a road."""
    bus = next((tags[k] for k in ("oneway:bus", "oneway:psv") if k in tags), None)
    rule = bus or tags.get("oneway") or ("yes" if tags.get("junction") == "roundabout" else "no")
    contraflow = bus is None and any(k.startswith(("busway", "bus:lanes")) and "opposite" in v for k, v in tags.items())
    return (True, True) if rule == "no" or contraflow else (False, True) if rule == "-1" else (True, False)


RAILWAYS = {"rail", "subway", "light_rail", "tram", "narrow_gauge"}
KINDS = {"underground": {"subway"}, "dlr": {"light_rail"}, "tram": {"tram"}, "overground": {"train"}, "elizabeth-line": {"train"}, "bus": {"bus"}}


def read(osm: Path) -> tuple[dict, list[tuple[str, str, str, set[int]]]]:
    import osmium as o

    relations, wanted = [], set()
    for r in o.FileProcessor(str(osm), o.osm.RELATION).with_filter(o.filter.KeyFilter("route")):
        kind = r.tags.get("route")
        if kind in ("subway", "light_rail", "tram", "train", "bus"):
            ways = {m.ref for m in r.members if m.type == "w" and not m.role.startswith("platform")}
            relations.append((kind, r.tags.get("ref") or "", r.tags.get("name") or "", ways))
            if kind == "bus":
                wanted |= ways
    ways = {}
    for w in o.FileProcessor(str(osm), o.osm.NODE | o.osm.WAY).with_locations().with_filter(o.filter.EntityFilter(o.osm.WAY)):
        rail = w.tags.get("railway") in RAILWAYS
        if rail or w.id in wanted:
            points = [(n.ref, (n.lon * LON_M, n.lat * LAT_M)) for n in w.nodes if n.location.valid()]
            ways[w.id] = (points, {t.k: t.v for t in w.tags}, rail)
    return ways, relations


def build(graph, osm: Path = OSM) -> dict:
    ways, relations = read(osm)

    def network(ids, step: float, road: bool) -> Network:
        net = Network(step)
        for i in sorted(ids):
            if i in ways:
                points, tags, _ = ways[i]
                if road:
                    net.add(points, 1.0, *_oneway(tags))
                else:  # sidings and crossovers only when nothing else joins up
                    net.add(points, 2.0 if tags.get("service") else 1.0)
        return net

    hops: dict[tuple[str, str], set[tuple[str, str]]] = defaultdict(set)
    for t in graph.trips.values():
        line = "" if t.mode == "national-rail" else t.line_name
        hops[t.mode, line].update((a.stop_id, b.stop_id) for a, b in zip(t.calls, t.calls[1:]))
    railway = network([i for i, w in ways.items() if w[2]], 100.0, False)
    paths, report = {}, {}
    for (mode, line), pairs in sorted(hops.items()):
        road = mode == "bus"
        own = set().union(*(ids for kind, ref, name, ids in relations if kind in KINDS.get(mode, ())
                            and (mode in ("dlr", "tram") or (ref == line if road else line.removesuffix(" line") in (ref, name) or line.removesuffix(" line") in name))))
        nets = ([network(own, 20.0 if road else 50.0, road)] if own else []) + ([] if road else [railway])
        tally = report.setdefault(mode, {"hops": 0, "followed": 0})
        for a, b in sorted(pairs):
            p, q = ((graph.stops[s].lon, graph.stops[s].lat) for s in (a, b))
            tally["hops"] += 1
            if None in p or None in q:
                continue
            p, q = (p[0] * LON_M, p[1] * LAT_M), (q[0] * LON_M, q[1] * LAT_M)
            straight = math.dist(p, q)
            longest = straight * 3 + 500 if road else straight * 1.6 + 500
            found = next((f for n in nets if (f := n.path(p, q, 60.0 if road else 300.0, longest))), None)
            if found and len(found) > 1:
                paths[key(mode, line, a, b)] = encode([(y / LAT_M, x / LON_M) for x, y in simplify(found, 4.0)])
                tally["followed"] += 1
    return {"source": "OpenStreetMap contributors, ODbL 1.0", "report": report, "paths": paths}


def main() -> None:
    from unison.ingestion.snapshot import load_or_build_base_graph

    current = json.loads(Path("data/processed/trial-current.json").read_text(encoding="utf-8"))
    result = build(load_or_build_base_graph(Path(current["raw_dir"]), current["service_date"], tuple(current["window"])))
    SHAPES.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    for mode, t in result["report"].items():
        print(f"{mode}: {t['followed']} of {t['hops']} hops follow the real route")
    print(f"Wrote {SHAPES} ({SHAPES.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
