# Engineering 4.5 implementation brief for Claude

[Handoff](11-engineering-4-5-handoff.md) · [Findings F1–F10](08-independent-review-engineering-4.md) · [Algorithm rationale](../research/14-collective-refinement.md) · [Performance decisions](../research/15-rust-and-performance.md) · [Exit gates](10-engineering-4-5-validation.md)

## Delivery contract

Start from verified main `a54a64e` plus this review material on a new implementation branch. Keep `3aab9ee` for corrected historical comparison and `a54a64e` for marginal comparisons. Read AGENTS, ROADMAP, the [requirements register](../product-discovery/06-requirements-register.md) and related discovery decisions before changing public behaviour. Preserve earlier evidence. Use small independently reversible commits. Package numbers are a dependency order, not estimates of effort.

The target is a backend suitable for a controlled mobile integration trial. Support 2–12, all four origin/destination patterns, heterogeneous subgroups, staggered boarding, cascading splits, consented delivery and feasible onward journeys. Keep individual planning as comparator, connector and fallback. Preserve London buses, rail, Underground, DLR, Overground, Elizabeth line and walking. Expose gaps in the actual snapshot. Keep the provisional weights, expected founder disagreement and separate approval for active changes. No UI, new account system, automatic rerouting, public launch or generic routing rewrite.

**Mandatory** means required for this phase's integration recommendation. **Recommended** means implement if paired evidence supports it. **Experimental** means a controlled comparison with permission to reject the change. **Deferred** means record dependency and do not block the phase on it. Interface names below specify responsibilities. Equivalent implementations may share modules or use different internal types if the evidence and observable contracts hold.

For every package run the applicable [validation gates](10-engineering-4-5-validation.md), add a minimal failing test first, add an integrity mutation for each new safety rule, capture before/after counters, and document exact versus bounded behaviour. No package may convert an incomplete search into a proof. Rollback of a correctness change means withholding the affected claim or feature until safe. Never silently fall back to an invalid old result.

## P0 · Mandatory · preserve comparisons before optimising

**Why and scope.** The prior “same answers” conclusion missed category changes. Establish the evidence boundary now. No dependencies. Work in a new experiment beside `experiments/14_performance/run.py` and `summarise.py`, using `08_benchmark/registry.json` and `12_group_benchmark` unchanged. Keep Experiment 16 as a pinned diagnostic.

1. Archive the source revision, diff hash if dirty, runner hash, interpreter, OS, hardware, graph and policy fingerprints, workload, random seed, budgets and cache/GC settings. Assert identity on re-use. Reject duplicate attempt IDs and accidental appends to historic results.
2. Record request status, complete/incomplete reasons, stages, coverage, per-person comparator and uncertainty, all category and alternative actions, candidate counts, lock expansions, unique replay members, Pareto sizes, retry work, DP transitions before and after caps, elapsed/CPU and process peak. Store synthetic or public-stop traces locally. Exclude personal locations and secrets.
3. Build two comparison projections. One tracks actual dated actions including walk, exit and link. The other tracks outcomes, delay vector, price availability, continuity, changes and robustness. Report removed and added witnesses at each stage and all timeouts. Keep tracing off for performance trials.
4. Register new synthetic training, regression and blind evaluation pools before choosing heuristics. Keep scenario definitions independent of implementation.

**Accept** when the ledger reproduces the 22/30, 30/30 and eight changed groups plus all category counts, and a deliberately altered runner or policy cannot reuse an attempt. Benchmark tracing overhead on a small and a large dev case. **Fallback** is read-only analysis of legacy rows with missing fields marked unavailable. Exclude new production telemetry and registry edits.

## P1 · Mandatory · independent reference and action fixtures

