"""The web API and app server for a supervised trial (docs/engineering/19-trial-web-app.md).

    python -m unison.cli prepare --date YYYY-MM-DD      # once per trial date
    python -m unison.web                                # serves the app and the API on this computer
    python -m unison.web --host 0.0.0.0                 # and to phones on the same network

A thin layer over `unison.service.TrialService`, using only the standard library. It adds what a browser
needs and the planner does not have:

* **Stations.** People choose stations by name; the server turns a station into the stops and walks the
  planner searches, the same way for every request (`Stations.access`).
* **Names and coordinates** for the stops in an answer, and the calls of each vehicle, for drawing.
* **Groups** (`unison.groups`). One invitation gathers the group; each person has one private link to their
  own part, from joining to arriving. Nobody is ever assumed to have agreed.
* **Line checks** (`unison.line_status`). TfL's closures for the day and live delays, on the lines used.

Boundaries. Links are unguessable and made here. A friend's link shows only their own part and the
companions they ride with, never another person's start or destination. Groups are deleted when the travel
day ends; no location is ever asked for or stored, and request paths are not logged.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import gzip
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import secrets
import socket
import threading
import time
from collections import OrderedDict, deque
from typing import Callable
from urllib.parse import urlsplit

from unison.env_file import load_env
from unison.groups import ApiError, Groups, Store
from unison.ingestion.london import RELIABLE_POLICY, STREET_MODES, access_stops_near, boardable_grid
from unison.ingestion.prepare import CURRENT
from unison.ingestion import change_times, track_shapes
from unison.line_status import LineStatus, fetch as ask_tfl
from unison.london_clock import london, timestamp
from unison.models import TimetableGraph
from unison.service import TrialService, load_trial_graph

MAX_BODY = 32_768
NEARBY_M = 800.0  # stops walkable from a chosen station, as in the registered benchmark (Experiment 12)
DETOUR_SEC = 18 * 60  # each person's search bound past their own earliest arrival, as in the benchmark
# Requests one address may make in ten minutes. Friends in one place share an address, so these are roomy.
LIMITS = {"start": 30, "join": 120, "plan": 60, "change": 2000}
_SUFFIX = re.compile(r"( Underground Station| DLR Station| Rail Station| Tram Stop| \(London\)| Platforms? \S+)+$")


def plain_name(name: str) -> str:
    return _SUFFIX.sub("", name).strip() or name


class Stations:
    """Every station people can choose, and the stops and walks each one means to the planner."""

    def __init__(self, graph: TimetableGraph, policy=RELIABLE_POLICY) -> None:
        self.graph, self.policy, self.grid = graph, policy, boardable_grid(graph)
        lines: dict[str, set[tuple[str, str]]] = {}
        for trip in graph.trips.values():
            if trip.mode != "bus":
                for c in trip.calls:
                    lines.setdefault(c.stop_id, set()).add((trip.mode, trip.line_name))
        members: dict[str, list[str]] = {}
        for sid in lines:
            st = graph.stops[sid]
            if st.lat is not None and st.lon is not None:
                members.setdefault(st.hub_id or st.parent_station or sid, []).append(sid)
        self.members = {k: sorted(v) for k, v in members.items()}
        self.listing = []
        for key, sids in self.members.items():
            named = sorted({plain_name(graph.stops[p].name if (p := graph.stops[s].parent_station) in graph.stops
                                       else graph.stops[s].name) for s in sids}, key=lambda n: (len(n), n))
            tube = [plain_name(graph.stops[s].name) for s in sids if graph.stops[s].mode_hint == "underground"]
            name = min(tube, key=lambda n: (len(n), n)) if tube else named[0]
            self.listing.append({
                "id": key, "name": name, "also": [n for n in named if n != name],
                "lat": round(sum(graph.stops[s].lat for s in sids) / len(sids), 5),
                "lon": round(sum(graph.stops[s].lon for s in sids) / len(sids), 5),
                "lines": [{"mode": m, "line": n} for m, n in sorted(set().union(*(lines[s] for s in sids)))]})
        self.listing.sort(key=lambda s: s["name"])
        self.by_id = {s["id"]: s for s in self.listing}

    def access(self, key: str) -> list[dict]:
        """The station's own platforms at no walk, and every other stop within `NEARBY_M` with the
        estimated walk to it under the trial's slower-walker policy."""
        st = self.by_id[key]
        walks = {a.stop_id: a.walk_seconds
                 for a in access_stops_near(self.graph, st["lat"], st["lon"], self.policy, NEARBY_M, self.grid)}
        walks.update({s: self.policy.own_station_access_sec for s in self.members[key]
                      if self.graph.stops[s].mode_hint not in STREET_MODES or s not in walks})
        return [{"stop": s, "walk_sec": w} for s, w in sorted(walks.items(), key=lambda x: (x[1], x[0]))]


