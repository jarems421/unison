# Engineering 4 · Collective quality and scale

19 December 2026 · branch `engineering/collective-scale` (from `main` at 9ef01b3) · [Independent review of Engineering 3](06-independent-review-engineering-3.md) · [Sources](../research/13-engineering-4-sources.md) · [Performance (Experiment 14)](../../experiments/14_performance/README.md) · [Robustness (Experiment 15)](../../experiments/15_robustness/README.md) · [Roadmap](../../ROADMAP.md)

## Summary

Engineering 4 set out to make group planning fast enough to use and to scale it to the larger and harder groups in the benchmark, without weakening journey integrity or the fairness of comparisons. It first closed the five correctness findings from Astra's review of Engineering 3.

**What changed for users.**
* **Every benchmark group now gets an answer, quickly.** All 30 registered groups finish within a 120 s budget, against 22 before. The median plan takes 2.9 s instead of 33 s, and the slowest 67 s instead of more than 120 s. Groups of 6–12 travellers finish in 15–64 s; the two largest (10 and 12 people) previously ran out of time.
* **Some groups get better plans.** Seven groups that ran out of time now receive a recommendation, and an eighth (G27) a clear verdict. Two more (G18, G28) get worthwhile shared plans the old menus never found, and one large group gets more time together (G22, 260 against 245 accompanied minutes). One large group gets a worse plan (G21, §5); it is reported, not hidden.
* **Same answers elsewhere.** Where both versions finished, recommendations are unchanged, apart from G20 (a different plan with identical outcomes), G21 and G22. Every recommendation still passes independent replay (73 of 73).
* **The planner stops on time.** It enforces its own budget and says it stopped. It no longer runs on (the baseline overran to 180 s) or reports a stopped search as "nothing worthwhile".
* **Robust choices survive.** When two plans are otherwise equal, the one with spare time at its changes is recommended, whatever the trips are called and whichever search found them.

**What was learned.**
* **The cost was wasted search, not slow scanning.** Splitting search labels by stations the group can never revisit cost up to 100×. Other costs were scans over connections no answer can use, quadratic Pareto filtering, recomputation inside the large-group combination, and label-search menus. All of these were fixed exactly. A compiled kernel is not needed yet.
* **Algorithmic gains dominate.** On the 22 groups both versions complete, CPU time fell by a median 9.8×. Freezing the loaded graph out of Python's garbage collector removes some 3-second pauses (a further 11% in total), and is reported separately. Repeat runs vary by about ±10%.
* **Nearly every journey is fragile, together or alone.** With two extra minutes on every change, only a quarter of travellers still make all their connections, on group plans and on their own fastest journeys alike. Maximum Time Together is the least robust category (Experiment 15).
* **Faster exact candidates are not automatically better candidates.** The run-anchored menus are faster. Against the old menus they found plans the old ones missed in two groups, more time together in two more (one at the cost of more total delay), and a worse plan in one. They also needed a fix to keep offering robust alternatives (§7).

**The prerequisite fixes** (R1–R5) and the stable-choice finding are closed with regression tests (§1).

**Readiness.** Engineering 5's group studies can use the planner on this snapshot and benchmark. It is not a production service (§10).

## 1. The review's prerequisite fixes (R1–R5)

Astra's review of Engineering 3 ([06](06-independent-review-engineering-3.md), committed unchanged with its scripts in 2d4822c) found five correctness defects to close before any optimisation. Each was reproduced first, fixed, and given a regression test that fails on 9ef01b3 (`tests/test_engineering4_prerequisites.py`). The optimisations were measured against a baseline that already contains these fixes (3aab9ee), never against the defective planner.

