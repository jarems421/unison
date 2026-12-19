# Engineering 4.5 · performance architecture and Rust decision

[Review](../engineering/08-independent-review-engineering-4.md) · [Experiments and commands](../../experiments/16_engineering_4_review/README.md) · [Validation](../engineering/10-engineering-4-5-validation.md)

**Decision.** Keep Python as owner of request semantics, source evidence, recommendation policy, replay and reference algorithms. Fund a bounded Rust experiment for the large-product combiner after correcting eligibility and freezing the new reference. Keep split search and scans in Python until their own measured gates justify migration. A faster version of today's four winners would still lose G21.

## Where the time goes

First clean optimised Experiment 14 attempt per group on the pinned graph, seconds. These are wall-clock stages, including time spent allocating and collecting. Label counts in the previous report are secondary evidence.

| Group | Members | Total | Individual | Menus | Combination | Split |
|---|---:|---:|---:|---:|---:|---:|
| G21 | 6 | 14.91 | 2.14 | 0.31 | 12.42 | — |
| G22 | 8 | 31.00 | 2.68 | 0.28 | 27.96 | — |
| G23 | 10 | 24.38 | 2.88 | 0.35 | 21.10 | — |
| G24 | 12 | 64.41 | 7.14 | 0.45 | 56.75 | — |
| G27 | 3 | 67.02 | 1.11 | 0.31 | — | 65.51 |

G27 returns no plan found. A fresh trace reproduced 53 split outcomes, nine banned splits, four iterations and zero candidates for replay. The unconstrained tree does substantial work before the escort predicate filters the result. Speeding DP alone leaves this worst case almost untouched. Instrument time and counts per recursive block, label comparisons and bucket lengths, leaf cache, replay, rejection and retry. Check a required delivery witness before expanding irrelevant partitions, keeping conservative bounds. Measure G25 separately. Treat the report's 3.17 million G27 labels as a hypothesis about cost allocation until sampled stacks agree.

G24's nominal menu product is 7,689,510,985,728,000. The compressed DP's 25,000 cap applies **after** expansion. Balanced layer 7 alone crosses 25,000 states with 27 rows and emits 634,058 distinct keys before sorting. Layer 9 emits 600,463. Four separate objectives repeat incidence construction, hashing, arbitrary-precision bit updates, choice tuple construction and stable sorts. The mask is compact. The transient dictionary and predecessor allocations are large. Poor locality is plausible but no hardware cache-miss counters were taken.

First try the following in Python and reprofile on corrected menus.

