# Unison Frontend Design & Architecture Log

**Branch:** `frontend/ui` (worktree at `../Unison-frontend`, branched from `main` at `a4850c3`)  
**Status:** Live trips for the supervised trial (28 December 2026). The sections after the example trips record earlier exploration  
**Target Platform:** Progressive Web App (PWA) first, mobile-first (`390x844` baseline), installable on iOS and Android for real-device field testing ahead of any app store packaging.

---

## The live app

`src/live/` plans real trips against the [trial server](../engineering/19-trial-web-app.md). Run `python -m unison.web`, then `npm run dev`. It opens on **Go together**. The demo below is under **Trips → Example trips**.

| 2026-12-28 | Decision |
|---|---|
| **People, not routes, are the subject** | Each person keeps one colour on their face, their strand and the map. The logo's woven strands are now the main view: side by side while you share a train, apart where you part. |
| **Moments, not legs** | The story lists setting off, meeting, changing and parting, and leaves out what people do alone unless asked. Everyone's own steps are one tap away. |
| **Promises** | A companion requirement is a promise between named people. If it can't be kept the app says so; it is never quietly dropped. |
| **Everyone has a part** | Friends open their own link, say "I'm in", tap each step and see how the others are getting on. |

| **One link, not one typist** | The organiser gives only their own details. Friends scan or open one link and add themselves, and appear on everyone's screen as they join. |
| **One page from joining to arriving** | A person's link is the same throughout: waiting, agreeing, travelling. It opens with no signal. |
| **Calmer results** | "Balanced" reads "Best for everyone". The map is large when there is a plan and small behind a form. Warnings go on top only when there is something to warn about. |

## Example trips

Run `npm ci` and `npm run dev` in `frontend/`. Use the address printed by Vite. Run `npm run build` for the TypeScript and production build checks.

Choose one under **Trips**. The planning view opens with shared time, the group’s split or arrival summary, and your own departure, arrival and fare. Choose a traveller under **Group arrivals** for their itinerary. **Compare routes** shows the alternatives for this trip. On a narrow screen, scroll the panel below the map for the stop sequence. The target button refits the map.

These are illustrative fixtures. Lines follow mapped transit ways. Gaps at interchanges represent different boarding locations. Walking paths are not drawn. Times, fares, savings and the disruption choices are simulated. Only Balanced has a navigation preview. The other Soho routes have summaries only, so they omit individual itineraries and unprovided companion paths. The app makes no live routing or location requests. Map tiles still load from an external service.

### Demo map data