class Limiter:
    """Counts requests by address in a sliding window. Addresses are kept only as long as the window."""

    def __init__(self, clock: Callable[[], float] = time.time, window_sec: float = 600) -> None:
        self._clock, self._window, self._lock = clock, window_sec, threading.Lock()
        self._seen: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()

    def check(self, kind: str, address: str) -> None:
        now = self._clock()
        with self._lock:
            while self._seen and next(iter(self._seen.values()))[-1] <= now - self._window:
                self._seen.popitem(last=False)
            times = self._seen.setdefault((kind, address), deque())
            while times and times[0] <= now - self._window:
                times.popleft()
            if len(times) >= LIMITS[kind]:
                raise ApiError(429, "too_many", "That’s a lot of requests. Wait a few minutes and try again.")
            times.append(now)
            self._seen.move_to_end((kind, address))


class App:
    """Everything behind the API. The timetable loads in the background: until then nobody can start, join
    or plan, but a trip that is already planned still opens."""

    def __init__(self, replay: bool = False, clock: Callable[[], float] = time.time, store: Store | None = None,
                 ask: Callable[[str], list] | None = None, shapes: dict[str, str] | None = None,
                 timings: Path | None = None) -> None:
        self.timings = timings  # where changes that travellers chose to time are kept; None keeps none
        self.shapes = shapes or {}  # drawn paths between stops; without them the map draws straight lines
        self.replay, self.clock, self._ask = replay, clock, ask
        self.service: TrialService | None = None
        self.stations: Stations | None = None
        self.lines: LineStatus | None = None
        self.groups, self.limiter = Groups(clock, store), Limiter(clock)
        self._plans: OrderedDict[str, tuple[str, int]] = OrderedDict()  # organiser's link -> request id, revision
        self._lock = threading.Lock()
        self.failed: str | None = None

    def load(self, graph_or_loader, **service_options) -> None:
        try:
            graph = graph_or_loader() if callable(graph_or_loader) else graph_or_loader
            stations = Stations(graph)
            service = TrialService(graph, allow_past_dates=self.replay,
                                   **{"today": lambda: london(self.clock()).date(), **service_options})
            if self._ask:
                self.lines = LineStatus(service.generation.service_date, self.clock, self._ask)
                self.lines.look()
            self.stations, self.service = stations, service
        except Exception as exc:  # noqa: BLE001 - shown on the server's console and as a failed state
            self.failed = f"{type(exc).__name__}: {exc}"
            raise

    def _ready(self) -> tuple[TrialService, Stations]:
        if self.service is None or self.stations is None:
            raise ApiError(503, "loading", "The timetable could not be loaded." if self.failed else
                           "The timetable is still loading; try again in a moment.")
        return self.service, self.stations

    def health(self) -> dict:
        if self.service is None:
            return {"state": "failed" if self.failed else "loading"}
        h = self.service.health()
        window = self.service.generation.window or (0, 86400)
        return {"state": "ready", "service_date": h["service_date"], "generation": h["generation"], "stale": h["stale"],
                "practice": self.replay, "window": list(window), "max_extra_min": DETOUR_SEC // 60, "native_kernel": h.get("native_kernel"),
                "queued": h["queued"], "running": h["running"]}

    # -- groups ------------------------------------------------------------------------------------------
    def _station(self, key) -> dict:
        stations = self._ready()[1]
        if not isinstance(key, str) or key not in stations.by_id:
            raise ApiError(400, "unknown_station", "Choose the station from the list.")
        return {"id": key, "name": stations.by_id[key]["name"]}

    def start(self, body: dict) -> dict:
        service, _ = self._ready()
        if service.health()["stale"] and not self.replay:
            raise ApiError(409, "stale_snapshot", "This timetable has ended. New trips need a new one.")
        day = service.generation.service_date
        until = timestamp(dt.datetime.combine(day + dt.timedelta(days=1), dt.time(4)))
        token = self.groups.create(body, self._station, {"service_date": str(day), "practice": self.replay},
                                   self.clock() + 12 * 3600 if self.replay else until)
        return {"token": token}

    def join(self, invite: str, body: dict) -> dict:
        self._ready()
        return {"token": self.groups.join(invite, body, self._station)}

    def trip(self, token: str) -> dict:
        view = self.groups.view(token)
        with self._lock:
            view["searched"] = token in self._plans  # the organiser can come back to a search or its answer
        if "trip" in view:
            view["trip"]["line_status"] = self.lines.on(view["trip"]["plan"]["rides"]) if self.lines else None
        return view

    def change(self, token: str, body: dict) -> dict:
        if body.get("do") == "choose":
            self.choose(token, body)
        elif body.get("do") == "timed":
            self.time_change(token, body)
        else:
            self.groups.change(token, body, self._station)
        return {"state": "ended"} if body.get("do") in ("end", "leave") else self.trip(token)

    def time_change(self, token: str, body: dict) -> None:
        """Keep how long one change took, for `ingestion.change_times`: the station and lines, the two platforms,
        the seconds, the month and the hour. Nothing says who, which trip or which day."""
        graph = self._ready()[0].generation.graph
        if self.replay or self.timings is None:
            raise ApiError(409, "practice", "Changes are not timed in practice.")
        before, change, after, seconds = self.groups.timed(token, body)
        u, v = graph.stops[change["from"]], graph.stops[change["to"]]
        where = [s.hub_id or s.parent_station or s.stop_id for s in (u, v)]
        if where[0] != where[1]:
            return  # a walk along the street is not a station's change time
        a, b = (change_times.line_token(r["mode"], r["line"]) for r in (before, after))
        now = london(self.clock())
        with self._lock:
            self.timings.parent.mkdir(parents=True, exist_ok=True)
            with self.timings.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"change": change_times.change_key(where[0], a, b), "from": u.stop_id, "to": v.stop_id,
                                    "seconds": seconds, "month": f"{now:%Y-%m}", "hour": now.hour}) + "\n")

    # -- plans -------------------------------------------------------------------------------------------
    def start_plan(self, token: str) -> dict:
        """Plan for the group as it is now. One plan a group at a time: a new one replaces the last."""
        service, stations = self._ready()
        rev, people, requirements, group = self.groups.to_plan(token)
        day = group["service_date"]
        if day != str(service.generation.service_date):
            raise ApiError(409, "stale_snapshot", "This timetable has ended. Start a new trip.")
        now = london(self.clock())
        gone = sorted({p["time"] for p in people.values() if f"{day}T{p['time']}" < now.strftime("%Y-%m-%dT%H:%M")})
        if gone and not self.replay:
            raise ApiError(400, "past_time", f"{gone[0]} has already gone. Choose a later time.")
        self.cancel_plan(token)
        answer = service.submit({
            "request_id": secrets.token_urlsafe(16), "service_date": day, "requirements": requirements,
            "travellers": [{"id": i, "origins": stations.access(p["from"]["id"]), "destinations": stations.access(p["to"]["id"]),
                            "ready_at": f"{day}T{p['time']}", "max_detour_sec": DETOUR_SEC} for i, p in people.items()]})
        if answer["state"] == "refused":
            raise ApiError(503 if answer["error"]["code"] == "overloaded" else 400, **answer["error"])
        with self._lock:
            self._plans[token] = (answer["request_id"], rev)
            while len(self._plans) > service.keep_answers:
                self._plans.popitem(last=False)
        return {"state": answer["state"], "rev": rev}

    def _planned(self, token: str) -> tuple[dict, int]:
        rev = self.groups.rev(token)  # only the organiser gets past this
        with self._lock:
            request_id, made_for = self._plans.get(token, (None, -1))
        answer = self._ready()[0].poll(request_id) if request_id else {"state": "unknown"}
        if answer["state"] == "unknown":
            raise ApiError(404, "unknown_plan", "This plan has expired. Plan again.")
        return answer, made_for if made_for == rev else -1

    def plan(self, token: str) -> dict:
        answer, rev = self._planned(token)
        if answer["state"] == "error":
            print(f"[web] a plan failed: {answer.get('messages')}", flush=True)  # the kind of fault, never who or where
        out = {**self.with_places(answer), "group_changed": rev < 0}
        del out["request_id"]
        if self.lines and "organiser" in out:
            out["line_status"] = {c: self.lines.on([r for p in o["travellers"].values() for r in p["rides"]])
                                  for c, o in out["organiser"]["categories"].items() if "travellers" in o}
        return out

    def cancel_plan(self, token: str) -> dict:
        self.groups.rev(token)
        with self._lock:
            request_id, _ = self._plans.pop(token, (None, 0))
        return {"state": self._ready()[0].cancel(request_id)["state"] if request_id else "unknown"}

    def choose(self, token: str, body: dict) -> None:
        answer, rev = self._planned(token)
        if set(body) != {"do", "category"} or answer["state"] != "done" or "organiser" not in answer:
            raise ApiError(400, "invalid_request", "Choose one of the options.")
        categories = answer["organiser"]["categories"]
        option = categories.get(body["category"]) if isinstance(body["category"], str) else None
        if option is None or "travellers" not in option:
            raise ApiError(400, "unknown_option", "That option is not available for this group.")
        separate = answer["organiser"]["fallback"]["travellers"]
        _, people, _, group = self.groups.to_plan(token)
        # Kept whole, with its stop names, so an open trip never depends on the timetable being loaded.
        chosen = self.with_places({"people": {i: {"plan": p, "separate": separate.get(i)} for i, p in option["travellers"].items()}})
        self.groups.choose(token, rev, {
            **chosen, "category": body["category"], "generation": answer["generation"],
            "requirements": answer["organiser"]["requirements"], "names": {i: group["people"][i]["name"] for i in people},
            "ends": {i: {s: p[s]["name"] for s in ("from", "to")} for i, p in people.items()}})

    def with_places(self, answer: dict) -> dict:
        """The answer with each ride's calls, and the name and position of every stop it mentions."""
        graph = self._ready()[0].generation.graph
        stops: set[str] = set()

        def walk(x):
            if isinstance(x, list):
                return [walk(v) for v in x]
            if not isinstance(x, dict):
                return x
            out = {k: walk(v) for k, v in x.items()}
            stops.update(v for k, v in x.items() if k in ("at", "from", "to") and isinstance(v, str))
            if "from_seq" in x and "vehicle" in x:
                trip = graph.trips[x["vehicle"]]
                calls = [c for c in trip.calls if x["from_seq"] <= c.seq <= x["to_seq"]]
                stops.update(c.stop_id for c in calls)
                out["calls"] = [{"seq": c.seq, "stop": c.stop_id, "station": graph.stops[c.stop_id].parent_station or c.stop_id,
                                 "arrive_sec": c.arrival_sec, "depart_sec": c.departure_sec} for c in calls]
                for c, after in zip(out["calls"], out["calls"][1:]):
                    if path := self.shapes.get(track_shapes.key(trip.mode, trip.line_name, c["stop"], after["stop"])):
                        c["path"] = path  # to the next call
            return out
        out = walk(answer)
        out["places"] = {s: {"name": plain_name(graph.stops[s].name), "lat": graph.stops[s].lat, "lon": graph.stops[s].lon,
                             "mode": graph.stops[s].mode_hint} for s in sorted(stops) if s in graph.stops}
        return out


