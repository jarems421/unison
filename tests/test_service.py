"""Engineering 4.6: the trial service boundary (review C5).

Dated requests against one pinned timetable generation, server-owned knobs, an immediate pending or
refused answer, one deadline counted from submission (queue time included), cancellation, bounded
queue and memory, nothing published late, a startup parity check and frozen collector, and
active-plan changes switched off."""

from __future__ import annotations

import datetime as dt
import gc
import threading
import time
import unittest

from oracle_fixtures import fx
from scenario_adapter import to_production
from unison.routing.collective import plan_collective_journey
from unison.service import TrialService


def graph(day: str = "2026-12-21", window=(0, 26 * 3600)):
    g, _, _ = to_production(fx({"t": ("OXD", 100, 400, 800), "u": ("XE", 520, 900)}, ["OD", "OE"], "X"))
    g.service_date, g.time_window_sec = day, window
    return g


def request(**over):
    raw = {"service_date": "2026-12-21",
           "travellers": [{"id": "A", "origins": [{"stop": "O"}], "destinations": [{"stop": "D"}], "ready_at": "2026-12-21T00:00"},
                          {"id": "B", "origins": [{"stop": "O"}], "destinations": [{"stop": "E"}], "ready_at": "2026-12-21T00:00"}]}
    raw.update(over)
    return raw


def service(**kw):
    kw.setdefault("freeze_gc", False)
    kw.setdefault("check_native", False)
    kw.setdefault("today", lambda: dt.date(2026, 12, 21))
    return TrialService(graph(), **kw)


class RequestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.svc = service()

    def tearDown(self) -> None:
        self.svc.close()

    def refused(self, raw) -> str:
        r = self.svc.submit(raw)
        self.assertEqual(r["state"], "refused", r)
        return r["error"]["code"]

    def test_a_dated_request_is_planned_and_pinned(self) -> None:
        r = self.svc.submit(request(request_id="q1"))
        self.assertEqual(r["state"], "pending")
        done = self.svc.wait("q1", 10)
        self.assertEqual((done["state"], done["status"]), ("done", "ok"))
        self.assertEqual(done["generation"], self.svc.generation.version)
        self.assertEqual(done["organiser"]["service_date"], "2026-12-21")
        self.assertEqual(set(done["travellers"]), {"A", "B"})

    def test_dates_and_times_outside_the_snapshot_are_refused(self) -> None:
        self.assertEqual(self.refused(request(service_date="2026-12-22")), "outside_snapshot")
        late = request()
        late["travellers"][0]["ready_at"] = "2026-12-23T01:00"
        self.assertEqual(self.refused(late), "outside_snapshot")
        offset = request()
        offset["travellers"][0]["ready_at"] = "2026-12-21T00:00+00:00"
        self.assertEqual(self.refused(offset), "invalid_time")
        after_midnight = request()  # 01:00 the next calendar day is 25:00 on this service day
        after_midnight["travellers"][0]["ready_at"] = "2026-12-22T01:00"
        self.assertEqual(self.svc.submit(after_midnight)["state"], "pending")

    def test_a_past_service_day_is_stale(self) -> None:
        past = service(today=lambda: dt.date(2026, 12, 22))
        try:
            r = past.submit(request())
            self.assertEqual(r["error"]["code"], "stale_snapshot")
            self.assertTrue(past.health()["stale"])
        finally:
            past.close()

    def test_knobs_unknown_fields_and_delivery_are_refused(self) -> None:
        self.assertEqual(self.refused(request(cartesian_exact_limit=0)), "invalid_request")
        knob = request()
        knob["travellers"][0]["max_changes"] = 9
        self.assertEqual(self.refused(knob), "invalid_request")
        deliver = request(requirements=[{"travellers": ["A", "B"], "mode": "escort_to_destination", "recipient": "B"}])
        self.assertEqual(self.refused(deliver), "unsupported_requirement")
        self.assertEqual(self.refused(request(deadline_sec=10_000)), "invalid_request")

    def test_planner_refusals_come_back_as_results(self) -> None:
        dup = request(request_id="dup")
        dup["travellers"][0]["destinations"] = [{"stop": "D"}, {"stop": "D", "walk_sec": 60}]
        self.svc.submit(dup)
        r = self.svc.wait("dup", 10)
        self.assertEqual(r["status"], "unsupported_request")

    def test_changing_an_agreed_plan_is_switched_off(self) -> None:
        self.assertEqual(self.svc.propose_change()["state"], "disabled")


