# Roadmap

Evidence-gated. Each step names what it must prove before the next one relies on it. The engineering sequence follows [research/11-roadmap](docs/research/11-roadmap.md); status and changes are recorded in [engineering/01-routing-foundation](docs/engineering/01-routing-foundation.md).

## Done

* **Phase 0 – discovery and probe.** Vision, critique, TfL API probe (Experiment 01). Several conclusions were later withdrawn ([research/10](docs/research/10-synthesis.md)).
* **Product discovery bank.** Confirmed scope: 2–12 travellers, four origin/destination patterns, strict companions, consented re-planning, London then Midlands.
* **Research bank** (twelve stages, Experiment 02). Common-clock baselines, data supply, fares, solver options and evaluation design.
* **Engineering 1 – routing foundation** (this branch). Corresponds to research assignments 1–2 and the start of 3:
  * Full-London dated snapshot (all Underground/DLR/tram/bus lines plus rail) with manifests, supersession of duplicate timetable versions and transfer provenance.
  * Exact earliest-arrival scans and profiles, an exact split-tree group solver, physical audits and a London validation suite (Experiment 04) compared with TfL's planner.
  * Engine reuse decision: keep the custom event-level search and use MOTIS as an independent comparator (Experiment 03).

## Next

**Engineering 2 – transfer truth and wider collective shapes.** See the report for the full brief.

1. Replace straight-line walks with an OSM footpath graph and add measured or published interchange times for the corridors Experiment 04 showed to be knife-edge (Canada Water, Victoria, Notting Hill Gate, London Bridge). Gate: the S1 Balanced plan stays stable under ±60 s on every assumed interchange it uses, or the result is shown as uncertain.
2. Extend exact search beyond one origin: different origins joining one train (k→1), and crossing companions, using the same event model. Gate: agreement with brute force on seeded fixtures, as for the split tree.
3. Independent engine check at scale: export the snapshot to GTFS and compare MOTIS individual arrivals with `routing.exact` on 100+ sampled origin–destination pairs. Gate: zero unexplained mismatches.
4. A 30–50 scenario benchmark stratified by pattern, party size, time of day and corridor, with held-out cases; a fare reconciliation pass against TfL FareTo for every supported fare class.

## Later (unchanged in intent, not yet scheduled)

* Preference evidence for Balanced with real groups (research assignment 4). The current rule is a placeholder.
* Live overlays and replay of real changes (assignment 5), then active-journey validation on devices (assignment 6).
* London coverage qualification (assignment 7), then a Midlands corridor audit.
* Performance work (compiled core, service shape) only after profiling shows where time goes. The current exact search runs in 2–22 s per query in Python, and the slow part is identified.
