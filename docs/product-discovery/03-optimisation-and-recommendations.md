# 03 — Optimisation and recommendations

Status: qualitative preferences **Confirmed**; objective functions, thresholds, weights, exactness and optimisation methods **Research**.

## 1. The primary routing objective

Find efficient, practical collective travel plans. Neither maximising time together alone nor minimising independent journey times alone captures the product. The balanced recommendation should account for all of the following:

| Dimension | Confirmed intent |
|---|---|
| Individual timing | Get each person to their intended destination efficiently; limit unnecessary additional time relative to travelling separately. |
| Collective timing | Consider combined journey times and the time until the last traveller arrives. |
| Shared travel | Seek meaningful co-travel, especially when a modest additional time produces a substantially better group experience. |
| Fairness | Prefer fairer distribution of inconvenience when it does not unnecessarily increase total journey time. Do not make everyone's experience worse purely to equalise inconvenience. |
| Cost | Consider individual fares and savings; be transparent about the monetary trade-off. |
| Convenience | Minimise unnecessary transfers, separate journey planning, walking and fragmented transport; prefer continuous shared travel when timing differences are modest. |
| Companionship | Satisfy explicitly selected companion requirements; offer stronger accompaniment as a deliberate choice. |
| Personal comfort | Recognise the value of travelling with another person, including a potential reduction in solo travel; no unvalidated safety score or guarantee is established. |

The founder explicitly endorsed minimising a combination of the sum of individual journey times, the time until the last traveller arrives, and extra time relative to individual baselines. No single mathematical scalar or lexicographic hierarchy has been approved. The exact handling of these measures with different departure times is a research priority, including distinguishing travel duration, elapsed time from readiness, waiting, and absolute arrival time.

A recommendation should not prioritise an unconventional route merely because it is unconventional. Conventional routes are acceptable when they best satisfy the criteria.

## 2. Baseline and metric definitions to investigate

To compare fairly, hold each traveller's origin, actual destination, relevant readiness/departure condition, mode constraints, fare assumptions and service dataset constant.

For a simultaneous departure query, let t0 be the time all users are ready and A_i* the earliest feasible individual arrival. A candidate arrival A_i gives individual arrival regret Delta_i = A_i - A_i*. Use a common query clock so a later-starting itinerary does not appear faster just because it excludes initial waiting. For different readiness/departure times, the baseline must reflect each person's real constraint and not penalise or reward artificial waiting. This is a proposed reference definition to validate and extend, not a claim about the final implementation.

Research must also distinguish:

- Person travel time (including access, transfers, waiting and egress) versus time on a vehicle.
- Planned arrival clock time versus in-transit duration.
- Absolute shared minutes, individual shared fractions, all-group versus subgroup shared time, and solo portions.
- Shared useful movement versus waiting together. Waiting for the last connection is not interchangeable with actively travelling together.
- Actual full-journey fares versus separate-leg quotes; cap state, time of travel and other fare conditions may affect estimates.
- Transfer count and transfer feasibility; a transfer on one person's branch must not erroneously penalise another person who stays on the same service.

A correct earliest-arrival baseline cannot be beaten on identical data and constraints by definition. Apparent improvements over a planner's selected route may be real improvements over that particular external alternative, a better use of a different cost/time balance, or evidence that a baseline/method is wrong. Investigate rather than claim a mathematical impossibility.

## 3. Founder preference examples

All figures below are hypothetical unless explicitly labelled as existing experimental evidence elsewhere. These examples are requirements elicitation, not hard-coded universal thresholds.

### Example A — avoid excessive delay for companionship

| Route | Shared minutes | Additional time A | Additional time B |
|---|---:|---:|---:|
| A | 25 | 0 | 0 |
| B | 35 | 0 | 3 |
| C | 45 | 8 | 1 |
| D | 50 | 14 | 0 |

Founder preferred A in this comparison, highlighting that the no-delay shared route is already useful and D introduces an unsatisfactory 14-minute detour. Do not encode this as "always return the fastest individual journeys" or infer that every extra minute is unacceptable.

### Example B — worthwhile small delay versus individual travel

Both people could independently reach their destinations in 40 minutes.

