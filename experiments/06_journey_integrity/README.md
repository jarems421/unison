# Experiment 06 · Journey integrity traces

18 December 2026 · [Script](run_traces.py) · [Results](results/traces.json) · [Engineering 2 report](../../docs/engineering/03-journey-integrity.md)

> **Engineering 2.1 note.** The script's replay call originally omitted companion requirements and detour deadlines, so it could not catch a lock or deadline breach in a category winner. It now passes both. The saved results below come from the original call; [Experiment 07](../07_integrity_closure/README.md) reran everything with the corrected call and found no changes. "All statuses and Balanced plans are unchanged" covers Balanced only. S1 Cheapest did change (see the [Engineering 2 report](../../docs/engineering/03-journey-integrity.md)).

## Question

After the Engineering 2 fixes (rail links, replay gate, comparator, fare-class candidates, lock-preserving combination), do the London results still hold? Is every recommended journey followable, and what changes in what each traveller is told?

## Method

One rebuild of the London snapshot (schema v6, graph `london-2026-12-18-synd:3626dc20-gb:d6b3e1ed-in:a3e3dda2-full-w1020-1440-v6`), then:

* **Targeted traces:** S1 (reference case), S4 (tied baselines and fares), S5 (no worthwhile sharing) and S1 with a strict 20-minute companion requirement. Each category winner is replayed independently. "Before" is Experiment 04's saved result (Engineering 1 code).
* **Sweep:** the product planner once on every Experiment 04 scenario, recording status, replay counts and per-person Balanced outcomes.

The full Experiment 04 benchmark (menu-only vs tree, sensitivity variants) was deliberately not rerun: its expensive parts do not depend on these changes.

## Results

* **All 8 statuses and Balanced plans are unchanged.** 187 candidate plans replayed, 0 rejected.
* **The first sweep rejected 21 candidates** in S2, S3 and S7. That exposed a split-tree reconstruction defect: a same-stop change after leaving the group was missing its change step. It has been fixed.
* **S1:** both travellers are flagged fragile (0 s spare at Canada Water, 60 s at Bond Street; both assumed times). A saves £2.00, B £0.00.
* **S4:** the Forest Hill traveller's separate journey is now the direct 18:44 Southern train, the same one TfL returns. Our zone data cannot price it, so that traveller's saving is withheld.
* **Timing:** planner wall time 0.8–51 s (S3 slowest); S1 5.1 s warm.

See the Engineering 2 report for the before/after table.

## Limits

Scheduled data only, one evening, eight hand-chosen common-origin scenarios. Single runs on one Windows laptop. Interchange, walking and fare assumptions are unchanged from Engineering 1.

## Reproduce

```sh
python -m unison.cli build
python experiments/06_journey_integrity/run_traces.py
```