def content_policy(index_html: str) -> str:
    """Only this server's own scripts run: inline ones in the built page are allowed by their hash."""
    # A browser reads CRLF as LF before it hashes a script, so a page built on Windows is hashed that way too.
    inline = re.findall(r"<script>(.*?)</script>", index_html.replace("\r\n", "\n"), re.S)
    hashes = " ".join(f"'sha256-{base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()}'" for s in inline)
    return (f"default-src 'self'; script-src 'self' {hashes}; style-src 'self' 'unsafe-inline'; "
            "font-src 'self'; worker-src 'self'; img-src 'self' data: https://server.arcgisonline.com; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")


def make_handler(app: App, static: Path | None, behind_proxy: bool = False) -> type[BaseHTTPRequestHandler]:
    static = static.resolve() if static and static.is_dir() else None

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version, sys_version = "Unison", ""
        timeout = 30

        def log_message(self, *_args) -> None:
            """Paths hold private links, so requests are not logged."""

        def _send(self, status: int, body: bytes, kind: str, cache: str = "no-store", extra: dict | None = None) -> None:
            squeeze = len(body) > 1024 and "gzip" in self.headers.get("Accept-Encoding", "") and not kind.startswith("image/")
            if squeeze:
                body = gzip.compress(body, 5)
            self.send_response(status)
            for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": cache,
                         "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                         **({"Content-Encoding": "gzip"} if squeeze else {}), **(extra or {})}.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, status: int, value: dict | list) -> None:
            self._send(status, json.dumps(value, separators=(",", ":")).encode(), "application/json; charset=utf-8")

        def _body(self) -> dict:
            try:
                length = int(self.headers.get("Content-Length", ""))
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_BODY:
                self.close_connection = True  # the unread body must not be taken for the next request
                raise ApiError(413, "too_large", "The request is too large.")
            raw = self.rfile.read(length)
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                raise ApiError(415, "invalid_request", "Send JSON.")
            try:
                value = json.loads(raw)
            except (ValueError, RecursionError):
                raise ApiError(400, "invalid_request", "The request is not valid JSON.") from None
            if not isinstance(value, dict):
                raise ApiError(400, "invalid_request", "Send a JSON object.")
            return value

        def _limit(self, kind: str) -> None:
            """The proxy adds the address it saw last; anything before it is the client's own claim."""
            sent = self.headers.get("X-Forwarded-For", "") if behind_proxy else ""
            app.limiter.check(kind, sent.rsplit(",", 1)[-1].strip() or self.client_address[0])

        def _route(self) -> None:
            path = urlsplit(self.path).path
            if self.command not in ("GET", "HEAD") and not (self.command == "POST" and path.startswith("/api/")):
                self.close_connection = True  # a body nobody reads must not be taken for the next request
            try:
                if not path.startswith("/api/"):
                    if self.command not in ("GET", "HEAD"):
                        raise ApiError(405, "invalid_request", "Not available.")
                    return self._file(path)
                parts, verb = path.split("/")[2:], "GET" if self.command == "HEAD" else self.command
                body = self._body() if verb == "POST" else None
                match (verb, *parts):
                    case ("GET", "health"):
                        out = app.health()
                    case ("GET", "stations"):
                        out = app._ready()[1].listing
                    case ("POST", "groups"):
                        self._limit("start")
                        out = app.start(body)
                    case ("GET", "invites", invite):
                        self._limit("change")
                        out = app.groups.invitation(invite)
                    case ("POST", "invites", invite):
                        self._limit("join")
                        out = app.join(invite, body)
                    case ("GET", "trips", token):
                        out = app.trip(token)
                    case ("POST", "trips", token):
                        self._limit("change")
                        out = app.change(token, body)
                    case ("POST", "trips", token, "plan"):
                        self._limit("plan")
                        out = app.start_plan(token)
                    case ("GET", "trips", token, "plan"):
                        out = app.plan(token)
                    case ("DELETE", "trips", token, "plan"):
                        out = app.cancel_plan(token)
                    case _:
                        raise ApiError(404, "not_found", "Not found.")
                self._json(200, out)
            except ApiError as exc:
                self._json(exc.http, {"error": {"code": exc.code, "message": str(exc)}})
            except (ConnectionError, TimeoutError):
                self.close_connection = True
            except Exception as exc:  # noqa: BLE001 - never a traceback to a browser
                print(f"[web] {self.command} failed: {type(exc).__name__}", flush=True)
                self._json(500, {"error": {"code": "internal", "message": "Something went wrong. Try again."}})

        do_GET = do_HEAD = do_POST = do_DELETE = _route

        def _file(self, path: str) -> None:
            if static is None:
                raise ApiError(404, "not_built", "The app is not built. Run npm run build in frontend/.")
            target = (static / path.lstrip("/")).resolve()
            if not target.is_relative_to(static) or not target.is_file():
                if "." in path.rsplit("/", 1)[-1]:
                    raise ApiError(404, "not_found", "Not found.")
                target = static / "index.html"
            data = target.read_bytes()
            kind = ("application/manifest+json" if target.suffix == ".webmanifest"
                    else "text/javascript" if target.suffix == ".js"  # Windows' registry can say text/plain
                    else mimetypes.guess_type(target.name)[0] or "application/octet-stream")
            if target.suffix == ".html":
                return self._send(200, data, "text/html; charset=utf-8", "no-cache",
                                  {"X-Robots-Tag": "noindex", "Content-Security-Policy": content_policy(data.decode())})
            self._send(200, data, kind, "public, max-age=31536000, immutable" if path.startswith("/assets/") else "no-cache")

    return Handler


