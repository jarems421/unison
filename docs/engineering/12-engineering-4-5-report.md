# Engineering 4.5 · Collective refinement

20 December 2026 · branch `engineering/collective-refinement` (from `review/engineering-4-5` at 95b7ec9 = main `a54a64e` plus the review) · [Independent review](08-independent-review-engineering-4.md) · [Plan](09-engineering-4-5-plan.md) · [Validation protocol](10-engineering-4-5-validation.md) · [Evidence (Experiment 17)](../../experiments/17_engineering_4_5/README.md) · [Roadmap](../../ROADMAP.md)

## Summary

⟨tbd: filled after the final validation run⟩

## 1. Scope, baselines and how evidence was kept

Work started from verified main `a54a64e` plus Astra's review (`95b7ec9`). `3aab9ee` remains the corrected historical control and `a54a64e` the Engineering 4 control. Both were run again on this machine with the current runner, so every comparison below is paired under `ledger.pair`: same graph, policy, registry, runner, interpreter, OS, CPU, memory and settings, with only the code and the native setting varied on purpose. No registry request changed and no feed was acquired.

**Evidence ledger (P0).** Experiment 17 keeps one immutable line per attempt. Each line holds the source revision, a hash of any uncommitted change, a content hash of the planner, the runner hash and the machine, graph, policy, registry and settings. The ledger refuses duplicate attempts and refuses writes outside its folder, and attempts that differ in a controlled field cannot be paired. Each record keeps coverage, comparators, every category and alternative as dated actions and as outcomes, replay results, all planner counters and memory before and after.

`legacy.py` recounts Experiment 14 from its saved rows alone. It reproduces 22/30 → 30/30 completion, the eight changed groups (G09, G18, G19, G20, G21, G22, G28, G30), 42 → 73 category entries and the 9.769 median paired CPU ratio. Tracing overhead could not be separated from run-to-run noise on G02 and G22 (two interleaved warm pairs each).

**Registered pools (P0).** Synthetic training, regression and blind pools were registered by seed and hash before any heuristic was chosen. There are three families: `tiny`, `dense` (sizes 2–12) and `reach`. `reach` was added before any heuristic choice because 151 of 200 `tiny` training scenarios had an unreachable person.

A London blind pool of 16 new public-station groups was also registered: all four endpoint patterns, sizes 2–12, staggered readiness, three onboard joins and five lock or delivery requests. It was evaluated once, at the end (§9).

## 2. Independent oracle (P1)

`tests/oracle_events.py` is a standard-library raw-event reference that never imports the planner. Paths are action words:

- `start`/`onboard`, then at most one initial change;
- `board`, `ride`, `link` and `alight`, with pick-up and set-down rights applied;
- `walk`/`egress` at the end;
- `deliver` for an escort's walk to a door and back.

Each movement can be used at most once, so zero-time cycles terminate and earn nothing. The oracle keeps three sets apart:

- **physical**: the product of complete paths;
- **admissible**: the history policy plus the explicit contracts;
- **objective**: vectors with witness sets, and per-pair continuity.

It counts every elimination by reason, and an aborted enumeration is unscored.

`tests/scenario_adapter.py` builds planner inputs from the same raw facts. It decodes every returned journey into an action word and checks membership by actions. It also checks every coordination instruction against each named person's own actions, and recall. `shrink()` reduces a mismatch to a minimal scenario. On the unmodified code the oracle rediscovered F1 (a false unreachable verdict and a false proof), F2, F3, F4 and F10, and the bounded loss in the 24-service diversity fixture.

## 3. Findings and how each was closed

