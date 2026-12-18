# Instructions for AI Development Agents (`AGENTS.md`)

When operating in this repository, adhere strictly to the following rules:

## 1. Phase Awareness & Scope Discipline

- Check [`ROADMAP.md`](ROADMAP.md) and [`docs/04-proposed-architecture-and-direction.md`](docs/04-proposed-architecture-and-direction.md) before introducing new modules or dependencies.
- Do **not** scaffold speculative microservices, premature frontend boilerplate, unused database schemas, or heavy dependency trees ahead of the current phase.
- Keep **collective / shared journey optimisation (`1 -> N` and hierarchical group splitting)** at the centre of every design decision. Do not dilute focus into building a generic `1 -> 1` transit app clone.

## 2. Privacy, Security & Secret Hygiene

- **Secrets:** Never commit `.env` files, API keys (`TFL_APP_KEY`, `BODS_API_KEY`, `RAIL_DATA_API_KEY`), or credentials. Load all keys exclusively from environment variables.
- **Personal Locations:** Never record or commit real personal home addresses, residential postcodes, or private user location traces in code comments, documentation, commit messages, or test fixtures. Frame all examples impersonally using public transit stations or synthetic coordinates.
- **Bulk Transit Feeds:** Do not commit raw GTFS, TransXChange (`.xml`), CIF, or OpenStreetMap (`.osm.pbf`) archives to Git. Store downloaded feeds under gitignored `data/raw/` and `data/processed/` paths and provide deterministic download/build scripts instead.

## 3. Technical & Algorithmic Standards

- **Separate Fact From Assumption:** Whenever documenting benchmarks, API behaviours, fare rules, or routing accuracy, clearly separate empirically verified results from unverified assumptions.
- **UK Transit Data Realities:**
  - Do not assume Transport for London publishes a single official all-modes GTFS feed; TfL static schedules are published primarily as TransXChange XML (`journey-planner-timetables.zip`), BODS covers buses (TransXChange / GTFS), and National Rail heavy-rail schedules come from Rail Delivery Group / Rail Data Marketplace (CIF / DTD), stitched via **NaPTAN** stop identifiers.
  - Do not rely on HTTP stitching of TfL `/Journey/JourneyResults` for production split-point search (see [`docs/adr/0001-in-memory-timetable-vs-api-stitching.md`](docs/adr/0001-in-memory-timetable-vs-api-stitching.md) and [`experiments/01_london_split_point_probe/README.md`](experiments/01_london_split_point_probe/README.md)).
  - In TfL Unified API probes, always send an explicit `User-Agent` header (default `Python-urllib` headers are rejected with HTTP 403 by TfL's CDN/WAF) and pass `icsId` or explicit ATCO codes rather than `HUB*` IDs to `/Journey/JourneyResults` (which misparses `HUB*` strings as free-text disambiguation queries returning HTTP 300).
- **Deterministic Testing:** Timetable routing logic must be tested against fixed, synthetic or snapshot micro-timetables so unit tests remain fast, offline, and deterministic.
