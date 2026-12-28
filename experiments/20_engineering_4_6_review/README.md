# Experiment 20 · Review of Engineering 4.6

Reproduces the findings in [the review](../../docs/engineering/18-review-engineering-4-6.md). Run from the repository root with `PYTHONPATH="src;tests"` (`src:tests` outside Windows):

* `python experiments/20_engineering_4_6_review/audit.py` prints what the service does with malformed requests, a slow explanation and many answers (S1–S4). No timetable needed. On the code before the review it shows the worker thread dying.
* `python experiments/20_engineering_4_6_review/window_edge.py` shows missed-change facts near the end of the timetable (S5).

The regression tests are in `tests/test_service_robustness.py`, and mutations M111–M117 check that they bite.
