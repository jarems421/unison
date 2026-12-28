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
from unison.groups import ApiError, Store
from unison.ingestion import track_shapes
from unison.web import DETOUR_SEC, LIMITS, App, Limiter, Stations, content_policy, make_handler, plain_name
from http.server import ThreadingHTTPServer

SPOTS = {"O": (51.50, -0.10), "X": (51.52, -0.10), "D": (51.54, -0.10), "E": (51.52, -0.14)}
OPTIONS = dict(freeze_gc=False, check_native=False, today=lambda: dt.date(2026, 12, 21))


def graph():
    g = small_graph()
    for s, (lat, lon) in SPOTS.items():
        g.stops[s] = replace(g.stops[s], name=f"{s} Underground Station", lat=lat, lon=lon, mode_hint="underground")
    return g


def start(**over):
    return {"shape": "home", "place": "O", "time": "00:00", "you": {"name": "Ana", "to": "D", "time": None}, **over}


BEN = {"name": "Ben", "to": "E", "time": None}


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.now = dt.datetime(2026, 12, 20, 23, 0, tzinfo=dt.timezone.utc).timestamp()  # the evening before
        cls.app = App(clock=lambda: cls.now)
        cls.dir = tempfile.TemporaryDirectory()
        root = Path(cls.dir.name)
        (root / "dist").mkdir()
        (root / "dist/index.html").write_text("<script>let a = 1;</script><p>app</p>", encoding="utf-8")
        (root / "dist/app.js").write_text("1", encoding="utf-8")
        (root / "secret.txt").write_text("secret", encoding="utf-8")
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.app, root / "dist"))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.loading = cls.call("GET", "/api/health"), cls.call("POST", "/api/groups", start())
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

    def ok(self, method, path, value=None):
        status, r = self.call(method, path, value)
        self.assertEqual(status, 200, r)
        return r

    def refused(self, code, method, path, value=None):
        status, r = self.call(method, path, value)
        self.assertEqual(r.get("error", {}).get("code"), code, (status, r))
        return status

    def gathered(self, **over):
        """Ana starts a trip and Ben joins: (Ana's link, Ben's link, the invitation)."""
        ana = self.ok("POST", "/api/groups", start(**over))["token"]
        invite = self.ok("GET", f"/api/trips/{ana}")["invite"]
        return ana, self.ok("POST", f"/api/invites/{invite}", BEN)["token"], invite

    def planned(self, ana):
        self.ok("POST", f"/api/trips/{ana}/plan", {})
        for _ in range(200):
            done = self.ok("GET", f"/api/trips/{ana}/plan")
            if done["state"] not in ("pending", "running"):
                return done
            time.sleep(0.02)
        self.fail("not planned")

    def going(self):
        ana, ben, invite = self.gathered()
        self.planned(ana)
        return ana, ben, invite, self.ok("POST", f"/api/trips/{ana}", {"do": "choose", "category": "Balanced"})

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

    def test_a_timed_change_keeps_no_one(self) -> None:
        _, ben, _, _ = self.going()
        view = self.ok("GET", f"/api/trips/{ben}")["trip"]
        step = next(i for i, x in enumerate(view["plan"]["actions"]) if x["action"] in ("change", "walk"))
        allowed = view["plan"]["actions"][step]["minimum_sec"]
        send = lambda **over: ("POST", f"/api/trips/{ben}", {"do": "timed", "trip": view["id"], "step": step, "seconds": 45, **over})
        kept = Path(self.dir.name) / "run/timings.jsonl"
        self.refused("practice", *send())  # nowhere to keep them
        self.app.timings = kept
        self.addCleanup(setattr, self.app, "timings", None)
        self.app.replay = True
        self.refused("practice", *send())
        self.app.replay = False
        self.refused("invalid_request", *send())  # the evening before: nobody is travelling yet
        self.addCleanup(setattr, type(self), "now", self.now)
        type(self).now = self.now + 3600 + view["plan"]["rides"][0]["arrive_sec"]
        for bad in ({"step": 0}, {"step": step - 1}, {"step": 99}, {"seconds": 5}, {"seconds": 4 * max(60, allowed) + 1}, {"seconds": True}, {"who": "B"}):
            self.refused("invalid_request", *send(**bad))
        self.refused("plan_changed", *send(trip="old"))
        self.assertFalse(kept.exists())
        self.ok(*send())
        self.refused("invalid_request", *send())  # once each
        record = json.loads(kept.read_text(encoding="utf-8"))
        self.assertEqual(record, {"change": "X|t|u", "from": "X", "to": "X", "seconds": 45, "month": "2026-12", "hour": 0})

    def test_a_plan_can_be_drawn(self) -> None:
        trips = self.app.service.generation.graph.trips.values()
        self.app.shapes = {track_shapes.key(t.mode, t.line_name, "O", "X"): "drawn" for t in trips}
        self.addCleanup(setattr, self.app, "shapes", {})
        done = self.planned(self.gathered()[0])
        self.assertEqual((done["state"], done["status"], done["group_changed"]), ("done", "ok", False))
        ride = done["organiser"]["categories"]["Balanced"]["travellers"]["A"]["rides"][0]
        self.assertEqual([c["stop"] for c in ride["calls"]], ["O", "X", "D"])
        self.assertEqual([c.get("path") for c in ride["calls"]], ["drawn", None, None])  # a hop without one is drawn straight
        self.assertEqual(ride["with"][0]["who"], ["B"])
        self.assertEqual(done["places"]["O"], {"name": "O", "lat": 51.5, "lon": -0.1, "mode": "underground"})

    def test_bad_requests_are_refused_with_a_reason(self) -> None:
        you = start()["you"]
        for value, code in ((start(knob=1), "invalid_request"), (start(shape="away"), "invalid_request"), (start(shape=["home"]), "invalid_request"),
                            (start(place="nowhere"), "unknown_station"), (start(place=["O"]), "unknown_station"), (start(place=None), "unknown_station"),
                            (start(time="7pm"), "invalid_request"), (start(time="24:00"), "invalid_request"), (start(you=5), "invalid_request"),
                            (start(you={**you, "to": "O"}), "same_station"), (start(you={**you, "from": "X"}), "invalid_request"),
                            (start(you={**you, "name": " "}), "invalid_request"), (start(you={**you, "name": "x" * 25}), "invalid_request"),
                            (start(you={**you, "name": "a\nb"}), "invalid_request"), (start(you={**you, "time": 5}), "invalid_request"),
                            (start(shape="mixed"), "invalid_request")):
            with self.subTest(code=code, value=value):
                self.assertEqual(self.refused(code, "POST", "/api/groups", value), 400)
        ana, ben, invite = self.gathered()
        self.assertEqual(self.refused("name_taken", "POST", f"/api/invites/{invite}", {**BEN, "name": "ana"}), 409)
        for path in ("/api/trips/none", "/api/invites/none", f"/api/invites/{ana}", f"/api/trips/{invite}"):
            self.assertEqual(self.refused("unknown_trip", "GET", path), 404)
        self.assertEqual(self.refused("unknown_plan", "GET", f"/api/trips/{ana}/plan"), 404)
        for bad in ({}, {"do": "fly"}, {"do": ["answer"]}, {"do": "answer", "answer": "maybe"}, {"do": "answer", "answer": "in", "x": 1},
                    {"do": "leave", "x": 1}, {"do": "edit", "name": "Ben"}):
            with self.subTest(bad=bad):
                self.assertEqual(self.call("POST", f"/api/trips/{ben}", bad)[0], 400)

    def test_transport_limits(self) -> None:
        json_type = {"Content-Type": "application/json"}
        self.assertEqual(self.raw("POST", "/api/groups", "{}", {"Content-Type": "text/plain"})[0].status, 415)
        self.assertEqual(self.raw("POST", "/api/groups", "x" * 40_000, json_type)[0].status, 413)
        self.assertEqual(self.raw("POST", "/api/groups", "[" * 30_000, json_type)[0].status, 400)
        self.assertEqual(self.raw("POST", "/api/groups", "[1]", json_type)[0].status, 400)

    def test_an_invitation_shows_no_ones_own_station(self) -> None:
        ana, ben, invite = self.gathered()
        seen = self.ok("GET", f"/api/invites/{invite}")
        self.assertEqual((seen["place"]["name"], [p["name"] for p in seen["people"]]), ("O", ["Ana", "Ben"]))
        self.assertEqual({k for p in seen["people"] for k in p}, {"id", "name"})
        friend, host = self.ok("GET", f"/api/trips/{ben}"), self.ok("GET", f"/api/trips/{ana}")
        self.assertFalse({"from", "to", "time", "link"} & {k for p in friend["people"] for k in p})
        self.assertEqual(friend["mine"]["to"], {"id": "E", "name": "E"})
        self.assertEqual([p.get("to", {}).get("name") for p in host["people"]], [None, "E"])

    def test_a_friends_link_shows_only_their_own_part(self) -> None:
        ana, ben, _, host = self.going()
        self.assertEqual(set(host["trip"]["plans"]), {"A", "B"})
        mine = self.ok("GET", f"/api/trips/{ben}")
        self.assertEqual((mine["you"], mine["stage"], mine["trip"]["plan"]["companions"]), ("B", "going", ["A"]))
        self.assertNotIn("plans", mine["trip"])
        self.assertNotIn("link", {k for p in mine["people"] for k in p})
        self.assertNotIn("D", mine["trip"]["places"])  # Ana's destination
        self.assertEqual((mine["trip"]["ends"], set(host["trip"]["ends"])), ({"B": {"from": "O", "to": "E"}}, {"A", "B"}))

    def test_only_the_organiser_plans_and_changes_the_group(self) -> None:
        ana, ben, _ = self.gathered()
        self.assertEqual(self.refused("not_yours", "POST", f"/api/trips/{ben}/plan", {}), 403)
        self.assertEqual(self.refused("not_yours", "GET", f"/api/trips/{ben}/plan"), 403)
        self.assertEqual(self.refused("not_yours", "DELETE", f"/api/trips/{ben}/plan"), 403)
        for change in ({"do": "end"}, {"do": "again"}, {"do": "remove", "person": "A"}, {"do": "promises", "promises": []},
                       {"do": "settings", "place": "X", "time": "00:00"}, {"do": "add", **BEN, "name": "Cal"}, {"do": "choose", "category": "Balanced"}):
            with self.subTest(change=change):
                self.assertEqual(self.refused("not_yours", "POST", f"/api/trips/{ben}", change), 403)

    def test_silence_is_never_agreement_and_progress_is_the_persons_own(self) -> None:
        ana, ben, _, host = self.going()
        plan = host["trip"]["id"]
        self.assertEqual({p["id"]: p["answer"] for p in host["people"]}, {"A": "in", "B": None})
        self.ok("POST", f"/api/trips/{ben}", {"do": "answer", "trip": plan, "answer": "in"})
        steps = len(host["trip"]["plans"]["B"]["actions"])
        for done, label in ((1, "travelling"), (steps, "arrived"), (0, "not started")):
            self.ok("POST", f"/api/trips/{ben}", {"do": "done", "trip": plan, "steps": done})
            seen = {p["id"]: p for p in self.ok("GET", f"/api/trips/{ana}")["people"]}
            self.assertEqual((seen["B"]["answer"], seen["B"]["progress"], seen["A"]["progress"]), ("in", label, "not started"))
        for bad in ({"steps": -1}, {"steps": steps + 1}, {"steps": True}, {"steps": "1"}, {}):
            self.assertEqual(self.call("POST", f"/api/trips/{ben}", {"do": "done", "trip": plan, **bad})[0], 400)

    def test_a_yes_counts_only_for_the_plan_it_was_given_to(self) -> None:
        ana, ben, _, first = self.going()
        old = first["trip"]["id"]
        self.ok("POST", f"/api/trips/{ben}", {"do": "answer", "trip": old, "answer": "in"})
        self.ok("POST", f"/api/trips/{ana}", {"do": "again"})
        self.assertEqual(self.ok("GET", f"/api/trips/{ben}")["stage"], "gathering")
        self.assertEqual(self.refused("plan_changed", "POST", f"/api/trips/{ben}", {"do": "answer", "trip": old, "answer": "in"}), 409)
        self.planned(ana)
        second = self.ok("POST", f"/api/trips/{ana}", {"do": "choose", "category": "Balanced"})
        self.assertNotEqual(second["trip"]["id"], old)
        self.assertEqual([p["answer"] for p in second["people"]], ["in", None])
        for stale in ({"do": "answer", "answer": "in"}, {"do": "done", "steps": 1}):
            self.assertEqual(self.refused("plan_changed", "POST", f"/api/trips/{ben}", {**stale, "trip": old}), 409)
        self.assertEqual([p["answer"] for p in self.ok("GET", f"/api/trips/{ana}")["people"]], ["in", None])

    def test_a_plan_is_only_chosen_for_the_group_it_was_made_for(self) -> None:
        ana, ben, invite = self.gathered()
        self.planned(ana)
        cal = self.ok("POST", f"/api/invites/{invite}", {"name": "Cal", "to": "X", "time": None})["token"]
        self.assertTrue(self.ok("GET", f"/api/trips/{ana}/plan")["group_changed"])
        self.assertEqual(self.refused("plan_changed", "POST", f"/api/trips/{ana}", {"do": "choose", "category": "Balanced"}), 409)
        self.ok("POST", f"/api/trips/{cal}", {"do": "leave"})
        self.refused("unknown_trip", "GET", f"/api/trips/{cal}")
        self.refused("plan_changed", "POST", f"/api/trips/{ana}", {"do": "choose", "category": "Balanced"})
        self.planned(ana)
        for bad in ("Quickest", ["Balanced"], None):
            self.refused("unknown_option", "POST", f"/api/trips/{ana}", {"do": "choose", "category": bad})

    def test_someone_drops_out_and_the_rest_plan_again(self) -> None:
        ana, ben, invite, first = self.going()
        plan = first["trip"]["id"]
        self.ok("POST", f"/api/trips/{ben}", {"do": "answer", "trip": plan, "answer": "out"})
        late = self.ok("POST", f"/api/invites/{invite}", {"name": "Cal", "to": "E", "time": None})["token"]
        waiting = self.ok("GET", f"/api/trips/{late}")
        self.assertEqual((waiting["stage"], waiting["planned"], "trip" in waiting), ("gathering", True, False))
        self.ok("POST", f"/api/trips/{ana}", {"do": "again"})
        self.planned(ana)
        again = self.ok("POST", f"/api/trips/{ana}", {"do": "choose", "category": "Balanced"})
        self.assertEqual({p["id"]: (p["coming"], p["in_plan"]) for p in again["people"]}, {"A": (True, True), "B": (False, False), "C": (True, True)})
        self.assertEqual((self.ok("GET", f"/api/trips/{late}")["stage"], self.ok("GET", f"/api/trips/{ben}")["stage"]), ("going", "gathering"))

    def test_nobody_is_replanned_from_the_start_once_someone_has_set_off(self) -> None:
        ana, ben, _, trip = self.going()
        self.ok("POST", f"/api/trips/{ben}", {"do": "done", "trip": trip["trip"]["id"], "steps": 1})
        self.assertEqual(self.refused("under_way", "POST", f"/api/trips/{ana}", {"do": "again"}), 409)

    def test_a_promise_is_never_quietly_dropped(self) -> None:
        ana, ben, _ = self.gathered()
        promise = {"kind": "together", "who": ["A", "B"], "whose": None, "minutes": 1}
        home = {"kind": "home", "who": ["A"], "whose": "B", "minutes": 1}
        for bad in ({**promise, "who": ["A"]}, {**promise, "who": ["A", "Z"]}, {**promise, "whose": "A"}, {**promise, "minutes": 0},
                    {**home, "who": ["B"]}, {**home, "whose": None}, {**home, "kind": "door"}, {}, 5):
            with self.subTest(bad=bad):
                self.assertEqual(self.call("POST", f"/api/trips/{ana}", {"do": "promises", "promises": [bad]})[0], 400)
        self.ok("POST", f"/api/trips/{ana}", {"do": "promises", "promises": [promise]})
        self.assertEqual(self.planned(ana)["organiser"]["requirements"][0]["travellers"], ["A", "B"])
        self.ok("POST", f"/api/trips/{ana}", {"do": "add", "name": "Cal", "to": "E", "time": None})
        self.ok("POST", f"/api/trips/{ben}", {"do": "leave"})
        left = self.ok("GET", f"/api/trips/{ana}")["promises"]
        self.assertEqual((len(left), left[0]["broken"]), (1, True))
        self.assertEqual(self.refused("broken_promise", "POST", f"/api/trips/{ana}/plan", {}), 400)
        self.ok("POST", f"/api/trips/{ana}", {"do": "promises", "promises": []})
        self.planned(ana)

    def test_a_group_holds_two_to_twelve(self) -> None:
        ana = self.ok("POST", "/api/groups", start())["token"]
        self.assertEqual(self.refused("alone", "POST", f"/api/trips/{ana}/plan", {}), 400)
        for i in range(11):
            self.ok("POST", f"/api/trips/{ana}", {"do": "add", "name": f"P{i}", "to": "E", "time": None})
        self.assertEqual(self.refused("full", "POST", f"/api/trips/{ana}", {"do": "add", "name": "Lou", "to": "E", "time": None}), 409)
        invite = self.ok("GET", f"/api/trips/{ana}")["invite"]
        self.assertTrue(self.ok("GET", f"/api/invites/{invite}")["full"])

    def test_ending_a_trip_removes_it_for_everyone(self) -> None:
        ana, ben, invite, _ = self.going()
        self.assertEqual(self.ok("POST", f"/api/trips/{ana}", {"do": "end"}), {"state": "ended"})
        for path in (f"/api/trips/{ana}", f"/api/trips/{ben}", f"/api/invites/{invite}"):
            self.refused("unknown_trip", "GET", path)

    def test_the_app_is_served_and_nothing_beside_it(self) -> None:
        r, data = self.raw("GET", "/")
        self.assertIn(b"app", data)
        self.assertIn("'sha256-", r.headers["Content-Security-Policy"])
        self.assertEqual(self.raw("GET", "/app.js")[0].headers["Content-Type"], "text/javascript")
        for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/..\\secret.txt", "//secret.txt", "/missing.js"):
            r, data = self.raw("GET", path)
            self.assertNotIn(b"secret", data, path)
        self.assertEqual(self.raw("POST", "/", "{}")[0].status, 405)


