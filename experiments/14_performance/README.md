# Experiment 14 · Planner performance and quality, before and after Engineering 4

19 December 2026 · [Runner](run.py) · [Summary](summarise.py) · [Profiler](profile_group.py) · [Records](results/attempts.jsonl) · [Engineering 4 report](../../docs/engineering/07-collective-scale.md)

## Questions

1. How long does the product planner take on the 30 registered groups (Experiment 08 registry v1), and how many finish within a fixed budget?
2. What did Engineering 4 change, and how much of the change is algorithmic rather than runtime or noise?
3. Did any recommendation get worse?

## Method

* **One record per attempt.** Each attempt appends an immutable JSON line to `results/attempts.jsonl` with the code revision (and whether `src/` was modified), graph version, transfer policy, registry hash, budget, menu mode and runtime settings, so a record can be compared only with records made the same way. A resume skips an attempt only when an identical configuration already has a record; nothing is rewritten.
* **What each record holds.**
  * Status and how the attempt ended (completed, or stopped by the budget and in which stage).
  * Wall and CPU time, per-stage milliseconds and peak working set.
  * The process phase: the first plan in a process pays lazy index setup.
  * Search counters and every category's plan signature.
  * Per-person extra time and saving, and replay of each winner.
  * Spare seconds at every change, at every join and on each member's own journey (Experiment 15).
* **The planner enforces its own budget** (`budget_sec`), cooperatively inside every long loop, and returns `search_incomplete` naming the stage. A stopped attempt never reports "nothing worthwhile".
* **Percentiles are censored.** An attempt stopped by its budget has an unknown latency above the budget, so a percentile that lands on one is reported as "> budget" ([summarise.py](summarise.py)).
* **Same machine, back to back, idle.** AMD Ryzen 5 5600 (6 cores, 12 threads), 16 GB, Windows 11, Python 3.13.15, single-threaded planning, nothing else running. Earlier work-in-progress runs shared the machine with other jobs and are kept in the records but not used for conclusions.
* **Baseline run interrupted once.** The baseline sequence was stopped after G15 to fix a robustness gap in the new menus (report §7), then resumed. The resume skipped the 15 recorded groups, so G16 is that process's first plan and pays lazy setup (its record says so).
* **Baseline.** Commit 3aab9ee: the Engineering 3 planner with the review's correctness fixes (R1–R5), the robust tie-break and the budget, before any optimisation, run through this runner with `--src` so both sides use the same runner, snapshot (graph `london-2026-12-18-...`, calibrated policy) and registry.

## Configurations (final runs)

| Run | Code | Menus | Runtime | Purpose |
|---|---|---|---|---|
| `final-baseline` | 3aab9ee | label search (`auto`) | default GC | Before |
| `final-optimised` | 8f594aa | run-anchored (`runs`, the new default) | default GC | After |
| `final-optimised:repeat-2` | 8f594aa | run-anchored | default GC | Run-to-run noise |
| `final-optimised-gcfreeze` | 8f594aa | run-anchored | `gc.freeze()` after loading | Runtime setting, reported separately |
| `final-optimised-labelmenus` | 8f594aa | label search (`auto`) | default GC | Separates the menu change from the other changes |

## Results

| Run | Finished in 120 s | Median | 90th percentile | Slowest | Total | Peak memory |
|---|---|---|---|---|---|---|
| `final-baseline` | 22 / 30 | 33.4 s | > 120 s | > 120 s (ran on to 180 s) | 1,777 s | 1.50 GB |
| `final-optimised` | **30 / 30** | **2.9 s** | **24.4 s** | **67.0 s** | **270 s** | 1.56 GB |
| `final-optimised:repeat-2` | 30 / 30 | 2.8 s | 22.0 s | 65.4 s | 258 s | 1.56 GB |
| `final-optimised-gcfreeze` | 30 / 30 | 1.5 s | 22.7 s | 66.0 s | 240 s | 1.56 GB |
| `final-optimised-labelmenus` | 28 / 30 | 4.1 s | 101 s | > 120 s | 799 s | 1.33 GB |

* **Speed.** On the 22 groups both finish, CPU time fell by a median 9.8× (1.7×–41×).
* **Determinism and noise.** The repeat gave identical statuses and Balanced plans in all 30 groups; per-group time ratios ranged 0.87–1.46 (median 0.96).
* **Runtime setting.** `gc.freeze` removed some ~3 s collector pauses (11% of total time).
* **Replay.** All 73 optimised winners and all 42 baseline winners replay.
* **Quality.** Group-by-group quality, the attribution of each difference to the menu change, and the one worse recommendation (G21) are in the [Engineering 4 report](../../docs/engineering/07-collective-scale.md) §5.
* **Work-in-progress runs.** The runs labelled `baseline`, `e4-wip-auto` and `e4-wip-runs` shared the machine with other jobs and are not used for conclusions. `smoke-src` checked the `--src` path.

## Reproduce

From the repository root with the snapshot built (`python -m unison.cli build`):

```
git worktree add ../unison-baseline 3aab9ee
python experiments/14_performance/run.py --label final-baseline --budget 120 --menu-search auto --src ../unison-baseline/src
python experiments/14_performance/run.py --label final-optimised --budget 120
python experiments/14_performance/run.py --label final-optimised --variant repeat-2 --budget 120
python experiments/14_performance/run.py --label final-optimised-gcfreeze --budget 120 --gc-freeze
python experiments/14_performance/run.py --label final-optimised-labelmenus --budget 120 --menu-search auto
python experiments/14_performance/summarise.py --compare final-baseline final-optimised
```

`profile_group.py G25 --menu-search runs` prints the stage clock and the hottest functions for one group. cProfile inflates per-call costs. It made empty scan iterations look expensive when they were not (see the report), so confirm any conclusion with an unprofiled run.
