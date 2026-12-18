# Engineering 1 · Routing foundation

> Historical report. The [independent review](02-independent-review.md) qualifies the audit, timing, fare and search claims. The [current roadmap](../../ROADMAP.md) supersedes the original next steps.

18 December 2026 · branch `engineering/routing-foundation` (from `research/collective-routing` at 5ede026) · [Validation results](../../experiments/04_london_collective_validation/README.md) · [Engine trial](../../experiments/03_engine_reuse_and_london_validation/README.md)

## Summary

**What exists.** A dated full-London timetable (every Underground, DLR, tram and bus line plus rail; 1.7 M evening connections) built reproducibly from official sources. Exact earliest-arrival searches with exact per-traveller profiles. An exact split-tree solver for groups leaving one place together, with joint splits at any point and subgroups. A merged planner with provisional recommendations. A validation harness that compares results with TfL's planner, compares the two solvers and audits every plan against the timetable.

**What the evidence says.**
* 15 of 19 individual baselines match TfL's journey planner to the minute. The rest differ only where Unison estimates an interchange or walk.
* The inherited heuristic solver missed 178 of 195 non-dominated collective plans that the exact solver found, including the reference case's recommended plan. The exact solver missed 1 of the heuristic's: one low-value plan lost to its conservative no-doubling-back rule.
* No physical violation in 195 audited plans.
* On the founder's route the answer is "ride together to London Bridge": 21 minutes together, +2 for one person, cheaper overall. The habitual Canada Water split is worse, and Surrey Quays is not viable on the evidence available.

**What decides answers now is transfer data, not search.** One unmeasured minute at Canada Water flips the reference recommendation, and every TfL disagreement traces to an estimated interchange.

**Decisions taken.**
* Keep a custom event-level search instead of adopting MOTIS or OpenTripPlanner as the core.
* Use exact search wherever the request shape allows, and the heuristic only for shapes it doesn't cover yet.
* Label every transfer's provenance.
* Treat the Balanced weighting as a placeholder until there is preference evidence.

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
| Transfers | 269,979 directed edges: 21,482 same-stop, 4,404 same-station, 1,230 same-hub interchange, 239,286 straight-line street walks and 3,577 from the rail feed (station minimum connection times plus fixed links; 1,832 fixed links raised to the platform-walk estimate) |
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

### Baselines vs TfL's planner

15 of 19 traveller baselines arrive at exactly the same minute as TfL's earliest journey. 3 are earlier and 1 is later:

| Traveller | Unison | TfL | Unison − TfL (min) |
|---|---|---|---|
| S1 A | 20:15 | 20:17 | -2 |
| S2 A | 23:15 | 23:27 | -12 |
| S3 C | 20:04 | 19:58 | +6 |
| S7 C | 20:31 | 20:41 | -10 |

Every difference sits on an interchange or walk that Unison estimates and TfL models differently:

* **S1 A and S7 C (ours earlier).** The default 180 s same-station change at Notting Hill Gate / Green Park and an estimated Victoria Underground→mainline walk. TfL presumably allows longer.
* **S2 A (ours earlier by 12).** Same Victoria interchange. TfL's own timetable may also lack the 23:03 (planned works are not in our weekly standard schedule).
* **S3 C (ours later by 6).** TfL catches bus 196 at Brixton five minutes after the Victoria line arrives; our 180 s station exit plus street walk misses it. With 120 s station access our baseline becomes 19:59.

This is the expected signature of estimated transfers, and it is why measured interchange data is the next priority.

Fares agree wherever both planners chose the same journey: 11 of 11 comparable baselines match TfL's quote. The S8 fares are reported unknown (National Rail-only stations without zone data), while TfL quotes £3.70. Other differences come from different routes tied on arrival time.

### Menu search vs exact split-tree search

A *miss* is a non-dominated plan (arrival per person, accompanied minutes) from one solver that the other solver does not match or beat.

