# Experiment 05 · Engineering review probes

18 December 2026 · [Probes](checks.py) · [Review](../../docs/engineering/02-independent-review.md) · [Engineering 2 report](../../docs/engineering/03-journey-integrity.md)

Read-only probes written for the independent review of revision `e25f31d`. They print observations rather than assert, so later fixes change their output.

| Probe | At review (e25f31d) | After Engineering 2 |
|---|---|---|
| Experiment 04 recount | 19 rows, 15 same minute, 18 distinct queries | Unchanged (reads saved results) |
| Disconnected rides O→X, Y→D | Accepted (no violations) | Rejected: "boards second without alighting or a change" |
| Already aboard at t=50 | `unreachable_traveller` | `ok`, arrives at X at 100 |
| Cheapest, rail 0–600 vs bus 60–660 | auto 440p, always 370p | 370p on both |
| A must ride with B (C early only) | Cartesian `ok`, compressed `infeasible_constraints` | `ok` on both |
| `--trusted-base`: six platform self-edges | 120 s `uncertain` (Purley, Sutton, Woking) | 240/240/240/240/300/300 s `published` |
| `--trusted-base`: retained links | 26 boundary-and-chronological, 27 not | 53 links, all same-station and chronological (26 continuation, 14 division, 13 join) |

The assertions of correct behaviour live in `tests/test_review_regressions.py`, `tests/test_replay.py` and `tests/test_rail_links.py`. Only run `--trusted-base` on a pickle you built locally.

```powershell
$env:PYTHONPATH = "src"
python experiments/05_engineering_review/checks.py
python experiments/05_engineering_review/checks.py --trusted-base data/processed/<your london-base pickle>
```
