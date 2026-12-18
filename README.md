# Unison

**Collective public-transport journey planning for groups leaving the same place for different destinations.**

> *Status: Phase 0 — Discovery, Empirical Feasibility & Architectural Foundation*

---

## The Problem

Existing journey planners optimise strictly for **individuals (`1 -> 1`)**: moving one traveller from one origin to one destination. Even "meet in the middle" tools only solve **convergent venue selection (`N -> 1`)**.

In everyday city life, friends, partners, colleagues, and families constantly leave a shared location—a dinner, pub, gig, office, or match—heading home to different neighbourhoods. People *want* to travel together for part or most of the way home, so they rely on rough mental heuristics (*"Let's both ride to Canada Water and split there"*).

Neither passive overlap of individual routes nor human intuition finds the best collective journey. On real London timetables ([Experiment 01](experiments/01_london_split_point_probe/README.md)):

- **Zero-overlap blindness:** Three friends leaving **King's Cross St Pancras** for **Brixton**, **Clapham Common**, and **Herne Hill** share **0 minutes together** under independent fastest-duration routing because the Herne Hill traveller is sent via Farringdon/Thameslink. A **2-stage hierarchical split** (`Victoria line together to Stockwell` $\to$ `Brixton` + `Bus 196`) keeps the trio together for **70–100% of their journeys**, incurs **0 minutes delay** for Brixton and Clapham Common, gets the Herne Hill traveller home **6 minutes earlier on the wall clock** (`19:58` vs `20:04`), and costs **£0.15 less**.
- **Dominated human heuristics:** Leaving **White City** for **Peckham Rye** and **Deptford**, staying together one stop past Canada Water to **Surrey Quays** on the Windrush line boosts shared travel from **30 min to 35 min (~75% of the trip)** with **+0 min delay** to Peckham Rye and equal or faster onward connections to Deptford—while orbital Overground alternatives with pink route-validator taps cut uncapped single fares down to **£2.20**.

---

## Vision & Core Principles

Unison models collective dispersal as a multi-criteria **Time-Dependent Directed Steiner Arborescence** problem over real public-transport timetables:

- **Active Collective Discovery:** Finds parallel-corridor substitutions, downstream split extensions, orbital/Zone-1-free routes, asymmetric late-night accompaniments (*"ride them home"*), and multi-stage hierarchical splits for groups of $k \in \{2, \dots, 6\}$.
- **Individual Guardrails:** Maximises quality-weighted shared travel time while respecting each person's configurable detour cap, fare preferences (Oyster/Contactless zones, pink readers, daily capping), walking limits, and step-free needs.
- **London First, Region-Agnostic Core:** Built initially for Greater London's multi-modal network (Tube, Overground, Elizabeth line, DLR, National Rail, Buses, Trams, Walking), over a canonical GTFS + pluggable `FarePolicy` boundary designed to expand across the UK and international cities.
- **Evidence-Based Engineering:** Every architectural commitment is preceded by focused empirical verification on real transport data.

---

## Repository Structure

```text
├── README.md                                     # Project overview and quick navigation
├── ROADMAP.md                                    # Evidence-gated phased development plan
├── CONTRIBUTING.md                               # Engineering, privacy, and data-licensing rules
├── AGENTS.md                                     # Operational guidelines for AI coding agents
├── LICENSE                                       # MIT software licence + OGL v3.0 data attribution
├── .env.example                                  # Optional API key environment variable template
├── docs/
│   ├── 01-product-vision-and-critique.md         # Product vision, UX model & independent critique
│   ├── 02-feasibility-and-landscape.md           # UK/London data, engines, real-time, costs & expansion
│   ├── 03-mathematical-formulation.md            # Steiner arborescence & CSA/RAPTOR/subset-DP design
│   ├── 04-proposed-architecture-and-direction.md # Proposed V1 architecture, risks & open decisions
│   └── adr/
│       ├── 0001-in-memory-timetable-vs-api-stitching.md
│       └── 0002-gtfs-canonical-ingestion-for-expansion.md
└── experiments/
    └── 01_london_split_point_probe/              # Live TfL Unified API split-point & stitching probe
        ├── README.md                             # Hypotheses, verified findings & API defect table
        ├── probe_split_points.py                 # Zero-dependency Python 3 reproduction script
        └── results/
            └── latest_summary.json               # Sanitized station-to-station empirical run output
```

---

## Reproducing Phase 0 Experiments

Phase 0 experiments require only **Python 3.11+** (zero third-party packages):

```bash
python experiments/01_london_split_point_probe/probe_split_points.py
```

By default, the script uses polite anonymous rate limiting against the live TfL Unified API. To run higher-rate sweeps, register a free key at the [TfL API Portal](https://api-portal.tfl.gov.uk/) and set `TFL_APP_KEY` in your environment (never commit `.env` files or keys).

---

## Data Attribution & Licensing

Code in this repository is licensed under the [MIT License](LICENSE).

Transport timetable and live API experiments are **Powered by TfL Open Data** and reference UK public sector datasets (**TfL**, **NaPTAN**, **DfT Bus Open Data Service**) licensed under the **Open Government Licence v3.0 (OGL v3.0)**, alongside **National Rail** open licensing frameworks.
