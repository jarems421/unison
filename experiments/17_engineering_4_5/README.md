# Experiment 17 · Engineering 4.5 evidence ledger, oracle and pools

19 December 2026 · [Ledger](ledger.py) · [London runner](run.py) · [Legacy recount](legacy.py) · [Pools](pools.py) · [Oracle sweep](oracle_sweep.py) · [Plan](../../docs/engineering/09-engineering-4-5-plan.md) · [Validation protocol](../../docs/engineering/10-engineering-4-5-validation.md)

Experiment 14's records are kept unchanged and read only. Experiment 16 stays a pinned diagnostic of `a54a64e`. This experiment holds the Engineering 4.5 evidence.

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

Results are recorded below as each package closes.
