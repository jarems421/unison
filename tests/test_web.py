"""The trial web API: what a browser may ask, what it gets back, and what each private link shows."""

from __future__ import annotations

from dataclasses import replace
import datetime as dt
import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from test_service import graph as small_graph
from unison.web import DETOUR_SEC, App, Stations, Trips, content_policy, make_handler, plain_name
from http.server import ThreadingHTTPServer

SPOTS = {"O": (51.50, -0.10), "X": (51.52, -0.10), "D": (51.54, -0.10), "E": (51.52, -0.14)}
OPTIONS = dict(freeze_gc=False, check_native=False, today=lambda: dt.date(2026, 12, 21))


def graph():
    g = small_graph()
    for s, (lat, lon) in SPOTS.items():
        g.stops[s] = replace(g.stops[s], name=f"{s} Underground Station", lat=lat, lon=lon, mode_hint="underground")
    return g


def body(**over):
    people = [{"id": t, "from": "O", "to": d, "ready_at": "2026-12-21T00:00"} for t, d in (("A", "D"), ("B", "E"))]
    return {"service_date": "2026-12-21", "travellers": people, **over}


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.now = 1_000.0
        cls.app = App(clock=lambda: cls.now)
        cls.dir = tempfile.TemporaryDirectory()
        root = Path(cls.dir.name)
        (root / "dist").mkdir()
        (root / "dist/index.html").write_text("<script>let a = 1;</script><p>app</p>", encoding="utf-8")
        (root / "dist/app.js").write_text("1", encoding="utf-8")
        (root / "secret.txt").write_text("secret", encoding="utf-8")
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.app, root / "dist"))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.loading = cls.call("GET", "/api/health"), cls.call("POST", "/api/plans", body())
        cls.app.load(graph(), **OPTIONS)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.app.service.close()
        cls.dir.cleanup()

    @classmethod
    def raw(cls, method, path, payload=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", cls.server.server_port, timeout=10)
        c.request(method, path, payload, headers or {})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r, data

    @classmethod
    def call(cls, method, path, value=None):
        r, data = cls.raw(method, path, None if value is None else json.dumps(value),
                          {"Content-Type": "application/json"} if value is not None else {})
        return r.status, json.loads(data)

    def planned(self, **over):
        status, r = self.call("POST", "/api/plans", body(**over))
        self.assertEqual((status, r["state"]), (200, "pending"))
        for _ in range(200):
            status, done = self.call("GET", f"/api/plans/{r['request_id']}")
            if done["state"] not in ("pending", "running"):
                return r["request_id"], done
            time.sleep(0.02)
        self.fail("not planned")

    def shared(self):
        rid, _ = self.planned()
        status, r = self.call("POST", f"/api/plans/{rid}/trip",
                              {"category": "Balanced", "you": "A", "names": {"A": "Ana", "B": " Ben "}})
        self.assertEqual(status, 200)
        host = self.call("GET", f"/api/trips/{r['token']}")[1]
        return r["token"], host["links"]["B"], host

    def test_requests_wait_for_the_timetable(self) -> None:
        (_, health), (status, refused) = self.loading
        self.assertEqual(health, {"state": "loading"})
        self.assertEqual((status, refused["error"]["code"]), (503, "loading"))
        ready = self.call("GET", "/api/health")[1]
        # The app must be able to say how much extra time a failed promise was tried with.
        self.assertEqual((ready["service_date"], ready["max_extra_min"]), ("2026-12-21", DETOUR_SEC // 60))

    def test_stations_have_plain_names_lines_and_their_own_platforms(self) -> None:
        listing = self.call("GET", "/api/stations")[1]
        self.assertEqual([s["name"] for s in listing], ["D", "E", "O", "X"])
        self.assertEqual(self.app.stations.access("O"), [{"stop": "O", "walk_sec": 0}])
        self.assertEqual(plain_name("Bank Underground Station"), "Bank")
        self.assertEqual(plain_name("Peckham Rye Platform 1"), "Peckham Rye")

    def test_a_plan_can_be_drawn(self) -> None:
        _, done = self.planned()
        self.assertEqual((done["state"], done["status"]), ("done", "ok"))
        ride = done["organiser"]["categories"]["Balanced"]["travellers"]["A"]["rides"][0]
        self.assertEqual([c["stop"] for c in ride["calls"]], ["O", "X", "D"])
        self.assertEqual(ride["with"][0]["who"], ["B"])
        self.assertEqual(done["places"]["O"], {"name": "O", "lat": 51.5, "lon": -0.1, "mode": "underground"})

    def test_bad_requests_are_refused_with_a_reason(self) -> None:
        def person(**over):
            b = body()
            b["travellers"][0].update(over)
            return b
        for value, code in ((body(travellers=[]), "invalid_request"), (body(knob=1), "invalid_request"),
                            (body(travellers=5), "invalid_request"), (person(**{"from": "nowhere"}), "unknown_station"),
                            (person(**{"from": ["O"]}), "unknown_station"), (person(to="O"), "same_station"),
                            (person(ready_at="soon"), "invalid_time"), (person(id=["A"]), "invalid_request"),
                            (body(service_date="2026-12-22"), "outside_snapshot"),
                            (body(requirements=[{"travellers": ["A", "B"], "mode": "escort_to_destination", "recipient": "B"}]),
                             "unsupported_requirement")):
            with self.subTest(code=code, value=value):
                status, r = self.call("POST", "/api/plans", value)
                self.assertEqual((status, r["error"]["code"]), (400, code))
        self.assertEqual(self.call("GET", "/api/plans/r1")[0], 404)
        self.assertEqual(self.call("GET", "/api/health/x")[0], 404)

    def test_transport_limits(self) -> None:
        json_type = {"Content-Type": "application/json"}
        self.assertEqual(self.raw("POST", "/api/plans", "{}", {"Content-Type": "text/plain"})[0].status, 415)
        self.assertEqual(self.raw("POST", "/api/plans", "x" * 40_000, json_type)[0].status, 413)
        self.assertEqual(self.raw("POST", "/api/plans", "[" * 30_000, json_type)[0].status, 400)
        self.assertEqual(self.raw("POST", "/api/plans", "[1]", json_type)[0].status, 400)

    def test_a_friends_link_shows_only_their_own_part(self) -> None:
        _, friend, host = self.shared()
        self.assertEqual(set(host["plans"]), {"A", "B"})
        mine = self.call("GET", f"/api/trips/{friend}")[1]
        self.assertEqual((mine["you"], mine["plan"]["companions"]), ("B", ["A"]))
        self.assertFalse({"links", "plans"} & set(mine))
        self.assertNotIn("D", mine["places"])  # Ana's destination
        self.assertEqual((mine["ends"], set(host["ends"])), ({"B": {"from": "O", "to": "E"}}, {"A", "B"}))
        self.assertEqual([p["name"] for p in mine["people"]], ["Ana", "Ben"])

    def test_silence_is_never_agreement_and_progress_is_the_persons_own(self) -> None:
        host_link, friend, host = self.shared()
        self.assertEqual({p["id"]: p["answer"] for p in host["people"]}, {"A": "in", "B": None})
        self.assertEqual(self.call("POST", f"/api/trips/{friend}", {"answer": "in"})[0], 200)
        steps = len(host["plans"]["B"]["actions"])
        for done, label in ((1, "travelling"), (steps, "arrived"), (0, "not started")):
            self.call("POST", f"/api/trips/{friend}", {"done": done})
            seen = {p["id"]: p for p in self.call("GET", f"/api/trips/{host_link}")[1]["people"]}
            self.assertEqual((seen["B"]["answer"], seen["B"]["progress"], seen["A"]["progress"]), ("in", label, "not started"))
        for bad in ({"answer": "maybe"}, {"answer": ["in"]}, {"done": -1}, {"done": steps + 1}, {"done": True},
                    {"answer": "in", "done": 1}, {}):
            self.assertEqual(self.call("POST", f"/api/trips/{friend}", bad)[0], 400)

    def test_sharing_needs_a_real_option_and_a_name_for_everyone(self) -> None:
        rid, _ = self.planned()
        good = {"category": "Balanced", "you": "A", "names": {"A": "Ana", "B": "Ben"}}
        for change in ({"category": "Quickest"}, {"category": ["Balanced"]}, {"you": "C"}, {"you": ["A"]}, {"names": {"A": "Ana"}},
                       {"names": {"A": "Ana", "B": " "}}, {"names": {"A": "Ana", "B": "x" * 25}}, {"names": {"A": "Ana", "B": 5}}):
            with self.subTest(change=change):
                self.assertEqual(self.call("POST", f"/api/plans/{rid}/trip", {**good, **change})[0], 400)
        self.assertEqual(self.call("POST", "/api/plans/none/trip", good)[0], 404)

    def test_the_app_is_served_and_nothing_beside_it(self) -> None:
        r, data = self.raw("GET", "/")
        self.assertIn(b"app", data)
        self.assertIn("'sha256-", r.headers["Content-Security-Policy"])
        self.assertEqual(self.raw("GET", "/app.js")[0].headers["Content-Type"], "text/javascript")
        for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/..\\secret.txt", "//secret.txt", "/missing.js"):
            r, data = self.raw("GET", path)
            self.assertNotIn(b"secret", data, path)
        self.assertEqual(self.raw("POST", "/", "{}")[0].status, 405)


class TripLifetimeTests(unittest.TestCase):
    def test_a_trip_is_deleted_when_its_day_ends(self) -> None:
        now = [0.0]
        trips = Trips(lambda: now[0])
        part = {"actions": [{}], "companions": []}
        about = {"service_date": "2026-12-21", "generation": "g", "category": "Balanced", "practice": False, "requirements": [], "ends": {}}
        token = trips.create({"A": part, "B": part}, {}, {"A": "Ana", "B": "Ben"}, "A", about, expires=10.0)
        self.assertEqual(trips.view(token)["you"], "A")
        now[0] = 10.0
        with self.assertRaises(Exception):
            trips.view(token)
        self.assertEqual((trips._trips, trips._links), ([], {}))


class HelperTests(unittest.TestCase):
    def test_only_the_pages_own_scripts_may_run(self) -> None:
        policy = content_policy("<script>a()</script><script src='x.js'></script>")
        self.assertEqual(policy.count("sha256-"), 1)
        # A page checked out on Windows: the browser hashes the script with plain line feeds.
        self.assertEqual(content_policy("<script>a()\r\nb()</script>"), content_policy("<script>a()\nb()</script>"))
        self.assertNotIn("'unsafe-inline'", policy.split("script-src")[1].split(";")[0])

    def test_platforms_beyond_the_centre_still_belong_to_the_station(self) -> None:
        g = graph()
        g.stops["X"] = replace(g.stops["X"], hub_id="HUB", lat=51.503, lon=-0.10)  # 330 m from O, one complex
        g.stops["O"] = replace(g.stops["O"], hub_id="HUB")
        self.assertEqual([a for a in Stations(g).access("HUB")], [{"stop": "O", "walk_sec": 0}, {"stop": "X", "walk_sec": 0}])


if __name__ == "__main__":
    unittest.main()
