# Unison

**Collective public-transport journey planning: find the best way for a group to travel, together for as long as it is worth it.**

> Status: first engineering phase. A working London routing prototype on real timetables, validated against TfL's journey planner and against exhaustive search. Not a product yet: no app, no live data.

## The idea

Journey planners optimise one person going from A to B. Groups leaving the same pub, gig or office for different homes have to coordinate by hand: *"let's both ride to Canada Water and split there"*. That is a guess. Unison searches the timetable jointly. It finds where to travel together and where to split. It shows what each person gives up compared with their fastest route. It also finds shared options that no individual search would return, because each person's part of them is slightly slower.

The confirmed product scope ([decision register](docs/product-discovery/09-decision-and-traceability-register.md)) covers groups of 2–12, all four origin/destination patterns (one origin to many homes, many to one, mixed, same to same), explicit companions, live re-planning with consent, and London first, then the Midlands.

## What exists today

* **A dated, full-London timetable** built from official sources: TfL TransXChange (Underground, DLR, tram, every bus route), National Rail / Overground / Elizabeth line GTFS, NaPTAN and TfL station data. It is cached as a versioned snapshot: 21,909 stops, 47,327 trips and 1.7 M connections for an evening window. Every transfer carries its source and certainty (published, assumed, estimated or uncertain).
* **Exact earliest-arrival searches** with exact per-traveller arrival profiles. These give common-clock baselines: each person's earliest possible arrival from the moment they are ready. Each search takes about a second per traveller on full London in pure Python.
* **An exact split-tree solver.** For groups leaving one place together it finds every non-dominated way to ride together and split, including hierarchical splits (A,B,C → A | B,C → B | C). Plans are compared on each person's arrival and on the minutes spent riding together. Randomised tests check it against brute-force enumeration.
* **A heuristic menu solver** inherited from the first prototype. It covers the other origin/destination patterns, with joins and strict companions.
* **Provisional recommendations:** Balanced, Fastest, Cheapest and Maximum Time Together. They include per-person delay, whole-journey fare estimates with pink-reader prompts, and the honest "no worthwhile shared route" fallback.

```text
Balanced (S1: White City -> Peckham Rye + Deptford, 19:30)
  Both: Central 19:32 -> Bond Street, Jubilee 19:49 ->
  19:58 London Bridge: B alights for Southeastern 20:06 -> Deptford 20:12 (+0 min)
        A stays seated to Canada Water, Windrush 20:05 -> Peckham Rye 20:17 (+2 min)
  21 minutes together each; £8.20 combined
```

**Validated on eight London scenarios** ([Experiment 04](experiments/04_london_collective_validation/README.md)):

* 15 of 19 individual baselines match TfL's own journey planner to the minute. The rest differ only at interchanges Unison estimates.
* The exact solver found 178 non-dominated group plans that the earlier heuristic missed, including the recommended plan for the case above.
* There were zero physical violations across 195 audited plans.
* The biggest remaining uncertainty is interchange and walking times: one unmeasured minute at Canada Water changes the recommendation above.

The findings, including where earlier claims did not survive, are in [the engineering report](docs/engineering/01-routing-foundation.md).

## Quick start

Python 3.11+, standard library only.

```sh
python -m unison.ingestion.acquire        # download raw inputs listed in data/sources.txt (~200 MB)
python -m unison.cli build                # parse into data/processed/ (~70 s, cached)
python -m unison.cli plan --origin 940GZZLUWCY --destinations 910GPCKHMRY 910GDEPTFD --time 19:30
python -m unittest discover -s tests      # offline, deterministic, < 1 s
```

On Windows PowerShell set `$env:PYTHONPATH = "src"` first (or `pip install -e .`).

## Repository map

```text
src/unison/
  ingestion/   acquire, TransXChange, GTFS, NaPTAN, London fusion, snapshot cache, manifests
  routing/     exact.py (exact scans), split_tree.py (exact group solver),
               collective.py (planner), individual.py (menu search), oracle.py (brute force)
  fares.py, recommendations.py, validation.py, cli.py, models.py
tests/         seeded synthetic timetables; exactness checks against brute force
experiments/   01 TfL API probe · 02 research checks · 03 engine reuse · 04 London validation
docs/
  engineering/      what was built, validated and decided (start here)
  research/         research bank and roadmap that this phase implements
  product-discovery/ confirmed product decisions (authoritative scope)
  01-04, adr/       Phase 0 documents, kept as history; several claims withdrawn in research/10
data/sources.txt   input URLs; data/raw, data/processed, data/cache are gitignored
```

## Data and licences

Code: [MIT](LICENSE). Powered by TfL Open Data. Contains OS data © Crown copyright and database rights 2016 and Geomni UK Map data © and database rights [2019]. Contains public sector information licensed under the Open Government Licence v3.0 (DfT NaPTAN). National Rail timetable via the [GB Transit](https://github.com/planarnetwork/gb-transit) release: Rail Delivery Group (Rail Settlement Plan data licence), National Rail Enquiries Knowledgebase licence. No raw feed, credential or personal location is committed.