class BoundedWorkTests(unittest.TestCase):
    def slow(self, seconds: float, calls: list):
        def plan(index, travellers, constraints, budget):
            calls.append(1)
            end = time.monotonic() + seconds
            while time.monotonic() < end and not budget.cancelled:
                time.sleep(0.005)
            return plan_collective_journey(index, travellers, constraints, budget=budget)
        return plan

    def test_a_full_queue_refuses_before_any_work(self) -> None:
        calls: list = []
        svc = service(max_queue=2, plan=self.slow(0.3, calls))
        try:
            states = [svc.submit(request(request_id="q0"))["state"]]
            time.sleep(0.1)  # the worker has taken q0; the queue holds what waits
            states += [svc.submit(request(request_id=f"q{i}"))["state"] for i in range(1, 5)]
            self.assertEqual(states, ["pending", "pending", "pending", "refused", "refused"])
            self.assertEqual(svc.submit(request(request_id="q0"))["error"]["code"], "duplicate_request")
        finally:
            svc.close()

    def test_queue_time_counts_and_an_expired_request_never_starts(self) -> None:
        calls: list = []
        svc = service(plan=self.slow(0.4, calls))
        try:
            svc.submit(request(request_id="first"))
            svc.submit(request(request_id="hurry", deadline_sec=0.1))
            self.assertEqual(svc.wait("hurry", 5)["state"], "expired")
            self.assertEqual(svc.wait("first", 5)["state"], "done")
            self.assertEqual(len(calls), 1)  # the expired request did no work
        finally:
            svc.close()

    def test_cancelling_a_running_or_queued_request(self) -> None:
        calls: list = []
        svc = service(plan=self.slow(5.0, calls))
        try:
            svc.submit(request(request_id="run"))
            svc.submit(request(request_id="wait"))
            time.sleep(0.05)
            self.assertEqual(svc.cancel("wait")["state"], "cancelled")
            t0 = time.monotonic()
            svc.cancel("run")
            r = svc.wait("run", 5)
            self.assertEqual(r["state"], "cancelled")
            self.assertNotIn("organiser", r)  # nothing published
            self.assertLess(time.monotonic() - t0, 1.0)
        finally:
            svc.close()

    def test_memory_admission(self) -> None:
        svc = service(memory_limit_mb=1.0)
        try:
            r = svc.submit(request())
            if r["state"] == "refused":  # a platform with a current-memory probe
                self.assertEqual(r["error"]["code"], "overloaded")
        finally:
            svc.close()

    def test_a_new_generation_applies_only_to_later_requests(self) -> None:
        calls: list = []
        svc = service(plan=self.slow(0.3, calls))
        try:
            old = svc.generation.version
            svc.submit(request(request_id="before"))
            g2 = graph()
            g2.graph_version = "next-generation"
            swap = svc.swap_generation(g2)
            self.assertEqual(swap, {"previous": old, "current": "next-generation"})
            svc.submit(request(request_id="after"))
            self.assertEqual(svc.wait("before", 5)["generation"], old)
            self.assertEqual(svc.wait("after", 5)["generation"], "next-generation")
        finally:
            svc.close()

    def test_startup_freezes_the_collector_and_checks_the_kernel(self) -> None:
        svc = TrialService(graph(), today=lambda: dt.date(2026, 12, 21))
        try:
            self.assertGreater(svc.startup["gc_frozen_objects"], 0)
            self.assertIn("native_kernel", svc.startup)
            if svc.startup["native_kernel"] == "in use":
                self.assertEqual(len(svc.startup["native_kernel_sha256"]), 64)
        finally:
            svc.close()
            gc.unfreeze()
            from unison.routing import native_dp
            native_dp.FORCE = None


if __name__ == "__main__":
    unittest.main()
