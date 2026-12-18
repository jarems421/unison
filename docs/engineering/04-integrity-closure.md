# Engineering 2.1 · Journey integrity and correctness closure

18 December 2026 · branch `engineering/integrity-closure` (from `main` at 4eaa876) · [Engineering 2 report](03-journey-integrity.md) · [Roadmap](../../ROADMAP.md) · [London reruns and mutation check](../../experiments/07_integrity_closure/README.md)

## Summary

All 12 findings in the second review were reproduced on 4eaa876. All are fixed, as are the five additional concerns. Four further defects turned up during the work and are fixed too (§2).

The review's regression suite was referenced but not attached, and nothing like it is in the repository. I wrote reproductions from the written findings instead. They may not match the review's exact cases.

**What holds now:**
* **One transfer rule set.** Search, arrival profiles and replay all take the changes available at a stop from `TimetableGraph.transfer_options`, so they cannot disagree about prohibitions or defaults.
* **Replay checks every claim it can derive independently.**
  * Changes: walking legs, boarding minima, and each leg's certainty and provenance claims.
  * Journey shape: listed movements, origin departure, and zero-step journeys.
  * Sharing: shared intervals and coordination events, which must match an independent derivation exactly.
  * Each person's comparison.
* **Travellers already aboard.** Only riding after the request time counts. Onboard travellers are never priced, and a request with someone aboard must have one request moment.
* **Comparisons.** Every change is checked for fragility. Tied journeys found by the group search join the comparator before any saving is stated. Ranking and the fallback use one unknown-fare rule.
* **Combination.** The compressed DP credits sharing inside a locked group, and fare-class searches cannot ride through an excluded section.

**What changed for users in London:** the warnings, not the plans.
* **Plans are unchanged.** Statuses and every traced category are unchanged in S1, S4, S5 and the strict-pair S1, as are each person's arrival, extra time, fares, saving, shared time and legs. Balanced is unchanged in all eight scenarios. Every category winner in the sweep replays with its constraints and deadlines.
* **Every fragile change is now named, not only each person's tightest.** In the sweep, 41 person-rows across all categories have a fragile change, and 30 of them have more than one (5 of 8 in Balanced). Before, one was named.
  * S1 Balanced A now also shows Bond Street (60 s spare, assumed), which was hidden behind Canada Water (0 s).
  * S1 Balanced B's tightest-change label moved from Bond Street to London Bridge. Both have 60 s spare; the tie now breaks by stop, and both are listed as fragile.
* **The plans did not change because none of the eight scenarios exercises the defects:**
  * no travellers already aboard;
  * no prohibitions in the pinned feed;
  * no linked-trip row naming two stations;
  * 0 of 20 fare-class journeys ride through an excluded section, even on the old code.
* The evidence for the fixes is therefore synthetic: 21 new tests, exhaustive comparisons and a mutation check.

**Readiness.** Engineering 3 can proceed (§7).

## 1. Findings, causes and changes

"Reproduced" means a test asserting the correct behaviour failed on 4eaa876 and passes now ([`tests/test_integrity_closure.py`](../../tests/test_integrity_closure.py)).

