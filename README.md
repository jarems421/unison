# Unison

**Collective public-transport journey planning: find the best way for a group to travel, together for as long as it is worth it.**

> **Research prototype.** The London CLI finds shared journeys on a dated timetable. Every journey it reports is independently replayed against the timetable, and each traveller sees their extra time, saving (or why it is withheld), their tightest change and any fragile change. [Engineering 2](docs/engineering/03-journey-integrity.md) fixed the defects the [independent review](docs/engineering/02-independent-review.md) found, and [Engineering 2.1](docs/engineering/04-integrity-closure.md) closed those found by a second review. [Engineering 3](docs/engineering/05-credible-inputs.md) checked the inputs against TfL: two timetable defects fixed, fares verified against TfL's official fares, and walking and interchange times based on measured paths and TfL planner evidence. [Engineering 4](docs/engineering/07-collective-scale.md) made group planning fast: all 30 benchmark groups finish within a 120 s budget (median 2.9 s, slowest 67 s, against 22 groups and a 33 s median before), with every recommendation still replayed. [Engineering 4.5](docs/engineering/12-engineering-4-5-report.md) fixed the defects a third review found: false impossibility proofs, wrong instructions for riders who stay aboard, vague escort rules and lost alternatives. It checks the planner against a new independent event oracle, with no mismatch found on 880 synthetic scenarios. It adds explicit companion contracts, margins and stress tests, consented changes to an active plan and consumer views, plus an optional native combination kernel. With the kernel the 30 groups finish with a median of 1.7 s, a p90 of 8.1 s and a slowest of 23 s. [Engineering 4.6](docs/engineering/14-engineering-4-6-report.md) closes that review's findings. It adds a bounded trial service and its [frontend contract](docs/engineering/16-frontend-integration-contract.md). It also plans changes for slower walkers: in Balanced plans, 67 of 88 travellers keep every change with a minute more at each, against 47. Within-station change times are still unobserved, and walking paths and mixed TfL and National Rail fares are still uncertain; see the [roadmap](ROADMAP.md). A [trial web app](docs/engineering/19-trial-web-app.md) lets friends join from one link, plan a real timetabled journey together and agree to it. It shows TfL's line status but does not reroute. It is for supervised trials, not a public service yet.

## The idea

Journey planners optimise one person going from A to B. Groups leaving the same pub, gig or office for different homes have to coordinate by hand: *"let's both ride to Canada Water and split there"*. That is a guess. Unison searches the timetable jointly. It finds where to travel together and where to split. It shows what each person gives up compared with their fastest route. It also finds shared options that no individual search would return, because each person's part of them is slightly slower.

The confirmed product scope ([decision register](docs/product-discovery/09-decision-and-traceability-register.md)) covers groups of 2–12, all four origin/destination patterns (one origin to many homes, many to one, mixed, same to same), explicit companions, live re-planning with consent, and London first, then the Midlands.

## What exists today

* A London evening snapshot with 21,909 stops, 47,327 trips and 1.7 million connections. It combines TfL TransXChange, GB Transit rail GTFS, NaPTAN and TfL station data.
* Earliest-arrival scans and profiles for individual comparisons. Seeded tests compare small scheduled journeys with exhaustive enumeration.
* A split-tree search for 2–4 travellers starting together. It supports cascading splits and subgroups. Its objectives are individual arrivals and accompanied moving time. Backtracking restrictions and limited suffix choices can lose alternatives.
* Bounded menus for other patterns, joins and strict companions, built from exact journeys through each candidate shared run, and a beam-limited combination for groups of 5–12. A failed search can miss a feasible plan.
* A planner time budget: a search that runs out of time says so and claims nothing.
* Four explicit companion contracts (shared segment, final ride, station handoff, escort to the door), checked by planner and replay independently. A final gate holds every shown plan to independent comparator evidence.
* A bounded trial service (`unison.service`): dated requests against a pinned timetable, a queue, deadlines, cancellation, change times planned for slower walkers, and what missing each change costs.
* An independent raw-event oracle for small cases (`tests/oracle_events.py`), per-boarding margins and stress tests, consented changes to an active plan, and plain consumer views (`unison.projection`, schema `unison-result/1`).
* Provisional Balanced, Fastest, Cheapest and Maximum Time Together recommendations. Prices are estimates where available. The example below depends on an assumed three-minute interchange at Canada Water with no spare time.