| Finding | What was wrong | Fix | Adjacent defects fixed with it |
|---|---|---|---|
| **R1** A strict requirement could be falsely declared impossible | Menu search let a traveller walk from an origin stop before boarding; the exact scan, profiles, fewest-rides search, oracle and split tree did not. The viable sets behind the conflict proof omitted the joining ride, so a pair who could ride together for 400 s was "proven" impossible | One admissible-access contract everywhere: a start stop may take any change edge, or walk to a destination, before the first boarding (5289495) | Pre-boarding waits use real leg durations; the brute-force tree test now counts walks the way the solver does |
| **R2** Replay could lose a published minimum | A second change edge could reset readiness, bypassing a published 180 s minimum through an estimated same-stop change, or a prohibition through a two-hop walk | Replay rejects chained changes between rides; search never produces them (ed15cf0) | — |
| **R3** A fragile change could vanish from a valid comparison | Clearing `fragile` on a real 0 s change still replayed | Fragility, fragile changes and the tightest change are re-derived from replayed connections by one shared rule. Every member needs their own comparison. Shown changes, walking and waiting must match the journey, and each ride's line and mode must match its trip (1831163) | — |
| **R4** Generated inputs could change or invent service | An unknown school calendar ran on every weekday. A zone refresh could lose coverage. TfL upper bounds could create connections. Reversed survey times and surveys for another date were applied | Unknown calendars quarantine the journey. Zone refresh re-queries, keeps old values on failure, refuses losses and writes atomically. A bound only shortens an existing change. Survey date and order are checked. Snapshot schema v11 (c914feb) | Duplicate platform pairs; unmatched bounds counted; optional inputs recorded in the manifest |
| **R5** Price evidence decided too much | Approximate fares entered dominance, Cheapest, Balanced, tie pricing and savings | Fares carry an evidence grade; only TfL-verified cells and official quotes decide (`decision_fare`). Approximate prices are shown, labelled, and decide nothing (f5ddd9c) | The mixed zones 1–2 cell (510p against a 310p quote) became station-pair facts. Evening journeys into Zone 1 are off-peak. Boundary stations take the narrowest zone span |

**Review item A (stable choices).** Renaming two trips flipped Balanced between a change with no spare time and one with 180 s. Dominance now requires a plan to be at least as robust (fragile changes, then spare time on weakly evidenced changes, both from the replayed comparison). Ties go to the more robust plan, then to what people actually do (stops and clocks), never to trip IDs (72538db). §7 describes a later regression of this behaviour and its fix.

**Review item B (comparable measurements).** The planner now enforces its own time budget inside every long loop and returns `search_incomplete`, naming the stage, never a verdict (7a5549d). Experiment 14 keeps immutable per-attempt records (3aab9ee, §3).

**The review's 11 reproduction checks** (`experiments/13_engineering_3_review/checks.py`, run unchanged): 10 pass. `test_fragility_is_replayed` stops at its own precondition. It expects the planner's Balanced plan in the locked-choice case to be the fragile one, but the planner now correctly picks the robust one. What that check exercises (replay rejecting a removed fragile warning) is covered by `ReplayedSummaryTests` and mutation M34. While the new menus briefly lacked robust alternatives, that precondition held again: this is how the regression in §7 was found.

## 2. Research

Sources are in [research 13](../research/13-engineering-4-sources.md), each marked reported or measured. The findings that shaped the work:

| Finding | Decision |
|---|---|
| RAPTOR-style target pruning and Early Pruning (2026, up to 57% faster) discard work that provably cannot beat a known bound | Exact bound pruning in the split tree (§4.1) |
| Labels carrying visited sets explode, and treating unreachable nodes as visited restores dominance (Feillet et al. 2004, elementary shortest paths) | The no-doubling-back rule had exactly this blow-up; labels now keep only reachable station groups (§4.2) |
| Trip-based routing and ULTRA need preprocessing and help where scan cost dominates | Profiling showed scan cost did not dominate, so neither was needed |
| Pareto sets can grow exponentially; relaxed or restricted sets bound them only with a stated loss | Every speed-up here is exact against its reference. The one change of candidate sets (menus) was evaluated on quality before adoption |
| Multiagent travel sharing (Hrnčíř et al.) splits groups into subgroups and guarantees each member is no worse off | Matches the split tree and the per-person comparison; no published algorithm covers timetabled joins, splits and rejoins together |
| Delay-robust routing prefers journeys with backups and slack | Robustness enters dominance and ties (review A); Experiment 15 measures survival under slower changes |
| Compiled kernels (Cython, PyO3) reach about 100× on tight loops (reported, unverified) | Deferred: after the algorithmic changes no single loop dominates enough to justify a second language (§6) |

## 3. How performance was measured (Experiment 14)

