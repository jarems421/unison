# Experiment 04 · Collective routing on the full London timetable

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

{{RESULTS}}

## Limits

* Scheduled feasibility only: a weekly standard timetable, no live data, no planned works. Nothing here shows a group actually making these connections.
* One date, evening hours, eight hand-chosen scenarios, all with a common origin. This is a correctness and behaviour check, not a benchmark of London demand or a miss rate.
* Walking and many interchanges are estimates (see the transfer certainty counts). TfL's planner is a comparator, not ground truth.
* Timings are single runs on a 12-thread Windows laptop in CPython 3.13.

## Reproduce

```sh
python -m unison.ingestion.acquire && python -m unison.cli build
python experiments/04_london_collective_validation/run_validation.py            # cached TfL responses only
python experiments/04_london_collective_validation/run_validation.py --fetch-tfl  # refresh from the TfL API
```

The hard-coded date will roll out of TfL's planner; fresh TfL runs need a new date and snapshot. Powered by TfL Open Data. Contains OS data © Crown copyright and database rights 2016 and Geomni UK Map data © and database rights [2019]. Contains public sector information licensed under the Open Government Licence v3.0.
