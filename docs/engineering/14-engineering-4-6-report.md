# Engineering 4.6 · Final correctness, interchange reliability and integration readiness

21 December 2026 · branch `engineering/integration-readiness` (from `review/independent-4-5` at 25ed649 = Engineering 4.5 `b4f8b9a` + the independent review) · [review](13-independent-review-engineering-4-5.md) · [closure checklist](15-review-closure-checklist.md) · [interchange research](../research/16-interchange-reliability.md) · [integration contract](16-frontend-integration-contract.md) · [Engineering 5 field-trial plan](17-engineering-5-field-trial-plan.md)

## Summary

Engineering 4.6 closes the independent review's critical findings C1–C4 and builds the trial boundary C5 asked for. It also changes how change times are planned, using the evidence on walking speeds.

* **Correctness.**
  * One escort can no longer be promised to two places: delivery is refused in the trial, and the oracle rejects the case on its own.
  * A stop listed twice can no longer turn reachable into a proof of the opposite.
  * Consent covers everyone whose dated company or instructions change, and approvals name the exact proposal.
  * Consumer views show every join and split, including at stay-aboard boundaries, and carry the requirements they were planned under.
* **Trial boundary.** `unison.service.TrialService`:
  * dated requests against one pinned timetable generation, refusing other or past dates;
  * an immediate pending or refused answer, with a bounded queue and memory checked before any work;
  * one deadline counted from submission, cancellation, and nothing published late;
  * `gc.freeze` and a native parity check at startup.
  
  Native cancellation now uses an atomic token the library owns, and kernel inputs are bounded.
* **Interchange reliability.** The trial plans change times for slower walkers. Street walks use 0.97 m/s (the 15th-percentile speed of people aged 65 and over) and other walking-based times are scaled to match; published rules and stay-aboard links are unchanged.
  * In Balanced recommendations, people keeping every change with 60 s more at each rise from 47 to 67 of 88, and whole groups from 3 to 14 of 22.
  * The cost is a mean +87 s per person (median 0, worst 12.7 min, in large groups), with company unchanged at the median group.
  * Every change shows its typical-walker time, its evidence and exactly what missing it costs.
  * No observed London transfer data exists to validate either policy.
* **Validation.**
  * A new registered pool of 120 parties of 5–12 is fully scored, with no mismatch; 34 have a feasible joint plan.
  * Existing pools are unchanged.
  * All 314 tests pass. Each of the 110 rules in the mutation check, including M97–M110 for this phase's fixes, makes at least one test fail when disabled.
* **No performance regression.** The benchmark sweep matches Engineering 4.5 in 29 of 30 groups (the 30th, G27, is a delivery request now refused). p90 8.1 s and slowest 22.1 s.
* **Recommendation.** Ready for a **controlled, supervised London trial** of scheduled group choices once three operational steps are done (§9): a fresh snapshot for the trial date, the kernel built and parity-checked on the target host (or Python only), and the consumer app implementing the contract. Not ready for public use or live navigation.

## 1. Context

The review's verdict on `b4f8b9a`: proceed after targeted fixes; hold passenger use. It found four defects that tests had missed (C1–C4) and a missing trial boundary (C5). Each finding was reproduced with `experiments/18_independent_review/audit.py` before it was changed. The audit now shows each one closed. The branch keeps both Engineering 4.5 and the review intact.

## 2. Critical findings

Each was reproduced, its cause identified, fixed generally, pinned by a targeted test and guarded by a mutation. Details are in the [checklist](15-review-closure-checklist.md).

| | Reproduced | Cause | General fix |
|---|---|---|---|
| C1 | ok, one admissible outcome for two deliveries | Delivery checked by duration in the planner, replay and oracle | Refused in the trial. When enabled experimentally, one escort serves one door; the oracle's delivery action names its door |
| C2 | ok, then unreachable, by list order | The last of two walks to one stop won | Duplicates refused; a strict, bounded request boundary |
| C3 | B's approval applied a change that cost A | Name sets and own vehicles only | Dated company, actions, and joins and splits define who is affected; approvals bound to a proposal id and generation; changes off in the trial |
| C4 | A saw only "stay seated" | Strict interior checks, a separate requirements argument | Boundary events by call identity; unshown events suppress the plan; results carry the request; richer, distinct responses |
| C5 | A dated graph, a racy cancel flag | No service boundary; a plain byte shared across threads | `TrialService`; an atomic token the library owns, set under a lock; bounded inputs; hardened loading; startup parity |

## 3. Interchange reliability

The full account is [research 16](../research/16-interchange-reliability.md).

* **Audit.** Of 269,979 London change edges, 6,312 are published National Rail minimums and 109 come from TfL's planner. The rest are Unison defaults, assumptions and straight-line street estimates. Recommendations had a median spare of 87 s, and 37% of changes had under 60 s.
* **Evidence.**
  * There is no published London distribution of interchange times. TfL holds station-area times internally.
  * Walking-speed percentiles are published, and Unison's 1.25 m/s is the 15th percentile of under-65s at crossings.
  * Other engines add a blanket slack.
  * The cost of a missed connection varies widely; Unison can compute it exactly from the timetable.
