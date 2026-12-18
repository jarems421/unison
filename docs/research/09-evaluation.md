# Can joint search recover otherwise missed journeys?

R3 / R6 · [Reproduction and data notices](../../experiments/02_collective_checks/README.md) · [Rail code](../../experiments/02_collective_checks/rail.py) · [Counts](../../experiments/02_collective_checks/train-results.txt)

**The strongest simple baseline is coordinating all tied fastest journeys.** With a five-minute change assumption and five extra minutes permitted per person, 321 of 359 requests with some shared movement already had sharing at earliest arrival. In 38 cases allowing a detour introduced sharing. In one more it increased existing overlap. Compare against a capable coordinator before crediting the collective solver with all 359.

## Scheduled London rail study

Friday 18 December 2026. Five origins × three readiness times (18:30, 19:30, 20:30) × 78 unordered pairs of 13 distinct destination stations. One common start, two people. The dated [GB feed](03-london-data.md) was filtered to route type 2, calendar exceptions and timed calls with ordinary pickup and alighting. Allow direct or one change at a restricted set of 29 stations, reject repeated selected hubs and require arrival within 65 minutes. Both destinations were reachable in 744 of 1,170 cases under each change setting. The 426 excluded requests are failures of coverage in this experiment.

Enumerate all retained pairs within the allowance relative to each earliest arrival. Maximise seconds in common on identical trip and downstream sequence segments. Exclude dwell and wait. Overlap can be fragmented. Secondary criterion is lower summed arrival. Verify existence separately by intersecting each person's reachable movement union. The first-N baseline sorts individual options by arrival, ride count, trip identifiers and change point, then coordinates across the retained choices. This ordering deliberately exposes tie effects. These are experimental cutoffs, never recommended user limits.

| Minimum change | Extra per person | Some overlap | More than best earliest tie | Top 1 misses all | Top 3 misses all | Top 5 misses all |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 0 | 321 | 0 | 144 | 32 | 24 |
| 5 | 3 | 340 | 19 | 163 | 33 | 25 |
| 5 | 5 | 359 | 39 | 182 | 35 | 27 |
| 5 | 10 | 380 | 70 | 203 | 42 | 33 |
| 8 | 0 | 276 | 0 | 89 | 25 | 21 |
| 8 | 3 | 286 | 10 | 99 | 25 | 21 |
| 8 | 5 | 313 | 37 | 126 | 33 | 23 |
| 8 | 10 | 350 | 83 | 163 | 37 | 24 |

At 5/5 top three lost some overlap in 55 cases including 35 total misses. Requiring three different first trains instead lost some in 117 including 39 total misses. That variant also changes tie order. First-train diversity can discard useful downstream choices. Even at zero tolerance top three missed 32 opportunities. Preserve equivalent arrival alternatives until the joint search. Larger tolerances change the comparison set. These deliberately correlated cases do not estimate London demand or a commercial planner's miss rate.

### Clapham Junction to Brockley and Forest Hill

At 18:30 the model finds a common departure reaching Surrey Quays at 18:55. Both change onto the 19:01, one alights at Brockley at 19:10 and the other stays to Forest Hill at 19:15. They share 32 moving minutes. Against the rail baseline, arrival changes by zero and three minutes. The second rider gives up a direct train. Six minutes to change passes the five-minute test and fails the eight-minute one.

The [TfL comparison](../../experiments/02_collective_checks/supplement-results.txt) found Brockley at 19:07 via bus 136 and Southern and Forest Hill at 19:12 by direct train. Against these observations the same proposal costs **three minutes each**. A 19:10 Brockley alternative via Waterloo also exists. A via constraint does not guarantee the same run or path. Verify fare and transfer before recommending. This example demonstrates why a rail-only prototype cannot establish the true door-to-door compromise.

### White City to Peckham Rye and Deptford

The [dated snapshot](../../experiments/02_collective_checks/snapshot-results.txt) supports a continuous 20:05 Canada Water, 20:07 Surrey Quays, 20:13 Queens Road Peckham, 20:17 Peckham Rye ride. Whether the other person should stay to Surrey Quays depends on the connection. The table shows earliest returned onward arrival after delaying the separate onward query from each stated clock. All entries are 20:xx.

| Split and destination | +0 | +3 | +5 | +8 | +10 |
|---|---:|---:|---:|---:|---:|
| Canada Water 20:02 to Deptford Rail | 22 | 25 | 30 | 30 | 30 |
| Surrey Quays 20:07 to Deptford Rail | 20 | 29 | 30 | 30 | 32 |
| Canada Water to Deptford Bridge | 20 | 28 | 28 | 28 | 28 |
| Surrey Quays to Deptford Bridge | 18 | 28 | 28 | 28 | 30 |

The apparent Surrey Quays win relies on a 20:07 bus departure at the instant of train arrival. Adding three minutes flips the Rail comparison. A calendar of independent queries cannot measure the actual walking time. The complete via-Surrey-Quays queries gave 20:30 and 20:28 with a different departure. Preserve the through ride as a useful candidate and withdraw the strict dominance claim.

## Group-size experiment

[Script](../../experiments/02_collective_checks/oracle.py) · [All sizes and results](../../experiments/02_collective_checks/oracle-results.txt) · [Proof and limits](06-solvers.md)

Ten seeded synthetic menus at each size from two to 12. Four choices per person, a private fastest trip or a continuous stretch of one of three trains. Nine shared segments of five minutes each. Private connectors and delays are stipulated. The test objective deliberately isolates occupancy counting. A strict test pair must overlap somewhere. This is weaker than a specified full escort.

* Exhaustive Cartesian search agreed with compressed dynamic programming in 100 comparisons, ten seeds × five sizes through six × two constraint settings. Additional assertions cover an impossible pair, crossing subgroups, a two-person coordinated change and a fully shared twelve.
* At 12, 4^12 = 16,777,216 assignments reduce to a maximum 5,358 retained states in a layer and 73,164 transitions across layers in the unconstrained trials. No full 12-person brute-force comparison was run. Two choices per person lost score on all ten seeds, and incorrectly appeared to rule out the required pair on seven. The same two people's menus recur across sizes, so those failures are dependent.
* This measures combinatorial work under very high overlap. Real movement identities, walks, fare history and consent were excluded. It supplies no London latency estimate.

## Next benchmark

Stratify by all four origin/destination patterns, party sizes, branch density, time of day, step-free uncertainty, cross-boundary routes, late services and disruptions. Hold out corridors and dates before tuning. Compare solo fastest, all earliest ties, coordinated fixed menus, run-conditioned expansion and tiny exhaustive search. Keep infeasible, timeout and data-missing outcomes separate. Score physical violations, missed useful plans, regret per traveller, worst delay, continuity, fare coverage, successful joins and alternative diversity. Report cold/warm latency distributions, memory, update load and per-stage timing on named hardware. Set performance budgets from observed user decisions and service deadlines. The present study has no production load test.

Powered by TfL Open Data. Contains OS data © Crown copyright and database rights 2016 and Geomni UK Map data © and database rights [2019].
