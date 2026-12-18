# Engineering 1 · Routing foundation

18 December 2026 · branch `engineering/routing-foundation` (from `research/collective-routing` at 5ede026) · [Validation results](../../experiments/04_london_collective_validation/README.md) · [Engine trial](../../experiments/03_engine_reuse_and_london_validation/README.md)

## Summary

{{SUMMARY}}

## 1. Starting point and what had to change

This assignment began from an uncommitted prototype left by an earlier session: about 4,000 lines under `src/` and `tests/`, plus Experiment 03. Its structure was sound and most of it is kept: the event model, the TransXChange/GTFS/NaPTAN readers, whole-journey fares and the menu solver. Reviewing it against the data and the research found defects that changed results. Each one below was checked against the raw files, not inferred.

| Found | Evidence | Change |
|---|---|---|
| Northern, Piccadilly, Waterloo & City lines and trams missing | Line filter used `NOR`; the archive token is `NTN`. Piccadilly, W&C and tram were never listed | Default is every line in the archive. Only out-of-scope river services and the cable car are excluded, by mode and token |
| Circle, H&C, District and Piccadilly loaded twice | A year-long base file and a date-specific variant are both active on 18 Dec; e.g. 96 of 98 evening Circle trips are identical in both | One version per line family: the narrowest operating period wins, and the decision is logged with an overlap count. 8 bus families had the same pattern with timings shifted by a few minutes (revised timetables) |
| Seven hand-picked bus routes | List contained the routes the reference scenario needed | All 39,472 evening bus trips |
| Hand-entered interchange times labelled `verified`, overriding published ones | Clapham Junction 300 s, London Bridge 240 s, Surrey Quays 120 s outranked National Rail minimum connection times of 600 / 600 / 300 s in `gb.zip` | Explicit precedence: published beats assumed beats estimated. Hand values relabelled `assumed` with their source, conflicting ones removed |
| Underground/DLR/tram platforms without coordinates | 634 boardable stops (e.g. Clapham Common, Deptford Bridge DLR) had no position: NaPTAN was fetched for area 490 (buses) but metro platforms are area 940 | Area 940 added to `data/sources.txt` and the build. 1 stop without coordinates remains |
| Fare zones missing at interchange stations | TfL keys them `HUBxxx`; platforms absent from its list never reached the record | Station-level codes mapped to the hub record. 346 of 1,701 rail-like stops still lack a zone, 271 of them National Rail-only; fares touching them are reported unknown |
| "Balanced" claimed consistent with founder examples A–D | It chooses against the founder in Examples A and C (test added) | Replaced by a simpler, stated rule that matches the authoritative Examples B and C. Example A is kept as an expected test failure |
| Baselines from the heuristic search | That search's label caps and slack rules can miss the earliest arrival | Baselines, deadlines and pruning sets now come from exact connection scans |
| Experiment 03 over-read | OTP `passThrough` cannot apply when the shared train terminates at the hub; its 1.7 s was a cold first query | Experiment written up with these caveats |
| "Already capped" priced at £0 | Contradicts [research/05](../research/05-fares.md): a generic toggle cannot give a marginal charge | Reported as unknown |

## 2. What was built

```text
data/sources.txt ─ acquire ─► data/raw/ (gitignored)
                                  │
         ingestion/{txc,gtfs,naptan,london}.py ── supersession, provenance, manifests
                                  │
         ingestion/snapshot.py ─► data/processed/london-base-<date>-<hash>.pkl (cached base graph)
                                  │  + TransferPolicy (walk speed, station access, radii) re-wired on load
                                  ▼
         routing/exact.py ── forward earliest arrival, backward arrival profiles, viable connections
            │                      │
            ▼                      ▼
   routing/split_tree.py    routing/individual.py (menu search, heuristic)
   exact, one origin          other origin/destination shapes, strict companions
            └──────────┬───────────┘
                       ▼
         routing/collective.py ── merge, Pareto filter ─► recommendations.py (categories)
                       │                                    fares.py (whole-journey PAYG)
                       ▼
         validation.py (physical audit, lost-alternative measure) · cli.py
```

The interfaces follow the [research roadmap](../research/11-roadmap.md):

* *Import and reconcile.* The snapshot records an input hash per file, the service date, the window and every supersession decision.
* *Find journeys.* `traveller_bounds` returns the exact earliest arrival, the detour deadline, an exact arrival profile and the set of connections that can be part of a journey meeting the deadline.
* *Coordinate.* Each candidate plan carries the dated trips each person rides and the solver that found it (`source`).
* *Price and explain.* Each plan reports per-person fare evidence, pink-reader prompts and the certainty of every transfer.

### 2.1 Data foundation

| Item | Value (18 Dec 2026, 17:00–24:00 window) |
|---|---|
| Inputs | TfL TransXChange archive (14 Dec), GB Transit GTFS (17 Dec release), NaPTAN areas 490 / 940 / 7 adjacent areas, TfL station data |
| Graph | 21,909 stops · 47,327 trips (39,472 bus, 3,610 Underground, 2,443 National Rail, 658 Overground, 611 DLR, 286 Elizabeth line, 247 tram) · 1,706,675 connections |
| Transfers | {{TRANSFER_COUNTS}} |
| Build | 68 s parse with 11 worker processes, cached; 5 s to load; 11 s to index |

**Walking is the weakest part.** Without an OSM path network, a walk between different stations or stops is estimated as straight-line distance × 1.3 / 1.25 m/s, plus 180 s for each end that is a rail or Underground platform. Limits are 400 m street to street, 500 m platform to street and 800 m between stations. Every such edge is labelled `uncertain`, and plans containing one are flagged.