| Finding | Root cause | Change | Evidence |
|---|---|---|---|
| **1a** A linked-trip row naming two stations allowed staying seated between them | `_apply_in_seat_link` looked up each trip's call by its own named stop and never checked that both named the same station | If the row's named stops resolve to different stations, the row is quarantined (`in_seat_link_stations_differ`). Otherwise the link is applied at that one station | Reproduced. Pinned rail feed: 3,150 linked rows, 0 name two stations. The v7 snapshot is identical to v6 in trips, calls, 53 links, 8,186 transfers and exception counts |
| **1b** A default same-stop change bypassed a prohibition, so search failed replay (`search_error`) instead of finding the legal journey | The index synthesised a default X→X buffer whenever no explicit X→X edge existed, without consulting `prohibited_transfers`. `add_transfer` blocked only explicit edges | `TimetableGraph.transfer_options(stop, default)` returns explicit unprohibited edges plus the default only if X→X is not prohibited. The index, profiles and replay all call it | Reproduced (the legal 900 s journey is returned). 0 prohibitions in the pinned feed |
| **1c** Restrictions, minima and link semantics must agree across ingestion, search and validation | Only the default edge above disagreed. Explicit edges, published minima and link semantics already came from the graph | Single `transfer_options` as above. Replay also rejects a leg whose certainty or provenance differs from the graph's edge | Mutation M08 killed |
| **2a** A walking leg bypassed the boarding minimum | After a walk, replay set readiness at the walk's end (start + walk) and ignored the edge's minimum | Readiness after any change is start + max(minimum, walk) | Reproduced (60 s walk, 300 s minimum) |
| **2b** Missing or wrong shared intervals and invented events passed | Replay checked only that each *claimed* interval was ridden together, never the reverse, and ignored events. The planner's extraction had no written definition | `SHARING_DEFINITION` written down (`recommendations.py`). Planner extraction rewritten to follow it. Replay derives intervals and events from timetable calls and requires an exact match in both directions | Reproduced. Agreement checked on 960 random groups (below) |
| **2c** A wrong origin departure time passed | Not checked | The claimed departure must equal the first step's start (the request time for someone aboard) | Reproduced (0 and 400 rejected, 300 accepted) |
| **2d** A traveller already at their destination got `search_error` | Replay required at least one step | A zero-step journey is valid when an origin stop is a zero-walk destination stop | Reproduced. A pair where one person is already there no longer errors |
| **2e** Other under-verified claims | Replay trusted the listed movements inside a ride and most comparison fields | Replay checks listed movements against the trip's calls. It checks each comparison's arrival, departure, readiness, shared time, companions and connections, its extra time against the plan's comparator, and its fares and saving against the plan's prices | Mutations M08–M11 killed |
| **3a** Movement history counted as future shared time and towards strict companion requirements | `ride_atoms` returned the whole movement in progress from its original departure | `ride_atoms` drops movements that ended before readiness and clips the one in progress. Replay clips independently from its own state | Reproduced. Positive case: 300 s of future riding satisfies a 300 s requirement |
| **3b** Group plans priced onboard travellers | The menu block called `evaluate_journey_fare` directly, not `_priced` | Menu journeys use `_priced` | Reproduced |
| **4a** Zone-1 avoidance reconstructed through masked movements | A masked connection was skipped but the rider stayed aboard, so the next allowed connection on that trip extended the ride through the excluded section | A rider loses the trip at a masked movement. Alight back-pointers now carry the boarding record captured at that moment (see §2, found on the London rerun) | Reproduced. Exhaustive comparison on 960 random requests (below). London: 0 of 20 fare-class journeys affected on either version |
| **4b** Cheaper or unpriced tied-earliest journeys were found but left out of the comparison | The tie pool was fixed before the group search ran | After the replay gate, every replayed group journey arriving at a person's earliest arrival joins their tie pool. Comparator, tie fares and unpriced count are recomputed before any comparison. Plans share the comparator dict | Reproduced (a group-found unpriced tie now withholds the saving) |
| **5** Compressed DP ignored sharing inside a locked group | The DP's universe holds only movements usable by two or more layers. Sharing within one locked layer scored 0 | n ≥ 2 riders from one layer contribute n × duration (the same telescoped total as the occupancy cap) | Reproduced |
| Fragile assumed change hidden by a tighter published one | Fragility looked only at the tightest connection | Every change is examined. `PersonComparison.connections` and `fragile_connections` are recorded, and replay verifies them. Explanations and the CLI name every fragile change | Reproduced (0 s published and 60 s assumed: fragile, naming the 60 s change) |
| Bounded searches made definitive claims | Fixed wording | `no_worthwhile_shared_route` and `no_plan_found` say "among the searched plans" and name what the search does not cover | Wording only |
| Ranking and fallback imputed unknown fares differently | Ranking imputed from useful plans, the fallback from all frontier plans | One `pessimistic_fares(frontier)` map is passed to categorisation and used by the fallback | Test with a non-useful plan that changes the choice (M23 killed) |
| The experiment replay omitted constraints and deadlines | Experiment 06's `summarise` called `replay_plan(graph, reqs, plan)` | It now passes companion requirements, detour deadlines and the same-stop default. Experiment 07 replays every category with them | — |
| Engineering 2 report blurred unchanged Balanced and changed categories | "Recommendations are unchanged" covered only Balanced | Corrected inline in [the Engineering 2 report](03-journey-integrity.md): S1 Cheapest moved to £8.05 (B +17 min). The strict-pair trace's Fastest had no earlier result. The sweep compared Balanced only | — |

