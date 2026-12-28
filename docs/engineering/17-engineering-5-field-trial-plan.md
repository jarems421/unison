# Engineering 5 · Field-trial plan

21 December 2026, updated 28 December · follows [Engineering 4.6](14-engineering-4-6-report.md) · [integration contract](16-frontend-integration-contract.md) · [interchange research](../research/16-interchange-reliability.md)

The engine is far ahead of the evidence about its users. The next useful evidence comes from people choosing and making group journeys. This plan covers what to learn, what to measure, and the safeguards.

## Trial shape

* **Supervised, scheduled group comparisons.** Groups of 2–12 consenting adults plan an evening journey between public stations. The app shows its recommendation(s) and each person's separate journey, and the group chooses. A staff member accompanies or is reachable.
* **Not relied on.** Nobody depends on the app for safe delivery, live navigation or changing a plan on the move. Changes to an agreed plan are switched off in the trial service.
* **Timetable.** `python -m unison.cli prepare --date YYYY-MM-DD` builds it from fresh feeds, planned for slower walkers. The day must be an ordinary one: bank holidays and 24–26 and 31 December are refused. The service refuses requests for any other date.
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

**Since 28 December** the first pass of this is done with TfL's own values, released under Freedom of Information ([how](19-trial-web-app.md#how-long-a-change-takes)). They are maxima from about 2013, so measurements matter most at the stations rebuilt since (Bank, Victoria, Finsbury Park), everywhere the Elizabeth line stops, and for changes that are only predicted.

**Timed in the app.** Someone travelling may turn on "Time my changes". It measures from tapping that they got off to tapping that they reached the next platform, so it includes the time to notice and tap. Five timings of a change can lengthen it; twenty can replace it, by the 85th percentile.

## Consent and data: draft to agree

A starting point for the founder and anyone supervising, not legal advice. Check it against any ethics process that applies before collecting anything from participants.

> We are testing an app that plans group journeys in London. You will plan a trip with your group, and may make it. You can stop at any time and travel however you like; you will always have your own separate route.
>
> The app keeps your first name (or a nickname), the station you choose, whether you are coming, and the steps you tap. The person who starts the trip sees your station and route; the others see your name and the parts you travel together. You can choose to use your location on the way; it stays on your phone and is never sent to us or your group. The map pictures come from Esri, which can see your phone's internet address and the area shown. The server deletes this at 04:00 after the trip; your own phone keeps a copy of your trip until the app next clears it, and remembers your name and station until you tap "Forget me". If a friend types you in instead of sending you the link, their phone remembers your name and station too. If you turn on "Time my changes", we keep how long each change took, with the station, lines, platforms, month and hour, and nothing about who or which trip. Because of that we cannot find yours to delete later. It is off unless you turn it on. The researcher's notes do not use your name, and are deleted by ______.
>
> The times come from a timetable. Always follow the station boards and staff.

* **Adults only**, consenting individually and in writing before the first plan.
* **Nicknames are enough.** Nobody needs to enter a real name, and stations are public ones chosen for the trial, not the nearest to someone's home.
* **Notes** use a participant number. The list linking numbers to people is kept apart and deleted first.
* **To decide:** who holds the notes, the deletion date, who to contact to withdraw, and whether ethics approval is needed.

## Trial readiness checklist

| | State on 28 December 2026 |
|---|---|
| The app implements the [contract](16-frontend-integration-contract.md): waiting and expired states, spare time and its evidence, unknown prices, promises, separate journeys never offered as a plan under a promise | Done: [trial web app](19-trial-web-app.md) |
| Review of Engineering 4.6 | [Done by the development agent](18-review-engineering-4-6.md); not independent |
| A timetable for the trial date, with TfL's change times | Done for 29 December, and one command for another ordinary day. TfL's planner still refuses the survey, so the times are [TfL's released values, 12 December walks and predictions](19-trial-web-app.md#how-long-a-change-takes) |
| A host friends can reach from their phones on the move, over HTTPS | **Open.** A [hosting package](../../deploy/README.md) is written but has never been run |
| `/api/health` at the start of each session: `ready`, today's date, not `stale`, not `practice`, and the kernel "in use" or "off" | At each session |
| One link for the group, planning again when someone drops out, trips that survive a restart and open with no signal | Done: [report](20-group-link.md) |
| Consent, retention and deletion agreed | **Open.** Draft above |
| A run-through on real phones (iPhone and Android) in practice mode | **Open** |
| Staff can stop a session, and everyone has their own separate journey to hand | At each session |
