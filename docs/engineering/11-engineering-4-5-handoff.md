# Engineering 4.5 · executive handoff to Claude

**Decision for `a54a64e` — proceed with backend refinement. Hold consumer reliance on itinerary instructions and conflict proofs.** The 30-group benchmark now completes, but only 21 groups produce shared recommendations. The remaining groups include seven separate-route outcomes and two bounded failures. The median paired CPU gain is real. The 67-second tail, incorrect instructions and loss of useful alternatives remain material for people making a shared journey.

## Read and execute

1. Start with the [implementation plan](09-engineering-4-5-plan.md). P0–P1 establish the evidence and independent reference. Set up cancellation and profiling early.
2. Close [F1–F10](08-independent-review-engineering-4.md). First prevent false impossibility at equal clocks, wrong through-service alighting and unsupported escort claims. Then fix continuity, dominance, price eligibility, final replay and action identity.
3. Implement the [shared-movement approach](../research/14-collective-refinement.md) for different origins and staged boarding. Keep common-origin split search. Protect useful exits, alternatives and independently feasible onward journeys under strict locks. Verify every category and all sizes 2–12.
4. Apply [the performance strategy](../research/15-rust-and-performance.md) to the corrected solver. Reduce discarded work first. Experiment with Rust for the prepared large-product combiner only if it remains expensive. Investigate G27's repeated split search separately.
5. Publish evidence against the [validation protocol](10-engineering-4-5-validation.md) before recommending a controlled mobile integration trial. The [review kit](../../experiments/16_engineering_4_review/README.md) includes an independent tiny oracle, exact regression probes and a stand-alone Rust benchmark.

## Evidence to preserve

* G21's corrected baseline gives 59 accompanied person-minutes with no individual delay. E4 gives 45 and delays C by three minutes. Reintroducing the missing individual routes alone fails. Early admissibility plus shared prefixes produced **61 at zero delay** in a diagnostic run. The original complete witness still wins when supplied to E4. Recover the lost priced alternative as well. No scenario-specific runtime rules.
* All 51 existing mutations were detected and 136 tests ran with one expected failure. Those tests missed a false proof and a replayed instruction to alight while staying aboard. Treat replay and search completeness as separate claims.
* In a two-minute interchange stress test only 22/84 Balanced riders retained every scheduled change. The same solo count hides different people. Show individual margins, uncertainty and feasible alternatives. Do not present stress tests as missed-connection probabilities.
* The prepared G24 Balanced calculation fell from roughly 12–14 seconds in Python to about two in Rust with matching output. This excludes candidate generation and the other objectives. Deployment depends on end-to-end benefit, memory and correctness.

**No founder decision blocks implementation.** Support explicit station handoff and destination delivery as distinct contracts. Keep unmeasured preference weights provisional. Later validate preferred defaults, acceptable waits, trade-offs and consent interactions with participants. Preserve guest planning, London multimodal coverage and approval by all affected travellers before changing an active plan. This review changes no production code.
