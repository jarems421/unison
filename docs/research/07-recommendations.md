# What should Balanced mean?

R2 · OPT-01–13 · [Founder comparisons A–D](../product-discovery/03-optimisation-and-recommendations.md)

## Why a fixed exchange rate fails

Suppose each shared minute is worth w and each additional passenger-minute costs p > 0. Hold other factors equal. In example A the preference for 25 shared minutes and zero delay over 35 and three extra passenger-minutes implies 10w ≤ 3p. In example B the preference for 40 over 30 shared minutes at three more minutes **each** implies 10w ≥ 6p. Both cannot hold. A fixed extra penalty on maximum individual delay adds the same three-minute change to each comparison and leaves this contradiction intact.

This is a test of a specific score. Example A lacks full durations and the founder clarified their understanding before B. Possible explanations include the fraction of the journey spent together, short remaining solo legs, continuity, or an evolving preference. Re-ask matched comparisons before inferring a nonlinear function. Likewise, preferring a 90p saving over five minutes once cannot fix everyone's value of time.

## Measure before ranking

1. Record ready time, latest acceptable arrival, actual proposed departure, arrival, time at home before leaving, walk, waits, vehicle changes, fare scenario, uncertainty and last feasible recovery per person. Baseline each against the same network, day, endpoint and readiness without the social constraint. Also expose the incremental cost of a compulsory escort against the best compliant plan. Never subtract two routes with unrelated departure assumptions.
2. Report elapsed time from readiness and burden after leaving separately. Use actual clock time for the last arrival. For fixed readiness and baselines, summed elapsed and summed delay differ by a constant. Weighting both double-counts the same effect. Treat worst-person delay and distribution as separate diagnostics.
3. Count a passenger once per shared interval. Track longest continuous stretch, share of meaningful movement, final solo walk/wait, and who is with whom. Four people riding ten minutes generate 40 accompanied passenger-minutes, 60 pair-minutes and 10 full-party minutes. Two separate pairs generate 40, 20 and zero. Keep all three views. Counting pairs alone strongly rewards large clusters. A strict pair needs individual evidence.
4. Show shared walking separately from waiting and riding. Test interchange friction using [London interchange research](https://www.sciencedirect.com/science/article/pii/S0965856410001564). Its evidence about different transfer components provides no companionship weights. Compare each detour against an earlier split, direct suffix or staying onboard. Remove a purposeless loop that only accumulates overlap. Allow a useful backtrack for an express departure, materially better connection or deliberate handover.

## Generate recommendations

Filter physical feasibility and strict commitments first. Build a frontier over complete plans. For dominance, compare equivalent commitments and require no deterioration on relevant individual outcomes and at least one improvement. Preserve uncertainties if the order could reverse. Weighted sums can miss useful options. For example in two costs to minimise, (0,10), (6,6), (10,0) are all nondominated. No positive linear weighting selects the middle point, though a cap of six on each cost makes it the only choice.

| View | Proposed selection to evaluate |
|---|---|
| Balanced | Start among useful shared plans. Compare individual delay, group completion, total burden, price, continuity and fragile joins. Prefer fairer distribution for otherwise equally efficient plans. Show the principal sacrifice and the closest useful alternative. |
| Fastest | Within useful shared options show earliest group completion and expose a lower summed-time alternative when they differ. Test the order with users. |
| Cheapest | Rank comparable [fare scenarios](05-fares.md), show individual costs and identify who pays more. Expose an alternative if the group minimum burdens one person. |
| Maximum Time Together | Optimise meaningful accompanied movement within agreed constraints. Show the longest continuous stretch, split and extra time. Test whether users prefer a full-party stretch to longer pairwise coverage. |

Group near-duplicates by join, split, critical movement and price differences. Keep genuinely different departures accessible in expanded lists. If categories coincide, show one option with multiple reasons. In a useful result set individual benchmarks stay in the comparison. If sharing provides no worthwhile benefit explain why and show fastest separate journeys. If these break a strict requirement, identify the conflict and seek relaxation first. Distinguish “no compatible plan found in this search” from a proved impossibility.

## Learn where the choice changes

Adapt [robust ordinal regression](https://www.sciencedirect.com/science/article/pii/S0377221707008752) by fitting a family of preference models compatible with observed rankings. A necessary preference holds across that family. A possible preference holds in at least one model. If no compatible model exists investigate the comparisons directly. Compare simple thresholds, piecewise values and interactions using held-out groups.

Test the same ten-minute gain with different solo tails, one-sided delay versus equal delay, one transfer versus remaining seated, and certain versus uncertain savings. Ask each traveller privately, then record the joint choice and whether someone vetoes it. Include choosing separate journeys. Randomise ordering and hold out whole groups and corridors. Measure acceptability to every member, missed useful alternatives, regret after travel and explanation comprehension. Recruitment should include spontaneous and planned trips, tourists and residents. No participant study has yet calibrated the default.