* **Choice.**
  * A slower-walker allowance on walking-based times, not a blanket buffer: published rules are kept, and a 60 s cross-platform default grows by 9 s, not 120 s.
  * Exact miss consequences as information.
  * No probabilities: there are no observations to calibrate them.
* **Implementation.**
  * `TransferPolicy.interchange_scale` and `RELIABLE_POLICY`; the calibrated policy keeps its version.
  * `typical_seconds` on edges and legs, checked by replay.
  * `reliability.if_missed`.
  * Views show the minimum, the typical time and provenance per change, and the service adds what a miss costs.
* **Result** (Experiment 19, identical requests, judged on the calibrated timetable):

| Keeping every change with +60 s at each | Calibrated | Slower-walker |
|---|---|---|
| Balanced: people / groups | 47 of 88 / 3 of 22 | 67 / 14 |
| Fastest | 47 / 3 | 69 / 15 |
| Maximum Time Together | 32 / 3 | 68 / 14 |
| Cheapest | 17 of 51 / 2 of 13 | 38 of 52 / 6 of 13 |
| Separate journeys | 61 of 104 | 92 of 104 |

**Costs and regressions, Balanced (paired):**

- 26 of 88 people arrive later (mean +87 s, p90 +302 s, at most +759 s), all nine over 5 min in G08, G21 and G23.
- Two arrive earlier.
- 7 people newly miss a change at +60 s, against 27 newly keeping all.
- Accompanied time is unchanged for the median group (7 groups less, 7 more).

Maximum Time Together gives up 2.6% of accompanied time in all. Statuses and category availability are unchanged, and the planner is slightly faster (75 s against 90 s in all).

The fixed shocks are sensitivity tests, not observed failure rates. The trial measures the real thing ([field-trial plan](17-engineering-5-field-trial-plan.md)).

## 4. Targeted validation

| Pool | Scenarios | Scored | Feasible joint plan | Mismatches | Recall |
|---|---|---|---|---|---|
| Training, regression, blind (unchanged hashes) | 880 | 398 | — | 0 | 66/68 · 208/215 · 6/6 · 40/42 · 111/115 · 1/1 · 19/19 · 129/137 · 1/1 |
| **large** (new, registered before evaluation) | 120 (sizes 5–12) | 120 | 34 (8 / 12 / 14 for 5–6 / 7–9 / 10–12) | 0 | 145/149 |

In the large pool:

* **77 scenarios are proven impossible.** The requirements are strict on purpose, and the oracle finds no admissible plan in each.
* **8 are not found, and not proven impossible.** The planner is conservative here: the oracle finds no plan either, but the planner does not claim a proof.
* **1 was refused** because the generator declared the same requirement twice.

These scenarios exercise:

* staggered readiness, so some people can take only the later vehicle;
* shared destinations and a branch change;
* a prohibited change;
* a continuation link people stay aboard through;
* overlapping continuous requirements, checked by the oracle's new all-members continuity.

**Other targeted checks:**

* incompatible escorts (C1, oracle and planner);
* changed companionship during replanning (C3);
* every coordination event shown in views across the regression pool (C4);
* request boundaries (C2);
* reliability policy wiring and replay of typical times.

## 5. Integration readiness

* **Service** (`unison.service`).
  * **Behaviour:** as in the summary, plus generation swap and health.
  * **Trial settings:** active-plan changes and delivery are off.
  * **Tests** (`tests/test_service.py`): dates, refusals, knobs, queue bound, queue-time expiry, cancellation of queued and running work, memory admission, generation pinning, startup.
