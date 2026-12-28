"""Review of Engineering 4.6 (docs/engineering/18): malformed requests never stop the service, a finished
plan is never expired by its explanation, answers are forgotten, missed-change facts say when the
timetable ran out, an approval covers the requirements, and a trial day must be an ordinary one."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
import random
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.error

from oracle_fixtures import fx
from scenario_adapter import to_production
from test_service import request, service
from unison import service as service_module
from unison.ingestion import interchange_survey
from unison.ingestion.prepare import rail_feed_problem, special_day
from unison.models import AccessStop, CompanionConstraint, TravellerRequest
from unison.reliability import if_missed
from unison.replanning import _proposal_id
from unison.routing.budget import process_private_mb
from unison.routing.collective import plan_collective_journey
from unison.routing.exact import INF, ReadyAt, forward_earliest
from unison.routing.individual import CompiledTimetableIndex


class MalformedRequestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.svc = service()
        self.addCleanup(self.svc.close)

    def test_wrong_types_are_refused_and_never_raise(self) -> None:
        def person(**over):
            return request(travellers=[{**request()["travellers"][0], **over}])
        pair = {"travellers": ["A", "B"]}
        for raw in (None, 5, [], request(travellers=5), request(travellers={"id": "A"}), request(requirements=5),
                    request(requirements=[{"travellers": [["A"], "B"]}]), request(requirements=[{**pair, "recipient": ["B"]}]),
                    person(id=["A"]), person(id=7), person(id=" "), person(id="x" * 65), person(origins="O"),
                    person(origins=[{"stop": ["O"]}]), person(ready_at=5), person(onboard={"trip_id": [], "next_call_seq": 0}),
                    request(service_date=5), request(deadline_sec="60"), request(deadline_sec=float("nan"))):
            with self.subTest(raw=raw):
                r = self.svc.submit(raw)
                self.assertEqual(r["state"], "refused")
                self.assertIn(r["error"]["code"], ("invalid_request", "invalid_time"))

    def test_an_answer_that_cannot_be_shown_does_not_stop_the_worker(self) -> None:
        with mock.patch.object(service_module, "organiser_view", side_effect=TypeError("unshowable")):
            self.svc.submit(request(request_id="bad"))
            self.assertEqual(self.svc.wait("bad", 5)["state"], "error")
        self.svc.submit(request(request_id="good"))
        self.assertEqual(self.svc.wait("good", 5)["state"], "done")


class FinishedAnswerTests(unittest.TestCase):
    def test_a_slow_explanation_never_expires_a_finished_plan(self) -> None:
        real = service_module.if_missed

        def slow(*a, **k):
            time.sleep(0.8)
            return real(*a, **k)
        svc = service()
        self.addCleanup(svc.close)
        with mock.patch.object(service_module, "if_missed", slow):
            svc.submit(request(request_id="q", deadline_sec=0.7))
            self.assertEqual(svc.wait("q", 5)["state"], "done")

    def test_scans_stop_when_time_is_up(self) -> None:
        g, _, _ = to_production(CHANGE)
        index, plan, reqs = planned(g)
        rows = if_missed(index, plan, reqs, out_of_time=lambda: True)["A"]
        self.assertTrue(rows)
        self.assertTrue(all(m.next_arrival_sec is None and not m.exact for m in rows))

    def test_finished_answers_are_forgotten_by_number_and_by_age(self) -> None:
        svc = service(keep_answers=2)
        self.addCleanup(svc.close)
        for i in range(5):
            svc.submit(request(request_id=f"q{i}"))
            svc.wait(f"q{i}", 5)
        svc.submit(request(request_id="last"))
        svc.wait("last", 5)
        self.assertEqual(svc.poll("q0")["state"], "unknown")
        self.assertEqual(svc.poll("q4")["state"], "done")
        svc.keep_answers_sec = 0.0
        svc.submit(request(request_id="after"))
        self.assertEqual(svc.poll("q4")["state"], "unknown")


CHANGE = fx({"t": ("OX", 100, 400), "u": ("XD", 900, 1200)}, ["OD", "OD"], "X")


def planned(g):
    index = CompiledTimetableIndex.build(g)
    reqs = tuple(TravellerRequest(t, (AccessStop("O", 0),), (AccessStop("D", 0),), 0, 900) for t in "AB")
    plan = plan_collective_journey(index, reqs).recommended_by_category["Balanced"]
    return index, plan, {r.traveller_id: r for r in reqs}


class WindowEdgeTests(unittest.TestCase):
    def test_nothing_found_past_the_window_is_not_a_fact(self) -> None:
        g, _, _ = to_production(CHANGE)
        for window, exact in (((0, 1000), False), ((0, 86400), True)):
            with self.subTest(window=window):
                g.time_window_sec = window
                (m,) = if_missed(*planned(g))["A"]
                self.assertIsNone(m.next_arrival_sec)
                self.assertEqual(m.exact, exact)


class MissedChangeScanTests(unittest.TestCase):
    def test_stopping_at_the_arrival_gives_the_full_scans_answer(self) -> None:
        """The scan now ends once nothing later can arrive earlier; the reference runs the whole horizon."""
        rng, compared = random.Random(4600), 0
        for _ in range(60):
            t1 = rng.randrange(200, 500)
            trips = {"t": ("OX", 100, t1)}
            for i in range(rng.randint(2, 6)):
                dep = t1 + rng.randrange(0, 1500)
                route = rng.choice(("XD", "XYD", "YD", "XY"))
                times = [dep]
                for _s in route[1:]:
                    times.append(times[-1] + rng.randrange(60, 600))
                trips[f"u{i}"] = (route, *times)
            g, _, _ = to_production(fx(trips, ["OD", "OD"], "XY"))
            index = CompiledTimetableIndex.build(g)
            reqs = tuple(TravellerRequest(t, (AccessStop("O", 0),), (AccessStop("D", 0),), 0, 3600) for t in "AB")
            plan = plan_collective_journey(index, reqs).recommended_by_category.get("Balanced")
            if plan is None:
                continue
            for m in if_missed(index, plan, {r.traveller_id: r for r in reqs})["A"]:
                ready = m.departure_sec + 1
                full = forward_earliest(index, "A", [ReadyAt(m.stop_id, ready, 0, "")], {"D": 0}, ready, ready_time_sec=0,
                                        scan_until_sec=ready + 7200, reconstruct=False).arrival_sec
                self.assertEqual(m.next_arrival_sec, None if full >= INF else full)
                compared += 1
        self.assertGreater(compared, 20)


class EveryOptionIsExplainedTests(unittest.TestCase):
    def test_each_category_carries_its_missed_changes(self) -> None:
        g, _, _ = to_production(CHANGE)
        g.service_date, g.time_window_sec = "2026-12-21", (0, 86400)
        svc = service_module.TrialService(g, freeze_gc=False, check_native=False, today=lambda: dt.date(2026, 12, 21))
        self.addCleanup(svc.close)
        svc.submit(request(request_id="q", travellers=[
            {"id": t, "origins": [{"stop": "O"}], "destinations": [{"stop": "D"}], "ready_at": "2026-12-21T00:00"} for t in "AB"]))
        cats = svc.wait("q", 5)["organiser"]["categories"]
        self.assertGreater(len(cats), 1)
        for cat, p in cats.items():
            self.assertEqual([m["at"] for m in p["travellers"]["A"]["if_missed"]], ["X"], cat)


class ProposalIdentityTests(unittest.TestCase):
    def test_dropping_a_requirement_is_a_different_proposal(self) -> None:
        g, _, _ = to_production(CHANGE)
        _, plan, reqs = planned(g)
        r = tuple(reqs.values())
        keep = _proposal_id(1, "v", plan, r, (CompanionConstraint(("A", "B")),))
        self.assertNotEqual(keep, _proposal_id(1, "v", plan, r, ()))
        self.assertEqual(keep, _proposal_id(1, "v", plan, r, (CompanionConstraint(("A", "B")),)))


class TrialDayTests(unittest.TestCase):
    HOLIDAYS = {"england-and-wales": {"events": [{"title": "Boxing Day", "date": "2026-12-28"},
                                                {"title": "Good Friday", "date": "2027-03-26"}]}}

    def test_only_ordinary_days_are_prepared(self) -> None:
        for day, ordinary in (("2026-12-29", True), ("2026-12-28", False), ("2027-03-26", False), ("2026-12-31", False),
                              ("2026-12-24", False), ("2027-03-27", False)):  # the last is beyond the published list
            with self.subTest(day=day):
                self.assertEqual(special_day(dt.date.fromisoformat(day), self.HOLIDAYS) is None, ordinary)

    def test_the_rail_release_must_cover_the_day(self) -> None:
        meta = {"feed_start_date": "20261217", "feed_end_date": "20270317"}
        self.assertIsNone(rail_feed_problem(dt.date(2027, 1, 12), meta))
        self.assertIsNotNone(rail_feed_problem(dt.date(2027, 4, 1), meta))


class SurveyRefusalTests(unittest.TestCase):
    """On 28 December 2026 TfL's planner answered every survey request with HTTP 403. The refusals were
    cached as answers, so every later survey would have found no change times at all."""
    TARGETS = [{"origin": "O1", "destination": "D1"}, {"origin": "O2", "destination": "D2"}]

    def survey(self, folder: Path, code: int, key: str = ""):
        seen = []

        def urlopen(req, timeout):
            seen.append(req.full_url)
            raise urllib.error.HTTPError(req.full_url, code, "no", {}, None)
        with mock.patch.object(interchange_survey.urllib.request, "urlopen", urlopen), \
                mock.patch.object(interchange_survey.time, "sleep"), \
                mock.patch.dict("os.environ", {"TFL_APP_KEY": key}):
            try:
                return seen, interchange_survey.fetch(self.TARGETS, "20270112", folder / "out.json", folder / "cache")
            except interchange_survey.SurveyRefused as exc:
                return seen, exc

    def test_a_refusal_stops_the_survey_and_is_never_remembered(self) -> None:
        for code in (401, 403, 429):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as d:
                seen, result = self.survey(Path(d), code, key="secret")
                self.assertIsInstance(result, interchange_survey.SurveyRefused)
                self.assertEqual(len(seen), 1)
                self.assertIn("app_key=secret", seen[0])
                self.assertNotIn("secret", str(result))
                self.assertFalse((Path(d) / "out.json").exists())
                self.assertEqual(list((Path(d) / "cache").iterdir()), [])

    def test_only_definite_answers_are_remembered(self) -> None:
        for code, cached, unanswered in ((404, 2, 0), (300, 2, 0), (500, 0, 2)):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as d:
                seen, result = self.survey(Path(d), code)
                self.assertNotIn("app_key", seen[0])
                self.assertEqual(len(list((Path(d) / "cache").iterdir())), cached)
                self.assertEqual(result["unanswered"], unanswered)


class MemoryCheckTests(unittest.TestCase):
    def test_the_memory_check_works_while_another_thread_uses_it(self) -> None:
        """A request arriving during someone else's planning used to make that plan fail (Windows)."""
        problems: list[str] = []

        def check() -> None:
            try:
                for _ in range(1500):
                    process_private_mb()
            except Exception as exc:  # noqa: BLE001 - reported below
                problems.append(f"{type(exc).__name__}: {exc}")
        interval = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)  # makes the threads interleave inside the call
        try:
            threads = [threading.Thread(target=check) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        finally:
            sys.setswitchinterval(interval)
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
