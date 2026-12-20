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

⟨tbd⟩

## 6. Reliability and changing an active plan (P7)

⟨tbd⟩

## 7. Performance, memory and concurrency (P8)

⟨tbd⟩

## 8. Native combination kernel (P9)

⟨tbd⟩

## 9. Validation against the protocol (P10)

⟨tbd⟩

## 10. Consumer integration readiness

⟨tbd⟩

## 11. Remaining limitations and open issues

⟨tbd⟩

## 12. Evidence for the independent final review

⟨tbd⟩