* **Contract:** [`unison-result/1`](16-frontend-integration-contract.md). It covers requests, states, error codes, statuses, views, actions, prices, reliability, separate journeys and consumer obligations. Additions in this phase: status meanings, search scope, `typical_sec`, `if_missed`, `activatable`.
* **Native kernel:**
  * atomic cancel token (cancelling mid-call from another thread stops within 0.25 s in the test);
  * bounds checked on both sides (the review's 2^63 case is refused and Python decides);
  * malformed, foreign and missing libraries fall back with a reason;
  * startup parity check; interface version 2.
  
  **Not tested on Linux:** no Linux host was available. The service runs the parity check on the target host and switches the kernel off on any failure.
* **Memory:** the budget's guard reads current resident memory on Linux, not the high-water mark.

## 6. Performance and regression

Same machine, runner, registry and snapshot as Engineering 4.5. The planner runs under the calibrated policy, so the comparison isolates code changes.

| Run | Completed | p50 (nearest-rank / conventional) | p90 | max | total CPU | statuses |
|---|---|---|---|---|---|---|
| Engineering 4.5 final (`7d298e7`) | 30/30 | 1.71 / 1.72 s | 8.11 s | 22.79 s | 113.1 s | ok 22, separate 6, no plan 2 |
| Engineering 4.6 (`d20df2f`) | 30/30 | 1.74 / 1.75 s | 8.14 s | 22.11 s | 109.3 s | ok 22, separate 6, no plan 1, unsupported 1 |

Recommendations are identical in 29 of 30 groups. G27 (delivery) is now `unsupported_request` by design (C1).

With `gc.freeze` (three repeats of the nine tail groups), the sum of medians falls from 52.0 s to 49.6 s. G27 is now refused at once. Otherwise every group stays within 0.2 s: G21 4.5 → 4.7, G22 5.7 → 5.9, G23 7.9 → 8.1 and G24 18.7 → 18.6 s.

On the London blind pool, all 16 groups complete with p90 7.6 s, and the ten shared plans are identical. B06, B07 and B11 (delivery requests) are now refused instead of ending in `no_plan_found`.

The slower-walker policy did not slow the planner: total 75 s against 90 s on the same groups in Experiment 19. Ledger attempts and unique outcomes are counted separately: each group's outcome is compared once per pair of runs, whatever the repeats.

## 7. Validation summary

| Check | Result |
|---|---|
| Unit and integration tests | 314, all passing (one declared expected failure: the founder's Example A, a known preference disagreement) |
| Mutation check (source of commit `7658986`) | 110/110 killed. Two runs on identical `src/` and `tests/`: M01–M90 in the first run, which stopped at M91 because the new `register_native` made that target ambiguous. M91 was retargeted to the `raise` in `check`, and M91–M110 were rerun. The runner now checks every target before starting and can rerun a subset |
| Oracle sweeps (training, regression, blind, large) | 0 mismatches; recall above |
| Review audit (`experiments/18_independent_review/audit.py`) | C1 refused, C2 refused, C3 needs A and B, C4 shows both events, 2^63 refused |
| Witness verdicts against Engineering 3 and 4 (saved per plan) | No earlier plan dominates a current recommendation. Engineering 3: 14 plans, 7 retained and 7 no longer offered, two of which (G22 Balanced and Fastest) double back for three people and are not admitted. Engineering 4 benchmark: 73 plans, 62 retained, 5 dominated, 6 no longer offered (G20 and G22 Maximum, G22 Balanced and Fastest, G24 Cheapest and Maximum). Engineering 4 blind: 28 plans, 17 retained, 6 dominated, 2 no longer offered (B03 and B15 Maximum), 3 unevaluable (B09, checker). Files: `results/witness_e46_vs_*.json` |
| London benchmark | 30/30; no timing regression |

## 8. Limitations

* **Interchange times are unobserved in London.** Both policies are models. The slower-walker target is an assumption about whom a change should suit.
* **Delivery to the door is refused.** Restoring it needs escort actions bound to a recipient, a door, and timed outward and return paths, with a cross-requirement check in replay.
* **Changing an agreed plan is off.** Enabling it needs authenticated group membership, exact approvals (built here), and tests with live positions.
* **The Linux kernel is unverified.** The Python reference gives identical results, with a slower large-group tail (G24 about 85–92 s).
* **The snapshot is dated 18 December 2026.** A trial needs one built for its date from fresh feeds. Snapshot refresh with rollback under traffic is unmeasured.
* **Bounded search still misses some outcomes.** Recall is 145/149 in the large pool and 129/137 on blind `reach`. Eight earlier trade-offs, mostly Maximum Time Together, are no longer offered.
* **Weights stay provisional** (OPEN-R02).

## 9. Recommendation for controlled London trials

**Ready for a controlled, supervised trial of scheduled group choices**, as the review described: staff oversight, consenting adults, public stations, and no reliance on the app for safe delivery or live navigation. No false proof, unsafe instruction or silent relaxation was found in any check. The review's critical findings are closed or restricted server-side with tests.

**Blockers to clear before the first session (operational, not engineering):**

1. **Fresh snapshot.** Build it for the trial date from freshly acquired feeds (`acquire`, then `cli build --date`) and load it with `load_trial_graph`. The service refuses any other date.
2. **Target host.** Build the kernel there and confirm the startup parity check, or run Python only and budget for the large-group tail.
3. **Consumer app.** It implements the contract's obligations: pending and expired states, uncertainty labels, unknown prices, requirements, and separate journeys never activatable under a requirement.

**Not ready for public use, live navigation, delivery to the door or changes on the move.** Each needs field evidence first.

## 10. Reproduction

```sh
PYTHONPATH="src;tests" python -m unittest discover -s tests
python experiments/07_integrity_closure/mutations.py
python experiments/18_independent_review/audit.py
python experiments/17_engineering_4_5/oracle_sweep.py --pool large --family group --label X
python experiments/19_interchange_reliability/run.py --label X
python experiments/17_engineering_4_5/run.py --label X [--gc-freeze] [--only ...] [--pool blind]
python experiments/17_engineering_4_5/witness_check.py G01,...,G30 ledger:e4-control --json=PATH
```

Results: `experiments/19_interchange_reliability/results/e46-policies.json`, `experiments/17_engineering_4_5/results/` (ledger, oracle sweeps), `experiments/07_integrity_closure/results/mutations.json`.

**A correction to the Engineering 4.5 report.** Its "eight earlier trade-offs" counted six Engineering 4 registry entries and two blind entries. Six Engineering 3 entries were counted separately, and badges can share one plan. Per-plan verdicts are now saved (`witness_check.py --json`).
