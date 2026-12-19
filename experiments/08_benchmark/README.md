# Experiment 08 · Benchmark registry

18 December 2026 · [Generator](generate.py) · [Registry](registry.json) · [Engineering 3 report](../../docs/engineering/05-credible-inputs.md)

## Purpose

A fixed, stratified set of London requests for Engineering 3 (roadmap 3D). It was generated once and committed **before** any comparison was run. Nothing was chosen or dropped by looking at a result. Every later experiment reads this file.

## Contents

* **148 individual requests.**
  * **108 station to station.** Every combination of four straight-line distance bands (1.5–4, 4–8, 8–15 and 15–25 km) and three departure bands (17:15–19:00, 19:00–21:00, 21:00–22:15), nine per cell.
  * **40 with bus-stop endpoints.** 20 bus stop to bus stop, and 20 station to bus stop.
  * **Endpoints** are ATCO codes for stations and stops within 22 km of Charing Cross, which TfL's Journey Planner accepts. Both planners answer the same question.
* **30 group scenarios:**
  * 14 common-origin groups of 2–4 people;
  * 6 groups with different origins meeting at one destination;
  * 4 large groups (6, 8, 10 and 12 people);
  * 3 with a strict companion requirement (two shared-segment, one escort);
  * 3 where one traveller is already aboard a real Underground train and another waits at a later call.

## Rules

* **Calibration uses `dev` only.** About a third of items are `dev`, by a hash of the item ID: 46 requests and 12 groups. Results on `heldout` are evaluation evidence.
* **Regenerating needs a version bump.** It is deterministic for the pinned v7 snapshot and seed 20261218, but a new graph changes the station pool. Regenerate only with a new registry version, and keep this one for comparison.
* **Departures are on the snapshot date,** Friday 18 December 2026, between 17:15 and 22:15, so journeys finish inside the snapshot window.

## Correction after freezing

On 19 December the first group run crashed at G25. The generator had serialized each companion requirement as its key names only (`list(dict)`), losing the values.

* **The fix.** The three requirements (G25–G27: A and B together for at least 600 s, with B escorted in G27) were restored in place from the generator's own values, and the generator was fixed.
* **What did not change.** No request, endpoint or time changed; the diff touches only those three entries and the note.

## Limits

* Stations are drawn uniformly, so busy central stations are not over-represented as they would be in real demand.
* Bus stops are a small sample of 17,750.
* All requests are on one weekday evening.