## 2. Found during this work

* **The first mask fix broke reconstruction on London.** Dropping a trip at a masked movement also dropped the boarding record that an earlier, legal ride on that trip needed (a KeyError in S1's first fare-class scan). Boarding the same trip again after the masked section would have silently rewritten that earlier ride. Each alight back-pointer now carries its own boarding record, so reconstruction never reads mutable per-trip state. Pinned by a fixture covering both cases.
* **Fragile warnings named the wrong change.** Explanations and the CLI printed each person's tightest change and labelled it fragile, even when the tightest was published and the fragile one was elsewhere. Single-traveller results printed no fragile warning at all. Both now list every fragile change.
* **Comparisons were not replay-checked in the product path.** The planner built each person's comparison after its replay gate, so only external replays checked it. Each comparison is now replayed before ranking, at the cost of one extra replay per valid plan. A failure drops the plan, or returns `search_error` for a single traveller.
* **Request moment.** Shared time is counted from readiness. If someone aboard asked at 18:05 while a companion was "ready" at 18:00, the same movement would be clipped differently for each, and totals would disagree. A request containing someone already aboard now needs one request moment that nobody is ready before; otherwise it is `unsupported_request`.
* **Two onboard tests were vacuous.** With every plan rejected, a loop over an empty frontier passed. They now require a frontier and exact totals.

## 3. Decisions and disagreements

* **The movement in progress counts from the request time.** The review asked that history not count. I agree, but the remainder of the movement in progress (from the request to the next call) is future time spent together and counts. Excluding the whole movement would understate real sharing.
* **1c was narrower than framed.** The only disagreement between ingestion, search and replay was the synthesised same-stop default. Explicit edges, minima and link semantics already came from one place. I did not restructure link handling.
* **Replay shares the graph model with search, by design.** Replay is independent of the search's state machine and back-pointers. It is not independent of the parsed graph or of `transfer_options`. A defect there would be shared, not caught. Sampling raw feed calls is 3A's job.
* **Some claims are not replay-verified.** Fare amounts (the fare engine is the only authority), category assignment and explanation wording.
* **The tie pool is still bounded.** It now includes every journey the group search found, but a cheaper or unpriced tie that no search reaches can still exist. Savings are withheld only for ties we found.
* **`cheaper_solo`** records the cheapest separate journey found within the allowance when it beats the comparator. It is information, not a search guarantee.

## 4. Validation

**Tests** (`PYTHONPATH="src;tests" python -m unittest discover -s tests`): 88 tests, 87 pass plus the documented Example A expected failure, offline in about 6 s. Engineering 2 had 67.
* **`test_integrity_closure.py`:** 19 reproductions and checks, 18 of which fail on 4eaa876.
* **`test_closure_exhaustive.py`:** two exhaustive comparisons on seeded random timetables.
  * **Masked scan against brute force,** 40 seeds × 2 generators × 2 masks × 6 requests = 960 requests, 805 with a journey. Arrival is never later than the best journey the mask allows, every movement obeys the mask, and every journey replays. The oracle never rides a trip twice, so the scan may beat it only with a journey that boards a trip again after an excluded section. That never happened here; the London-found re-boarding case is pinned by its own fixture. The generator is denser than the default because the old ride-through needs a four-call trip. On 4eaa876 this test fails at seed 32.
  * **Planner extraction against independent derivation,** 40 seeds × 2 generators × 12 random groups of two to four enumerated journeys = 960 groups, 657 with coordination events. They must agree exactly.

**Mutation check** ([`mutations.py`](../../experiments/07_integrity_closure/mutations.py)): each of the 23 rules introduced or tightened here was disabled in turn in a copy of `src/`. **23/23 were caught** by the suite.
* The first run caught 16. The survivors exposed missing tests: tampered certainty claims, partial movement lists, tampered comparison connections and savings, model-level history clipping, and the fare-map test, whose fixture accidentally made its control plan useful. Those tests were added.

**London** ([Experiment 07](../../experiments/07_integrity_closure/README.md)): v7 snapshot, before = Experiment 06 (Engineering 2 code).

| Case | Result |
|---|---|
| Snapshot | v7 rebuilt in 131 s. Identical to v6 apart from the version tag |
| S1, S4, S5, S1 with a 20-minute strict pair | Same status. 0 changes in any category for any person in arrival, extra time, fares, saving, shared time, the fragile flag and legs. Fragile warnings list more changes (above) |
| Sweep, all 8 | Same statuses and Balanced in all 8. 187 candidates replayed, 0 rejected. Every category winner replays with constraints and deadlines |
| Fare-class journeys (old and new code) | 0 of 20 break their mask |
| Planner time | 0.7–48 s per scenario (S3 slowest); S1 3.8 s warm, 10.2 s cold including one-off fare-class masks. Engineering 2 recorded 0.8–51 s, so the extra comparison replay is not visible in single runs |

## 5. Recommendation changes

No London plan changed. Warnings did: every fragile change is now named (§ Summary). Plans change only in the cases the defects covered:
* onboard requests (shared time, companion requirements and pricing);
* prohibited same-stop changes;
* linked-trip rows naming two stations;
* masked fare-class journeys;
* tied journeys found only by the group search (savings withheld or comparator changed);
* locked groups in large-group combination;
* the not-worthwhile decision when unknown fares are imputed.

## 6. Limitations and risks

* **The London scenarios do not exercise these fixes.** Engineering 3's benchmark (3D) should include onboard requests, a prohibition, a Zone-1-sensitive fare case and a large group with a lock.
* **The sharing definition is implemented twice**, once in the planner and once in replay. This is deliberate, so that replay is independent, but both must change together. Their agreement is fuzzed, not proved.
* **Fragility uses a provisional threshold** of 120 s and weak certainty.
* **The request-moment rule constrains the API.** A client must send one request moment when someone is aboard.
* **Unchanged from Engineering 2:**
  * A through train split into two trip IDs counts as two intervals.
  * The no-doubling-back rule uses global bans with an iteration cap.
  * k = 3–4 runtime is dominated by label dominance (S3 is slowest).
  * Fares and interchange times are estimates.

## 7. Engineering 3 adjustments and readiness

**Adjustments** (added to the [roadmap](../../ROADMAP.md)):
1. **3D adds integrity fixtures to the benchmark.** These are the cases London did not exercise: onboard travellers, a prohibited change, a Zone-1-sensitive fare comparison, a group-found tie and a large locked group.
2. **3A samples raw calls into replay.** Replay checks the parsed graph. Sampling raw feed rows is what would catch an ingestion defect that search and replay share.
3. **Every new transfer or walking source (3B) enters through `transfer_options`** and the existing provenance rules, so search and replay cannot diverge again.
4. **3C reports the withheld-saving rate with the wider tie pool.** More ties can withhold more savings; the rate is the honest measure of fare coverage.

**Readiness: Engineering 3 can proceed.**
* **Holds:** every number a user sees comes from a journey that replays from the request, with derived claims checked against the plan's own data. Every 2.1 rule is pinned by a test that fails when the rule is removed.
* **Not shown:** that the fixes matter on London. These scenarios did not exercise them, so 3D must.