def network_address() -> str | None:
    """This computer's address on its own network, for phones on it. Choosing a route sends nothing."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # a documentation address: only the route to it is looked up
            return s.getsockname()[0]
        except OSError:
            return None


def main(argv: list[str] | None = None) -> int:
    load_env()
    ap = argparse.ArgumentParser(description="Serve the Unison trial app and API.")
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 lets phones on the same network connect")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--replay", action="store_true",
                    help="Practice mode: allow a prepared date that has passed. The app says so on every screen")
    ap.add_argument("--static", type=Path, default=Path("frontend/dist"))
    ap.add_argument("--state", type=Path, default=Path("data/run/groups.sqlite3"),
                    help="Keeps open trips across a restart; each is deleted when its day ends")
    ap.add_argument("--no-state", action="store_true", help="Keep trips in memory only")
    ap.add_argument("--behind-proxy", action="store_true",
                    help="Take each visitor's address from X-Forwarded-For. Only when a proxy sets it")
    ap.add_argument("--memory-limit-mb", type=float, default=4000.0)
    args = ap.parse_args(argv)
    if not CURRENT.exists():
        print("No timetable is prepared. Run: python -m unison.cli prepare --date YYYY-MM-DD")
        return 1
    current = json.loads(CURRENT.read_text(encoding="utf-8"))
    if current["service_date"] < str(london(time.time()).date()) and not args.replay:
        print(f"The prepared timetable ({current['service_date']}) has passed. Prepare a new date, or practise with --replay.")
        return 1

    practice = args.replay or current["practice_only"]  # built without TfL's change times: nobody travels on it
    app = App(practice, store=None if args.no_state else Store(args.state), ask=ask_tfl,
              shapes=track_shapes.load(), timings=change_times.TIMED)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(app, args.static, args.behind_proxy))
    server.daemon_threads = True
    print(f"Unison on http://{'localhost' if args.host in ('127.0.0.1', '0.0.0.0') else args.host}:{args.port} "
          f"for {current['service_date']}{' (practice only)' if practice else ''}; loading the timetable...", flush=True)

    if args.host == "0.0.0.0" and (address := network_address()):
        print(f"Open http://{address}:{args.port} on this computer too: links made at localhost only work here.", flush=True)

    def load() -> None:
        t0 = time.perf_counter()
        app.load(lambda: load_trial_graph(current["service_date"], tuple(current["window"]), Path(current["raw_dir"])),
                 memory_limit_mb=args.memory_limit_mb)
        print(f"Ready in {time.perf_counter() - t0:.0f} s: {len(app.stations.listing)} stations, "
              f"native kernel {app.service.startup['native_kernel']}.", flush=True)
    threading.Thread(target=load, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
