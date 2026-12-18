# ADR 0002: Decouple UK Data Ingestion From the Core Solver via a Canonical GTFS + Pluggable Tariff Boundary

- **Status:** Proposed
- **Date:** 2026-12-18

## Context

Unison launches in Greater London, where public transport schedules are split across UK-specific formats:
- **TransXChange XML** (TfL Underground, Overground, DLR, Trams, River, Buses; BODS Buses)
- **ATOC / CIF** flat files (National Rail heavy-rail commuter services)
- **NaPTAN** stop identifiers (`ATCO` / `CRS` / `TIPLOC`)
- **London-specific fare rules** (Oyster/Contactless zones, Zone 1 default assumptions, Pink Card Reader route validators, National Rail mixed scales, £1.75 60-minute Bus Hopper).

However, the longer-term roadmap targets expansion across other UK regions and international cities, where **GTFS** and **GTFS-RT** are the universal standard and fare systems vary widely.

## Decision

Enforce a strict architectural boundary between **Region Ingestion Adapters** and the **Core Collective Solver**:

1. **Canonical Timetable & Footpath Schema:** The core solver accepts only normalized, region-agnostic timetable tables equivalent to **GTFS Schedule + OSM Footpaths + GTFS-RT trip updates** (`Stops`, `Routes`, `Trips`, `StopTimes`/Elementary Connections, `Transfers`, and `ServiceCalendars`).
2. **UK Ingestion Adapter (`adapters/uk/`):** Converts TfL TransXChange, BODS GTFS, and National Rail CIF feeds—stitched via NaPTAN parent/child station hierarchies and `tfl-stationdata-detailed` interchange timings—into the canonical timetable snapshot offline.
3. **Pluggable `FarePolicy` Interface:** Fare evaluation is injected as a modular policy (`LondonOysterFarePolicy`, `FlatFarePolicy`, `ZeroFarePolicy` fallback) operating on complete traveller leg sequences, zones/stations touched, and route-validator flags.

## Consequences

- **Positive:** Adding Manchester, Birmingham, or Edinburgh reuses the UK BODS + NaPTAN + National Rail adapter immediately; adding New York, Paris, or Berlin requires zero changes to the UK parser or the core solver—only pointing ingestion at official agency GTFS/GTFS-RT feeds and supplying (or deferring) a local `FarePolicy`.
- **Positive:** Enables unit testing the collective routing algorithms on tiny, deterministic synthetic GTFS fixtures.
- **Trade-off:** Requires careful preservation of London fare metadata (fare zones and pink-reader availability) as stop/station attributes inside the canonical stop table so `LondonOysterFarePolicy` has everything it needs without reaching back into raw TfL XML.
