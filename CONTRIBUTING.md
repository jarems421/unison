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

- `src/unison/` — Ingestion, routing, fares, recommendations and validation code; `tests/` holds deterministic unit tests on synthetic timetables.
- `docs/` — Product discovery (authoritative scope), research bank, engineering reports (`docs/engineering/`), Phase 0 documents and Architecture Decision Records (`docs/adr/`).
- `experiments/` — Self-contained, reproducible empirical experiments testing specific routing, data, or API hypotheses. Each experiment directory must include a `README.md` stating its hypothesis, methodology, verified findings, and reproduction command.
- `ROADMAP.md` — Phased development plan and validation gates.
- `AGENTS.md` — Specific operational rules for AI development agents working in this repository.

## Running Code, Tests and Experiments

Everything uses Python 3.11+ and the standard library only:

```bash
export PYTHONPATH=src                         # PowerShell: $env:PYTHONPATH = "src"
python -m unittest discover -s tests          # offline, deterministic
python -m unison.ingestion.acquire            # raw inputs into gitignored data/raw/
python -m unison.cli build                    # cached London snapshot in data/processed/
python experiments/04_london_collective_validation/run_validation.py
```

`src/unison/` holds the routing package (see the [engineering report](docs/engineering/01-routing-foundation.md)). Optionally export `TFL_APP_KEY` in your shell environment (never hardcoded) for extended TfL API sweeps.
