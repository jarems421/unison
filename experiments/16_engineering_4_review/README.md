# Experiment 16 · independent Engineering 4 review

[Findings](../../docs/engineering/08-independent-review-engineering-4.md) · [Research](../../docs/research/14-collective-refinement.md) · [Performance](../../docs/research/15-rust-and-performance.md)

Pinned to `fb1bca1`, with an optional isolated `b4d833e` export. All scripts are diagnostics, outside the production import path. Run from the repository root. The lightweight checks and Rust fixtures work without a London build. The following examples use PowerShell.

~~~powershell
$env:PYTHONPATH = "src;tests"
$review = "experiments/16_engineering_4_review"
python "$review/contracts.py"
python "$review/compare.py"
python "$review/evidence.py"
~~~

* `contracts.py` prints counterexamples at the actual production functions. The two proxy rows isolate DP scoring. They are not offered as replayable routes. The comparison and event corruptions intentionally test whether the replay API rejects bad claims.
* `events.py` imports only the standard library. `compare.py` adapts raw fixtures independently to production and the event search. It prints counts and a few missing objective witnesses. See the [exact domain](../../docs/engineering/10-engineering-4-5-validation.md#independent-oracle). These diagnostic results include intentional discrepancies. Preserve the probes and promote counterexamples to assertions in 4.5.
* `evidence.py` recomputes completion, timing, CPU ratios, signature changes and sensitivity from saved Experiment 14 rows. Printed runtime summaries include time spent on stopped jobs. Use the original censored estimator for completion quantiles. The matched cohort includes the 21 groups with Balanced results. When traces exist this also compares every observed stage and writes `data/cache/review16/diff.json`.

## Optional London traces

Use the original trusted local v11 snapshot inputs for 2026-12-18, 17:00–24:00 and calibrated policy. Expected graph `london-2026-12-18-synd:3626dc20-gb:d6b3e1ed-in:bf63e420-full-w1020-1440-v11-acc180-stn180-pol:3b7a22a9`. The loader can rebuild if the cache is absent. No downloads are requested. Memory sampling in trace/service requires Windows x64. Each process builds an index. Run selectively, allowing minutes for London traces.

~~~powershell
python "$review/snapshot.py"
python "$review/service.py"
python "$review/trace.py" G21
python "$review/trace.py" G19:auto:runs G22:auto:runs:clean:safe G23:runs:clean G24:runs:clean:safe G27:runs G30:auto:runs
$srcCopy = Join-Path $env:TEMP ("review16-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $srcCopy
git archive --format=zip -o "$srcCopy/src.zip" b4d833e src
Expand-Archive -LiteralPath "$srcCopy/src.zip" -DestinationPath $srcCopy
python "$review/trace.py" G21:baseline --src "$srcCopy/src"
python "$review/evidence.py"
~~~

`snapshot.py` audits simultaneous ordering and counts edge evidence. It prints the profile exits for the three A anchors. `service.py` times staged loading, warm serial, simultaneous same-case requests and a 1 ms diagnostic. Memory samples are resident, peak resident and private committed MiB. Traces retain object summaries and perturb timings. Use the original Experiment 14 for performance comparisons.

`trace.py` uses the existing request builder and compiles instrumented copies of two functions in memory. Source anchors are deliberately pinned and asserted. No files in src or the registry are edited. Writes under ignored `data/cache/review16` replace earlier local traces of the same group and mode. Each call has a 180 s cooperative diagnostic budget. Discard incomplete traces. A plain G21 runs the following sequence. For selective intervention calls, include auto first in the same process when an old witness is required.

| Mode | Intervention |
|---|---|
| baseline | Run the actual corrected source export with its auto menus |
| auto | E4 label-menu control |
| runs | E4 default, also export grouped Balanced rows on DP cases |
| addA, addC, addAC | Append those old Balanced members after menu construction |
| peer | Try every eligible same-origin, same-ready peer prefix through an intermediate drop and a replayed earliest-arrival-tied suffix. Diagnostic only |
| clean | Enforce the existing baseline-conditioned revisit exclusion on menus before combination |
| safe | Combine peer then clean. The name is shorthand for the experiment and gives no safety guarantee |
| witness | Inject the complete old Balanced assignment before the existing history, replay, comparison and ranking gates |

Raw and retained journey records contain ordered trip:from-to rides, arrival, leave time, decision pence, attached pence and revisit flag. Raw rows may precede pricing and do not include separately appended roomy siblings. Plans contain accompanied person-seconds, extra seconds in sorted member order and each person's rides. Differences use traveller, rides and arrival for journey sets and all three plan fields for combined sets. This collapses equivalent projections, including potentially different walks. Output arrays are left-only, common and right-only, with label/baseline → runs and runs → intervention. The trace records every observed option, proxy, combined candidate, valid candidate and returned frontier under this projection. It does not enumerate the infeasibly large full London products.

## Native experiment without a graph

Requires an installed Rust compiler. No Cargo dependencies. Run the Python code from fb1bca1.

~~~powershell
$exe = Join-Path $env:TEMP ("review16-" + [guid]::NewGuid().ToString() + ".exe")
rustc -O "$review/kernel.rs" -o $exe
python "$review/paired.py" $exe G21 G23 G24
python "$review/random_rows.py" $exe
~~~

The frozen numeric inputs in `fixtures` are prepared Balanced rows, with no station, trip, address or user IDs. `trace.py` produces equivalent .in files locally. The adjacent JSON files retain only the original Python score, selection, trace timing and Balanced layer counts. A line-ending conversion changes byte counts but no values. Each .in starts with layer count, class count and cap, then duration and final layer per class. Each layer gives row count followed by rows of option ID, local gain, delay, historical proxy fare, hit count and (class, rider count) pairs. This reproduces the existing pricing defect and must never become a new policy. The kernel expects trusted fixture input and at most 12 layers.

`paired.py` executes the extracted E4 transition loop and the compiled program twice each. It asserts layer sizes, choices and score against the frozen reference and prints case, implementation, bytes, class count, wall and Python CPU or native internal seconds. `evidence.py $exe` optionally checks regenerated local inputs three times. Rust timings are experimental, machine-dependent and exclude Python row extraction. No compiled artefact, production dependency or native runtime path is installed by this review.
