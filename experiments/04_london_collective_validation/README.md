# Experiment 04 · Collective routing on the full London timetable

> Historical report. The [independent review](../../docs/engineering/02-independent-review.md) qualifies the audit, timing, fare and search claims. The [current roadmap](../../ROADMAP.md) supersedes the original next steps.

18 December 2026 · [Script](run_validation.py) · [Scenarios](scenarios.json) · [Full results](results/validation_summary.json) · [Engineering report](../../docs/engineering/01-routing-foundation.md)

## Questions

1. Are the baselines (each person's earliest arrival) right? Compared with TfL's own Journey Planner for the same station pair and departure time.
2. Does the heuristic menu search lose collective plans that an exact search finds, and does the exact split-tree search lose anything the menu finds?
3. Is every plan physically followable on the timetable?
4. Which recommendations survive changing the walking and interchange assumptions?

## Method

Snapshot `london-2026-12-18-synd:3626dc20-gb:d6b3e1ed-full-w1020-1440`: 21,909 stops, 47,327 trips and 1,706,675 connections between 17:00 and 24:00 on Friday 18 December 2026. Eight scenarios cover one origin with 2–4 travellers; why each was chosen is recorded in `scenarios.json`. Destinations are station-centred points. Each traveller may arrive up to 18 minutes after their own earliest arrival; this is an exploration bound, not a product limit.

* **TfL comparison:** `/Journey/JourneyResults` station to station, departing at the scenario time, `journeyPreference=leasttime`. We take the earliest arrival among returned journeys that start no earlier than the ready time. TfL builds its own timetable (including planned works), so it checks data and search together. Raw responses are cached under gitignored `data/cache/exp04_tfl/`; 19 requests in total.
* **Solver comparison:** the menu solver alone (`menu_search="always"`, no split tree) and the exact split-tree solver alone, each reporting its non-dominated plans. A plan point is (each person's arrival, accompanied passenger-minutes). A miss is a point from one solver that no plan from the other weakly dominates.
* **Audit:** `validation.audit_plan` re-reads the timetable for every leg and checks:
  * calls, times and pick-up/set-down rights match the timetable;
  * no step starts before the previous one ends, and no transfer is below its minimum;
  * every shared interval is one dated trip ridden by every traveller listed;
  * no stay-seated rider has an unmerged leg (which would double their fare).
* **Sensitivity:** recommendations recomputed with station access 120 s and 300 s (default 180 s), default same-station change 240 s (default 180 s), and the Canada Water Jubilee→Overground assumption at 240 s (default 180 s).

## Results

### Baselines vs TfL's planner

15 of 19 traveller baselines arrive at exactly the same minute as TfL's earliest journey. 3 are earlier and 1 is later:

| Traveller | Unison | TfL | Unison − TfL (min) |
|---|---|---|---|
| S1 A | 20:15 | 20:17 | -2 |
| S2 A | 23:15 | 23:27 | -12 |
| S3 C | 20:04 | 19:58 | +6 |
| S7 C | 20:31 | 20:41 | -10 |

Every difference sits on an interchange or walk that Unison estimates and TfL models differently:

* **S1 A and S7 C (ours earlier).** The default 180 s same-station change at Notting Hill Gate / Green Park and an estimated Victoria Underground→mainline walk. TfL presumably allows longer.
* **S2 A (ours earlier by 12).** Same Victoria interchange. TfL's own timetable may also lack the 23:03 (planned works are not in our weekly standard schedule).
* **S3 C (ours later by 6).** TfL catches bus 196 at Brixton five minutes after the Victoria line arrives; our 180 s station exit plus street walk misses it. With 120 s station access our baseline becomes 19:59.

This is the expected signature of estimated transfers, and it is why measured interchange data is the next priority.

Fares agree wherever both planners chose the same journey: 11 of 11 comparable baselines match TfL's quote. The S8 fares are reported unknown (National Rail-only stations without zone data), while TfL quotes £3.70. Other differences come from different routes tied on arrival time.

### Menu search vs exact split-tree search

A *miss* is a non-dominated plan (arrival per person, accompanied minutes) from one solver that the other solver does not match or beat.

| Scenario | Travellers | Exact non-dominated plans | Missed by menu | Missed by exact | Planner s | Menu-only s | Exact-only s |
|---|---|---|---|---|---|---|---|
| S1 | 2 | 6 | 5 | 0 | 7.8 | 10.2 | 2.8 |
| S2 | 2 | 21 | 19 | 0 | 7.5 | 28.7 | 4.5 |
| S3 | 3 | 49 | 47 | 1 | 49.8 | 57.7 | 46.8 |
| S4 | 2 | 8 | 4 | 0 | 2.4 | 7.9 | 2.3 |
| S5 | 2 | 2 | 0 | 0 | 1.9 | 6.5 | 5.0 |
| S6 | 2 | 8 | 4 | 0 | 0.6 | 2.1 | 0.6 |
| S7 | 4 | 98 | 98 | 0 | 19.4 | 44.7 | 22.1 |
| S8 | 2 | 3 | 1 | 0 | 4.1 | 2.0 | 0.9 |

The menu search missed 178 of 195 exact plans. The exact search missed 1 of the menu's: in S3, one plan with B +16 minutes and 3 more shared minutes than the exact search's best at those arrivals. That plan is lost to the conservative no-doubling-back ban ([engineering report §2.3](../../docs/engineering/01-routing-foundation.md)). In S1 the menu search misses the plan Balanced recommends. The product planner therefore uses the exact search wherever the shape allows (`menu_search="auto"`).

### Physical audit

195 frontier plans and every exact plan were re-checked against the timetable: no violations. No reconstruction mismatch between profile arrivals and rebuilt journeys occurred.

### What the recommendations say

| Scenario | Balanced | Fastest | Cheapest | Max Time Together |
|---|---|---|---|---|
| S1 | 42 min shared; A +2, B +0 | 24 min shared; A +0, B +0 | 42 min shared; A +2, B +0 | 63 min shared; A +16, B +17 |
| S2 | 34 min shared; A +0, B +0 | 34 min shared; A +0, B +0 | 68 min shared; A +16, B +7 | 88 min shared; A +16, B +17 |
| S3 | 46 min shared; A +0, B +0, C +2 | 29 min shared; A +0, B +0, C +0 | 46 min shared; A +0, B +0, C +2 | 79 min shared; A +18, B +18, C +17 |
| S4 | 64 min shared; A +3, B +3 | 51 min shared; A +0, B +0 | 64 min shared; A +3, B +3 | 74 min shared; A +17, B +10 |
| S5 | — | — | — | — |
| S6 | 14 min shared; A +0, B +0 | 14 min shared; A +0, B +0 | 14 min shared; A +0, B +0 | 31 min shared; A +18, B +18 |
| S7 | 38 min shared; A +0, B +0, C +0, D +0 | 38 min shared; A +0, B +0, C +0, D +0 | 46 min shared; A +0, B +0, C +0, D +9 | 94 min shared; A +18, B +12, C +16, D +17 |
| S8 | 20 min shared; A +0, B +0 | 20 min shared; A +0, B +0 | — | 26 min shared; A +14, B +14 |

* **S1, White City → Peckham Rye + Deptford.** Balanced: Central and Jubilee together; B leaves at London Bridge for Southeastern (+0); A stays seated to Canada Water for the Windrush (+2). That is 21 minutes together each and £8.20 combined against £10.20 on individual fastest routes. The habitual Canada Water split costs B 13 minutes (B's best onward route doubles back to London Bridge). Staying on to Surrey Quays is not on the frontier at all: the bus there is missed unless the platform-to-stop walk is near-instant. This confirms the research's withdrawal of Phase 0's "Surrey Quays dominates".
* **S3, King's Cross → Brixton, Clapham Common, Herne Hill.** Balanced is the two-stage split Phase 0 described: B leaves at Stockwell; A and C stay to Brixton, where C continues. On a common clock the claimed "6 minutes earlier" for Herne Hill is +0–2 minutes, as the research audit found.
* **S4, Clapham Junction → Brockley + Forest Hill.** Balanced is the research case exactly: one Windrush train to Surrey Quays, change (published 5 min), the 19:01 onward. +3 minutes each, £2.30 each with a pink-reader prompt, against £5.90 / £6.60 on the earliest routes we found.
* **S5, opposite directions.** "No worthwhile shared route" with fastest separate journeys, as GRP-12 requires.
* **S6, same destination.** Both on the same train.
* **S7, four travellers from Oxford Circus.** A, B on one Victoria line train (B leaves at Stockwell); C, D on one Jubilee train (D leaves at London Bridge); everyone +0.
* **S8, National Rail only.** Fares honestly unknown.

**Maximum Time Together is literal and often unattractive.** It is the most shared riding within each person's 18-minute allowance, e.g. +16 min each in S1 for 31 shared minutes each, partly on a bus. Whether it should exist in this form is a founder decision.

### Sensitivity (Balanced: accompanied minutes; delay per traveller)

| Scenario | Default | Station access 120 s | Station access 300 s | Same-station change 240 s | Canada Water 240 s |
|---|---|---|---|---|---|
| S1 | 42; A+2 B+0 | 42; A+2 B+0 | 42; A+0 B+0 | 42; A+2 B+0 | 24; A+0 B+0 |
| S4 | 64; A+3 B+3 | 64; A+3 B+3 | 64; A+3 B+3 | 64; A+3 B+3 | 64; A+3 B+3 |
| S6 | 14; A+0 B+0 | 14; A+0 B+0 | 14; A+0 B+0 | 14; A+0 B+0 | 14; A+0 B+0 |
| S8 | 20; A+0 B+0 | 20; A+0 B+0 | 20; A+0 B+0 | 20; A+0 B+0 | 20; A+0 B+0 |

S1's Balanced plan survives station-access times from 120 to 300 s and a slower same-station default. It **flips** when the unmeasured Canada Water interchange moves from 180 to 240 s: the 20:05 Windrush connection is lost. S4, S6 and S8 are stable everywhere. S2 (late evening), S3, S5 and S7 were not rerun: under some variants the no-doubling-back re-solve exceeded 40 minutes ([engineering report §6](../../docs/engineering/01-routing-foundation.md)).


## Limits

* Scheduled feasibility only: a weekly standard timetable, no live data, no planned works. Nothing here shows a group actually making these connections.
* One date, evening hours, eight hand-chosen scenarios, all with a common origin. This is a correctness and behaviour check, not a benchmark of London demand or a miss rate.
* Walking and many interchanges are estimates (transfer certainty counts per scenario are in the results JSON). TfL's planner is a comparator, not ground truth.
* Timings are single runs on a 12-thread Windows laptop in CPython 3.13.

## Reproduce

```sh
python -m unison.ingestion.acquire && python -m unison.cli build
python experiments/04_london_collective_validation/run_validation.py            # cached TfL responses only
python experiments/04_london_collective_validation/run_validation.py --fetch-tfl  # refresh from the TfL API
```

The hard-coded date will roll out of TfL's planner; fresh TfL runs need a new date and snapshot. Powered by TfL Open Data. Contains OS data © Crown copyright and database rights 2016 and Geomni UK Map data © and database rights [2019]. Contains public sector information licensed under the Open Government Licence v3.0.
