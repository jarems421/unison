# Engineering 5 · Field-trial plan

21 December 2026 · follows [Engineering 4.6](14-engineering-4-6-report.md) · [integration contract](16-frontend-integration-contract.md) · [interchange research](../research/16-interchange-reliability.md)

The engine is far ahead of the evidence about its users. The next useful evidence comes from people choosing and making group journeys. This plan covers what to learn, what to measure, and the safeguards.

## Trial shape

* **Supervised, scheduled group comparisons.** Groups of 2–12 consenting adults plan an evening journey between public stations. The app shows its recommendation(s) and each person's separate journey, and the group chooses. A staff member accompanies or is reachable.
* **Not relied on.** Nobody depends on the app for safe delivery, live navigation or changing a plan on the move. Changes to an agreed plan are switched off in the trial service.
* **Timetable.** A snapshot built for the trial date from freshly acquired feeds, wired for slower walkers. The service refuses requests for any other date.
* **Privacy.** No personal location traces. Origins and destinations are public stations chosen for the trial. Interchange observations (below) are station-level events with times only, kept separately from identities.

## Questions, in order of value

| Question | Measure | Decision it informs |
|---|---|---|
| Do groups value a shared plan at the cost the planner proposes? | Choice between shared options and separate journeys; post-trip regret; vetoes | Whether the product's premise holds; the Balanced trade-off (weights stay provisional until this evidence exists) |
| Which lost trade-offs matter? | Engineering 4.5 dropped eight earlier alternatives, mostly Maximum Time Together. Show paired options, from the [review's](13-independent-review-engineering-4-5.md) I1 list | Whether to widen candidate generation, and where |
| Are instructions understood and followed? | Joins, splits, "stay seated" through a linked service, "get off with", handovers: observed actions against the plan | Simplify or redesign the itinerary views |
| How long will people wait for a plan? | Time to first shown result; abandonment while pending | Budgets and the pending experience |
| Are planned change times right? | Interchange protocol (below) | Replace defaults and assumptions with measurements; the slower-walker policy |
| What walking paces do participants have? | Self-reported pace (slow, average, fast) against observed walking legs | Whether to offer a per-person pace |
| Are prices right? | Taps and charges against the price shown, especially mixed TfL and National Rail journeys | Cheapest's coverage; withheld savings |
| How often are connections actually missed, and what did it cost? | Observed misses against the plan's exact `if_missed` consequence | Whether consequence-aware recommendations are needed |

## Interchange measurement protocol

**What to record.** For each observed change, the station, the from and to platform (or stop), the direction, and the time of:

- the doors opening;
- leaving the train;
- reaching the next platform;
- the next vehicle's departure;
- boarding.

Add the walker's self-reported pace, whether they carried luggage, step-free needs, crowding (low, medium, high), and the day and time. Record no location trace and no identity in the same record.

**How.**

* Two observers per change, or a volunteer with a timestamp app at those events only.
* At least 20 traversals per directed pair, spread over the evening window and two weekdays, to estimate a median and an 85th percentile.
* Separate typical and slower walkers.

**Analysis.** Compare each pair's observed median and 85th percentile with the calibrated minimum and the slower-walker minimum. Report coverage (the share of traversals each would have allowed) per evidence class. Never turn a small sample into a probability.

**Where first.** These directed changes were most often tight (under 2 minutes spare) in current London recommendations (Experiment 19, calibrated plans):

1. Stockwell, Underground platform to platform (assumed time)
2. Kennington, same platform (Unison 60 s default)
3. West Brompton, Overground or National Rail to District line (TfL planner allowance)
4. King's Cross St Pancras, Underground platforms (assumed)
5. Bank, Underground platforms (default)
6. Street walks between stations: Custom House, Barnes, Northolt and Putney Bridge (straight-line estimates)
7. Tram and bus same-stop changes: Morden Road, Brentford Market Place, Jude Street (60 s default)

TfL holds station-area interchange times internally. Asking TfL for them, under its open-data terms, may replace much of this field work.

## Trial readiness checklist

* A fresh snapshot for the trial date. The service refuses any other date.
* Service health checked at start: the generation, collector frozen, and the kernel state ("in use", or "off" with the reason).
* The native kernel built and parity-checked on the target host, or switched off.
* The consumer app implements the [contract](16-frontend-integration-contract.md): pending and expired states, uncertainty labels, unknown prices, requirements, and separate journeys never activatable under a requirement.
* Consent, retention and deletion agreed before any personal evidence is collected.
* Staff can stop a session, and every participant has their separate journey.
