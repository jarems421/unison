# Experiment 18 · Independent Engineering 4.5 validation

[Review, severity and closure plan](../../docs/engineering/13-independent-review-engineering-4-5.md) · 865f1fb · Windows x64 · Python 3.13.15 · 20 December 2026

Run from the repository root in PowerShell. The synthetic probes use the standard library and repository modules. London requires the existing Experiment 17 snapshot. The optional local DLL was present. rustc was absent from PATH, so this run establishes behaviour of the local binary and does not verify its build provenance.

```powershell
$env:PYTHONPATH='src;tests'
python -m unittest discover -s tests
python experiments/18_independent_review/audit.py --sweep --ledger
python experiments/17_engineering_4_5/witness_check.py G21 auto
$env:UNISON_NATIVE_DP='1'
1,2 | ForEach-Object {
  python experiments/18_independent_review/london.py --label independent --repeat $_ --gc-freeze --only G02,G20,G21,G24
}
$env:UNISON_NATIVE_DP='0'
python experiments/18_independent_review/london.py --label review-python --gc-freeze --only G02,G20,G21
Remove-Item Env:UNISON_NATIVE_DP
```

The London wrapper redirects the runner's ledger to a temporary file. Measurements used the same runpy redirection to a separate file and subsequent comparison. The original ledger stays unchanged. Use the default registry without trace. Compare graph, source and category dictionaries, including actions and outcomes. Timings are process-local wall milliseconds excluding graph load.

## Fresh evidence

* 273 tests in 40.483 s, one expected failure (Example A prefers zero delay). Native tests ran. No unexpected failure. A green suite coexists with the following new reproductions.
* audit.py without flags prints C1–C4. Expect ok and one admissible combination for incompatible deliveries, a through action missing both companion events, ok then unreachable on reversed walks, and applied with B alone. These are observations of defects, not assertions that future builds should preserve them.
* Three distinct origins X/Y/Z on a single train towards W, all three required to share at least one second. Enumerate all 27 duration triples from {0, 1, 60}. The independent criterion is positive Z–W duration. All 18 feasible cases returned ok and the nine zero-tail cases returned proven conflict. No adapter mismatch. This isolates temporal boundaries without demonstrating arbitrary transfer completeness.
* Regenerated and compared the 880 training, regression and blind cases with scenario_adapter.compare. No flagged invalid, inadmissible, false proof, false unreachable or event error. Recall scored for 398, distributed 7/162/128/101 for sizes 1/2/3/4 and zero above four. 296 scored scenarios had any admissible combination. Sixteen missed at least one frontier vector. Of 299 cases with locks, 144 scored. Of 43 with links, 24 scored. None supplied an explicit prohibited list. Closed-world absence of a same-stop edge still occurs.
* oracle_events.py is implementation-independent in imports and enumerates action words. It shares contract assumptions, particularly duration-only delivery. The adapter reduces access and destination to one each, does not pass a continuous measure, deduplicates action words, skips some inadmissibility checks by status and returns early on unsupported cases. It compares arrival and accompanied vectors and internal events. It cannot certify UI, pricing, consent or the full product order. Large products and unreachable cases are distinct from complete joint recall. A missing vector need not pass the worthwhile policy.
* G21 auto witness rerun returned frontier size 32, retained both 3,540 badges, and passed the older 8,040 and 5,676 plans through the gate without either dominating a current recommendation. This uses the project's checker and its dominance definition. It is separate from the raw-event experiment.

| Group | Native 1 | Native 2 | Python | Native preparation / kernel, first run |
|---|---:|---:|---:|---:|
| G02 | 3467 | 3527 | 3526 | no native calls |
| G20 | 1230 | 1171 | 1257 | 1.3 / 3.3 |
| G21 | 4791 | 4645 | 20903 | 1.8 / 1316.7 |
| G24 | 19793 | 19873 | — | 4.0 / 10399.9 |

All eleven category dictionaries matched e45-final. Both native runs matched its planner source and graph. Native peak working sets reached 1,416.6 and 1,415.7 MiB. The graph was london-2026-12-18-synd:3626dc20-gb:d6b3e1ed-in:bf63e420-full-w1020-1440-v11-acc180-stn180-pol:3b7a22a9. The G21 gain materially exceeds the repeat spread. Copy cost is tiny relative to G24 and G21. G20 provides little reason for further native work. G02 was first in a fresh process, so do not use it to estimate a warm median.

A separate smoke test of the final wrapper ran G20 first in a fresh process. It matched the archived graph, source and categories but took 4,117 ms, with 1.9 ms inside Rust. Request order matters when interpreting the table.

## Independent recount of stored evidence

The ledger option compares first repeats under runner prefix b60eae for e4-control and e45-final plus blind equivalents. Printed tuples are accompanied, continuous, total delay, maximum delay in seconds and fully priced group pence. These are category comparisons, not all-frontier proofs. New-only categories are excluded from paired tuples. No live feeds or altered registry requests were used.

* Both 30/30 within 120 s, no censoring. Status counts ok/separate/no plan changed from 21/7/2 to 22/6/2. Total CPU 246.703 to 113.108 s. Nearest-rank p50/p90/max 1.498/23.362/65.103 to 1.711/8.107/22.785 s. The conventional midpoint median is 1.842 to 1.718 s. Rank 27 of 30 is fourth slowest, despite the report's wording.
* Median paired wall ratios for groups up to three and four are 1.197 (22) and 1.190 (26). For up to four, median individual stage 769 to 827 ms, final gate 12 ms on the new version. These medians do not decompose the regression. No fixed-menu isolation. Profile representative warm slow cases before changing menus.
* Experiment 17 service evidence, not independently load-tested here, reports thread contention, four G20 calls in 3.9 s versus one in 0.9 s, 8 s last queue wait, 420 ms Python beam gap, and cancellation inside native calls in 44–101 ms. A successful cancellation test cannot establish memory-model safety. Full collections cost about 3 s there. Use [gc.freeze](https://docs.python.org/3.13/library/gc.html#gc.freeze) after loading and before serving on this runtime, measure again per deployment, and retire old generations. Freezing is a latency control, not a routing requirement. At the observed peak, two independent processes imply roughly 2.8 GiB before other services and reserve. Actual Linux sharing, hosting prices and sustainable throughput remain unmeasured.

## Native boundary and limits

The Rust loop receives prepared rows, packs two-bit occupancies, expires unused classes and uses strict score improvement with stable beam ordering. It implements the same four floating proxies as collective._combine_layers_dp. Search, menu construction, final scoring and replay remain Python. Existing tests compare choices, cuts and selected counters, including multiple words and concurrency. They do not prove numerical equivalence on unbounded integers.

The audit compares a zero-gain row against a positive local gain with zero delay and fare. All objectives choose row 1 at gain 1. At 2**63 ctypes converts to signed i64 and all choose row 0, contrary to each Python formula. This is a deliberately out-of-domain prepared row, with no evidence of a London discrepancy. Bound all inputs and intermediates, including sums, before crossing the ABI. Rust checks some offsets and counts but cannot infer buffer lengths from raw pointers. Keep the interface internal. Test ties, class expiry, integer limits, malformed library loading and a safe cancellation mechanism on the intended release build.

No fresh full Engineering 4 checkout, full London sweep, full historical witness matrix, mutation rerun, Linux installation, live timetable audit or passenger trial was performed. The historical comparisons rely on stored rows and the report where identified. This experiment cannot establish universal recall, empirical transfer reliability or platform-independent speed.
