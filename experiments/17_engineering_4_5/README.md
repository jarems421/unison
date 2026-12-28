# Experiment 17 · Engineering 4.5 evidence ledger, oracle and pools

19 December 2026 · [Ledger](ledger.py) · [London runner](run.py) · [Legacy recount](legacy.py) · [Pools](pools.py) · [Oracle sweep](oracle_sweep.py) · [Plan](../../docs/engineering/09-engineering-4-5-plan.md) · [Validation protocol](../../docs/engineering/10-engineering-4-5-validation.md)

Experiment 14's records are kept unchanged and read only. Experiment 16 stays a pinned diagnostic of `fb1bca1`. This experiment holds the Engineering 4.5 evidence.

## Ledger (P0)

Each attempt is one line in `results/ledger.jsonl`. It records the attempt and the identity needed to decide what it may be compared with:

* **Source.** The revision of the tree holding `src/`, whether it was modified, a hash of the modification and a content hash of every planner file.
* **Runner.** A hash of `run.py`, `ledger.py` and the Experiment 12 request builder it uses.
* **Machine.** Interpreter, OS, CPU model, logical cores and physical memory.
* **Inputs.** Graph version, policy tag and registry hash.
* **Settings.** Budget, menu mode, GC setting, seed, trace flag, variant and repeat index.

The ledger refuses a duplicate attempt and refuses to write anywhere outside `results/`. `pair()` refuses to compare two attempts whose controlled fields differ, unless the caller names the field the comparison deliberately varies (`tests/test_evidence_ledger.py`).

Beyond Experiment 14's fields, each record keeps the following:

* coverage and conflicts;
* each person's comparator (tie fares and unpriced ties);
* every category winner and every ranked alternative, both as dated actions and as outcomes, with a replay of each;
* every numeric planner counter (menu sizes before and after the cap, lock expansion, DP transitions and states before and after the cap, Pareto sizes, split-tree retries);
* memory before and after the request.

`--trace` also records every stage's witnesses (raw menus, retained menus, combined, admissible, valid, frontier, displayed) under the ignored `data/cache/exp17`, with their counts in the ledger. Tracing retains every candidate and changes timing. It is for diagnosis only.

`legacy.py` recounts Experiment 14 from its saved rows alone (the P0 fallback). Fields those rows never recorded are reported as unavailable.

## Pools (P0 step 4)

`pools.json` registers three synthetic pools by seed range and the SHA-256 of their generated definitions. They were registered before any heuristic was chosen:

* `training`, for development;
* `regression`, for fixed checks;
* `blind`, evaluated once at P10.

`london_blind.json` adds 16 new public-station London groups drawn by seed from the pinned snapshot. They lie outside registry v1 and cover all four endpoint patterns, sizes 2–12, staggered readiness, three onboard joins, companion locks and delivery requests. Nobody external holds the seeds. The safeguard is the registered hash and commit order, not secrecy. `pools.py --check` regenerates the synthetic pools and compares their hashes.

## Oracle (P1)

`tests/oracle_events.py` is a test-space reference that uses only the standard library. It reads the raw scenario format and shares no code with the planner. Its contract is in its docstring and in the [Engineering 4.5 report](../../docs/engineering/12-engineering-4-5-report.md). It keeps physical paths, admissible joint plans and objective vectors with witnesses separate, and counts each elimination by reason.

`tests/scenario_adapter.py` builds planner inputs from the same raw facts. It decodes planner journeys into action words, so membership is checked by actions, and it checks every coordination instruction against each named person's own actions. `oracle_sweep.py` runs the comparison over a pool and shrinks the first failures of each class.

## Tools added at P5–P10

* `witness_check.py G21 auto|baseline|ledger:LABEL`: rebuilds each category plan of a reference into real journeys from the timetable. It replays each plan, holds it to the current comparator evidence, passes it through the final gate and compares it with the current frontier under the planner's own dominance order. It reports whether the plan is retained, dominated (and by which plan) or not dominated, and whether it dominates a current recommendation (the protocol's quality gate). `ledger:LABEL` takes the reference from another run in the ledger, for example `ledger:e4-control`. B groups read the London blind pool.
* `robustness.py`: margins from replay by kind and evidence, and fixed-plan +60/+120 s shocks at changes and first boardings, for every category and for separate journeys (`results/robustness.json`).
* `service_bench.py [--gc-freeze]`: one long-lived process. It measures cold start; warm serial requests; 1, 2 and 4 concurrent requests; a bounded queue; cancellation; overrun at 1 ms, 5 s and 120 s; memory per phase; and full-collection pauses (`results/service_<label>.json`).
* `schema_examples.py`: consumer views (`unison-result/1`) for an organiser, joiner, linked rider, escort and fallback on synthetic fixtures (`results/schema_examples.json`).
* `audit_index.py`: equal-clock ordering on the London index.
* `probe_group.py`: one registered group with planner keyword overrides.

## Results (P10)

The full account is in the [Engineering 4.5 report](../../docs/engineering/12-engineering-4-5-report.md), §§7–9. In brief:

* **Oracle.**
  * 0 mismatches of any class on 880 synthetic scenarios (398 scored) across the training, regression and blind pools.
  * Recall of nondominated vectors on `reach`: 208/215 (training), 111/115 (regression) and 129/137 (blind).
  * `dense` is weakly scored, because most of its scenarios have an unreachable person.
* **London benchmark.** One full sweep per configuration, and three repeats of nine dev and tail groups.

  | Configuration | Completed | p50 | p90 | max |
  |---|---|---|---|---|
  | Engineering 4 control (`fb1bca1`) | 30/30 | 1.50 s | 23.4 s | 65.1 s |
  | Engineering 4.5 with the kernel | 30/30 | 1.79 s | 8.6 s | 21.1 s |
  | Engineering 4.5 Python reference | 30/30 | 1.70 s | 21.2 s | 92.3 s |

  Kernel and Python outcomes are identical, and repeats never changed an outcome.

  The final configuration (`dc2edb0`): 30/30, p50 1.71 s, p90 8.1 s, max 22.8 s. With `gc.freeze`, the nine tail groups sum to 52 s, against 194 s for Engineering 4 (`e45-final*` labels).
* **Witness checks.** No current recommendation is dominated by an earlier one (Engineering 3 witnesses, all of Engineering 4's benchmark and blind recommendations). Eight earlier trade-offs are no longer offered; see the report, §4.
* **London blind pool.** Engineering 4.5 completes 16/16 (p90 8.1 s), against 16/16 for Engineering 4 (p90 28.1 s).
  * Ten groups return shared plans, against eight, and Engineering 4's one `search_error` is gone.
  * Two onboard requests are refused correctly by both versions: the generator set their request moment after the vehicle reached the named call.
* **Service.**
  * About 25 s to the first request.
  * A request costs tens of MiB on a shared 1.28 GB index.
  * Threads add no throughput (GIL).
  * Cancellation takes 17 ms.
  * Without `gc.freeze`, a full collection pauses every thread for about 2.8 s.

Labels in `results/ledger.jsonl`:

* `e4-control`, `p9-native` and `p9-python`, with `#2` and `#3` for repeats;
* the `-gcf` variants, run with `gc.freeze`;
* `e4-control-blind` and `e45-blind`;
* the earlier package runs `p0-instrumented`, `p2`, `p3` and `p5`.