| Finding | What was wrong | Fix | Evidence |
|---|---|---|---|
| **F1** P0 | Zero-second connections at one clock were scanned in trip-ID order, so reachability depended on names (false unreachable, false proof). | `CompiledTimetableIndex.build` orders such blocks by dependency (same trip, named link, zero-minimum change); reverse scans read the dual order. A dependency cycle makes the index proof-ineligible. No negative verdict is issued past `graph.time_window_sec` or under a cycle. | Name permutations match the oracle (60 random cases × 3 renamings). Every oracle-usable movement is viable (200 training scenarios). London: 5,916 zero-second connections, 651 shared clocks, 0 moved, 0 cycles. |
| **F2** P0 | A through rider was told to alight with someone who finished; event identity ignored the vehicle and multiplicity. | Every movement records how each rider got on (board, aboard, through) and off (stay, through, alight), from journeys and independently from replay. New `couple` and `divide` events. Events are compared as a multiset including the vehicle (`event_key`). | Linked, through, division-without-set-down and staged-join fixtures. Corrupting vehicle, stop, time, roles or kind, duplicating or removing an event: all rejected. |
| **F3** P0 | A misspelled mode became ordinary sharing; "escort" checked only the last ride. | Requests are validated. Four explicit contracts: `shared_segment` (total or continuous), `final_ride` (the old relation, renamed), `station_handoff`, and `escort_to_destination` (finish together, or walk to the door and back and travel on, with an agreed extra allowance). Planner and replay check each contract independently. `routing/witness.py` builds escort journeys. Fares split at an escort's exit. | Oracle agreement on weak, handoff and delivery fixtures; malformed requests refused. |
| **F4** P1 | Continuity was the longest fixed-membership piece, so a third rider joining broke a continuous pair. | `pair_continuous_sec`: per pair, across joins and stay-aboard links; a change interrupts. | Third-joins, relay, link, interrupted and same-line-different-vehicle fixtures; oracle continuity agrees. |
| **F5** P1 | The accelerated Pareto filter was not a strict partial order. | A written product order; a known and an unknown price are incomparable; content never decides dominance; presentation-equivalent ties collapse afterwards; output ordered by content. | Exhaustive irreflexivity, asymmetry and transitivity on a small alphabet; incremental equals all-pairs under random orders; the review counterexample agrees in all six permutations. |
| **F6** P1 | Approximate prices changed menus, DP proxies and cheapest-each. | Decision-grade prices only, everywhere. An unknown price is imputed at the person's dearest known option; the DP reference follows the same rule. | Perturbing only approximations changes nothing (DP and whole planner). |
| **F7** P1 | Replay trusted several comparison fields. | `finalise_plan`: a separate final gate that needs a complete comparison held to immutable `ComparatorEvidence`, reprices every journey and requires a replayable fallback. | 14 single-field corruptions, a missing comparison, a substituted traveller, altered comparator membership and a valid but different comparator: all rejected. |
| **F8** P1 | Useful candidates were lost before ranking (G21). | See §4. | §4, §8. |
| **F9** P1 | Budgets were cooperative and sometimes unchecked; stops named the next stage. | Check before relabelling; injectable clock; cancellation; memory ceiling; polls in scans, comparison, lock assembly, DP, neighbourhood and final gate; a final check before returning. | An injected clock expiring in each of nine stages stops there and claims nothing. Measured overruns in §7. |
| **F10** P2 | Onboard states before the vehicle arrived; global split bans; DP winners collided by trip. | Onboard interval checked (live matches refused). Split bans apply only to histories that would double back (kept bits). Reconstruction first tries an onward leg avoiding the plan's own stations, and later legal legs become candidates. Identity is by full action. | Two-prefix fixture keeps the joint outcome; projection and memo on/off agree; future-mask recurrence checked. |

Two further defects found by the oracle sweeps were fixed. A zero-second movement leaving exactly at the ready moment was dropped from a rider's movements, which produced a wrong join instruction. And the start stop was not counted when a journey left it on foot and rode back through it.

## 4. Admission and recovery of useful candidates (P5)

All changes are general rules, measured on dev groups and then verified on G21. The old routes are evidence only and never seed the planner.