* Remove inadmissible options before combination. Trace combination seconds in runs → clean were G21 11.25 → 8.47, G22 22.77 → 14.35, G23 24.45 → 10.71, G24 68.59 → 21.16. These are instrumented single observations under varying load. G24 peer expansion takes it back to 64.69. Count transitions as well as seconds.
* Build incidence and durations once, then derive objective-specific grouped rows. Delay path copying until a key improves. Use deterministic partial selection with original insertion ordinal for equal scores. A heap alone cannot safely evict keys whose best value may still change without preserving the required update and tie semantics. Compare streaming bounded top-k plus archived ordinals against materialise-and-sort.
* Order independent components to minimise live classes across layer cuts. Compare states and incumbents on unbounded products first. A beam changes under reordering. Preserve a stable reference order and qualify any quality change.
* For small Cartesian searches such as G19/G20, avoid building identical per-person comparisons and transfer explanations for thousands of products. Reuse validated member evidence and stream only after F5 is resolved. Never skip independent final replay.
* Profile long waits using CPU, wall, allocations, collections and queue age separately. One process-level freeze after fully initialising immutable data is worth testing. [Python's GC documentation](https://docs.python.org/3/library/gc.html#gc.freeze) describes moving tracked objects to a permanent generation. It does not make them immutable or share them across spawned processes. The recorded 11.3% total improvement is a separate runtime effect.

## Memory and concurrency

`service.py`, Windows x64, Python 3.13, new process with local v11 pickle already present. Clock starts after imports. File-system cache state uncontrolled. Columns are cumulative seconds, resident MiB, peak resident MiB and private committed MiB.

| Stage | Seconds | Resident | Peak | Private |
|---|---:|---:|---:|---:|
| Imports | 0 | 29.1 | 29.1 | 20.1 |
| Base object graph | 5.12 | 654.8 | 718.8 | 648.0 |
| Policy and boardable grid | 7.47 | 656.3 | 718.8 | 649.2 |
| Compiled index | 21.45 | 1200.9 | 1331.7 | 1194.1 |
| Compact arrays | 24.64 | 1282.6 | 1331.7 | 1276.9 |
| Three masks | 25.65 | 1288.1 | 1331.7 | 1282.5 |
| Audit, collect and freeze | 28.60 | 1288.1 | 1331.7 | 1282.5 |

G02 then took 0.483 s. This path excludes download, graph rebuild, import and transport time. Warm requests assume those costs already paid. In this run the process high-water set during index construction hides subsequent small requests. Allocator reuse means deltas are not retained-object sizes.

* The base object graph adds about 626 MiB. The compiled index adds about 545 MiB. `IndexedConnection` has a dictionary and points to a ride atom. With 1,636,535 connections, 48 shallow bytes each alone account for about 75 MiB, plus 26,184,688 bytes in two lists of references. Do not count shared objects twice. Shallow compact fields sum to about 83.5 MiB before nested data. Compact arrays today coexist with object representations.
* Fare masks add around 5.5 MiB resident. Lazy `compact` and mask creation mutate the shared index. Prebuild and publish a complete read-only generation. A second Python service process may duplicate nearly all private memory. Four at the measured idle private size imply about 5 GiB before request peaks, without assuming effective page sharing.
* In the instrumented G24 run, menus had 258 options, just seven replayed combinations and 53 unique replay members in Experiment 14. Trace working set around 1,290 MiB at menu completion grew to around 1,474 at one layer with process peak around 1,555. That difference includes transient states, sorted collections and retained arenas. It is not the byte size of candidate journeys. Quantify attribution with isolated stage allocation snapshots on smaller groups, native allocator counters and OS sampling. A Python heap trace alone misses native memory.
* Request-private data includes reach maps, profiles, viable sets, predecessor paths, history masks, locks, menus, occupancy tables, replay cache and comparisons. Bound bytes per request and cancel on unsafe growth with truthful incomplete status. Measure long-run retention after collection and cache eviction separately.

Two identical requests, prewarmed graph, barrier-synchronised threads versus serial pairs. Winner signatures and statuses matched, category outputs replayed. Wall seconds include the harness checks for pairs.

| Group | Serial pair | Concurrent pair | Concurrent planner times |
|---|---:|---:|---|
| G02 | 1.073 | 0.901 | 0.880, 0.886 |
| G17 | 2.145 | 2.196 | 2.165, 2.185 |
| G20 | 7.983 | 6.736 | 6.605, 6.732 |

One pair per case, overlapping other review work, no capacity claim. G20 concurrent process CPU was 6.72 s for 6.74 wall. G17 was 2.19 for 2.20. Per-user latency worsened. This is consistent with contention in Python bytecode. Separate processes can improve CPU utilisation at a substantial memory cost. A bounded shared native worker pool should be tested against both. Use one parallelism budget across requests and kernels. Avoid nested pools, mutable shared scratch and parallel objectives that multiply peak dictionaries.

### Serving and refresh

Retain one immutable, validated service-day snapshot per generation, including effective policy, transfer evidence, source hashes and call mappings. Prefer direct construction of contiguous arrays with offset tables for trip calls, links and transfers. Materialise rich journeys only for selected witnesses. Keep text and provenance in side tables and enough raw facts for an independent replay path. [MOTIS Nigiri](https://github.com/motis-project/nigiri) documents compact and memory-mapped vector-of-vectors containers. That is a useful storage precedent even if Unison retains its search semantics.

Test a small Python representation change first, such as slots and lazy secondary lists, against a direct packed build. If still memory-bound, version a read-only binary image with header, widths, endianness, checksums and validated offsets. Map it once per worker and measure proportional/shared pages on the deployment OS. Warm it before admission. Single-flight build using unique temporary paths, validate, atomically publish, pin outstanding jobs to the old version and retire after drain. The current `ingestion.snapshot.load_or_build_base_graph` uses a fixed .tmp per key. Concurrent builders can race. A private trusted local pickle is a development cache, unsuitable for an untrusted deployment input. Test corrupt image rejection, build contention, cold rollback and simultaneous old/new memory before enabling rotation.

## Prepared-row native experiment

[Source](../../experiments/16_engineering_4_review/kernel.rs) · [Paired runner](../../experiments/16_engineering_4_review/paired.py)

I compiled a dependency-free Rust stand-alone kernel using optimised rustc 1.100.1 on Windows GNU x86-64. It receives the actual Balanced grouped rows, class lifetimes and durations from E4. A stable vector stores states and paths, a hash map finds their indices and a word array carries two bits per class. I kept the original score expression, cap, strict improvement and stable tie behaviour. Each paired run checks every pre-cap layer count, final score and full choice vector against the traced original. Python executes the extracted original transition loop. Order Python, Rust, Rust, Python. Times are seconds.

| Case | Classes / input bytes | Python loop x2 | Rust inner x2 | Rust process including stdin and output x2 |
|---|---|---|---|---|
| G21 | 84 / 5687 | 3.618, 3.954 | 0.255, 0.281 | 0.266, 0.289 |
| G23 | 117 / 7626 | 6.222, 6.537 | 0.863, 0.841 | 0.872, 0.849 |
| G24 | 160 / 13315 | 14.481, 12.418 | 2.005, 1.983 | 2.014, 1.992 |

All matched. A second run from the frozen fixtures also matched. Its G24 Python times were 12.09 and 11.92 s and the two Rust processes took 2.01 and 1.96 s. The table uses Windows CRLF input sizes. The [randomised differential](../../experiments/16_engineering_4_review/random_rows.py) also matched 128 seeded small row sets including zero classes, word boundaries, multi-rider counts and small beams. All 64 untruncated cases matched direct Cartesian scoring. These test transition arithmetic independently of real journey semantics. The paired runner excludes common row preparation and file load. Process time includes decimal parsing, spawn and pipes. No PyO3 integration, locks corpus, cancellation, native peak measurement or corrected objective is claimed. The implementation also changes data layout, so this measures an implementable package of changes. Relative gains will shrink if cleaner menus reduce state width. Even a hypothetical free G24 combination on the original trace leaves about 7.66 s. The experiment supports testing a native boundary and gives no basis for promising subsecond group results.

## Migration decisions

Each candidate inherits the same deployment contract below. Benefits without measurements are hypotheses.

| Decision dimension | A · combination | B · individual bounds and scans | C · split expansion and dominance |
|---|---|---|---|
| 1. Scope | `routing/collective._combine_layers_dp` after row preparation | `routing/exact.forward_earliest, build_arrival_profile, traveller_bounds` together | `routing/split_tree._solve, _insert_stop, _insert_aboard, _pareto` by complete block |
| 2. Evidence | 12–57 s in four groups, matching prototype | G24 7.14 s individual including class work, compact representation already present | G27 split 65.51 s, repeated retries. Specific dominance fraction unknown |
| 3. Technique | Stable state arena, packed occupancy, delayed predecessors, bounded selection | Chronological array sweeps, touched-index scratch, witnessed reverse results | Arena IDs, resource buckets, word subset tests, memoised suffixes |
| 4. Layout | CSR row offsets, u32 option/class IDs, rider counts, checked durations, immutable objective data | Read-only integer timetable, masks, offsets, rule references and event order | Immutable graph handle plus typed block state, history words, continuation rights and back-pointers |
| 5. Interface | `combine(batch, limits, token) → choices, scores, counts, cut reasons` | `bounds_many(snapshot, starts, terminals, limits) → handles, witnesses, coverage` | `solve_block(snapshot, bounds, block, limits) → witness DAG, diagnostics` |
| 6. Crossing | Small input observed. One call per batch. No Python callbacks per state | Upload graph once. Returning all profile dictionaries would erase gains. Consume handles in batches | High cost if calling Python leaves or labels per extension. Keep whole recursion local |
| 7. Memory | Scratch per job. Prototype duplicates keys, measure peak before accepting | Share immutable pages. Avoid parallel copies of the Python index | Bound arena, memo and history bytes. Release on cancel |
| 8. Concurrency | Detach, serial objectives initially, parallel jobs under byte admission | Independent member batches, cap simultaneous scratch, prewarm once | Avoid nested recursive pools. Split independent requests first |
| 9. Benefit | Measured above for old Balanced. Corrected whole-plan gain unknown | Expected lower interpreter and marshalling cost only if packed throughout | Potential lower allocation and subset cost. No relief for irrelevant search |
| 10. Risks | Equal scores, truncation order, overflow, unknown fares and lock interactions | Lost reachable bit, links, simultaneous calls, masks and readiness | History unsoundness, changed ties, lock pruning, reconstruction mismatch |
| 11. Equivalence | All objectives, full/capped states, locked rows, witness and category identity, random products | Every reachable bound, predecessor replay, restricted versus full and raw events | Full history, all objective vectors, independent split/escort fixtures and memo on/off |
| 12. Deployment | Small optional extension, no graph ABI initially | Requires versioned lifetime-safe snapshot ABI and old-image rollback | Same ABI plus versioned action and resource encodings |
| 13. Complexity | Moderate. Keep scoring parameters single-sourced and reference loop executable | High. Dual graph lifecycles and two reachability implementations | Very high. Duplicates rapidly evolving semantics |
| 14. Verdict | Experimental priority after correctness. Ship only after paired end-to-end gain | Defer until post-reuse profiles and memory data justify | Defer. Reduce repeated work and measure residual hot paths first |

### Common deployment contract and rejected shortcuts

Use [PyO3's detached execution](https://pyo3.rs/main/parallelism) after validation and copying into owned immutable buffers, or a Rust-owned read-only object with a pinned lifetime. Reattach to build the small response. Never keep borrowed mutable Python buffers through detached work. Use checked sizes and indices, explicit signed time widths, deterministic traversal independent of hash iteration, cancellation token and monotonic remaining duration. Return typed invalid, cancelled, budget or resource errors. No partial proof. Compare scaled integers with legacy floating-point ties before changing arithmetic. A failed native invocation may retry the reference only within remaining budget and on the same snapshot.

Use an optional [Maturin wheel](https://www.maturin.rs/distribution.html), pinned Rust and dependency lock, CPython build matrix for the actual Linux service and Windows development, wheel install/offline smoke and a pure-Python switch. Establish manylinux compatibility in CI. No Rust toolchain on end-user phones is required for server-side routing. Monitor native version, decisions, wall/CPU, allocation peaks and mismatch rate. Shadow traffic only within the same consent and retention boundary.

* Python improvements win when they eliminate states entirely. Compare against corrected, optimised Python before accepting native maintenance. Cython or a compiled array loop could test scans cheaply, but irregular state dictionaries and graph lifetimes still need redesign. A C++ core could reuse timetable libraries at greater semantics and packaging cost. Reconsider if a maintained engine demonstrates full coverage including links and independent evidence.
* Do not port individual comparison calls, fare policy, text generation or replay to chase microseconds. A shared native validator would also weaken independence. A batched Pareto implementation becomes credible only after strict-order correction and measured dominance cost. Avoid an FFI call per pair.
* SIMD is plausible for flat mask intersections and history subset checks. Hash probes, divergent transfers and branch-heavy updates are poor initial targets. Inspect vectorisation and hardware counters on deployment hardware, keep a portable scalar path and require exact results. Avoid GPU or speculative distributed search for these irregular interactive jobs.
* Reuse immutable activation data, then request-local profiles and compatible connectors. A partial group change can invalidate incidence classes, grouped rows and winners for every traveller. The [plan](../engineering/09-engineering-4-5-plan.md) specifies invalidation and full-recompute verification.
