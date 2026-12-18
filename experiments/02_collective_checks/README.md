# Experiment 02 · London replication and data checks

Can the earlier collective improvements survive common-clock and interchange checks? See [the audit](../../docs/research/00-audit.md) and [recorded outputs](audit-results.txt). From repository root use Python 3.11+ without third-party packages.

```sh
python3 experiments/02_collective_checks/audit.py
```

To repeat the historical network query in isolation, copy the script to a fresh ignored directory and compare its result. The hard-coded date will age out of the planner. An unavailable date makes this replay impossible against the live endpoint. Preserve the original summary.

```sh
mkdir -p data/cache/repeat
cp experiments/01_london_split_point_probe/probe_split_points.py data/cache/repeat/
env -u TFL_APP_KEY python3 data/cache/repeat/probe_split_points.py
python3 experiments/02_collective_checks/audit.py data/cache/repeat/results/latest_summary.json
```

Powered by TfL Open Data. Contains OS data © Crown copyright and database rights 2016 and Geomni UK Map data © and database rights [2019]. See [repository notice](../../LICENSE).

## Reproduce the follow-up studies

From the repository root, CPython 3.12.16 on Linux in the original run. Standard library only. Synthetic checks, the historical audit and the saved summaries require no network. Do not disable assertions. Timings for external requests include this environment's network overhead.

```sh
exp=experiments/02_collective_checks
python3 -B "$exp/oracle.py"
```

For a fresh acquisition check provider terms and quotas first. Use a clean checkout so earlier captures stay intact. Raw inputs are large and intentionally excluded. Acquire only the inputs needed. The rail study needs only gb.zip. The two bus studies use the timetable, NaPTAN and local live captures. The dated national release may roll off. Compare hashes before treating two runs as identical.

```sh
mkdir -p data/raw data/cache
while read -r name url; do
  curl -fsSL -A 'UnisonTransitResearch/0.2 (+https://github.com/jarems421/unison)' "$url" -o "data/raw/$name" || break
  sleep 2
done < "$exp/acquisition.txt"
python3 -B "$exp/rail.py"
python3 -B "$exp/observe.py" > data/raw/obs.jsonl
python3 -B "$exp/snapshots.py"
python3 -B "$exp/bus_join.py"
python3 -B "$exp/live_check.py"
python3 -B "$exp/sequence_check.py" --fetch
python3 -B "$exp/supplement.py" --fetch
```

The last two commands reuse cached responses. Omit --fetch for local replay. A rejected request may require a new acquisition. The optional jp.zip digest refers to the obsolete CDN archive in [the supply study](../../docs/research/03-london-data.md). It is unnecessary for routing. Keep data/raw and data/cache local. The retained [observation log](observations.jsonl) contains aggregates and payload hashes only. Recomputing the joins and revisions requires a new capture or lawful access to the matching raw inputs. The probe preserves one incorrect stop as a control. Fresh responses will differ.

| Question | Method and output | Interpretation |
|---|---|---|
| Do static IDs join? | [Snapshots](snapshot-results.txt), [bus](bus-results.txt), [route sequence](sequence-results.txt) | Border areas repair most omissions. Check route membership independently. |
| Can a prediction identify a scheduled run? | [Revisions](live-results.txt) and per-sweep code checks in snapshots | [Live data](../../docs/research/04-live-data.md) documents the failed literal join and overnight bias. |
| Does a split survive transfers and pricing? | [Public station comparisons](supplement-results.txt), prices in pence for journeys, pounds for FareTo | [Fares](../../docs/research/05-fares.md) and [evaluation](../../docs/research/09-evaluation.md) |
| What do short menus lose? | [Dated trains](train-results.txt) and [synthetic assignments](oracle-results.txt) | [Bounded comparisons](../../docs/research/09-evaluation.md) |

Contains public sector information licensed under the Open Government Licence v3.0. [GB Transit release credits](https://github.com/planarnetwork/gb-transit/releases/download/feed-2026-12-17/feed-meta.json). No raw timetable, personal trace or service credential is included.