- **Admission before slots.** A journey that doubles back, for someone not exempt, never takes a menu, beam or lock slot. Exemption needs every known earliest tie to double back; previously one scan's choice decided it.
- **Exits.** `journeys_via_trip` offers the earliest tied exit too, and replaces an inadmissible latest tied exit by the next admissible one. That is G21's A at Canada Water.
- **Boardings.** It also offers boarding further along directly from an origin (GRP-07). `later_boarding_ties` boards the last vehicle at a later call by another feeder (G21's C by bus 244), using one scan without that vehicle.
- **Priced family.** Each person gets journeys through the same runs in the evidence-priced network: buses and trams, plus TfL rail between zoned stops. A fully priced shared plan, and Cheapest, therefore stay reachable. No zone is guessed.
- **Companion opportunity.** Anchor slots are reserved per companion. Chains of two runs start from being aboard the first. A second pass anchors on runs that other members' candidates actually ride (targeted shared prefixes).
- **Protected assignments.** DP lanes for "nobody delayed" and "every price decision-grade" run on restricted menus. A bounded single-substitution neighbourhood around every DP winner keeps practical trades the proxies do not price.
- **Locks (P6).** Fail-first backtracking with an admissible shared-time bound replaces the first-200,000-combinations product; running out is reported, never proven. Runs all members of a lock could ride are anchored for each of them.

⟨tbd: G21/G19/G22/G30 witness verdicts, frontier comparisons, costs⟩

## 5. Convergence, locks and larger parties (P6)

Different origins converge on dated movements. Menus are built per person from their own exact scans, and every candidate is a complete journey. The split tree is kept for its eligible case: a common origin, at most four people, no handoff or delivery requirement.

What was added:

- **Witnesses.** `routing/witness.py` builds an escort's journeys for each journey of the person they escort: getting off with them, walking them to the door and back, or finishing together.
- **Joining the shared vehicle.** Anchored journeys can board further along directly from an origin. Chains connect two runs, and peer runs let a person join the vehicles companions actually take.
- **Locks.** Locked components are assembled fail-first with an admissible bound on shared time.

Each case below is checked against the oracle: returned plans must be physical, keep every requirement and carry correct instructions, with outcomes matched where the product can be enumerated.

| Case | Result |
|---|---|
| All four endpoint shapes | ok, no mismatch, oracle front matched |
| Coordinated deviation: both members leave their own fastest train to share a slower one under a lock | ok, the single feasible outcome |
| Staged three-member join | ok; joins at Y (one boarder) and Z (one boarder) with the right people already aboard |
| Overlapping pairwise locks on different sections | ok; the same people as one three-way lock is impossible and is proven so (the oracle agrees) |
| Escort with delivery and a third traveller | ok |
| Lock assembly with the only satisfying pair beyond 250,000 combinations | found in under 2,000 steps; exhausting the step limit is reported, not proven |
| Registered `dense` pool, sizes 2–12 | Thin evidence. The generator, registered before tuning, leaves someone unreachable in 71 of 80 scenarios across the training, regression and blind pools. Of the other nine, the 7- and 8-person plans are valid person by person, but their joint products are too large to enumerate, so they are unscored. Large-party evidence therefore rests on London G21–G24, the London blind pool (replay and final gate) and the fixed fixtures above, not on oracle recall. |

Bounded search remains bounded. Recall on the `reach` training pool is 208/215 nondominated vectors after P5–P6, and 66/68 on `tiny`. A plan that requires arbitrary repeated splitting and rejoining is not searched for explicitly; it is found only when the menus happen to contain it.

## 6. Reliability and changing an active plan (P7)

**Margins.** Replay now records every boarding: first, change, stay-aboard or aboard. Each entry has the dated departure, the person's readiness, the end of their walk, the spare time and the evidence for the minimum. A first boarding's margin is labelled "own timing", because it depends on when the person sets off and is not a timetable fact. `reliability.margins` attributes a join to the boarding (person, step, trip and call) that makes it, so a trip calling twice at one stop cannot misattribute it.

**Stress tests.** `reliability.stress` replays a fixed plan with stated seconds added to every change, or separately to every first boarding. For each person who would miss a boarding it gives the recovery journey (the earliest onward journey from that point, exact on the timetable), its delay and whose company is lost. A margin equal to the shock survives. No probability is stated. The London results are in §9.

**Changing an active plan.** `replanning` defines an immutable `ActivePlan` (version, snapshot, requests, requirements, plan). A `StateDelta` records what happened: someone is late, aboard another vehicle, has withdrawn, has joined, changed destination or has an uncertain position. `propose_change` recomputes jointly from everyone's current state and reports each affected person with reasons: a different connection, arrival, fare or company, or a requirement that no longer applies. Every affected person who is still in the group must approve. `apply_proposal` changes nothing on a decline, a missing approval, a stale version or a different snapshot. An uncertain position asks for confirmation instead of guessing.

Tests cover a late member, a decline, a stale acceptance, a newly affected companion under a lock, an uncertain position, a withdrawal that drops a requirement (and says so), a changed destination and positions read from the plan. Recomputation is full; no partial reuse is enabled. A proposal therefore costs the same as planning from the current state, which is the reference P8 asks to compare any reuse against.

## 7. Performance, memory and concurrency (P8)

⟨tbd⟩

## 8. Native combination kernel (P9)

⟨tbd⟩

## 9. Validation against the protocol (P10)

⟨tbd⟩

## 10. Consumer integration readiness

**What a consumer calls.** `plan_collective_journey(index, travellers, constraints, budget_sec=… | budget=…, memory_mb=…)` returns a `CollectiveResult`. Its status is one of eight, each with a stated meaning (`models.CollectiveResult`). Only `constraint_conflict_proven` is a proof, and it is issued only inside the proof-eligible domain (§3, F1). `search_incomplete` claims nothing. A caller can stop a request with `Budget.cancel()` from another thread; the native kernel sees the same flag.

**What a consumer shows.** `unison.projection` gives three plain, JSON-serialisable views under schema `unison-result/1`:

* `organiser_view`: every category and traveller, coverage and limits, and the separate fallback.
* `traveller_view`: one person's own steps, in order:
  * leave by, walk to the stop, board, stay seated, get off, accompany to the door and return, arrive;
  * who is already aboard or joins, every change with its spare time and evidence;
  * the price status (`decision-grade`, `estimate` or `unknown`; a missing price stays missing, and a saving is withheld with the reason);
  * the coverage limits, whose approval a change needs, the requirements that bind the person, and their separate fallback.
* `fallback_view`: separate journeys only, labelled as not a group plan.

Companions appear only where the person meets them on a shared vehicle. Another person's origin, access walk and destination never appear (`tests/test_projection.py`). `experiments/17_engineering_4_5/schema_examples.py` writes all five required views (organiser, joiner, linked rider, escort, fallback) on synthetic fixtures to `results/schema_examples.json`. The joiner's plan, abridged:

```json
{"schema": "unison-result/1", "traveller": "1", "status": "ok", "service_date": "2026-12-18", "category": "Balanced",
 "plan": {"leave_by": "00:03", "arrive": "00:11", "extra_minutes": 0.0, "shared_minutes": 6.7, "companions": ["0"],
  "actions": [{"action": "walk_to_stop", "to": "Y", "walk_sec": 90, "leave_by": "00:03"},
              {"action": "board", "at": "Y", "vehicle": "t", "time": "00:05", "joining": ["0"]},
              {"action": "get_off", "at": "D", "vehicle": "t", "time": "00:11"}, {"action": "arrive", "time": "00:11"}],
  "price": {"status": "decision-grade", "pence": 220, "saving_pence": 0, "basis": "London Nov-2026 PAYG Tariff Rules (whole-path)"},
  "changes": [], "fragile_changes": []},
 "separate_journey": {"label": "travel separately (not the group plan)", "arrive": "00:11", "actions": ["…"]},
 "changes_need_approval_from": [], "requirements": [], "coverage_limits": ["…"]}
```

**Changing an active plan.** Use `replanning.propose_change` and `apply_proposal` (§6). Nothing changes without the approval of every affected person still in the group. A stale or declined proposal leaves the plan as it was, and an uncertain position asks for confirmation.

**Integration requirements** (outside the planner, required before a trial):

1. **Service date.** The snapshot is one dated service day, and every view carries `service_date`. The planner refuses clocks outside the snapshot window, but it has no calendar. The consumer must refuse a request for another date and must stop serving an expired snapshot. Snapshot expiry is not tested here.
2. **Runtime configuration.** ⟨tbd: gc.freeze evidence⟩ Build the native kernel, or plan for the Python-only tail in §7.
3. **Waiting.** Set a budget, show a pending state, and show `search_incomplete` honestly. Typical requests finish within seconds; the measured tail is in §7.
4. **Uncertainty labels.** Interchange times are mostly estimated, so changes carry their spare time and evidence. Maximum Time Together is the least robust category (§9). Mixed TfL and National Rail fares are often unknown.

⟨tbd: decision (limited trial or hold) after §9⟩

## 11. Remaining limitations and open issues

| ID | Open issue | Evidence | Consequence | Next |
|---|---|---|---|---|
| E45-01 | Bounded search misses some joint outcomes. | Oracle recall: reach 208/215 (training), 111/115 (regression), 129/137 (blind); tiny 66/68, 40/42, 19/19. The missed vectors share at a cost in delay. In 2 of the 4 blind scenarios with misses the planner reported no worthwhile shared route. The oracle has no "worthwhile" policy, so whether those options would have been shown is not established. | A useful option can be absent. No false statement was found: 0 mismatches in every class. | Measure which misses would pass the worthwhile policy before widening generation. |
| E45-02 | The synthetic `dense` family is weakly scored. | 71 of 80 dense scenarios have an unreachable person; joint products for 7–8 people are unscored (§5). | Large-party recall is not measured by the oracle. | Register a new dense generator version with reachable members (the frozen pools stay as they are). |
| E45-03 | Earlier Maximum Time Together witnesses are not all recovered. | ⟨tbd: witness verdicts §4⟩ | | |
| E45-04 | Without the kernel the large-group tail is slower than Engineering 4. | ⟨tbd: §7⟩ | | |
| E45-05 | Small requests are slower than Engineering 4. | ⟨tbd: §7⟩ | | |
| E45-06 | Full garbage collections pause every thread. | ⟨tbd: §7⟩ | | |
| E45-07 | G20 takes the Cartesian path. | Product 11,550, just under the 12,000 exact limit: 2.7 s → about 10 s, with identical Balanced and Fastest outcomes and a different Maximum Time Together. | A trade-off: exact combination over the larger menus costs time. | Revisit the exact limit with paired evidence, not to make G20 faster. |
| E45-08 | Escort requests skip the split tree. | The tree has no delivery contract. G27 falls from 65 s to under 3 s and stays `no_plan_found`. | Escort requests rely on bounded menus and witnesses only. | Add the delivery contract to the tree only if the oracle finds losses. |
| E45-09 | Repeated splitting and rejoining is not searched for explicitly. | §5. | Found only when the menus happen to contain it. | Engineering 5 evidence on whether groups want it. |
| E45-10 | Inputs are unchanged since Engineering 3 and 4. | Interchange times mostly estimated; no full OSM walking network; mixed TfL and National Rail fares often unknown. | Spare times and prices carry labels; Cheapest is often unavailable on mixed journeys. | Prerequisites listed in the roadmap. |
| E45-11 | No calendar check in the planner. | The snapshot is one service day; the planner checks only the clock window. | The consumer must check the date and expiry (§10). | Integration requirement. |
| E45-12 | Replanning recomputes in full and uses no live data. | §6. | A proposal costs a full plan. No live position or prediction is used. | Engineering 6. |
| E45-13 | The native kernel is built from source on one platform. | Built with rustc 1.100.1 and tested on Windows x64 only. Linux and macOS library names exist but are untested, and there are no wheels. | Elsewhere the Python reference runs, giving identical results with the slower tail. | Build and test on the deployment platform before relying on the kernel. |
| E45-14 | Recommendation weights stay provisional (OPEN-R02). | Unchanged. | Balanced remains a provisional trade-off. | Engineering 5 preference evidence. |

## 12. Evidence for the independent final review

**Reproduction manifest.** From the repository root, on `engineering/collective-refinement`:

```sh
python -m unison.ingestion.acquire && python -m unison.cli build   # pinned inputs (data/sources.txt); graph version in every ledger line
python native/build.py                                            # optional kernel; needs rustc; output is gitignored
PYTHONPATH="src;tests" python -m unittest discover -s tests       # offline suite, including the oracle archive and stability checks
python experiments/07_integrity_closure/mutations.py              # every integrity rule disabled in turn on a frozen copy
python experiments/17_engineering_4_5/pools.py --check            # regenerates the registered synthetic pools and compares hashes
python experiments/17_engineering_4_5/oracle_sweep.py --pool regression --family reach --label X   # also tiny, dense; --pool blind
python experiments/17_engineering_4_5/run.py --label X [--src OTHER/src] [--only G21,G24] [--repeat N] [--pool blind]
UNISON_NATIVE_DP=0 python experiments/17_engineering_4_5/run.py --label X-python ...               # Python reference
python experiments/17_engineering_4_5/summarise.py --compare A B --vary source_sha256,code_revision,native_dp
python experiments/17_engineering_4_5/witness_check.py G21 auto   # or baseline, or ledger:e4-control
python experiments/17_engineering_4_5/robustness.py
python experiments/17_engineering_4_5/service_bench.py --label X [--src DIR] [--gc-freeze]
```

The Engineering 4 control is `a54a64e` in a separate worktree (`git worktree add ../unison-e4 a54a64e`), run with `--src ../unison-e4/src` so the runner, graph, registry and machine stay the same. Every attempt is a line in `experiments/17_engineering_4_5/results/ledger.jsonl`; `summarise.py` refuses to pair lines that differ in a field the comparison does not name.

**Artefacts.**

* Ledger and summaries: `experiments/17_engineering_4_5/results/` (London runs, oracle sweeps `oracle_<pool>_<family>_<label>.json`, service measurements `service_<label>.json`).
* Archived expected oracle results for the regression pool: `tests/fixtures/oracle_regression.json`, read by `tests/test_oracle_archive.py`.
* Mutation results: `experiments/07_integrity_closure/results/mutations.json` (92 rules, each with the tests that caught it).
* Result schema: `unison.projection.SCHEMA = "unison-result/1"`; examples in §10.

**Rollback.** `UNISON_NATIVE_DP=0` (or not building the kernel) restores the Python combination with identical results. A correctness rule cannot be switched off at run time; rolling one back means withholding the affected claim (plan 09 §13). The previous planner is `a54a64e` on `main`; this branch is not merged.
