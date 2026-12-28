"""The web API and app server for a supervised trial (docs/engineering/19-trial-web-app.md).

    python -m unison.cli prepare --date YYYY-MM-DD      # once per trial date
    python -m unison.web                                # serves the app and the API on this computer
    python -m unison.web --host 0.0.0.0                 # and to phones on the same network

A thin layer over `unison.service.TrialService`, using only the standard library. It adds what a browser
needs and the planner does not have:

* **Stations.** People choose stations by name; the server turns a station into the stops and walks the
  planner searches, the same way for every request (`Stations.access`).
* **Names and coordinates** for the stops in an answer, and the calls of each vehicle, for drawing.
* **Shared trips.** The group picks one option; each person gets a private link to their own part and can
  say whether they are in and how far they have got. Nobody is ever assumed to have agreed.

Boundaries. Request ids and links are unguessable and made here. A friend's link shows only their own part
and the companions they ride with, never another person's start or destination. Names, answers and
progress stay in memory and are deleted when the trial day ends; no location is ever asked for or stored,
and request paths are not logged.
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
from typing import Callable
from urllib.parse import urlsplit

from unison.ingestion.london import RELIABLE_POLICY, STREET_MODES, access_stops_near, boardable_grid
from unison.ingestion.prepare import CURRENT
from unison.models import TimetableGraph
from unison.service import TrialService, load_trial_graph

MAX_BODY = 32_768
MAX_TRIPS = 500
MAX_LABEL = 24  # a displayed name
NEARBY_M = 800.0  # stops walkable from a chosen station, as in the registered benchmark (Experiment 12)
DETOUR_SEC = 18 * 60  # each person's search bound past their own earliest arrival, as in the benchmark
PLAN_KEYS = {"service_date", "travellers", "requirements"}
PERSON_KEYS = {"id", "from", "to", "ready_at"}
_SUFFIX = re.compile(r"( Underground Station| DLR Station| Rail Station| Tram Stop| \(London\)| Platforms? \S+)+$")


class ApiError(Exception):
    def __init__(self, http: int, code: str, message: str) -> None:
        super().__init__(message)
        self.http, self.code = http, code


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


class Trips:
    """Options a group has chosen: one private link per person. In memory only, deleted at `expires`."""

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock, self._lock = clock, threading.Lock()
        self._trips: list[dict] = []
        self._links: dict[str, tuple[dict, str]] = {}

    def _sweep(self) -> None:
        now = self._clock()
        for trip in [t for t in self._trips if t["expires"] <= now]:
            self._trips.remove(trip)
            for p in trip["people"].values():
                self._links.pop(p["token"], None)

    def create(self, plan: dict, separate: dict, names: dict[str, str], you: str, about: dict, expires: float) -> str:
        with self._lock:
            self._sweep()
            if len(self._trips) >= MAX_TRIPS:
                raise ApiError(503, "overloaded", "Too many trips are being shared; try again later.")
            trip = {**about, "organiser": you, "expires": expires, "separate": separate, "people": {
                t: {"token": secrets.token_urlsafe(16), "name": names[t], "plan": part, "done": 0,
                    "answer": "in" if t == you else None} for t, part in plan.items()}}
            self._trips.append(trip)
            self._links.update({p["token"]: (trip, t) for t, p in trip["people"].items()})
            return trip["people"][you]["token"]

    def _find(self, token: str) -> tuple[dict, str]:
        self._sweep()
        if token not in self._links:
            raise ApiError(404, "unknown_trip", "This trip link has expired or does not exist.")
        return self._links[token]

    def update(self, token: str, change: dict) -> dict:
        with self._lock:
            trip, me = self._find(token)
            mine = trip["people"][me]
            if set(change) == {"answer"} and change["answer"] in ("in", "out"):
                mine["answer"] = change["answer"]
            elif (set(change) == {"done"} and isinstance(change["done"], int) and not isinstance(change["done"], bool)
                  and 0 <= change["done"] <= len(mine["plan"]["actions"])):
                mine["done"] = change["done"]
            else:
                raise ApiError(400, "invalid_request", "Send an answer ('in' or 'out') or the number of steps done.")
        return self.view(token)

    def view(self, token: str) -> dict:
        with self._lock:
            trip, me = self._find(token)
            host = me == trip["organiser"]

            def progress(p: dict) -> str:
                return ("arrived" if p["done"] >= len(p["plan"]["actions"]) else "travelling" if p["done"] else "not started")
            mine = trip["people"][me]
            out = {k: trip[k] for k in ("service_date", "generation", "category", "practice")}
            out.update({
                "requirements": [r for r in trip["requirements"] if host or me in r["travellers"]],
                "ends": {t: e for t, e in trip["ends"].items() if host or t == me},
                "you": me, "organiser": trip["organiser"], "answer": mine["answer"], "done": mine["done"],
                "plan": mine["plan"], "separate_journey": trip["separate"].get(me),
                "people": [{"id": t, "name": p["name"], "answer": p["answer"], "progress": progress(p)}
                           for t, p in trip["people"].items()]})
            if host:  # the organiser entered everyone's stations, and hands out the links
                out["links"] = {t: p["token"] for t, p in trip["people"].items() if t != me}
                out["plans"] = {t: p["plan"] for t, p in trip["people"].items()}
            return out


class App:
    """Everything behind the API. The timetable loads in the background; until then requests get 503."""

    def __init__(self, replay: bool = False, clock: Callable[[], float] = time.time) -> None:
        self.replay, self.clock = replay, clock
        self.service: TrialService | None = None
        self.stations: Stations | None = None
        self.trips = Trips(clock)
        self._ends: dict[str, dict] = {}  # request id -> the stations each person chose, newest last
        self.failed: str | None = None

    def load(self, graph_or_loader, **service_options) -> None:
        try:
            graph = graph_or_loader() if callable(graph_or_loader) else graph_or_loader
            stations = Stations(graph)
            service = TrialService(graph, allow_past_dates=self.replay, **service_options)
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

    def submit(self, body: dict) -> dict:
        service, stations = self._ready()
        if set(body) - PLAN_KEYS or not isinstance(body.get("travellers"), list):
            raise ApiError(400, "invalid_request", "A plan has service_date, travellers and optional requirements.")
        people = body["travellers"]
        if not 2 <= len(people) <= 12:
            raise ApiError(400, "invalid_request", "Unison plans for 2 to 12 people.")
        travellers = []
        for p in people:
            if not isinstance(p, dict) or set(p) != PERSON_KEYS:
                raise ApiError(400, "invalid_request", "Each traveller has id, from, to and ready_at.")
            for side in ("from", "to"):
                if not isinstance(p[side], str) or p[side] not in stations.by_id:
                    raise ApiError(400, "unknown_station", "Choose each station from the list.")
            if p["from"] == p["to"]:
                raise ApiError(400, "same_station", "Someone starts and finishes at the same station.")
            travellers.append({"id": p["id"], "origins": stations.access(p["from"]),
                               "destinations": stations.access(p["to"]), "ready_at": p["ready_at"],
                               "max_detour_sec": DETOUR_SEC})
        answer = service.submit({"request_id": secrets.token_urlsafe(16), "service_date": body.get("service_date"),
                                 "travellers": travellers, "requirements": body.get("requirements")})
        if answer["state"] == "refused":
            raise ApiError(503 if answer["error"]["code"] == "overloaded" else 400, **answer["error"])
        self._ends[answer["request_id"]] = {p["id"]: {s: stations.by_id[p[s]]["name"] for s in ("from", "to")} for p in people}
        for old in list(self._ends)[:-service.keep_answers]:
            self._ends.pop(old, None)
        return answer

    def plan(self, request_id: str) -> dict:
        service, _ = self._ready()
        answer = service.poll(request_id)
        if answer["state"] == "unknown":
            raise ApiError(404, "unknown_plan", "This plan has expired. Plan again.")
        return self.with_places(answer)

    def cancel(self, request_id: str) -> dict:
        return {"state": self._ready()[0].cancel(request_id)["state"]}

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
                calls = [c for c in graph.trips[x["vehicle"]].calls if x["from_seq"] <= c.seq <= x["to_seq"]]
                stops.update(c.stop_id for c in calls)
                out["calls"] = [{"seq": c.seq, "stop": c.stop_id, "arrive_sec": c.arrival_sec,
                                 "depart_sec": c.departure_sec} for c in calls]
            return out
        out = walk(answer)
        out["places"] = {s: {"name": plain_name(graph.stops[s].name), "lat": graph.stops[s].lat, "lon": graph.stops[s].lon,
                             "mode": graph.stops[s].mode_hint} for s in sorted(stops) if s in graph.stops}
        return out

    def share(self, request_id: str, body: dict) -> dict:
        """Start a shared trip from one option of a finished plan."""
        service, _ = self._ready()
        answer = service.poll(request_id)
        if answer.get("state") != "done":
            raise ApiError(404, "unknown_plan", "This plan has expired. Plan again.")
        if set(body) != {"category", "you", "names"} or not isinstance(body["names"], dict):
            raise ApiError(400, "invalid_request", "Sharing needs category, you and names.")
        option = answer["organiser"]["categories"].get(body["category"]) if isinstance(body["category"], str) else None
        if option is None or "travellers" not in option:
            raise ApiError(400, "unknown_option", "That option is not available for this group.")
        people, names = option["travellers"], body["names"]
        if (not isinstance(body["you"], str) or body["you"] not in people or set(names) != set(people)
                or not all(isinstance(n, str) and 0 < len(n.strip()) <= MAX_LABEL for n in names.values())):
            raise ApiError(400, "invalid_request", f"Give everyone a name of 1 to {MAX_LABEL} characters.")
        day = service.generation.service_date
        ends = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(4)).timestamp()
        about = {"service_date": str(day), "generation": answer["generation"], "category": body["category"],
                 "practice": self.replay, "requirements": answer["organiser"]["requirements"],
                 "ends": self._ends.get(request_id, {})}
        token = self.trips.create(people, answer["organiser"]["fallback"]["travellers"],
                                  {t: n.strip() for t, n in names.items()}, body["you"], about,
                                  self.clock() + 12 * 3600 if self.replay else ends)
        return {"token": token}

    def trip(self, token: str) -> dict:
        return self.with_places(self.trips.view(token))

    def update_trip(self, token: str, body: dict) -> dict:
        return self.with_places(self.trips.update(token, body))


def content_policy(index_html: str) -> str:
    """Only this server's own scripts run: inline ones in the built page are allowed by their hash."""
    # A browser reads CRLF as LF before it hashes a script, so a page built on Windows is hashed that way too.
    inline = re.findall(r"<script>(.*?)</script>", index_html.replace("\r\n", "\n"), re.S)
    hashes = " ".join(f"'sha256-{base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()}'" for s in inline)
    return (f"default-src 'self'; script-src 'self' {hashes}; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src https://fonts.gstatic.com; img-src 'self' data: https://server.arcgisonline.com; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")