class TimeAndRestartTests(unittest.TestCase):
    def app(self, now, store=None, **options):
        app = App(clock=lambda: now[0], store=store)
        app.load(graph(), freeze_gc=False, check_native=False, **options)
        self.addCleanup(app.service.close)
        return app

    def test_a_trip_cannot_start_in_the_past(self) -> None:
        now = [dt.datetime(2026, 12, 21, 0, 0, 30, tzinfo=dt.timezone.utc).timestamp()]
        app = self.app(now)
        ana = app.start(start())["token"]
        app.join(app.trip(ana)["invite"], BEN)
        app.start_plan(ana)
        now[0] += 60
        with self.assertRaises(ApiError) as e:
            app.start_plan(ana)
        self.assertEqual(e.exception.code, "past_time")

    def test_trips_survive_a_restart_and_are_erased_when_the_day_ends(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            path, now = Path(d) / "groups.sqlite3", [dt.datetime(2026, 12, 20, 23, 0, tzinfo=dt.timezone.utc).timestamp()]
            store = Store(path)
            app = self.app(now, store)
            ana = app.start(start(you={"name": "Anastasia", "to": "D", "time": None}))["token"]
            ben = app.join(app.trip(ana)["invite"], BEN)["token"]
            app.start_plan(ana)
            while app.plan(ana)["state"] in ("pending", "running"):
                time.sleep(0.02)
            app.change(ana, {"do": "choose", "category": "Balanced"})
            before = app.trip(ben)
            app.change(ben, {"do": "answer", "trip": before["trip"]["id"], "answer": "in"})
            store.close()

            store = Store(path)
            again = App(clock=lambda: now[0], store=store)  # its timetable has not loaded yet
            self.assertEqual(again.trip(ben)["trip"]["plan"], before["trip"]["plan"])
            self.assertEqual([p["answer"] for p in again.trip(ana)["people"]], ["in", "in"])
            now[0] = dt.datetime(2026, 12, 22, 3, 59, tzinfo=dt.timezone.utc).timestamp()
            again.trip(ben)
            now[0] += 60
            with self.assertRaises(ApiError):
                again.trip(ben)
            self.assertEqual((again.groups._groups, again.groups._links, store.load()), ({}, {}, []))
            store.close()
            self.assertNotIn(b"Anastasia", path.read_bytes())

    def test_a_group_past_its_day_is_erased_at_the_next_start(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = Store(Path(d) / "g.sqlite3")
            store.save({"invite": "i", "expires": 5.0, "people": {"A": {"token": "t"}}})
            self.assertEqual(App(clock=lambda: 10.0, store=store).groups._groups, {})
            self.assertEqual(store.load(), [])
            store.close()


class LimiterTests(unittest.TestCase):
    def test_one_address_is_slowed_and_then_forgotten(self) -> None:
        now = [0.0]
        limiter = Limiter(lambda: now[0])
        for _ in range(LIMITS["start"]):
            limiter.check("start", "a")
        with self.assertRaises(ApiError) as e:
            limiter.check("start", "a")
        self.assertEqual(e.exception.http, 429)
        limiter.check("start", "b")
        limiter.check("join", "a")
        now[0] = 601.0
        limiter.check("start", "a")
        self.assertEqual(list(limiter._seen), [("start", "a")])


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