The active Leaflet view uses `demoMap.ts` and `demoShapes.ts`. The latter contains a small derived database of [OpenStreetMap](https://www.openstreetmap.org/copyright) route sections, © OpenStreetMap contributors, provided under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The generator records the relation and boundary node IDs. It checks the snapshot hash, way continuity and direction. OpenStreetMap may simplify tunnels or omit stop positions. These paths are for display only and have no effect on the planner. The old concept screens still have schematic data.

To rebuild, download the [19 December 2026 Greater London extract from Geofabrik](https://download.geofabrik.de/europe/united-kingdom/england/greater-london/greater-london-261219.osm.pbf) to `data/raw/greater-london.osm.pbf`. With `osmium==4.4.0` installed in a separate Python environment, run `python frontend/build_demo_shapes.py` at the repository root. The frontend needs neither Python nor the raw extract to run.

## 1. Confirmed Decisions

| Date | Decision | Rationale |
|---|---|---|
| 2026-12-19 | **PWA-first delivery** | Enables immediate testing on the founder's phone and frictionless no-account guest sharing (`UX-01`, `UX-02`), without prematurely locking into App Store / Play Store distribution. Native background-tracking evaluation remains gated under Engineering 7. |
| 2026-12-19 | **Clean, non-slop design discipline** | Avoid generic AI aesthetics (excessive gradients, neon glow, decorative badges, visual noise). Prioritise calm simplicity, honest progressive disclosure, and legible London transit semantics. |
| 2026-12-19 | **Parallel mock-data prototyping** | Build interactive prototypes using realistic London mock data (including complex multi-origin, cascading splits, unknown fares, fragile changes, and live reroute proposals) independently of Claude's Engineering 4 backend work. |
| 2026-12-19 | **Direction converged: Quiet Map** | Founder preferred Quiet Transit's clean aesthetic over Paper & Timetable, requested Map-First spatial visibility (routes + live companion locations), and asked to strip out wordiness/prose so routes read visually at a glance (line-pill chains + collapsed 1-line person rows). |
| 2026-12-19 | **Plain-English & Savings rules** | Ban routing jargon (`solo baseline`, `saving withheld`, `buffer`, `0m00s spare`). Show **overall group savings** and **per-person savings** on the individuals who save when money or time is saved vs. conventional solo trips; when neither is saved, state the timing/cost clearly without unnecessary savings chatter. |
| 2026-12-19 | **USP-first Quiet Map hierarchy** | Dropped earlier v1 concepts to iterate exclusively on **Quiet Map**. Lead with travelling together as the unmistakable hero (proportional Together vs. Solo ribbon, bold shared map corridor with "Together" callout, sold benefit pills), keeping individual solo tails compact and subordinate until tapped. |
| 2026-12-19 | **Creative Direction Studio (Real London Maps)** | Replaced schematic SVG map with real interactive **MapLibre GL JS** London basemaps (`Voyager`, `Dark Matter`, `Positron`) using authentic London station coordinates, GeoJSON shared/solo corridors, and clustered HTML avatar markers. Built three distinct non-generic brand identities (**Hearth**, **Nightline**, **Chorus**) centred on people travelling together, prominent individual fares, explicit subgroup clarity, and full live reroute consent (showing affected/unaffected members, pending approvals, and explicit decline outcomes). |
| 2026-12-19 | **Unified Inter Design System & 3-Second Principle** | Established one coherent font family (**Inter**) with no mixed display/mono/all-caps styles; eliminated pill-soup, cramped mini-cards, horizontal scrollbars, and unexplained progress bars; switched map engine to **Leaflet** with reliable Carto tiles and non-overlapping markers; rewrote all copy for tired friends heading home after a night out (plain English, transparent timing explanations like `19:32–19:58 including 5 min change`, conversational live updates); exploring **Urban blue**, **Soft violet**, and **Warm charcoal** colour directions. |
| 2026-12-19 | **Visual-First Journey Graphic & Scannable Live Choice** | Shifted from prose descriptions to visual-first communication: central SVG united-to-fork / merge diagram using authentic TfL line colours + Tube/Rail/Bus icons, immediate trade-off stats on every category tab, prominent `Start journey` CTA, and ultra-scannable side-by-side live `Wait (+5 min)` vs `Continue (+0 min)` cards. Fixed mock consistency so `Most together` (40 min) is always ≥ `Cheapest` (34 min) and logged the category monotonicity check for backend integration. |
| 2026-12-19 | **Three-Experience Navigation Architecture & Verified Map Tiles** | Rebuilt IA around three distinct, single-purpose experiences: **(1) Planning together** (map-first with authentic TfL line colours, consistent 3-metric tabs `together · delta · your fare`, station-labelled visual spine, sticky `Start journey` + `Details` footer), **(2) Navigating together** (zoomed live guidance: active line, next stop, companion separation milestone, onward instruction, plus interactive missed-train decision), and **(3) Viewing journey details** (person selector `Alex (You)` / friends so you view one personal itinerary at a time). Diagnosed Carto's 2049-byte blank watermark tiles and replaced them with verified **ArcGIS World Topo** tiles (`26 KB` real London streets, parks, and River Thames). |
| 2026-12-19 | **Comprehension Over Compactness (UX Law #1)** | Never abbreviate numbers into cryptic notation (`14m · +2m`, `19:03 (+2 min)`). Every number carries its clear meaning and reference point (`14 min together · 2 min extra travel · £3.40`, `Extra travel is compared with your fastest independent journey`, `19:03 — 2 min later than travelling alone`). Deduplicate identical category winners (`Balanced · Also cheapest`). Hide desktop scrollbars inside the mobile frame; zoom map tightly onto the active corridor with named friend status pins. |
| 2026-12-19 | **Progressive Route Comparison & Dynamic Fare Savings** | Show only the selected `Balanced` (Recommended) summary by default (`Total journey`, `Time together`, `Your fare`, extra travel, honest fare/saving status) with `Compare other routes` revealing alternatives on demand — giving the map and route timeline proper room. Every route comparison includes all 5 metrics (`total journey time`, `time together`, `individual fare`, `extra travel vs solo`, and `verified savings vs solo`) computed dynamically via `computeFareComparison` against each person's actual independent-route fare. |
| 2026-12-19 | **Visual Direction Confirmed (Warm Charcoal + Continuous Details)** | Founder confirmed the **Warm charcoal** aesthetic and three-experience architecture. Added a **transport summary** (line chips + `trains · changes · walking min`), rebuilt Journey Details as **one continuous timeline** (embedding social join/separation events *inside* the vehicle leg when you stay aboard, plus expandable intermediate stops and prominent arrival time), added remaining journey duration to Active Navigation, and aligned map labels inward to eliminate screen-edge clipping. |

---

## 2. Design Explorations (In Review)

Three genuinely distinct visual + mental-model concepts built for side-by-side comparison before locking the design system and screen inventory:

1. **Concept 1 — "Paper & Timetable" (Schematic Metro-River Mental Model)**
   - **Visual language:** Warm off-white paper (`#F7F6F2`), slate ink, crisp hairline borders, tabular numerals, single restrained cobalt signal accent (`#1A56DB`), authentic TfL line badges.
   - **Mental model:** Leads with a schematic **branching metro-river diagram** showing how people converge and separate over time, with an optional map toggle.
   - **Goal:** Effortless clarity for multi-split groups (2–12 people) and honest side-by-side comparisons.

2. **Concept 2 — "Quiet Transit" (Calm Card & Conversational Plain-English Mental Model)**
   - **Visual language:** Soft neutral daylight canvas (`#FFFFFF` / `#F4F5F7`), subtle person-colour dots (up to 12 harmonious hues), generous whitespace, zero jargon.
   - **Mental model:** Leads with **human-readable narrative cards** (*"Leave together at 19:32 · Maya hops off at London Bridge · 21 min together"*), revealing exact timetables, individual deltas, and fares only when tapped.
   - **Goal:** Feels as simple as texting a friend, while keeping full accuracy one tap away.

3. **Concept 3 — "London Map-First" (Live Map + 3-Detent Bottom Sheet Mental Model)**
   - **Visual language:** Muted architectural London cartography (parks, Thames, rail corridors) with high-contrast route strokes, dark-capable bottom sheet, and crisp transit pills.
   - **Mental model:** Leads with a **live geographic map** showing shared trunk vs. individual branches, paired with an interactive bottom sheet for category switching (`Balanced`, `Fastest`, `Cheapest`, `Max Together`) and traveller filtering.
   - **Goal:** Immediate spatial intuition and direct continuity into live navigation (`NAV-01`–`NAV-10`).

---

## 3. Confirmed Product Feature Coverage Matrix

Tracks every confirmed requirement family from `docs/product-discovery/06-requirements-register.md` as screens are designed and approved:

| Area | Requirements | Planned Surface | Status |
|---|---|---|---|
| **Group patterns & size** | `GRP-01`–`GRP-08`, `GRP-14` | Group Trip Builder (2–12 people, mixed origins/destinations, staggered joins, subgroups) | Pending direction sign-off |
| **Companions & conflicts** | `GRP-09`–`GRP-11` | Companion lock selector, escort toggle, conflict explanation + relaxation sheet | Pending direction sign-off |
| **Recommendations & honesty** | `OPT-01`–`OPT-14`, `GRP-12` | Results view (`Balanced` default, `Fastest`, `Cheapest`, `Max Together`, expandable alternatives, separate fallback, withheld fares, fragile warnings) | Pending direction sign-off |
| **Guest vs. linked party** | `UX-01`–`UX-07` | No-account planner + shareable plan card; linked party invite, live progress & post-split ETAs | Pending direction sign-off |
| **Live navigation & consent** | `NAV-01`–`NAV-10` | Active Trip navigator, upcoming alighting/split alerts, manual recovery ("still onboard" / "got off"), affected-member reroute approval | Pending direction sign-off |
| **London multimodal scope** | `SCP-01`–`SCP-04` | Underground, Overground, Elizabeth line, National Rail, DLR, Bus, Walking | Pending direction sign-off |

---

## 4. Open Questions

- Preferred visual direction / hybrid from the three live concepts.
- Preferred primary mental model for collective route results (schematic river vs. plain-English cards vs. map + sheet).
- Light-first vs. adaptive light/dark default for evening London travel.
