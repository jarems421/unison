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
