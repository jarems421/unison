"""Independent raw-event reference for small collective journeys (Engineering 4.5, P1).

Standard library only. It reads the raw scenario format of
experiments/17_engineering_4_5/pools.py and shares no code with the planner: no graph build,
profiles, pricing, dominance, replay or history projection. It must never be used as a solver.

Contract implemented here, from the written definitions (validation protocol, "Independent
oracle"; Engineering 4.5 report, "Companion contracts"):

* A path is a word of actions from the request state to an actual destination: `start`
  (ready at the origin after any access walk) or `onboard` (the movement in progress), at most
  one `change` before the first boarding, `board`, `ride` (one movement: a dated trip between two
  consecutive calls), `link` (stay seated onto a named continuation, division or join), `alight`,
  then a finish (`egress`, or `walk` along a change edge then `egress`) or one `change` and
  another boarding. Waiting is implicit. A same-stop change exists only where it is listed.
  Boarding after a change needs max(minimum, walk). Each movement is used at most once, so
  zero-time cycles cannot repeat a movement or invent time. Pick-up and set-down rights apply;
  staying aboard or following a link needs neither.
* A link is usable only between calls of one station group whose onward call departs no earlier
  than the arrival; anything else is ignored and counted (`invalid_links`).
* An onboard state names the next call n of a trip: valid when n is not the first call and the
  request clock lies within [arrival at call n-1, arrival at call n]. The movement in progress
  counts from the request clock.
* Duplicate directed changes: the larger minimum binds (then the larger walk).
* Shared time of a movement is its duration clipped at each rider's readiness, counted once per
  rider when two or more ride it (accompanied person-seconds).
* Continuity of a pair: maximal chains of movements both ride, consecutive on one trip or across
  a link both follow; a change interrupts it. Dwell is excluded (movements are departure to
  arrival).
* History policy `elementary`: a person's path may not return to a station group it has left,
  unless every one of their earliest-arrival paths does so. After a delivery the escort's
  onward journey starts a new history (the agreed return leg).
* Locks (`members`, `min_shared`, `kind`, `recipient`, optional `extra`):
    shared_segment   movements all members ride total at least min_shared seconds;
    final_ride       that, and every member rides the recipient's final movement (the weaker
                     relation Engineering 4 implemented under the name escort_to_destination);
    station_handoff  final_ride, and every escort alights from that same call with the recipient
                     (and does not board that trip again there: that would be staying aboard);
    delivery         station_handoff, and every escort accompanies the recipient to the
                     destination: either finishing with the same final walk and egress, or a
                     `deliver` action of twice the recipient's alight-to-arrival time that
                     returns the escort to that stop, after which they travel on.
  Escorts of a lock with `extra` get that much more allowance (knowingly accepted extra time).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from itertools import product

HORIZON = 7200


class Aborted(Exception):
    """An enumeration exceeded its cap: the result is unscored, never a negative claim."""


@dataclass(frozen=True)
class Path:
    arrival: int
    word: tuple
    moves: tuple  # ((trip, call index), ...) in riding order
    groups: tuple  # station groups visited, for the history policy


@dataclass
class OracleResult:
    complete: bool
    reason: str = ""
    earliest: dict = field(default_factory=dict)
    deadlines: dict = field(default_factory=dict)
    paths: dict = field(default_factory=dict)  # person -> list[Path] within their deadline
    all_paths: dict = field(default_factory=dict)  # person -> list[Path] within the horizon
    physical: int = 0
    admissible: list = field(default_factory=list)  # list[Joint]
    eliminated: Counter = field(default_factory=Counter)
    vectors: dict = field(default_factory=dict)  # objective vector -> list of witnesses (Joint)
    front: set = field(default_factory=set)
    invalid_links: int = 0
    unsupported: str = ""


@dataclass(frozen=True)
class Joint:
    paths: tuple  # Path per person, in scenario order
    arrivals: tuple
    accompanied: int
    full_party: int
    continuous: dict  # (a, b) -> longest uninterrupted co-riding seconds

    @property
    def vector(self) -> tuple:
        return (*self.arrivals, -self.accompanied)


class Scenario:
    def __init__(self, raw: dict) -> None:
        self.raw = raw
        self.group = dict(raw["stops"])
        self.trips = {t: [tuple(c) for c in calls] for t, calls in raw["trips"].items()}
        for calls in self.trips.values():
            for s, *_ in calls:
                self.group.setdefault(s, s)
        prohibited = {tuple(x) for x in raw.get("prohibited", ())}
        best: dict[tuple[str, str], tuple[int, int]] = {}
        for u, w, m, wk in raw.get("changes", ()):
            self.group.setdefault(u, u)  # a stop named only by a change is still a stop
            self.group.setdefault(w, w)
            if (u, w) in prohibited:
                continue
            best[(u, w)] = max(best.get((u, w), (m, wk)), (m, wk))
        self.changes: dict[str, list[tuple[str, int, int]]] = {}
        for (u, w), (m, wk) in sorted(best.items()):
            self.changes.setdefault(u, []).append((w, m, wk))
        self.invalid_links = 0
        self.links: dict[tuple[str, int], list[tuple[str, int]]] = {}
        for t, a, u, b, _kind in raw.get("links", ()):
            i, k = a - 1, b - 1
            ok = (t in self.trips and u in self.trips and 0 < i < len(self.trips[t]) and 0 <= k < len(self.trips[u]) - 1
                  and self.group[self.trips[t][i][0]] == self.group[self.trips[u][k][0]]
                  and self.trips[u][k][2] >= self.trips[t][i][1])
            if ok:
                self.links.setdefault((t, i), []).append((u, k))
            else:
                self.invalid_links += 1
        self.departures: dict[str, list[tuple[int, str, int]]] = {}
        for t, calls in self.trips.items():
            for i, (s, _arr, dep, pick, _drop) in enumerate(calls[:-1]):
                if pick:
                    self.departures.setdefault(s, []).append((dep, t, i))
        for v in self.departures.values():
            v.sort()
        self.people = [dict(p) for p in raw["people"]]
        self.by_id = {p["id"]: p for p in self.people}
        for p in self.people:
            for s in (p.get("origin"), p["dest"]):
                if s is not None:
                    self.group.setdefault(s, s)

    # -- one person ---------------------------------------------------------------------

    def onboard_problem(self, p: dict) -> str:
        if not p.get("onboard"):
            return ""
        t, n = p["onboard"]
        calls = self.trips.get(t)
        if calls is None or not 2 <= n <= len(calls):
            return "onboard state names an unknown trip or call"
        if not calls[n - 2][1] <= p["ready"] <= calls[n - 1][1]:
            return "onboard request clock is outside the movement it names"
        return ""

    def paths(self, pid: str, limit: int | None = None, cap: int = 200_000,
              deliver: dict | None = None) -> list[Path]:
        """Every complete path of `pid` arriving by `limit` (default: ready + HORIZON).

        `deliver` maps (trip, alight call) -> (alight-to-arrival seconds, door) pairs of a recipient:
        after alighting there the person may also deliver (walk to that door and back, twice that
        time) and travel on from that stop. The action names its door, so one walk cannot serve
        two recipients with different destinations (Engineering 4.6, review C1)."""
        p = self.by_id[pid]
        dest, egress, ready = p["dest"], p["egress"], p["ready"]
        limit = ready + HORIZON if limit is None else limit
        out: list[Path] = []
        group = self.group
        deliver = deliver or {}

        def finish(word, moves, t, groups) -> None:
            if t <= limit:
                out.append(Path(t, word, moves, groups))
                if len(out) > cap:
                    raise Aborted(f"more than {cap} paths for {pid}")

        def at_ready(s, t, word, moves, groups, access) -> None:
            if access and s == dest:
                finish(word + (("egress", s),), moves, t + egress, groups)
            for dep, trip, i in self.departures.get(s, ()):
                if dep >= t:
                    ride(trip, i, word + (("board", trip, i),), moves, groups)
            if access:
                for w, m, wk in self.changes.get(s, ()):
                    if w == s:
                        continue
                    if w == dest:
                        finish(word + (("walk", s, w), ("egress", w)), moves, t + wk + egress, groups + (group[w],))
                    at_ready(w, t + max(m, wk), word + (("change", s, w),), moves, groups + (group[w],), False)

        def ride(trip, i, word, moves, groups) -> None:
            if (trip, i) in moves:
                return
            calls = self.trips[trip]
            v, arr, _dep, _pick, drop = calls[i + 1]
            if arr > limit:
                return
            moves2 = moves + ((trip, i),)
            word2 = word + (("ride", trip, i),)
            groups2 = groups + (group[calls[i][0]], group[v])
            if i + 2 < len(calls):
                ride(trip, i + 1, word2, moves2, groups2)
            for u, k in self.links.get((trip, i + 1), ()):
                ride(u, k, word2 + (("link", trip, i + 1, u, k),), moves2, groups2)
            if drop:
                alighted(v, arr, word2 + (("alight", trip, i + 1),), moves2, groups2, (trip, i + 1))

        def alighted(v, a, word, moves, groups, call) -> None:
            if v == dest:
                finish(word + (("egress", v),), moves, a + egress, groups)
            for w, m, wk in self.changes.get(v, ()):
                if w != v and w == dest:
                    finish(word + (("walk", v, w), ("egress", w)), moves, a + wk + egress, groups + (group[w],))
                at_ready(w, a + max(m, wk), word + (("change", v, w),), moves, groups + (group[w],), False)
            for half, door in sorted(deliver.get(call, ())):
                d = 2 * half
                # the return leg starts a new history (marker None splits it)
                at_ready(v, a + d, word + (("deliver", v, d, door),), moves, groups + (None, group[v]), True)

        problem = self.onboard_problem(p)
        if problem:
            raise ValueError(problem)
        if p.get("onboard"):
            t, n = p["onboard"]
            ride(t, n - 2, (("onboard", t, n - 2),), (), ())
        else:
            s = p["origin"]
            at_ready(s, ready + p.get("access", 0), (("start", s),), (), (group[s],), True)
        return out

    # -- joint ------------------------------------------------------------------------------

    def duration(self, move: tuple, rider: str) -> int:
        trip, i = move
        calls = self.trips[trip]
        return max(0, calls[i + 1][1] - max(calls[i][2], self.by_id[rider]["ready"]))

    def joint(self, combo: tuple[Path, ...]) -> Joint:
        ids = [p["id"] for p in self.people]
        riders: dict[tuple, list[str]] = {}
        for pid, path in zip(ids, combo):
            for m in path.moves:
                riders.setdefault(m, []).append(pid)
        acc = sum(self.duration(m, r) for m, rs in riders.items() if len(rs) >= 2 for r in rs)
        full = sum(self.duration(m, rs[0]) for m, rs in riders.items() if len(rs) == len(ids))
        cont: dict[tuple[str, str], int] = {}
        for x in range(len(ids)):
            for y in range(x + 1, len(ids)):
                cont[(ids[x], ids[y])] = continuous(combo[x], combo[y], lambda m: self.duration(m, ids[x]))
        return Joint(tuple(combo), tuple(p.arrival for p in combo), acc, full, cont)


def continuous(a: Path, b: Path, dur) -> int:
    """Longest uninterrupted co-riding: consecutive common movements reached by staying aboard
    or by a link both take (both words record the same link action between them)."""
    return continuous_all((a, b), dur)


def continuous_all(paths: tuple[Path, ...], dur) -> int:
    """Longest stretch every path rides together without interruption: consecutive movements all
    of them ride, each continuing by staying aboard or by the same link (Engineering 4.6: the
    measure of a continuous companion requirement, checked here independently of the planner)."""
    def steps(path: Path) -> dict:
        nxt = {}
        prev = None
        between = []
        for act in path.word:
            if act[0] == "ride":
                m = (act[1], act[2])
                if prev is not None:
                    nxt[prev] = (m, tuple(x for x in between if x[0] != "ride"))
                prev, between = m, []
            elif act[0] in ("link",):
                between.append(act)
            else:
                prev, between = None, []
        return nxt

    ns = [steps(x) for x in paths]
    common = set.intersection(*(set(x.moves) for x in paths))

    def together(m) -> bool:  # everyone continues from m to the same next movement, which all ride
        first = ns[0].get(m)
        return first is not None and first[0] in common and all(n.get(m) == first for n in ns[1:])

    best = 0
    for m in common:
        # start of a chain: no common movement everyone continues from into m
        if any(together(q) and ns[0][q][0] == m for q in common):
            continue
        total, cur = 0, m
        while True:
            total += dur(cur)
            if not together(cur):
                break
            cur = ns[0][cur][0]
        best = max(best, total)
    return best


def revisits(groups: tuple) -> bool:
    seen: list = []
    for g in groups:
        if g is None:  # history restarts after an agreed delivery return
            if len(seen) != len(set(seen)):
                return True
            seen = []
            continue
        if not seen or seen[-1] != g:
            seen.append(g)
    return len(seen) != len(set(seen))


def nondominated(vectors) -> set:
    vs = set(vectors)
    return {v for v in vs if not any(w != v and all(x <= y for x, y in zip(w, v)) for w in vs)}


def solve(raw: dict, history: str = "elementary", path_cap: int = 50_000, product_cap: int = 400_000) -> OracleResult:
    scn = Scenario(raw)
    res = OracleResult(complete=True, invalid_links=scn.invalid_links)
    ids = [p["id"] for p in scn.people]
    for p in scn.people:
        problem = scn.onboard_problem(p)
        if problem:
            res.unsupported = f"{p['id']}: {problem}"
            return res
    locks = raw.get("locks", ())
    try:
        for p in scn.people:
            res.all_paths[p["id"]] = scn.paths(p["id"], cap=path_cap)
            if not res.all_paths[p["id"]]:
                res.unsupported = f"{p['id']}: unreachable"
                res.earliest[p["id"]] = None
                return res
            res.earliest[p["id"]] = min(x.arrival for x in res.all_paths[p["id"]])
        # recipient alight-to-arrival times, for escorts who deliver
        deliver_for: dict[str, dict] = {}
        for lk in locks:
            if lk["kind"] != "delivery":
                continue
            r = lk["recipient"]
            calls: dict[tuple, set] = {}
            for x in res.all_paths[r]:
                tail = final_alight(x, scn)
                if tail is not None and tail[1] > 0:
                    calls.setdefault(tail[0], set()).add((tail[1], scn.by_id[r]["dest"]))
            for e in lk["members"]:
                if e != r:
                    for call, halves in calls.items():
                        deliver_for.setdefault(e, {}).setdefault(call, set()).update(halves)
        for p in scn.people:
            pid = p["id"]
            extra = max((lk.get("extra", 0) for lk in locks if pid in lk["members"] and pid != lk.get("recipient")),
                        default=0)
            res.deadlines[pid] = res.earliest[pid] + p["slack"] + extra
            if pid in deliver_for:
                res.paths[pid] = scn.paths(pid, res.deadlines[pid], cap=path_cap, deliver=deliver_for[pid])
            else:
                res.paths[pid] = [x for x in res.all_paths[pid] if x.arrival <= res.deadlines[pid]]
    except Aborted as stop:
        res.complete, res.reason = False, str(stop)
        return res
    size = 1
    for pid in ids:
        size *= len(res.paths[pid])
    res.physical = size
    if size > product_cap:
        res.complete, res.reason = False, f"joint product {size} exceeds {product_cap}"
        return res
    exempt = {pid for pid in ids if all(revisits(x.groups) for x in res.all_paths[pid]
                                        if x.arrival == res.earliest[pid])}
    for combo in product(*(res.paths[pid] for pid in ids)):
        why = admissible(scn, combo, locks, history, exempt)
        if why:
            res.eliminated[why] += 1
            continue
        j = scn.joint(combo)
        res.admissible.append(j)
        res.vectors.setdefault(j.vector, []).append(j)
    res.front = nondominated(res.vectors)
    return res


def admissible(scn: Scenario, combo: tuple[Path, ...], locks, history: str, exempt: set) -> str:
    ids = [p["id"] for p in scn.people]
    by = dict(zip(ids, combo))
    if history == "elementary":
        for pid, x in by.items():
            if pid not in exempt and revisits(x.groups):
                return "history"
    for k, lk in enumerate(locks):
        members = lk["members"]
        common = set.intersection(*(set(by[m].moves) for m in members))
        ready = max(scn.by_id[m]["ready"] for m in members)
        total = 0
        for trip, i in common:
            calls = scn.trips[trip]
            total += max(0, calls[i + 1][1] - max(calls[i][2], ready))
        if total < lk["min_shared"]:
            return f"lock{k}:total"
        if lk.get("measure") == "continuous":
            stretch = continuous_all(tuple(by[m] for m in members),
                                     lambda mv: max(0, scn.trips[mv[0]][mv[1] + 1][1] - max(scn.trips[mv[0]][mv[1]][2], ready)))
            if stretch < lk["min_shared"]:
                return f"lock{k}:continuous"
        if lk["kind"] == "shared_segment":
            continue
        r = lk["recipient"]
        rp = by[r]
        if not rp.moves or rp.moves[-1] not in common:
            return f"lock{k}:final_ride"
        if lk["kind"] == "final_ride":
            continue
        alights = [i for i, act in enumerate(rp.word) if act[0] == "alight"]
        if not alights:
            return f"lock{k}:handoff"
        ra = alights[-1]
        r_alight, r_tail = rp.word[ra], rp.word[ra + 1:]
        for e in members:
            if e == r:
                continue
            ew = by[e].word
            if r_alight not in ew:
                return f"lock{k}:handoff"
            ei = ew.index(r_alight)
            if ("board", r_alight[1], r_alight[2]) in ew[ei + 1:]:
                return f"lock{k}:handoff"  # stepping off and straight back on is staying aboard
            if lk["kind"] == "station_handoff":
                continue
            if not r_tail or r_tail[0][0] == "egress" and scn.by_id[r]["egress"] == 0:
                continue  # the destination is the stop itself: handing over there is delivery
            tail = ew[ei + 1:]
            same_finish = tail == r_tail and scn.by_id[e]["dest"] == scn.by_id[r]["dest"]
            half = rp.arrival - scn.trips[r_alight[1]][r_alight[2]][1]
            door = scn.by_id[r]["dest"]
            if not (same_finish or (tail and tail[0][0] == "deliver" and tail[0][2] == 2 * half
                                    and tail[0][3] == door)):
                return f"lock{k}:delivery"
    return ""


def final_alight(x: Path, scn: Scenario) -> tuple[tuple, int] | None:
    """(trip, call) of a path's last alighting and the time from it to arrival, if any."""
    idx = [i for i, act in enumerate(x.word) if act[0] == "alight"]
    if not idx:
        return None
    act = x.word[idx[-1]]
    return (act[1], act[2]), x.arrival - scn.trips[act[1]][act[2]][1]
