"""TransXChange school-term operation (Engineering 3, found by the TfL comparison).

TfL marks bus journeys that run only in school term, or only in school holidays, with
`ServicedOrganisationDayType` against one school calendar. The parser ignored it, so on a
term day (Friday 18 December 2026; the Christmas holiday starts on 21 December) 9,247
holiday-only journeys appeared alongside their term-time counterparts.
"""

from __future__ import annotations

import unittest

from unison.ingestion.txc import parse_txc_document

TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<TransXChange xmlns="http://www.transxchange.org.uk/">
  <ServicedOrganisations>
    <ServicedOrganisation>
      <OrganisationCode>SOId_XX-school</OrganisationCode>
      <Holidays>
        <DateRange><StartDate>2026-12-21</StartDate><EndDate>2027-01-04</EndDate></DateRange>
      </Holidays>
    </ServicedOrganisation>
  </ServicedOrganisations>
  <StopPoints>
    <AnnotatedStopPointRef><StopPointRef>490A</StopPointRef><CommonName>A</CommonName></AnnotatedStopPointRef>
    <AnnotatedStopPointRef><StopPointRef>490B</StopPointRef><CommonName>B</CommonName></AnnotatedStopPointRef>
  </StopPoints>
  <JourneyPatternSections>
    <JourneyPatternSection id="S1">
      <JourneyPatternTimingLink id="L1">
        <From><StopPointRef>490A</StopPointRef></From>
        <To><StopPointRef>490B</StopPointRef></To>
        <RunTime>PT5M</RunTime>
      </JourneyPatternTimingLink>
    </JourneyPatternSection>
  </JourneyPatternSections>
  <Services>
    <Service>
      <ServiceCode>1-T-_-y05-1</ServiceCode>
      <Lines><Line id="l1"><LineName>T</LineName></Line></Lines>
      <OperatingPeriod><StartDate>2026-12-14</StartDate></OperatingPeriod>
      <OperatingProfile><RegularDayType><DaysOfWeek><MondayToFriday/></DaysOfWeek></RegularDayType></OperatingProfile>
      <Mode>bus</Mode>
      <StandardService>
        <JourneyPattern id="JP1"><JourneyPatternSectionRefs>S1</JourneyPatternSectionRefs></JourneyPattern>
      </StandardService>
    </Service>
  </Services>
  <VehicleJourneys>{journeys}</VehicleJourneys>
</TransXChange>"""


def journey(code: str, dep: str, school: str = "") -> str:
    profile = (f"<OperatingProfile><RegularDayType><DaysOfWeek><MondayToFriday/></DaysOfWeek></RegularDayType>"
               f"<ServicedOrganisationDayType>{school}</ServicedOrganisationDayType></OperatingProfile>"
               if school else "")
    return (f"<VehicleJourney>{profile}<VehicleJourneyCode>{code}</VehicleJourneyCode>"
            f"<JourneyPatternRef>JP1</JourneyPatternRef><DepartureTime>{dep}</DepartureTime></VehicleJourney>")


def holidays(kind: str, ref: str = "SOId_XX-school") -> str:
    return f"<{kind}><Holidays><ServicedOrganisationRef>{ref}</ServicedOrganisationRef></Holidays></{kind}>"


XML = TEMPLATE.format(journeys="".join([
    journey("plain", "18:00:00"),
    journey("term_only", "18:10:00", holidays("DaysOfNonOperation")),
    journey("holiday_only", "18:20:00", holidays("DaysOfOperation")),
    journey("unknown_ref", "18:30:00", holidays("DaysOfOperation", "SOId_missing")),
])).encode()


def departures(service_date: str) -> tuple[set[int], dict[str, int]]:
    doc = parse_txc_document(XML, "tfl_1-T-_-y05-1.xml", service_date)
    return {t.calls[0].departure_sec // 60 % 60 for t in doc.trips}, dict(doc.counts)


class SchoolTermTests(unittest.TestCase):
    def test_term_day_runs_term_journeys_and_drops_holiday_only_ones(self) -> None:
        minutes, counts = departures("2026-12-18")  # Friday, school term
        self.assertEqual(minutes, {0, 10})  # 30 has an unknown calendar: quarantined
        self.assertEqual(counts["journeys_excluded_by_school_term"], 1)

    def test_holiday_runs_holiday_journeys_and_drops_term_only_ones(self) -> None:
        minutes, _ = departures("2026-12-22")  # Tuesday, school holiday
        self.assertEqual(minutes, {0, 20})

    def test_an_unknown_calendar_is_counted_not_guessed(self) -> None:
        _, counts = departures("2026-12-18")
        self.assertEqual(counts["txc_serviced_organisation_unknown"], 1)

    def test_unknown_references_quarantine_under_either_polarity_and_when_mixed(self) -> None:
        """Engineering 4 (review R4): an unresolved calendar ran on every matching weekday."""
        mixed = ("<DaysOfOperation><Holidays><ServicedOrganisationRef>SOId_XX-school</ServicedOrganisationRef>"
                 "<ServicedOrganisationRef>missing</ServicedOrganisationRef></Holidays></DaysOfOperation>")
        cases = {"op": holidays("DaysOfOperation", "missing"), "non_op": holidays("DaysOfNonOperation", "missing"),
                 "mixed": mixed}
        for name, school in cases.items():
            xml = TEMPLATE.format(journeys=journey("only", "18:30:00", school)).encode()
            for date in ("2026-12-18", "2026-12-22"):
                doc = parse_txc_document(xml, "tfl_1-T-_-y05-1.xml", date)
                self.assertEqual(doc.trips, (), (name, date))
                # every journey rejected, yet the document still reports why
                self.assertEqual(dict(doc.counts)["txc_serviced_organisation_unknown"], 1, (name, date))


if __name__ == "__main__":
    unittest.main()
