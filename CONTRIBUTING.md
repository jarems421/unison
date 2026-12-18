# Contributing to Unison

Unison is built incrementally with an emphasis on mathematical correctness, empirical verification against real transport timetables, and operational simplicity.

## Engineering Principles

1. **Evidence Before Architecture:** Do not add frameworks, services, queues, or UI layers until the underlying routing or UX hypothesis has been validated with real transit data.
2. **Distinguish Verified Facts From Hypotheses:** In research notes, ADRs, and PR descriptions, explicitly label what has been empirically measured on real transport feeds versus what remains a theoretical model or assumption.
3. **Zero Private Data in Git:**
   - Never commit API keys, tokens, `.env` files, or credentials. Use `.env.example` for variable templates.
   - Never commit personal residential street addresses, postcodes, GPS traces, or personally identifiable journey histories. Use public station identifiers (NaPTAN ATCO codes, ICS codes, or CRS codes) and generic scenarios in tests, fixtures, and documentation.
4. **Respect Transit Open-Data Licences and Rate Limits:**
   - Include required UK Open Government Licence v3.0 (OGL v3.0), TfL Open Data, BODS, and National Rail attributions whenever publishing derived outputs or UI views.
   - Rate-limit scripts querying live APIs (such as the TfL Unified API) and cache responses locally under gitignored `data/cache/` directories during development.
5. **Simplicity Over Boilerplate:** Prefer small, self-contained modules with clear inputs, deterministic timetable snapshots for unit tests, and minimal third-party dependencies.

## Repository Layout

- `docs/` — Product vision, technical feasibility research, mathematical formulations, proposed architecture, and Architecture Decision Records (`docs/adr/`).
- `experiments/` — Self-contained, reproducible empirical experiments testing specific routing, data, or API hypotheses. Each experiment directory must include a `README.md` stating its hypothesis, methodology, verified findings, and reproduction command.
- `ROADMAP.md` — Phased development plan and validation gates.
- `AGENTS.md` — Specific operational rules for AI development agents working in this repository.

## Running Experiments

Experiments in Phase 0 use Python 3.11+ standard library modules so they can be verified cleanly without external package setup:

```bash
python experiments/01_london_split_point_probe/probe_split_points.py
```

Optionally export `TFL_APP_KEY` in your shell environment (never hardcoded) if running extended parameter sweeps.
