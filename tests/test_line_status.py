"""TfL's line information: what counts for a ride, and that "not known" never reads as "no problems"."""

from __future__ import annotations

import datetime as dt
import unittest

from unison.line_status import LineStatus, notices, touches
from unison.london_clock import london, timestamp

DAY = dt.date(2026, 12, 29)


def entry(line, severity, text, reason="", planned=False, stops=(), period=None):
    route = [{"routeSectionNaptanEntrySequence": [{"ordinal": i, "stopPoint": {"naptanId": s}} for i, s in enumerate(stops)][::-1]}]
    return {"name": line, "lineStatuses": [{
        "statusSeverity": severity, "statusSeverityDescription": text, "reason": reason,
        "validityPeriods": [dict(zip(("fromDate", "toDate"), period))] if period else [],
        "disruption": {"category": "PlannedWork" if planned else "RealTime", "affectedRoutes": route if stops else []}}]}


def ride(line, *stations, mode="underground"):
    return {"line": line, "mode": mode, "calls": [{"station": s} for s in stations]}


class NoticeTests(unittest.TestCase):
    CLOSURE = entry("District", 5, "Part Closure", "No service", True, "ABC", ("2026-12-26T04:30:00Z", "2026-12-30T01:29:00Z"))

    def test_a_closure_counts_only_along_its_stretch_and_direction(self) -> None:
        n = notices([self.CLOSURE], DAY, planned=True)[0]
        self.assertEqual((n["line"], n["closed"], n["stretches"]), ("District", True, [["A", "B", "C"]]))
        for stations, hit in (("ZAB", True), ("AC", True), ("BCZ", True), ("CBA", False), ("ZA", False), ("CZ", False), ("AZ", False)):
            with self.subTest(stations=stations):
                self.assertEqual(touches(n, list(stations)), hit)

    def test_planned_works_apply_to_their_own_days(self) -> None:
        for day, n in ((dt.date(2026, 12, 25), 0), (DAY, 1), (dt.date(2026, 12, 30), 0)):
            self.assertEqual(len(notices([self.CLOSURE], day, planned=True)), n, day)

    def test_good_service_is_not_a_notice_and_the_two_kinds_stay_apart(self) -> None:
        payload = [entry("Central", 10, "Good Service"), entry("Victoria", 9, "Minor Delays", "Signal failure"), self.CLOSURE]
        self.assertEqual([n["line"] for n in notices(payload, DAY, planned=False)], ["Victoria"])
        self.assertEqual([n["line"] for n in notices(payload, DAY, planned=True)], ["District"])


class LineStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = [timestamp(dt.datetime(2026, 12, 29, 19, 0))]
        self.asked: list[str] = []
        self.live = [entry("Victoria", 6, "Severe Delays", "Signal failure")]
        self.fail = False

    def ask(self, url):
        self.asked.append("planned" if "/Status/2026" in url else "live")
        if self.fail:
            raise OSError("no")
        return [NoticeTests.CLOSURE] if self.asked[-1] == "planned" else self.live

    def status(self):
        s = LineStatus(DAY, lambda: self.now[0], self.ask)
        s.look = lambda: None  # the tests refresh by hand
        return s

    def test_your_own_lines_only(self) -> None:
        s = self.status()
        s.refresh()
        on = s.on([ride("District", "A", "B"), ride("Victoria", "V", "W")])
        self.assertEqual([(n["line"], n["closed_on_route"]) for n in on["notices"]], [("District", True), ("Victoria", False)])
        self.assertEqual(s.on([ride("District", "X", "Y"), ride("Central", "A", "B")])["notices"], [])
        self.assertEqual(s.on([ride("36", "A", "B", mode="bus"), ride("Southern", "A", "B", mode="national-rail")])["not_checked"], ["Southern", "bus 36"])

    def test_a_closure_without_a_stated_stretch_is_still_shown(self) -> None:
        self.live = []
        s = LineStatus(DAY, lambda: self.now[0], lambda url: [entry("Tram", 4, "Planned Closure", "Works", True)])
        s.look = lambda: None
        s.refresh()
        self.assertEqual([(n["line"], n["closed_on_route"]) for n in s.on([ride("Tram", "A", "B", mode="tram")])["notices"]], [("Tram", False)])

    def test_old_or_failed_checks_are_not_known(self) -> None:
        s = self.status()
        self.assertEqual((s.on([])["planned_checked_sec"], s.on([])["live_checked_sec"]), (None, None))
        s.refresh()
        self.fail = True
        self.now[0] += 540
        s.refresh()
        self.assertEqual(s.on([ride("Victoria", "V")])["live_checked_sec"], 540)  # kept, with its age
        self.now[0] += 120
        on = s.on([ride("Victoria", "V")])
        self.assertEqual((on["live_checked_sec"], on["notices"], on["planned_checked_sec"]), (None, [], 660))

    def test_tfl_is_asked_rarely_and_live_only_on_the_day(self) -> None:
        s = self.status()
        for _ in range(3):
            s.refresh()
        self.assertEqual(self.asked, ["planned", "live"])
        self.now[0] += 91
        s.refresh()
        self.assertEqual(self.asked, ["planned", "live", "live"])
        self.fail = True
        self.now[0] += 91
        s.refresh()
        self.now[0] += 91
        s.refresh()  # refused: left alone for longer
        self.assertEqual(self.asked, ["planned", "live", "live", "live"])
        early = self.status()
        self.now[0] = timestamp(dt.datetime(2026, 12, 28, 19, 0))
        self.asked.clear()
        early.refresh()
        self.assertEqual(self.asked, ["planned"])


class LondonClockTests(unittest.TestCase):
    def test_summer_time_whatever_the_host_uses(self) -> None:
        utc = lambda *a: dt.datetime(*a, tzinfo=dt.timezone.utc).timestamp()
        for at, wall in ((utc(2027, 1, 12, 19), (2027, 1, 12, 19)), (utc(2027, 7, 1, 19), (2027, 7, 1, 20)),
                         (utc(2027, 3, 28, 0, 59), (2027, 3, 28, 0, 59)), (utc(2027, 3, 28, 1), (2027, 3, 28, 2)),
                         (utc(2027, 10, 31, 0, 59), (2027, 10, 31, 1, 59)), (utc(2027, 10, 31, 1), (2027, 10, 31, 1))):
            self.assertEqual(london(at), dt.datetime(*wall))
        for wall in (dt.datetime(2027, 1, 12, 4), dt.datetime(2027, 7, 1, 4), dt.datetime(2027, 3, 28, 4), dt.datetime(2027, 10, 31, 4)):
            self.assertEqual(london(timestamp(wall)), wall)


if __name__ == "__main__":
    unittest.main()