The review found Engineering 3's timings unusable for comparison. Rows exceeded their advertised cap, resumes mixed configurations, and timeouts were reported as results. [Experiment 14](../../experiments/14_performance/README.md) replaces that:

* **Immutable records.** One JSON line per attempt, carrying code revision (and whether `src/` was modified), graph version, policy, registry hash, budget, menu mode and runtime settings. A resume skips an attempt only for an identical configuration.
* **What each record holds.** Wall and CPU time, peak working set, per-stage milliseconds, process phase (the first plan in a process pays lazy setup), how the attempt ended, quality (status, each category's plan, per-person outcomes, replay of every winner) and spare time at every change.
* **The planner's own budget.** 120 s, checked inside every long loop. A stopped search is `search_incomplete` and is censored in percentiles: reported as "> 120 s", never as 120 s.
* **One machine, back to back, idle.** AMD Ryzen 5 5600 (6 cores, 12 threads; the same model the review used), 16 GB, Windows 11, Python 3.13.15, single-threaded. Earlier work-in-progress runs shared the machine with other jobs; they are kept in the records but not used here, because contention slowed them by up to 2×.
* **The baseline is the corrected planner.** Commit 3aab9ee has R1–R5, the robust tie-break and the budget, before any optimisation. It runs through the same runner and snapshot with `--src`. The defective 9ef01b3 is never the comparison.
* **Five configurations.**
  * Baseline.
  * Optimised (8f594aa).
  * Optimised again, to measure noise.
  * Optimised with `gc.freeze()`, a runtime setting.
  * Optimised with the old label-search menus, to separate the menu change from everything else.

## 4. What changed in the search

Every change in this section returns exactly what the code before it returned. Each was checked by a randomised test against the slower implementation or a brute-force reference, and by comparing the split-tree frontier on every registered group that uses it. The menu change in §4.5 is the exception: it changes the candidate set, so it was evaluated on quality (§5) before it became the default.

### 4.1 Prune split-tree states that cannot meet a deadline

A joint label at a stop only leads to boarding there. If some member's exact profile shows they cannot get home by their deadline from that stop and time, no outcome can come from the label, so it is never inserted (57c3863). The test is one comparison against each stop's latest feasible ready time (`ArrivalProfile.latest_ready`), computed once per block (95d0577). G10's split tree went from over 300 s to 29 s.

### 4.2 Visited sets that only remember what can still be revisited

The split tree forbids a joint path from returning to a station group it has passed. That stops plans looping to inflate time together, so labels carry their visited groups and a label dominates another only if its set is a subset. On G25, buckets reached 2,236 labels at one stop; ignoring visited sets, 10–17 would have survived. Almost every label was incomparable because of stations far behind the group.

A visited group matters only if some continuation can still test it. One backward pass per block, over the union of the pairwise joint viable connections, gives bitsets of the groups each state can still reach (`split_tree._Future`). Each label keeps its visited set restricted to its state's future. Dominance stays exact: the dominating label is no later, so its future contains the dominated label's. Sub-block memo keys are projected too, so blocks that split from different histories share work (f0c7f42).

| Split tree, same machine | G04 | G07 | G25 | G27 |
|---|---|---|---|---|
| Split states before → after | 527,862 → 51,480 | 383,859 → 129,055 | 1,428,103 → 224,233 | not finished in 400 s → 3,173,727 |
| Time before → after | 10.8 s → 1.8 s | 27.9 s → 4.8 s | 108 s → 21 s | > 400 s → 165 s |

Both sides of this table ran while another benchmark shared the machine, so the counts matter more than the seconds. The outcome frontier is the same on all 16 groups both versions finish. Three groups (G08, G09, G11) return a different representative plan for an equal outcome. A randomised three-traveller test compares the projection with keeping every visited group, and mutations M48–M50 check that each kind of continuation is included.

### 4.3 Smaller exact steps in the split tree

* **Rides break ties instead of keeping labels alive.** Rides are not an objective, so a label kept only for having fewer rides could never produce a frontier outcome. It cost a third of G04's split states (95d0577).
* **Repeated work hoisted.** Dominance is compared inline. Each member's lower bound is cached per connection across all sub-solves. Each block's joint connections are sorted once. Walks after alighting are tested once per connection rather than once per label (976abc0).
* **Two attempts that did not pay, both reverted.** An event-driven scan that visits only connections able to do anything returned identical plans but no speed-up. Under cProfile, empty iterations had looked expensive, but unprofiled they were not. Emitting outcomes only from the best label per partition key also returned identical plans and ran slightly slower.

### 4.4 Member bounds and individual scans

* **Profiles restricted to reachable connections.** Each member's profile is queried only at states that member can reach, so it is built only over connections they can be aboard. It agrees with the full profile on every reachable state (randomised test, b11c012). G17's individual stage went from 8.7 s to 2.1 s.
* **Deadline-bound scans visit only viable connections.** Tie alternatives, fewest-ride journeys, fare-class scans, run-anchored suffixes and split-tree suffixes must all arrive by the traveller's deadline. Every connection on such a journey, or tying with one, is viable, so these scans visit only the traveller's viable connections. They return the same journeys (randomised test against the full scans; mutation M46). G03's ties, fewest rides and fare classes went from 4.8 s to 0.12 s.
* **One bounds scan instead of two.** The earliest journey and the reachability scan to the deadline are one scan (0edeaae; mutation M47).

### 4.5 Exact run-anchored menus replace bounded label searches (an evaluated change)

Groups without a common origin are combined from per-person menus. Engineering 1–3 built them with bounded multi-label searches, which dominated these groups' time (menus took 20 s of G16, 55 s of G18 and 58 s of G21 at baseline) and covered only what their bounds allowed.

Each menu now holds:
* the person's tied earliest and fare-class journeys;
* for each of up to 18 candidate shared runs, the exact earliest and longest journeys through that run. These are built from the forward scan and profile already computed: the prefix from the scan's back-pointers, the suffix from an exact scan after alighting (b11c012);
* for each such journey, a sibling with the most spare time at its first change after the shared ride, added after the menu cap (§7, 8f594aa).

This changes candidate sets, so it is not exact against the old menus. It became the default (77e33d2) only after the comparison in §5. The label-search menus remain as `menu_search="auto"`.

### 4.6 Large-group combination

Groups of 5–12 are combined by a beam-limited occupancy DP, one plan per proxy objective. With run-anchored menus it became the bottleneck: G24 spent 432 s in it while overrunning a 120 s budget. Four exact changes, all checked against a verbatim copy of the previous DP (randomised, beam truncation included):

* work that does not depend on the state is done once per option, not once per state and option;
* movements used by exactly the same options become one class (same occupancy in every state; gain linear in duration);
* options with the same shared usage are expanded once, keeping the earliest on ties;
* occupancy is packed two bits per class into an integer key.

The DP also now checks the budget inside its loops (f0c7f42, 3ad4818). In the final benchmark G21–G24 finish in 15, 31, 24 and 64 s (§5); the DP returns what the slower DP returned.

### 4.7 Ranking and replay bookkeeping

* **Pareto filtering.** The plan filter computes each plan's metrics once and filters against a running frontier. The dominance relation is a strict partial order, so this is exact; it is tested against the pairwise filter and for transitivity. G17's ranking went from 19.6 s to 0.35 s (G19's from 39 s to under 1 s).
* **Replay.** Member replays are memoised within a planning call: 4,256 candidate plans in G17 share 49 journeys. G17's replay gate went from 12.8 s to 1.7 s (57c3863).

## 5. Results: latency and quality before and after

**All 30 groups, 120 s budget, same machine, idle** (records in [Experiment 14](../../experiments/14_performance/README.md)):

| Run | Code, menus | Finished in budget | Median | 90th percentile | Slowest | Total | Peak memory |
|---|---|---|---|---|---|---|---|
| Baseline | 3aab9ee, label search | 22 / 30 | 33.4 s | > 120 s | > 120 s (ran on to 180 s) | 1,777 s (capped runs counted to where they stopped) | 1.50 GB |
| Optimised | 8f594aa, run-anchored | **30 / 30** | **2.9 s** | **24.4 s** | **67.0 s** | **270 s** | 1.56 GB |
| Optimised, repeated | same | 30 / 30 | 2.8 s | 22.0 s | 65.4 s | 258 s | 1.56 GB |
| Optimised, `gc.freeze` | same | 30 / 30 | 1.5 s | 22.7 s | 66.0 s | 240 s | 1.56 GB |
| Optimised, label-search menus | 8f594aa, label search | 28 / 30 | 4.1 s | 101 s | > 120 s | 799 s | 1.33 GB |

**By pattern** (baseline → optimised):

| Pattern | Groups | Finished | Median | Optimised slowest |
|---|---|---|---|---|
| Common origin | 14 | 10 → 14 | 28.7 s → 2.9 s | 8.1 s |
| Meet at destination | 6 | 6 → 6 | 26.7 s → 1.8 s | 4.2 s |
| Large group (6–12) | 4 | 2 → 4 | G21 69 s, G22 86 s, two stopped → 15, 31, 24, 64 s | 64.4 s |
| Strict shared segment | 2 | 1 → 2 | G25 stopped → 10.0 s; G26 9.2 → 0.6 s | 10.0 s |
| Strict escort | 1 | 0 → 1 | stopped → 67.0 s | 67.0 s |
| Traveller already aboard | 3 | 3 → 3 | 23.7 s → 1.2 s | 4.1 s |

On the 22 groups both versions finish, CPU time falls by a median 9.8× (geometric mean 9.9×, range 1.7×–41×), from 664 s to 92 s.

**Quality**, group by group (Balanced plan: accompanied minutes, total extra minutes, worst person's extra minutes):

| Outcome | Groups |
|---|---|
| Same status and same Balanced plan | G02, G03, G06, G08, G09, G12, G14, G19, G30 |
| Same "not worthwhile" or "no plan" verdict | G01, G11, G13, G15, G16, G17, G26, G29 |
| Different plan, identical outcomes | G20 (48 min together; one person +0.7 min, the same in both) |
| Stopped before, now recommended | G04, G05, G07, G10 (common origin), G23, G24 (large), G25 (strict) |
| Stopped before, now a clear verdict | G27: no plan meets the escort requirement among the searched candidates (`no_plan_found`; not a proof) |
| Worthwhile plan found where none was | G18 (40 min together, +8 min each), G28 (32 min together, +3 min for one person) |
| Better plan | G22: 260 accompanied minutes instead of 245, nobody delayed |
| **Worse plan** | **G21: 45 accompanied minutes and +3 min for one person, instead of 59 and nobody delayed** |

The label-search run separates the menu change from everything else. With all other optimisations but the old menus, G21 gets the 59-minute plan back, G23 a different trade-off (152 minutes together, against 230 with more total delay), and G18 and G28 lose their plans. So the menus cause the G18, G21, G22, G23 and G28 differences; everything else is exact.

**Why G21 is worse.** The label menus include a journey for one person (DLR then Jubilee line, changing at Canada Water) that rides two consecutive shared trains with a companion. The run-anchored menus never build it. The run-anchored construction alights where arrival is earliest and, on ties, as late as possible; here that rides past Canada Water and doubles back. Building every tied alighting call did not recover the plan either. The large-group combination is a beam-limited heuristic over bounded menus, so its answer depends on which candidates it sees. G21 is a measured quality loss of the new default. It is the main argument for the hybrid menus recommended in §11.

## 6. What is algorithmic, what is runtime, what is noise

| Source of change | Evidence | Size |
|---|---|---|
| **Search-space reductions** (exact): split-tree bound pruning, visited sets restricted to reachable groups, rides as tie-break, reachable-restricted profiles, viable-only deadline scans | Hardware-independent counts: split states, labels, scan positions (§4.2 table; counts table below) | The largest effect: up to 100× fewer labels per stop on G25; the visited-set step alone cut G04's split states from 528,000 to 51,000 |
| **Complexity fixes** (exact): frontier Pareto filter, replay memo, DP work outside the state loop | Operation counts, e.g. 4,256 plans share 49 journey replays in G17 | Ranking 19.6 s → 0.35 s and replay 12.8 s → 1.7 s on G17 |
| **A different candidate construction** (evaluated, not exact): run-anchored menus | Label-menu run on the same code | 1.4–19× faster (median 7.7×) than label menus on the same code, on the groups both finish; quality differences in five groups (§5) |
| **Python-level constant factors**: inlined dominance, packed integer keys, movement classes, caches | Same counts, less time per operation | Large-group DP about 2.5× faster (G24 combination 142 s → 56 s) |
| **Runtime setting**: `gc.freeze()` after loading | Optimised against optimised + freeze | 11% less total time; median 2.9 s → 1.5 s; removes some ~3 s collector pauses (G04 4.0 → 1.5 s, G18 4.2 → 1.2 s) |
| **Noise** | Two identical optimised runs | Identical statuses and Balanced plans in all 30 groups. Per-group time ratio median 0.96, range 0.87–1.46 (largest on sub-second groups) |

**Split-tree work, baseline (3aab9ee) against final (8f594aa).** These are hardware-independent counts from the split tree alone, with the planner's member bounds. Times are the split-tree stage, run on an idle machine. "+" marks a run stopped by its 120 s budget, which the old code overran. The old split tree was stopped after more than ten minutes on G25 and G27.

| Group | Split states (baseline → final) | Labels | Plans | Split-tree time |
|---|---|---|---|---|
| G01 | 4,180 → 1,825 | 2,680 → 1,505 | 6 → 6 | 1.9 s → 0.0 s |
| G02 | 4,089 → 1,314 | 2,655 → 1,110 | 9 → 9 | 6.5 s → 0.0 s |
| G03 | 26,137 → 12,235 | 19,835 → 11,494 | 12 → 12 | 33.0 s → 0.4 s |
| G04 | 230,528+ → 51,480 | 51,192+ → 28,917 | - → 16 | > 120 s → 0.6 s |
| G05 | 117,433+ → 49,519 | 58,134+ → 32,338 | - → 23 | > 122 s → 0.7 s |
| G06 | 177 → 153 | 93 → 120 | 1 → 1 | 0.6 s → 0.0 s |
| G07 | 277,152+ → 129,055 | 93,928+ → 72,201 | - → 29 | > 122 s → 1.7 s |
| G08 | 181,111 → 126,370 | 129,128 → 113,646 | 211 → 211 | 74.3 s → 5.8 s |
| G09 | 7,444 → 3,625 | 7,029 → 3,834 | 15 → 15 | 20.9 s → 0.2 s |
| G10 | 18,585+ → 89,177 | 12,860+ → 80,430 | - → 27 | > 166 s → 2.1 s |
| G11 | 31,152 → 25,769 | 21,512 → 21,769 | 60 → 60 | 9.3 s → 1.1 s |
| G12 | 88,290 → 29,953 | 38,627 → 16,663 | 34 → 34 | 36.1 s → 0.5 s |
| G13 | 5,550 → 3,618 | 3,822 → 2,916 | 9 → 9 | 3.1 s → 0.1 s |
| G14 | 61,498 → 43,218 | 31,721 → 31,100 | 105 → 105 | 12.0 s → 1.6 s |
| G26 | 598 → 595 | 434 → 519 | 4 → 4 | 0.5 s → 0.0 s |
| G25 | not finished → 224,233 | → 188,794 | → 25 | stopped → 7.5 s |
| G27 | not finished → 3,173,727 | → 3,056,709 | → 53 | stopped → 59.9 s |

Plan counts match wherever both finish. Outcome frontiers were compared at each step of the change (§4) and are identical. Split states fall by up to 4.5× (barely in G06 and G26), but split-tree time falls by about 8× to over 100×. Most of the saving is in work these counters do not see: stop labels never inserted (§4.1), dominance comparisons between labels that only differ in unreachable history (§4.2), and per-connection overhead (§4.3).

**What does not transfer.**
* **One snapshot.** These numbers come from one Friday evening snapshot of London, 30 groups and one machine. Ratios measured back to back on the same machine should carry over to similar hardware. Absolute seconds will not.
* **What the benchmark exercises.** The visited-set gain is largest where catchments put dozens of origin stops in play (G25: 46). Groups with one origin stop gain less.
* **No limits were tuned.** Menu caps, the 18 anchored runs and the DP beam are unchanged, so no gain comes from searching less. Every exact change was checked to return the same frontier.
* **Faster hardware would not remove the old limits.** The baseline's timeouts were exponential label growth and quadratic filtering, which machine speed does not fix.

## 7. Robustness, uncertain inputs and tie-breaking

**Tie-breaking that means something.**
* **Order of preference.** Plans are compared on arrivals, durations, time together, decision-grade fares, changes and robustness. Exact ties go to what people do (stops and clocks), never to trip identifiers or input order. Mutations M39–M41 check that a fragile plan never dominates a sturdier one, that ties are decided by content, and that the frontier filter is exact.
* **Rides inside the split tree.** Rides break exact ties only (§4.3), so among equal outcomes fewer boardings win.

**A regression found and fixed.**
* **How it showed.** After run-anchored menus became the default, the review's locked-choice check reached its precondition again: Balanced was choosing the 0-second change.
* **The cause.** The run-anchored suffix is the scan's first earliest path, and only the label-search menus had also produced the 180-second alternative.
* **The fix.** Each anchored journey now gets a sibling whose first change after the shared ride boards the latest departure that still arrives as early (`ArrivalProfile.latest_departure`, then an exact scan aboard it). Siblings join menus after the cap.
* **A second regression, caught in time.** Adding siblings before the cap pushed G18's 40-minute plan out of its menu. Joining after the cap preserves it.
* **Tests.** `RobustChoiceTests` covers both menu modes and both trip namings; mutation M51 disables the sibling.

**Uncertain inputs: [Experiment 15](../../experiments/15_robustness/README.md).**
* **Method.** Keep the chosen rides, make every change take 1, 2, 3 or 5 minutes longer, and count members, plans and meetings that still work.
* **Together costs little robustness.** Travelling together costs little robustness per person: at +2 minutes, 26% of Balanced members still make every change, the same as on their own fastest journeys.
* **Maximum Time Together is the most fragile category.** It has the most changes and a median of 0.4 minutes spare; 32% of members survive +1 minute against 55% alone.
* **Almost no plan survives for everyone at +2 minutes, together or apart.** 94% of changes rest on estimated, assumed or straight-line times, and earliest-arrival routing takes the first feasible connection.
* **Joins.** Planned joins are too rare in this benchmark (2 winning plans) to measure.
* **What follows.**
  * A fragile flag cannot separate options when nearly everything is fragile.
  * Spare time per change, shown to each person, is the more useful signal.
  * Measured interchange times remain the biggest uncertainty (Engineering 3).

## 8. Validation

* **Tests.** 136 tests (from 101 at the end of Engineering 3), all passing except the documented founder Example A expected failure, offline in about 15 s.
* **Speed-up equivalence** (`tests/test_collective_scale.py`). Each of these is checked against its slower reference on seeded random timetables:
  * the frontier filter and its dominance relation's order properties;
  * restricted scans (ties, fewest rides, masked fare classes, suffixes, the single bounds scan);
  * projected visited sets against unrestricted ones (three travellers);
  * the combination DP against a verbatim copy of the old one, beam truncation included.

  Split-tree tests against brute force (`tests/test_exact_and_split_tree.py`) gained exactness checks for reachable-restricted profiles and `latest_ready`.
* **Frontier comparisons on the registered groups.** For every split-tree change, outcome frontiers were identical on all groups both versions finish (§4.2).
* **Mutation check.** 51 of 51 rules caught when disabled, each by the test written for it. That includes the 21 Engineering 4 rules (M31–M51): admissible access in scan and split tree, chained changes, replayed fragility, calendar quarantine, zone and survey refusals, decision-grade fares, robust dominance, content ties, the frontier filter, reachable profiles, `latest_ready`, stop pruning, the budget, viable-only scans, the single bounds scan, the three kinds of continuation in the visited-set projection, and robust siblings. M20 and M30 were retargeted to the rewritten DP and bound code.
* **Replay.** All 73 category winners in the optimised runs replay with their requirements and deadlines, as do all 42 in the baseline.
* **The review's reproduction checks:** 10 of 11 pass; the eleventh stops at a precondition the planner now correctly avoids (§1).

**Verified, measured, or assumed:**

| Claim | Status |
|---|---|
| R1–R5 fixed | **Verified** by regression tests that fail on 9ef01b3, and by mutations M31–M38 |
| Exact speed-ups return the same frontier | **Verified** by randomised tests against references and frontier comparisons on all split-tree groups |
| 30 / 30 groups within 120 s, median 2.9 s | **Measured** on one machine, idle, back to back with the baseline; ±10% run to run |
| Run-anchored menus give better plans | **Measured, mixed**: better in G18, G22, G23 (trade-off), G28; worse in G21 |
| Robustness of recommendations | **Measured** as fixed-ride scenarios (Experiment 15), not probabilities |
| Interchange and walking times | Mostly estimated (unchanged from Engineering 3) |

## 9. Limitations

* **Bounded searches remain bounded.**
  * Menus hold at most 24 diverse journeys plus ties and robust siblings, from up to 18 anchored runs.
  * The large-group combination is a beam-limited DP with one plan per proxy objective.
  * G21 shows a better plan can sit outside what they see.
  * Coverage says so in every result.
* **The split tree is exact only for its stated shape and objectives.** That shape is one origin, joint riding, then splits. Its objectives are arrivals and accompanied time. Fares, changes and walking are not objectives. Its no-doubling-back rule is conservative, and solo suffixes are the first earliest path, so they do not prefer spare time.
* **Robust alternatives are partial.** Siblings improve only the first change after a shared ride, in menus.
* **Escort and strict requirements.** G27's `no_plan_found` is a statement about the searched candidates, not a proof. Converging origins with staggered boarding (roadmap 4.3) are not built.
* **The independent event oracle the roadmap and review asked for (4.1, review C.1) is not built.** Speed-ups are checked against the code they replace and against `routing/oracle.py`, but that oracle shares representations with the solvers.
* **Python, one process, one request at a time.**
  * Each process holds a 1.3–1.6 GB graph.
  * Concurrency, cold start and snapshot refresh were not measured.
  * The slowest groups (G24 at 64 s, G27 at 67 s) are far from interactive.
* **One snapshot, one evening.** As in Engineering 3: interchange and walking times are mostly estimated, mixed fares unknown, and no live data.

## 10. Production readiness

**Ready for:** offline group studies and Engineering 5 prototypes on this snapshot, with a budget per request and honest incomplete results. Every recommendation is replayed, comparisons are fair, and the planner says what it searched.

**Not ready for:** a public service. Missing:
* interactive latency for large and strict groups (64–67 s worst case; 15–31 s for most large groups);
* memory per process (about 1.5 GB) without shared snapshots;
* any concurrency, load or soak measurement;
* measured interchange times behind the fragility and spare-time claims;
* live data and repair (Engineering 6);
* operational concerns: refresh, rollback, monitoring and source rights.

No SLA was set; none is approved (roadmap). The recommended first production step is a long-lived planning service that loads a snapshot once and freezes it out of the garbage collector, then measured concurrency on shared memory.

## 11. Recommendations for the next stages

1. **Hybrid menus for large groups.** Add one guided label search per traveller to the run-anchored menus where time allows, or anchor pairs of consecutive shared runs. Evaluate on G21–G24 and new large-group scenarios before adopting. G21's loss is the test case.
2. **Build the independent event oracle (4.1, review C.1).** Time-expanded, written from calls and rules alone, for 2–4 travellers with multiple split levels, forbidden revisits and escorts. Then compare both directions of each declared exact frontier.
3. **Converging origins (4.3).** The benchmark has almost no joins, so join robustness is unmeasured. Add scenarios with staggered boarding onto a shared run.
4. **Show spare time, not a fragile flag.** Every option is fragile on today's evidence. Show each person's spare minutes at the changes that matter, and keep robust siblings in candidate generation. Revisit once interchange times are measured.
5. **Performance next.**
   * Share forward scans between travellers with a common origin.
   * Reduce the large-group DP's beam work.
   * Remove split-tree overhead on escort groups (G27).
   * Only then consider compiled kernels, against these records.
6. **Keep Experiment 14 as the gate.** Rerun its five configurations before and after any search change, and add concurrency and cold-start runs before any service claim.

Powered by TfL Open Data. Contains OS data © Crown copyright and database rights. Map data © OpenStreetMap contributors, ODbL. Contains public sector information licensed under the Open Government Licence v3.0.