**Depends on P0.** F1–F4 expose common-mode blind spots. Develop a test-only reference outside `src/unison` following the [oracle specification](10-engineering-4-5-validation.md#independent-oracle). `experiments/16_engineering_4_review/events.py` is a small start. Keep existing `routing/oracle.py` and `tests/test_exact_and_split_tree.py`.

1. Define raw synthetic call, permission, directed change, link, walking, dated state, group and delivery inputs. Feed them to two separate adapters. The oracle cannot import production models or generated graph decisions.
2. Enumerate event actions and all finite member paths, then the full joint product. Implement movement intervals, rights, station policy and obligations from the written definitions. Separate physical feasibility from contractual admissibility and objective projection.
3. Preserve witness sets for every distinct objective, plus stage-level reasons for eliminated routes. Build an automated shrinker deleting irrelevant trips, members and transfers while retaining a mismatch.
4. Add positive and negative fixtures including equal clocks, continuing portions, simultaneous transfers, noncontiguous sharing, mixed roots, onboard readiness and protected witnesses. Add a seeded small-case generator with independently archived expected results.

**Accept** when the oracle rediscovers the F1 failure, distinguishes the weak escort from delivery and validates legal cascades without planner helpers. Time and cap the offline corpus. An aborted enumeration must remain unscored. **Fallback** to smaller complete domains, logging excluded dimensions. No full-London enumeration or oracle reuse as a production solver.

## P2 · Mandatory · safe reachability, state and history

**Depends on P1.** F1 and F10. Change `routing/individual.CompiledTimetableIndex.build`, `routing/exact.CompactTimetable, forward_earliest, build_arrival_profile, traveller_bounds, fewest_rides_journey`, `routing/split_tree._Future, _solve, solve` and `routing/collective._start_states, _viable_positions, _conflict_proof`.

1. Validate calls, service day, monotone times, actual sequences, stop links, permissions, walk times and onboard time interval. Reject out-of-window states explicitly. Include before-window and post-midnight tests. Distinguish a schedule-based onboard state from a future live match.
2. Audit simultaneous dependencies at compilation. Store a common valid ordered event view or process equal-time closures. Reverse scans use dual dependencies. Carry an explicit proof-eligibility bit and diagnostic. An unresolved dependency, truncated feed horizon or unsupported rule cannot support an unqualified negative verdict.
3. Verify restricted profile values at every reachable state against unrestricted and independent paths. Include ongoing movement, initial change edge, terminal walk, through link without pickup and later masked reboarding. Check that every oracle-usable connection is in the proof superset.
4. Specify history tests at each new transition. Add debug assertions for the [future-mask recurrence](../research/14-collective-refinement.md#station-history-and-proof-obligations). Compare projection on/off, memo on/off and full event results. Use full relevant history at uncertain boundaries. Pass applicable history into legal solo reconstruction or retry a history-specific alternative before banning. Avoid a global ban for a path-dependent failure.
5. Annotate each exact claim with graph, horizon, restrictions and objective domain. Reject split reconstruction inconsistencies as errors in the relevant search, with explicit incomplete coverage for surviving independently validated alternatives.

**Accept** with ID-invariant F1 cases, zero false proofs, no omitted reachable events and agreement across declared exact frontiers. Measure graph audit and query cost on G02, G07, G25 and synthetic tied blocks. **Fallback** to verified full scans/history and conservative incomplete status. Exclude wider feed acquisition, arbitrary cyclic itineraries and location inference.

## P3 · Mandatory · delivery, continuity and independently checked output

**Depends on P1–P2.** F2–F4 and F7. Work in `models.py`, `routing/collective._validate_request, _satisfies_constraint, _plan`, `recommendations.extract_shared_intervals_and_events, is_useful_shared_plan`, `comparison.compare_person/compare_plan` and `validation.replay_journey, derive_sharing, replay_plan, check_comparison`.

1. Validate mode, distinct IDs, time and allowance ranges, optional arrival states, repeated or contradictory declarations and requested coverage. Define total-shared and continuous-shared explicitly. Do not reinterpret a total threshold silently. Document which API knobs are heuristic, including max_changes.
2. Preserve an explicit last-ride relation for compatibility. For destination delivery define the named recipient, agreed endpoint, required company until handoff, acceptable extra time and onward obligation. Require matching exit and egress evidence for all escorts. When an ordinary destination cannot be represented, report unsupported. Support an agreed station handoff without describing it as delivery beyond the station.
3. Encode an action sequence per traveller with dated predecessor/successor calls, time interval, location, permission, link and evidence references. Preserve `(trip_id, from_seq)` movement identity. Derive join, split, through and handover notifications from actual actions. Build per-pair continuous spans across membership changes, excluding dwell from moving seconds. Preserve exact membership intervals for displays and full-party measures.
4. Allow an explicitly agreed post-delivery return leg within its budget. Scope any revisit exception to that obligation. Price actual exits/reentries. Recheck the remaining journey and deadline. Do not infer that any solo baseline revisit licenses an arbitrary group loop.
5. Create a finalisation gate separate from candidate replay. Pass immutable comparator facts, evidence version and qualification with the plan. Independently verify movement, event multiset including vehicle, comparisons and availability of fallback. Render prose from validated structured facts after this gate. Keep existing role separation and replay cache scope.

**Accept** when all F2–F4 and F7 mutations fail closed, every claimed delivery has a handoff plus feasible onward travel and no invalid instruction reaches any category. Time member versus plan checks on G19 and G20. **Fallback** to structured, verified actions and explicit unsupported scope. No fabricated through service, user tracking or automatic agreement.

## P4 · Mandatory · dominance, fare evidence and stable selection

**Depends on P1, P3.** F5–F7. Update `models.decision_fare` consumers, `fares.evaluate_journey_fare` evidence handling, `routing/collective._comparator, _unique, _combine_layers_dp, _merge_identical_plans, _plan_collective_journey`, `recommendations._plan_metrics, _plan_dominates, _non_dominated, categorise_collective_plans` and comparison replay.

1. Define ordered metric components and exact vector equality. Require weak improvement everywhere and at least one strict improvement. Document the information order for unknown fares separately from monetary value. Include changes and full-party seconds. Collapse presentation-equivalent ties only after dominance. Keep the all-pairs reference.
2. Use decision-grade eligibility at every admission, cheapest selection, DP grouping and comparison. Separate unknown availability from numeric pence, preserve true zero. Give unpriced options a feasibility and companionship search path. Prevent approximate numbers changing eligibility or objective order. Use one fixed comparison and pessimistic context for ranking, explanation and fallback.
3. Build the cheapest known tied comparator from replayed eligible witnesses with full action identity. Keep unknown ties visible, qualify search reach and withhold savings where appropriate. Reprice when fare assumptions change. Verify independently against existing tariff fixtures. Do not present pending taps or cap assumptions as facts.
4. Track final action equivalence including both call endpoints, transfer, walk, timing, permission and price evidence. Keep stable content ordering independent of discovery order. Preserve a materially different traveller instruction even with equal metrics.

**Accept** with exhaustive small-order tests, exact incremental/all-pairs agreement, approximation perturbation invariance and no invented savings. Repeat fare-class and rank timings on G19/G20 and all founder comparisons. **Fallback** to all-pairs and unknown prices. Exclude weight calibration, restrictive fare defaults and new tariff guesses.

## P5 · Mandatory · admission and recovery of useful candidates

**Depends on P2–P4.** F8 and F10. Change `routing/exact.journeys_via_trip, _roomiest_first_change, earliest_tie_alternatives` and the menu, lock and fare-class paths in `routing/collective._plan_collective_journey`. Retain both generation controls.

1. Attach source, actual prefix, shared movement range, exit, arrival class, continuity, history eligibility, evidence and transfer margins to each option. Evaluate incontrovertible prohibitions before spending a cap, beam or lock slot. Defer context-dependent escort decisions until the required state is present. Keep the final gate.
2. Test earliest, latest and intermediate tied exits, especially before revisits and where peer or onward compatibility changes. Use bounded witnesses from viable calls. Preserve latest practical starts, earlier join options, robust siblings, useful fare families and no-delay candidates. Reserve alternatives by distinct companion opportunity. Record every loss caused by a cap.
3. Protect several complete feasible assignments before scalar compression, including no-delay, affordable known-price, sturdy and maximum useful sharing when present. Derive these from general rules. A Cartesian threshold or DP starting early cannot discard them. If a DP winner is rejected, investigate the cause and continue to eligible alternatives under budget.
4. Compare early checks only, exit diversity, targeted shared prefixes, paired anchors and guided labels on dev. Preserve candidates from the old control as offline witnesses and apply cross-injection at each stage. Keep the minimum implementation that covers the counterexamples without broad menu inflation.
5. Compare all categories and complete observed frontiers. Record changed delays, quality and fares separately for each person. Use G21 for verification after freezing choices. The old route is evidence, never a runtime seed.

**Accept** per [quality gates](10-engineering-4-5-validation.md#quality-and-stability), including recovery of the actual tied exit and a 59/+0 or better result, independent handling of the lost Cheapest and G19/G30 chains. Count peak options, CPU and memory on G19 and G22–24. **Fallback** to the qualified union of reference controls within resources, preserving incumbents. No menu-size increase by fiat or change to the registry.

## P6 · Mandatory · event-based convergence and locks

**Depends on P2–P5.** GRP-01–15. Extend `routing/exact` and `routing/collective` around the viable incidence, menu constructors, `_lock_components` and combination. Use a separate internal helper module only if needed. Keep `SplitTreeSolver` for its eligible case.

1. Build a request-local movement-to-member mask and reverse lists from verified bounds and in-progress atoms. Map every proposed anchor back to real calls. Generate intervals at membership, pickup, drop, link and transfer changes. Reserve required combinations before optional ones.
2. Implement `witness(member, interval, boundary, deadline)` returning zero or more complete action paths and a completeness reason. Use independently reachable boarding calls, latest feasible readiness and actual onward witnesses. Handle staggered joins, common destinations, multiple feeder paths and mixed subgroups. Search another valid connector when the first suffix conflicts with history or obligations.
3. Extend promising interval pairs through compatible transfers. Search from the actual previous state, carrying visited groups, agreed delivery, timed permissions and walk limits. Retain independent alternatives for those not on the trunk. Support several joining and separation events across the group without promising arbitrary unlimited rejoining.
4. Index a lock's remaining choices by their shared movements and delivery actions. Use incremental intersection, fail-first component assembly and admissible upper bounds. A connected component of several requirements is not one all-rider requirement. Avoid spending a prefix of the 200,000-product budget on mutually impossible choices. Keep bounded failure distinct from conflict proof.
5. Feed complete candidates through the same comparison, finalisation and ranking gates. Show actionable intermediate instructions in each traveller's view. Test a plan for a guest described by the organiser without requiring live participation.

**Accept** with positive joint witnesses and negative integrity fixtures across all four endpoint shapes, mixed groups and sizes 2–12. Include one case requiring coordinated deviation by two members, a staged three-member join, cascade, overlapping locks and escort return. Compare targeted versus wider generation at matched budget. **Fallback** to replayed existing candidates with an explicit coverage gap. The integration gate stays closed for missing required capabilities. Exclude an unrestricted multi-party state-space rewrite.

## P7 · Mandatory · reliability and partial replanning contract

**Depends on P3–P6.** Change `comparison.py`, `validation.py`, `models.py`, recommendation explanations, result coverage and an experiment beside `15_robustness`. See [paired evidence](../research/14-collective-refinement.md#reliability-and-decision-evidence).

1. For each board/change/join retain scheduled departure, incoming readiness, effective minimum, recorded walk completion, slack and source. Represent unknown margin separately. Include first access and onward dependencies, distinguish waits and in-seat actions. Associate joins with exact dated departures.
2. Replay fixed schedules under stated added-time scenarios. Separately test feasible replacement journeys from the failed boundary. Give each rider's delay and changed companionship. Offer a replayed comfortable alternative when found, keep nominal Fastest and expose uncertainty without an invented probability.
3. Define immutable plan and snapshot versions, member state and `propose_change(previous, state_delta)` returning proposed actions, affected people, reasons and pending approvals. Diff downstream dependencies including connection, costs, company and arrival. A rejection or stale state leaves the active journey unchanged.
4. Recompute jointly after additions, removals and changed destinations. Reuse only complete, keyed evidence per P8. Compare with full recompute before enabling reuse. Treat ambiguous onboard state as a request for confirmation and permit manual recovery.

**Accept** with repeated-stop join attribution, through-service and uncertainty mutations, sensitivity accounting and simulated consent including decline, stale acceptance and newly affected members. Measure warm proposal versus full recompute on synthetic sessions. **Fallback** to full recomputation and plain evidence-labelled schedules. Exclude GPS, notification transport, live prediction and field-derived probabilities.

## P8 · Mandatory controls, recommended optimisations · bound work and share data

**Depends on P0, P2.** Instrument early. Final comparisons depend on P5–P7. Files include `routing/budget.py`, `individual.CompiledTimetableIndex`, `exact.compact/fare_class_mask/traveller_bounds`, `split_tree._solve/solve`, `collective._combine_layers_dp` and `ingestion/snapshot.py`.

1. Make deadline, cancellation and memory accounting request-scoped. Poll during scans, sorts or chunk boundaries, lock products, backtracking, comparison and before return. Attribute elapsed time to the actual stage. Return truthful incomplete diagnostics. Avoid unbounded queued work and duplicate cold builds.
2. Separate algorithmic limits from runtime limits. Profile representative small Cartesian, G22–24, G25 and independent escort cases. Reduce redundant retries via history-specific alternatives and constraint-aware search. Precompute incidence once, delay allocation of losing paths and compare stable partial selection with sorting. Reordering, factorisation and additional bounds are experimental until exact-domain equivalence and quality tests pass.
3. Prewarm masks and publish immutable snapshots. Avoid duplicating indexed objects where packed arrays suffice. Test slots, lazy secondary structures and bounded arenas separately. Validate a shadow generation and its manifest, publish atomically and drain old references. Measure simultaneous old/new memory and rollback.
4. Key reachability by generation, overlay, start/aboard state, time window, horizon, permissions and policy. Cache destination profiles by terminal set and egress, window and restrictions. Include the reach domain for restricted profiles. A destination change can shorten or extend a previous search cutoff. Reuse only within proven coverage, otherwise extend or recompute. A member leaving invalidates holder counts, locks, incidence classes, baselines discovered by the group and ranked alternatives. Reprice on traveller/tap changes. Keep location-sensitive caches session-local with bounded lifetime.
5. Benchmark serial, two and four active jobs plus overload, cancellation and replacement. Keep a bounded worker model with measured headroom per generation. Compare Python processes to native detached jobs only if P9 qualifies.

**Accept** with the performance and memory gates, stable outputs against fresh computation and no stale graph mixing. **Fallback** to uncached reference computations, controlled admission and last validated generation. No speculative distributed deployment, database or public API rollout.

## P9 · Experimental · selective native combination

**Depends on P4–P6 and post-P8 profile.** [Migration decision A](../research/15-rust-and-performance.md#migration-decisions). Limit scope to an optional private extension behind `routing/collective._combine_layers_dp`.

1. Freeze the corrected reference rows and objective definitions, including lock-local gain, classes, unknown-price policy and tie order. Validate packed offsets, widths and overflow. Keep a pure-Python adapter and implementation switch.
2. Port one batch of prepared layer transitions. Use stable traversal with detached owned data and cancellable work. Return choices, state counts, truncation reasons and errors. Do not port Experiment 16's sentinel or assume a fixed limb count.
3. Differential-test every objective against Python plus raw products. Add invalid input, equal ties, empty layers, huge classes, locks, cancellation and concurrency. Package optional locked wheels and test installs with and without the extension.
4. Measure preparation, copying, crossings, scratch, time to final replayed result, p90, worst case and throughput on identical inputs. Reject the migration if benefit disappears, memory limits fail or semantic parity is lost.

**Accept** only under the [native gate](10-engineering-4-5-validation.md#runtime-memory-and-native-gates). **Fallback** to Python in one configuration change. Defer native graph, split and ranking ports, SIMD and phone-side routing. A negative experiment is a valid outcome.

## P10 · Mandatory · integration decision

**Depends on P0–P8 plus disposition of P9.** Run the [validation protocol](10-engineering-4-5-validation.md) with frozen configuration. Write a new engineering report, reproduction manifest, unresolved issue ledger and result schema examples. Keep all earlier reports intact.

1. Rerun tests, mutations, raw-event and replay checks, then scenario and performance comparisons. Separate independent evaluation from diagnosed regressions and record all rejected attempts.
2. Exercise the actual consumer-facing result projection for an organiser, individual linked rider, joiner, escort and fallback. Check that every required instruction, deadline, price status, coverage limitation and consent dependency survives serialisation without exposing another person's private origin.
3. Report measured support per requirement and deployment capacity, failures, residual unknowns, rollback switches and external evidence still required. Record a clear go, limited trial or hold with reasons.

**Accept** only when each mandatory gate has reproducible evidence and review of any trade-off. **Fallback** to internal synthetic demonstrations if blocked. A controlled integration decision does not approve public navigation or imply complete London coverage.