| Scenario | Travellers | Exact non-dominated plans | Missed by menu | Missed by exact | Planner s | Menu-only s | Exact-only s |
|---|---|---|---|---|---|---|---|
| S1 | 2 | 6 | 5 | 0 | 7.8 | 10.2 | 2.8 |
| S2 | 2 | 21 | 19 | 0 | 7.5 | 28.7 | 4.5 |
| S3 | 3 | 49 | 47 | 1 | 49.8 | 57.7 | 46.8 |
| S4 | 2 | 8 | 4 | 0 | 2.4 | 7.9 | 2.3 |
| S5 | 2 | 2 | 0 | 0 | 1.9 | 6.5 | 5.0 |
| S6 | 2 | 8 | 4 | 0 | 0.6 | 2.1 | 0.6 |
| S7 | 4 | 98 | 98 | 0 | 19.4 | 44.7 | 22.1 |
| S8 | 2 | 3 | 1 | 0 | 4.1 | 2.0 | 0.9 |

The menu search missed 178 of 195 exact plans. The exact search missed 1 of the menu's: in S3, one plan with B +16 minutes and 3 more shared minutes than the exact search's best at those arrivals. That plan is lost to the conservative no-doubling-back ban (section 2.3). In S1 the menu search misses the plan Balanced recommends. The product planner therefore uses the exact search wherever the shape allows (`menu_search="auto"`).

### Physical audit

195 frontier plans and every exact plan were re-checked against the timetable: no violations. No reconstruction mismatch between profile arrivals and rebuilt journeys occurred.

### What the recommendations say

| Scenario | Balanced | Fastest | Cheapest | Max Time Together |
|---|---|---|---|---|
| S1 | 42 min shared; A +2, B +0 | 24 min shared; A +0, B +0 | 42 min shared; A +2, B +0 | 63 min shared; A +16, B +17 |
| S2 | 34 min shared; A +0, B +0 | 34 min shared; A +0, B +0 | 68 min shared; A +16, B +7 | 88 min shared; A +16, B +17 |
| S3 | 46 min shared; A +0, B +0, C +2 | 29 min shared; A +0, B +0, C +0 | 46 min shared; A +0, B +0, C +2 | 79 min shared; A +18, B +18, C +17 |
| S4 | 64 min shared; A +3, B +3 | 51 min shared; A +0, B +0 | 64 min shared; A +3, B +3 | 74 min shared; A +17, B +10 |
| S5 | — | — | — | — |
| S6 | 14 min shared; A +0, B +0 | 14 min shared; A +0, B +0 | 14 min shared; A +0, B +0 | 31 min shared; A +18, B +18 |
| S7 | 38 min shared; A +0, B +0, C +0, D +0 | 38 min shared; A +0, B +0, C +0, D +0 | 46 min shared; A +0, B +0, C +0, D +9 | 94 min shared; A +18, B +12, C +16, D +17 |
| S8 | 20 min shared; A +0, B +0 | 20 min shared; A +0, B +0 | — | 26 min shared; A +14, B +14 |

