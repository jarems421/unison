# Experiment 07 · Integrity closure: London reruns and mutation check

18 December 2026 · [London reruns](run_closure.py) · [Mutation check](mutations.py) · [Results](results/) · [Engineering 2.1 report](../../docs/engineering/04-integrity-closure.md)

## Questions

1. After the Engineering 2.1 fixes, does anything change in what London travellers are told?
2. Does every category winner, not only Balanced, replay under the companion requirements and detour deadlines the planner used?
3. Would the test suite notice if any 2.1 rule regressed?

## Method

* **Snapshot.** The schema moved to v7 because a linked-trip row naming two stations is now quarantined. The snapshot was rebuilt once (131 s) and compared with the v6 graph: trips, calls, links, transfers, prohibitions and exception counts.
* **London reruns** (`run_closure.py`).
  * Experiment 06's traces: S1, S4, S5, and S1 with a strict 20-minute pair.
  * The product planner once on every Experiment 04 scenario.
  * Every category winner is replayed with constraints and deadlines.
  * "Before" is Experiment 06's saved result (Engineering 2 code). Traces are compared category by category and person by person (arrival, extra time, fares, saving, shared time, fragility, legs). The sweep compares statuses and Balanced, which is all Experiment 06 stored.
* **Mask audit (one-off).** The same 20 fare-class journeys for the eight scenarios were computed with 4eaa876 on v6 and with the current code on v7, counting movements that break their own mask.
* **Mutation check** (`mutations.py`). Each of 23 rules introduced or tightened in 2.1 is disabled in a temporary copy of `src/`, and the unit suite runs against it. A mutation is caught when any test fails.

## Results

* **Snapshot:** v7 is identical to v6 apart from the version tag: 47,327 trips, 53 links, 8,186 transfers, 0 prohibitions, same exception counts. The pinned rail feed has 3,150 linked rows and none names two stations.
* **Traces:** same statuses, and 0 changes in any category for any person in the compared fields (arrival, extra time, fares, saving, shared time, the fragile flag, legs).
* **Fragile warnings:** every fragile change is now named. In the sweep, 30 of 41 fragile person-rows across all categories have more than one (5 of 8 in Balanced); before, only the tightest was named. S1 Balanced A now also shows Bond Street (60 s, assumed). B's tightest-change label moved from Bond Street to London Bridge (both 60 s; tie broken by stop).
* **Sweep:** same statuses and Balanced plans in all eight scenarios. 187 candidates replayed, 0 rejected. Every category winner replays with its constraints and deadlines. Planner time 0.7–48 s (S3 slowest), against 0.8–51 s in Experiment 06.
* **Mask audit:** 0 of 20 fare-class journeys break their mask on either version. The ride-through defect did not affect these scenarios.
* **Mutations (later stages):** Engineering 3 added M24–M30 and Engineering 4 added M31–M51 ([report](../../docs/engineering/07-collective-scale.md) §8). On 8f594aa all 51 are caught, each by the test written for it (`results/mutations.json`).
* **Mutations:** 23/23 caught. The first run caught 16; the seven survivors showed missing tests, which were added (see the report, §4).
* **Found by the first rerun:** the first mask fix raised a KeyError in S1's first fare-class scan. Dropping a trip at a masked movement also dropped the boarding record an earlier ride needed. This was fixed before the reruns above.

None of the eight scenarios contains a traveller already aboard, a prohibited change, a linked row naming two stations or a ride-through fare-class journey. Unchanged London plans are therefore expected. The fixes are evidenced by synthetic tests, not by London.

## Limits

Scheduled data only, one evening, eight hand-chosen common-origin scenarios. Single runs on one Windows laptop. Interchange, walking and fare assumptions are unchanged.

## Reproduce

```sh
python -m unison.cli build
python experiments/07_integrity_closure/run_closure.py
python experiments/07_integrity_closure/mutations.py
```