def make_handler(app: App, static: Path | None) -> type[BaseHTTPRequestHandler]:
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
                    case ("POST", "plans"):
                        out = app.submit(body)
                    case ("GET", "plans", rid):
                        out = app.plan(rid)
                    case ("DELETE", "plans", rid):
                        out = app.cancel(rid)
                    case ("POST", "plans", rid, "trip"):
                        out = app.share(rid, body)
                    case ("GET", "trips", token):
                        out = app.trip(token)
                    case ("POST", "trips", token):
                        out = app.update_trip(token, body)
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
                                  {"Content-Security-Policy": content_policy(data.decode())})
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
    ap = argparse.ArgumentParser(description="Serve the Unison trial app and API.")
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 lets phones on the same network connect")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--replay", action="store_true",
                    help="Practice mode: allow a prepared date that has passed. The app says so on every screen")
    ap.add_argument("--static", type=Path, default=Path("frontend/dist"))
    ap.add_argument("--memory-limit-mb", type=float, default=4000.0)
    args = ap.parse_args(argv)
    if not CURRENT.exists():
        print("No timetable is prepared. Run: python -m unison.cli prepare --date YYYY-MM-DD")
        return 1
    current = json.loads(CURRENT.read_text(encoding="utf-8"))
    if current["service_date"] < str(dt.date.today()) and not args.replay:
        print(f"The prepared timetable ({current['service_date']}) has passed. Prepare a new date, or practise with --replay.")
        return 1

    practice = args.replay or current["practice_only"]  # built without TfL's change times: nobody travels on it
    app = App(replay=practice)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(app, args.static))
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