```text
Balanced (S1: White City -> Peckham Rye + Deptford, 19:30)
  Both: Central 19:32 -> Bond Street, Jubilee 19:49 ->
  19:58 London Bridge: B alights for Southeastern 20:06 -> Deptford 20:12 (+0 min)
        A stays seated to Canada Water, Windrush 20:05 -> Peckham Rye 20:17 (+2 min)
  21 minutes together each; £8.20 combined
```

**Evidence from eight common-origin scenarios** ([Experiment 04](experiments/04_london_collective_validation/README.md))

* 15 of 19 traveller arrivals matched TfL to the minute across 18 distinct requests. The reasons for the differences remain open.
* The menu missed 178 arrival and sharing outcomes found by the tree. The tree missed one menu outcome.
* The original audit flagged no violations across 195 frontier plans. A [follow-up check](experiments/05_engineering_review/checks.py) showed it could accept disconnected rides. Engineering 2 replaced it with a request-to-destination replay. On the same eight scenarios that replay first rejected 21 candidates from a reconstruction defect; after the fix it rejects 0 of 187 ([Experiment 06](experiments/06_journey_integrity/README.md)). Engineering 2.1 made replay check shared intervals, coordination events, walking minima and each person's comparison as well. London plans did not change, but warnings now name every fragile change ([Experiment 07](experiments/07_integrity_closure/README.md)).

Read [Engineering 1](docs/engineering/01-routing-foundation.md) for the original build and [the review](docs/engineering/02-independent-review.md) for the evidence limits and reproducible defects.

## Quick start

Python 3.11+, standard library only.

```sh
python -m unison.ingestion.acquire        # download raw inputs listed in data/sources.txt (~200 MB)
python -m unison.cli build                # parse into data/processed/ (~70 s, cached)
python -m unison.cli plan --origin 940GZZLUWCY --destinations 910GPCKHMRY 910GDEPTFD --time 19:30
python -m unittest discover -s tests      # offline, deterministic, about 30 s
python -m unison.cli prepare --date 2027-01-12   # a trial day's timetable; then: python -m unison.web
python native/build.py                    # optional: the native combination kernel (needs rustc)
```

On Windows PowerShell set `$env:PYTHONPATH = "src;tests"` first (or `pip install -e .`). The planner is standard-library Python. The optional kernel speeds up large-group combination. It is checked against the Python reference by `tests/test_native_dp.py`, and `UNISON_NATIVE_DP=0` turns it off.

## Repository map

```text
src/unison/
  ingestion/   acquire, TransXChange, GTFS, NaPTAN, London fusion, snapshot cache, manifests
  routing/     exact.py (exact scans), split_tree.py (group splits),
               collective.py (planner), individual.py (menu search), oracle.py (brute force)
               witness.py (escort witnesses), native_dp.py (optional kernel adapter), budget.py
  validation.py (independent replay, final gate), comparison.py (per-person outcome), fares.py,
  recommendations.py, reliability.py (margins, stress tests), replanning.py (consented changes),
  projection.py (consumer views), cli.py, models.py
native/        unison_dp.rs (optional combination kernel) and build.py
tests/         seeded synthetic timetables; exactness checks against brute force; oracle_events.py
               (independent raw-event oracle) and scenario_adapter.py (planner against the oracle)
experiments/   01 TfL API probe · 02 research checks · 03 engine reuse · 04 London validation · 05 review probes · 06 integrity traces
               · 07 mutation check · 08 benchmark · 09 TfL comparator · 10 fares · 11 walking · 12 groups
               · 13 review checks · 14 performance · 15 robustness · 16 Engineering 4 review · 17 Engineering 4.5 evidence
docs/
  engineering/      what was built, validated and decided (start here)
  research/         research bank and roadmap that this phase implements
  product-discovery/ confirmed product decisions (authoritative scope)
  01-04, adr/       Phase 0 documents, kept as history; several claims withdrawn in research/10
data/sources.txt   input URLs; data/raw, data/processed, data/cache are gitignored
```

## Data and licences

Code: [MIT](LICENSE). Powered by TfL Open Data. Contains OS data © Crown copyright and database rights 2016 and Geomni UK Map data © and database rights [2019]. Contains public sector information licensed under the Open Government Licence v3.0 (DfT NaPTAN). National Rail timetable via the [GB Transit](https://github.com/planarnetwork/gb-transit) release: Rail Delivery Group (Rail Settlement Plan data licence), National Rail Enquiries Knowledgebase licence. No raw feed, credential or personal location is committed.