* **S1, White City → Peckham Rye + Deptford.** Balanced: Central and Jubilee together; B leaves at London Bridge for Southeastern (+0); A stays seated to Canada Water for the Windrush (+2). That is 21 minutes together each and £8.20 combined against £10.20 on individual fastest routes. The habitual Canada Water split costs B 13 minutes (B's best onward route doubles back to London Bridge). Staying on to Surrey Quays is not on the frontier at all: the bus there is missed unless the platform-to-stop walk is near-instant. This confirms the research's withdrawal of Phase 0's "Surrey Quays dominates".
* **S3, King's Cross → Brixton, Clapham Common, Herne Hill.** Balanced is the two-stage split Phase 0 described: B leaves at Stockwell; A and C stay to Brixton, where C continues. On a common clock the claimed "6 minutes earlier" for Herne Hill is +0–2 minutes, as the research audit found.
* **S4, Clapham Junction → Brockley + Forest Hill.** Balanced is the research case exactly: one Windrush train to Surrey Quays, change (published 5 min), the 19:01 onward. +3 minutes each, £2.30 each with a pink-reader prompt, against £5.90 / £6.60 on the earliest routes we found.
* **S5, opposite directions.** "No worthwhile shared route" with fastest separate journeys, as GRP-12 requires.
* **S6, same destination.** Both on the same train.
* **S7, four travellers from Oxford Circus.** A, B on one Victoria line train (B leaves at Stockwell); C, D on one Jubilee train (D leaves at London Bridge); everyone +0.
* **S8, National Rail only.** Fares honestly unknown.

**Maximum Time Together is literal and often unattractive.** It is the most shared riding within each person's 18-minute allowance, e.g. +16 min each in S1 for 31 shared minutes each, partly on a bus. Whether it should exist in this form is a founder decision.

### Sensitivity (Balanced: accompanied minutes; delay per traveller)

| Scenario | Default | Station access 120 s | Station access 300 s | Same-station change 240 s | Canada Water 240 s |
|---|---|---|---|---|---|
| S1 | 42; A+2 B+0 | 42; A+2 B+0 | 42; A+0 B+0 | 42; A+2 B+0 | 24; A+0 B+0 |
| S4 | 64; A+3 B+3 | 64; A+3 B+3 | 64; A+3 B+3 | 64; A+3 B+3 | 64; A+3 B+3 |
| S6 | 14; A+0 B+0 | 14; A+0 B+0 | 14; A+0 B+0 | 14; A+0 B+0 | 14; A+0 B+0 |
| S8 | 20; A+0 B+0 | 20; A+0 B+0 | 20; A+0 B+0 | 20; A+0 B+0 | 20; A+0 B+0 |

S1's Balanced plan survives station-access times from 120 to 300 s and a slower same-station default. It **flips** when the unmeasured Canada Water interchange moves from 180 to 240 s: the 20:05 Windrush connection is lost. S4, S6 and S8 are stable everywhere. S2 (late evening), S3, S5 and S7 were not rerun: under some variants the no-doubling-back re-solve exceeded 40 minutes (see the performance item in section 6).


## 4. Engine reuse decision

Evidence: [Experiment 03](../../experiments/03_engine_reuse_and_london_validation/README.md) plus timings here.

* All three individual engines (scalar RAPTOR, MOTIS 2.11.4, OpenTripPlanner 2.7.0) drop an individually dominated shared trunk. That is correct for one person, fatal for a group.
* MOTIS's stop-level `via` is not a run constraint. OTP's forcing ability remains untested: the previous trial's `passThrough` check could not apply.
* The exact searches here take 0.6–19 s per group query on full London in pure Python. The slow part is identified (joint label dominance for 3–4 travellers), and none of it needs an external engine.

**Decision.** Keep the custom event-level search as the core. Use MOTIS (MIT, fast GTFS import) as an independent comparator for individual journeys on the exported snapshot. Reconsider embedding a native engine only if profiling after the next optimisation pass shows Python cannot meet a measured latency target.

## 5. What is verified, what is assumed

| Claim | Status | Evidence |
|---|---|---|
| Timetable trips, calls and pick-up/set-down rights match the source files | Verified | Audit re-reads every leg; ingestion tests |
| No duplicated Tube timetables on 18 Dec | Verified for the 4 Tube families (96–100 % identical trips) | Supersession log with overlap counts |
| Bus supersession picks the right version | Assumed (narrowest period wins); 8 families, revised timetables shifted by minutes; route 119 ambiguous in the source | Conflict log |
| National Rail station minimum connection times | Published by the rail industry (via GB Transit), not measured | `gb.zip` transfers |
| Underground↔rail interchange times (14 values) | Assumed; Canada Water 180 s matches what TfL's planner accepted, not a measurement | `ASSUMED_INTERCHANGE_SECONDS` |
| Street walks | Estimated (straight line × 1.3 at 1.25 m/s + 180 s per platform end) | `TransferPolicy` |
| Earliest arrivals are exact for the graph | Verified on 40 random timetables vs brute force; matches TfL for 15 of 19 London baselines | Tests, Experiment 04 |
| Split-tree search exact for its shape | Verified for pairs vs brute force; k = 3–4 covered by construction and targeted tests only | Tests |
| No-doubling-back rule | Conservative: 93 % of brute-force points kept on random timetables | Test |
| Fares | Four tariff cells and the £1.85 Hopper verified against TfL quotes; the rest unverified, so marked `rule_estimated` | `fares.py` header |
| Balanced recommendation | Placeholder: consistent with founder Examples B and C, not A; no user evidence | Tests |
| Anything about live operation | Not tested: weekly standard schedule, no live data | — |

## 6. Recommended changes to the roadmap

* **Insert "transfer truth" before collective quality** (between research assignments 2 and 3). Search is no longer the bottleneck: assumed interchanges and straight-line walks decide recommendations. Use an OSM footpath graph, TfL station data, and measured or published interchange times for knife-edge stations.
* **Make the exact search the reference for every new shape**, as the split tree is now. Next shapes: different origins joining one train (k→1), then crossing companions. The menu heuristic stays as a fallback until each shape has an exact method, then retires.
* **Fix the joint-label explosion before any language migration.** The 3–4 traveller cost is dominance over visited-station sets (176 M checks in S3). A better label design is likely worth more than Rust.
* **Drop the Phase 0 targets** (k ≤ 6, < 100 ms, a £15–30 server) from planning. They were never measured. Replace them with measured percentiles on the benchmark once it exists.
* **Treat fares as their own workstream** with FareTo reconciliation. Most of the zone table is unverified and saving money is a headline benefit.

## 7. Recommended next assignment

**Engineering 2: transfer truth and the k→1 join.** Deliverables:

1. **Walking.** An OSM-based footpath graph for platform-to-street and street-to-street walks. Replace straight-line estimates; keep provenance and certainty.
2. **Interchanges.** For the stations Experiment 04 shows to be decisive (Canada Water, London Bridge, Victoria, Notting Hill Gate, Green Park, Brixton, Surrey Quays), source published or measured times: TfL station data, a data request, or a short field measurement with a stopwatch. Rerun the S1–S8 sensitivity. Gate: every Balanced plan either survives ±60 s on each assumed interchange it uses, or is shown as uncertain.
3. **Independent engine check.** Export the snapshot to GTFS, run MOTIS, and compare 100+ sampled individual journeys with `routing.exact`. Gate: zero unexplained mismatches.
4. **Exact k→1 join** (friends at different places converging on one train and destination) with a brute-force test like the split tree's, plus the backtrack-free suffix search that removes the conservative ban.
5. **Performance pass** on joint labels for 3–4 travellers. Target: every S-scenario under 10 s, sensitivity for all group sizes.

Out of scope: UI, accounts, live data, a full tariff engine, language migration.

## 8. Decisions for the founder

1. **Balanced.** Is "small delays are cheap, delays beyond about 5 minutes are expensive, 90p is worth about 5 minutes" the right starting point? Example A (pre-clarification) disagrees. A short structured preference exercise with a few real groups would replace guesswork.
2. **Maximum Time Together.** Keep it literal (the most shared riding within each person's allowance, which can mean +16 minutes each), or cap it at a "reasonable" delay? If capped, what cap?
3. **The allowance itself.** The search uses 18 minutes per person as an exploration bound. What should the user-facing default be, and should it differ per person?
4. **What counts as "sharing".** Currently at least one pair riding together for 5 continuous minutes. Should shared walking count, and is 5 minutes right?
5. **Destinations.** The prototype uses station-centred areas (stops within 800 m). Is that the right privacy and precision model for homes?
6. **Interchange data.** Spend effort on measurement (fieldwork or a TfL data request), or accept published plus OSM estimates with visible uncertainty?

Powered by TfL Open Data. Contains OS data © Crown copyright and database rights 2016 and Geomni UK Map data © and database rights [2019]. Contains public sector information licensed under the Open Government Licence v3.0.