| Route | Shared minutes | Arrival duration A | Arrival duration B |
|---|---:|---:|---:|
| A | 0 | 40 | 40 |
| B | 30 | 42 | 42 |
| C | 40 | 45 | 45 |

After the meaning of additional delay was clarified, the founder preferred **C** by default: three minutes longer than B for both travellers, but substantially more shared travel, with just five minutes each left alone in this illustrative comparison. B remains a possible faster or cheaper alternative. C has five minutes of additional time relative to A, not three.

The founder did not want A listed routinely in a useful group-result set simply because it is faster. It remains the individual benchmark and an optional fallback where no worthwhile shared option exists.

Together, Examples A and B imply context-sensitive trade-offs: a meaningful amount of convenient co-travel can justify small extra time; the optimum depends on what the existing candidate already offers, not raw shared-minute maximisation or a universal zero-detour rule.

### Example C — cost versus time

Assume both journeys offer comparable useful co-travel.

| Route | Per-person fare | Total journey time |
|---|---:|---:|
| A | £3.10 | 45 min |
| B | £2.20 | 50 min |

The founder preferred the cheaper five-minute-longer option as the default balanced recommendation, with the quicker more expensive option immediately available. The example expresses willingness to trade modest time for meaningful affordability, not a fixed exchange rate between pounds and minutes or a statement about actual London tariffs.

### Example D — fairness

The founder prefers a fairer allocation of inconvenience when total efficiency is maintained. They would not add, for example, ten minutes just to equalise separate travel time. Formal fairness should account for total duration and individual impacts and be evaluated rather than assumed to be an overriding objective.

## 4. Meaningful time together and avoidance of artificial routes

Useful shared movement and uninterrupted transport should receive consideration. Shared walking is not necessarily worthless; waiting for a service is not equivalent to travelling together on it. Do not hard-code unvalidated mode-specific conversational weights (e.g., automatically assuming every Overground journey is socially better than every Tube journey) or automatically assign unrelated penalty values from Phase 0.

Where a sensible earlier split avoids a large extra walk or backtrack, prefer it unless the more complex route creates a genuine improvement or fulfils an explicitly requested accompaniment constraint. Do not inflate companionship by standing still, taking pointless loops, or unnecessarily accompanying someone to their door.

Explore the full range of shared and group-branch options where feasible, while detecting near-duplicate itineraries. A comparable faster option can still be shown even if its shared route differs only slightly; it need not be prominent unless it offers a useful distinction such as a lower fare or less time.

## 5. User-facing categories and selection

The default recommendation is **Balanced**. Other categories:

- **Fastest:** A fast, useful collective itinerary, with clearly reported individual timings and any cost/companionship trade-offs.
- **Cheapest:** A useful collective itinerary prioritising fare savings; show consequential time and convenience compromises.
- **Maximum time together:** A useful collective itinerary prioritising companionship; users can knowingly select it when longer.
- **Balanced:** The best overall compromise under the system's empirically calibrated recommendation logic.

Each category may offer an expandable set of additional journey options (a dropdown or equivalent), rather than hiding every other feasible alternative or presenting an undifferentiated page of routes.

The app should automatically recommend and explain suitable options, leaving the final choice to the travellers. The default interaction uses simple presets instead of a dense interface for optimisation weights. Exact limits, price/time exchange rates, whether simple per-person constraints are exposed, and the rule for deciding when routes are too similar remain research or future design questions. No arbitrary five-, ten- or twenty-minute global cap is approved.

Every option should be grounded in actual feasible travel. Explain why it is recommended: for example, its arrival implications, split(s) and joining point(s), meaningful time together, individual costs and relevant trade-offs. The founder explicitly wants the cost for each person and clarity about why each category is shown. Show inability to estimate a fare rather than falsely claiming a cost saving. The exact card layout and fields shown in collapsed vs expanded detail remain deferred.

## 6. Exceptional results and evidence

Where useful collective travel does not exist, explain and offer separate fastest feasible journeys. Where strict requests conflict, explain and let travellers relax them. These are exceptions, not routine replacements for the group feature.

Do not claim global optimality, exhaustive search, guaranteed savings, safety, fare accuracy or a runtime bound without evidence. A heuristic/candidate-limited solver may be acceptable, but its limitations must be documented and evaluated. The research phase must compare viable approaches before selecting one.
