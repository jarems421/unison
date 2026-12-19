# Experiment 09 · Unison against TfL's Journey Planner

18 December 2026 · [Comparator](run.py) · [Leg check](verify_legs.py) · [Results](results/) · [Engineering 3 report](../../docs/engineering/05-credible-inputs.md)

## Question

For the 148 frozen benchmark requests ([Experiment 08](../08_benchmark/README.md)), does Unison's fastest separate journey agree with TfL's Journey Planner on the same endpoints, date and departure time? Where it doesn't, why not?

## Method

* **TfL.** `JourneyResults` for each request, restricted to the modes Unison models and asked for least time. Raw responses are cached under gitignored `data/cache/`; only derived numbers are committed.
* **Unison, three endpoint models.**
  * `station`: the named station's own stops, no walking.
  * `complex`: the station's whole interchange complex plus stops within 200 m, no walking. This is what a TfL station code means.
  * `point`: stops within 800 m with estimated walks. This is the product model.
* **Agreement** means arrivals within one minute; TfL reports whole minutes. Each disagreement in the extremes was root-caused by hand, using the cached responses, the graph and TfL's other APIs.
* **Leg check (09b).** Every TfL-operated leg of every Unison journey was checked against TfL's published Line Timetable: does that line leave that stop at that minute (±1) on the Friday school-day schedule?

## Results

| Run | Model | Agree | Unison earlier | Unison later | 90th pct gap |
|---|---|---|---|---|---|
| Baseline (v7 graph) | station | 40% | 30 | 59 | 17 min |
| Baseline | point | 49% | 51 | 24 | 10 min |
| After the two data fixes (v8, hubs) | complex | 50% | 59 | 15 | 10 min |
| After the two data fixes | point | 48% | 53 | 24 | 10 min |

**Root causes found, by kind:**

* **Unison data defects, now fixed.**
  * 1,654 evening bus journeys that run only in school holidays were treated as running on this school day; school-term operation was ignored.
  * 287 rail platforms lacked their station's interchange complex, so changes such as West Brompton District to Southern became street walks with two station-access penalties.
* **Endpoint meaning.** A TfL station code is the whole complex: Waterloo's Jubilee platforms for "London Waterloo", the K3 stop for "Hinchley Wood". Strict station endpoints made Unison 30 minutes late in such cases.
* **TfL's planner is not an earliest-arrival oracle.** For I123 it skipped H12 departures at 21:35 and 21:47 that its own published timetable lists, with no disruption. Most remaining "Unison earlier" cases are of this kind.
* **Station access, tested and rejected.** TfL sometimes skips trains leaving 1–3 minutes after a station request, which first suggested an entrance-to-platform time. Adding one to Unison on the dev split made agreement collapse ([Experiment 11c](../11_walking_interchange/README.md)). These skips are planner choices, not a consistent access time.

**Leg check.** All 114 Unison bus legs that could be matched to a Friday school-day schedule were confirmed in TfL's published timetable; none was contradicted. Of the other bus legs, 10 had no such schedule to match and 2 had no timetable. The bus data agrees with TfL's own. Tube, DLR and Overground legs could not be checked: the timetable endpoint returned no schedule for most station-level codes without a direction.

## Limits

* TfL's planner is a heuristic reference, not ground truth, so agreement measures consistency with TfL, not correctness.
* One weekday evening only.
* National Rail legs have no TfL timetable to check against.
