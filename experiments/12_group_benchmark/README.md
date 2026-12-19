# Experiment 12 · Group scenarios and interchange sensitivity

19 December 2026 · [Runner](run.py) · [Comparison](compare.py) · [Results](results/) · [Engineering 3 report](../../docs/engineering/05-credible-inputs.md)

## Questions

1. How does the product planner do on the 30 registered group scenarios (Experiment 08) under the Engineering 3 policy?
2. Does every recommendation still replay?
3. How sensitive are recommendations to interchange times (roadmap 3B: ±60 s)?

## Method

* **Inputs.** Endpoints are station-centred points with 800 m catchments, with an 18-minute detour allowance, plus the registered strict requirements and travellers already aboard.
* **Replay.** Every category winner is replayed with its requirements and deadlines.
* **TfL check.** Each off-vehicle traveller's own fastest journey is compared with TfL's planner.
* **Time cap.** Each scenario plans in a worker process with a 180 s cap; longer searches are recorded as timeouts. An earlier uncapped run spent over 40 minutes on G25 without finishing.
* **Sensitivity.** Every assumed or estimated interchange (`interchange_delta_sec`) is shifted by +60 s and −60 s; published rules are never shifted. This covers 27 groups, leaving out G10, G23 and G24, which take 5–12 minutes each.
* **Timing caveat.** Runs shared one laptop with other jobs, so timings and timeouts are upper bounds.

## Results

**Engineering 3 policy, 30 groups.**

| Pattern | ok | Not worthwhile | No plan found | Timeout |
|---|---|---|---|---|
| Common origin (14) | 11 | 3 | | |
| Meet at destination (6) | 2 | 4 | | |
| Large group (4) | 4 | | | |
| Strict requirement (3) | | | 1 | 2 |
| Already aboard (3) | 1 | 2 | | |

* **Replay.** 18,887 candidates replayed, 0 rejected; every category winner replays.
* **Travellers' own journeys against TfL.** 51 of 98 agree within a minute; Unison is earlier in 26 and later in 21. Most earlier cases are TfL planner choices (Experiment 09).
* **Planner time.** Median 46 s, 90th percentile 369 s, maximum about 20 minutes (under load).
* **Timeouts.** Both are strict-requirement groups with point catchments at both ends (around 46 origin and 50 destination stops each). There the bounded menu search, which strict requirements and non-common origins need, does not scale.

**Sensitivity.**

| Shift | Status changes | Balanced plan changed | Other categories changed |
|---|---|---|---|
| +60 s | none | 8 of 15 groups | Fastest 7, Max Together 9, Cheapest 4 |
| −60 s | 3 groups become worthwhile (G01, G17, G18); 4 time out (G04, G05, G07, G08) | 5 of 11 comparable groups | Fastest 12, Max Together 14, Cheapest 10 (counts include added or removed categories) |

* **Interchange assumptions decide what Unison recommends.** A one-minute shift changes the Balanced plan in about half of the groups, and can turn "not worthwhile" into a recommendation. Measured interchange times are a prerequisite for credible recommendations, not a refinement.
* **Every category winner replays under both shifts.**

## Limits

* One evening; 30 scenarios.
* Single runs on a shared machine.
* Sensitivity shifts all assumed or estimated interchanges together; correlated slow walking and per-station perturbation are not covered.