**Destinations are station-centred points.** A traveller "going to Deptford" can finish at Deptford station's platforms (no walk) or at any stop within 800 m, using the same walking estimate. This lets bus and DLR alternatives compete fairly. It uses public station coordinates only.

### 2.2 Exact searches (`routing/exact.py`)

All searches run over a compact integer view of the connection table.

* `forward_earliest` is an earliest-arrival Connection Scan. It starts from any mix of "ready at a stop", "just alighted" and "seated aboard a trip" states, and reconstructs the journey.
* `build_arrival_profile` is the backward profile scan. For one traveller and one deadline it gives the exact earliest arrival from any stop at any time, after alighting anywhere, or while seated on any trip at any call.
* `traveller_bounds` computes viable connections: those a traveller can reach *and* finish from by the deadline. A journey meeting the deadline cannot use anything else, so restricting a search to them is lossless.

The tests compare the forward scan against brute-force enumeration on 40 seeded random timetables. They also compare the profile against forward scans from every stop/time and every aboard state. On full London one traveller's bounds take about 0.8–1.3 s in CPython.

### 2.3 Exact split-tree solver (`routing/split_tree.py`)

**Shape.** Everyone is ready at one origin at one time.
* The group may set off as one block or as several subgroups.
* A subgroup rides identical dated trips, may walk together between them, and then partitions again. Each part of two or more repeats this.
* Each person alone finishes on their exact earliest suffix.
* A joint part may not revisit a station, so there are no loops that only add shared minutes.
* Stay-seated continuations are part of the state, so a person who stays aboard while a companion leaves keeps one leg and one fare.

**Objective and exactness.** It returns every plan that is non-dominated on two things: each person's arrival time (within their own detour deadline) and accompanied passenger-minutes of riding.
* A joint label is discarded only when another is ready no later, with at least as much shared time, no more boardings and a subset of visited stations.
* A group is cut short only when some member's exact profile shows they can no longer make their deadline.
* With `forbid_backtracking=False` the search is exact for this shape. `test_pair_frontier_equals_exhaustive_tree_frontier` enumerates every pair of complete journeys on 40 seeded timetables and checks that the solver reaches every brute-force Pareto point. During development it found one error *in the test's own loop definition*, and none in the solver.

**No doubling back, at a small cost in exactness.** The founder asked to avoid doubling back unless it saves time. A solo suffix can break that across a split. In S7 the exact search had a traveller ride the Jubilee *past* London Bridge with a companion and come back, for 3 extra shared minutes at no time cost. Filtering such plans afterwards was tried and failed: the honest alternative (leaving at London Bridge) had already been pruned as dominated, so a worse plan was recommended. That is the same failure the research found in individual engines.

The shipped configuration therefore bans that traveller from splitting at that point and re-solves. Memoised sub-results that don't use a banned split are kept. This repeats until no reported plan doubles back, unless the traveller's own earliest route does. It is conservative: a banned split point might also have had a valid non-backtracking suffix. On the 40 random timetables the rule still reached 79 of 85 non-backtracking brute-force Pareto points (93%), and every reported point is achievable (`test_no_doubling_back_rule_reports_only_achievable_plans`). The proper fix is a suffix search that excludes already-visited stations, scheduled for the next assignment.

A second correction came from the same scenario. The first version required the *whole* group to ride together before any split, so "A and B share the Victoria line while C and D take the Jubilee" was unreachable. Pairs never exposed this. Origin partitions now fix it, with a dedicated 3-traveller test.

**Not covered:** different origins, staggered joining, crossing companions and repeated re-joins. Those stay with the menu solver until an exact method is built (next assignment).

### 2.4 Planner and recommendations

`plan_collective_journey` computes exact bounds for each traveller and runs the split-tree solver when the shape allows (k ≤ 4). It also runs the inherited menu solver when the shape needs it, when strict companion constraints are present, or when validation asks for both (`menu_search="always"`). The union is Pareto-filtered over arrivals, durations, fares, changes, shared time and transfer certainty.

Categories are selected from plans with at least one pair riding together for 5 continuous minutes:

* **Fastest:** earliest last arrival.
* **Maximum Time Together:** most accompanied minutes within everyone's allowance.
* **Cheapest:** lowest total fare among plans where every fare is known.
* **Balanced:** a placeholder rule, stated in full in `recommendations.py`:

```text
score = accompanied passenger-minutes
        − Σ_i [2 × min(delay_i, 5) + 6 × max(0, delay_i − 5)]   (minutes)
        − 15 × Σ_i (fare_i − baseline fare_i)                      (pounds)
```

It agrees with the founder in Example B (40 shared minutes at +5 each preferred) and Example C (90p cheaper for +5 minutes preferred). It disagrees with Example A, which was elicited before "additional time" was clarified: it prefers 35 shared minutes with one person +3 over 25 shared minutes with no delay. It is not calibrated, and the full frontier is always kept.

## 3. Validation results (Experiment 04)

{{VALIDATION}}

## 4. Engine reuse decision

{{ENGINE}}

## 5. What is verified, what is assumed

{{REGISTER}}

## 6. Recommended changes to the roadmap

{{ROADMAP_CHANGES}}

## 7. Recommended next assignment

{{NEXT}}

## 8. Decisions for the founder

{{DECISIONS}}

Powered by TfL Open Data. Contains OS data © Crown copyright and database rights 2016 and Geomni UK Map data © and database rights [2019]. Contains public sector information licensed under the Open Government Licence v3.0.
