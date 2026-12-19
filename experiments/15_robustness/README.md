# Experiment 15 · Do recommended plans survive slower changes?

19 December 2026 · [Analysis](analyse.py) · inputs: [Experiment 14 records](../14_performance/results/attempts.jsonl) · [Engineering 4 report](../../docs/engineering/07-collective-scale.md) §7

## Question

The review (Engineering 3, item A) asked that perturbations keep the chosen rides fixed and check whether the plan still works, separately from replanning. If every change in a recommended plan takes longer than the timetable model assumes, which members still make every connection, which plans still work for everyone, and which planned meetings still happen? Is travelling together less robust than each person's own fastest journey?

## Method

* **Inputs.** For every category winner in the Experiment 14 runs, the replayed spare seconds at every change and at every change where someone joins a companion; for comparison, each member's own earliest journey (their baseline). Only winners that replayed are counted.
* **Scenario.** Every change takes `d` seconds longer at once, for `d` = 1, 2, 3 and 5 minutes. A member survives if every change still has at least `d` spare; a plan survives if every member does; a meeting survives if every join does.
* **What it is not.** These are scenarios, not probabilities: no delay distribution is assumed (none is measured). A member who misses a change is counted as failing even when a later service would still get them home, and late vehicles, which can also help a connection, are not modelled. Replanning after a perturbation was measured in Experiment 12 (±60 s on interchange times).

## Results

Planner 8f594aa (`final-optimised`, 21 groups with a shared recommendation) and, for reference, the baseline 3aab9ee (`final-baseline`, 12 groups). Each cell is members / plans / meetings that still work when every change takes that much longer. "Own journeys" are the same members' own earliest journeys.

**Optimised planner (8f594aa)**

| Plans | Members | Changes (weakly evidenced) | Median tightest spare | +1 min | +2 min | +3 min | +5 min |
|---|---|---|---|---|---|---|---|
| Balanced (21) | 84 | 137 (128) | 0.6 min | 49% / 14% / 1 of 2 | 26% / 0% / 1 of 2 | 18% / 0% / 0 of 2 | 11% / 0% / 0 of 2 |
| Fastest (21) | 84 | 136 (127) | 1.0 min | 54% / 14% / 1 of 2 | 30% / 0% / 1 of 2 | 19% / 0% / 0 of 2 | 11% / 0% / 0 of 2 |
| Maximum Time Together (21) | 84 | 184 (175) | 0.4 min | 32% / 5% / 2 of 2 | 18% / 5% / 2 of 2 | 12% / 5% / 1 of 2 | 5% / 0% / 0 of 2 |
| Cheapest (10) | 38 | 68 (67) | 0.5 min | 32% / 10% / 1 of 2 | 21% / 0% / 1 of 2 | 8% / 0% / 0 of 2 | 3% / 0% / 0 of 2 |
| Own journeys (21 groups) | 84 | 117 (107) | 1.0 min | 55% / 24% / n/a | 26% / 0% / n/a | 18% / 0% / n/a | 11% / 0% / n/a |

**Baseline planner (3aab9ee)**, 12 groups: Balanced 50% / 8% at +1 min and 19% / 0% at +2 min; own journeys 45% / 8% and 17% / 0%.

## What this shows

* **Travelling together costs little robustness per person.** At +2 minutes, 26% of members on Balanced plans still make every change, the same share as on their own fastest journeys. Balanced adds about 20 changes across 84 members (137 against 117).
* **Maximum Time Together is the fragile category.** It has the most changes (184) and the least spare time (median 0.4 min), and only 32% of members survive one extra minute, against 55% on their own journeys. Its explanation should say so.
* **Almost no plan survives for everyone, and the same is true of separate travel.** Earliest-arrival routing takes the first feasible connection, so a typical change has well under a minute to spare, and 94% of these changes rest on estimated, assumed or straight-line times. The fragile warning cannot separate options when nearly everything is fragile (the review's point). Spare time on the changes that matter, shown to people, is more useful than a flag.
* **Planned meetings are rare here.** Only 2 winning plans include someone joining a companion, so this benchmark cannot say how often joins fail; it needs the converging-origin scenarios of roadmap 4.3.
* **Untested.** Delay distributions, late vehicles that help a connection, and recovery on a later service. Each needs measured interchange and running-time data (Engineering 3 recommendations 1 and 3; Engineering 6).
