# 05 — V1 scope, later scope and deferred decisions

This is the product target, not a claim that a release has been implemented, scheduled, or is already feasible across every feature.

## 1. V1 / initial public beta target (confirmed)

| Dimension | Scope |
|---|---|
| Geography | London first; focus on urban journeys. Make London genuinely useful before expanding. |
| Users | Couples, friendship groups and other everyday groups, residents and tourists. |
| Journey timing | Spontaneous and planned trips are both important. |
| Group size | Two to twelve people for collective journeys. |
| Origin/destination patterns | All four combinations (shared/different origins and shared/different destinations), including mixed groups. |
| Joining and splitting | Discover useful joining points, synchronized departures, separations and subgroups. |
| Companion constraints | Explicit preferred companion requirements and voluntary accompaniment; explain infeasible/conflicting constraints. |
| Route ranking | Balanced default plus fastest, cheapest and maximum-time-together alternatives; expanded alternatives in each category. |
| Efficiency | Account for individual and collective times, companionship, fares, walking and unnecessary transfers; competitive end-to-end journeys. |
| Fallback | Explain if no worthwhile shared route exists, then offer fastest separate routes. |
| Basic planning | Plan for the group without requiring an account or participation from everyone. |
| Advanced live party | Host invites authenticated users; planning with permissioned current locations and individual travel goals; personalised navigation and optional subgroup coordination. |
| Live navigation | Map/walking guidance, current location/direction when possible, live arrivals, upcoming stops, alighting notifications, missed-stop/wrong-vehicle detection, disruption alerts, manual recovery; see technical feasibility caveats in 04. |
| Dynamic changes | Confirm affected travellers' agreement before applying changes; recalculate from current state. |
| Companion progress | Continued journey progress and estimated arrivals, including after separation. |
| Individual routing | Required internally for baselines, independent portions and fallback; full standalone consumer mode follows group-first development. |

The founder explicitly wants all four origin/destination cases and groups up to twelve, notwithstanding the earlier Phase 0 proposal of a common-origin problem and smaller exact group size. If a capability turns out to be technically infeasible at the desired quality, seek an informed product revision rather than secretly removing it.

## 2. Transport mode priorities

| Mode | Initial London release direction |
|---|---|
| Underground | Confirmed required |
| Overground | Confirmed required |
| Elizabeth line | Confirmed required |
| National Rail | Confirmed required (especially important in parts of London with mixed rail and bus options) |
| DLR | Confirmed required |
| Buses | Confirmed required, including where the shared trunk is rail but the onward branch is a bus |
| Walking | Confirmed required for access, egress, transfers and navigation |
| Trams | Lower priority; founder said they might be removed from the first public release. Final inclusion is open, not a firm exclusion. |
| River services | Not necessary for the first public release |
| Cycling, hire bikes, taxis, additional modes | Not decided; outside confirmed initial transport coverage |

Mode filters, exact geographic service boundary, operator coverage and late-night service handling need research or implementation decisions. Do not silently omit buses from the public scope; a rail-only first experiment may be useful for isolation but is not the full product. Inclusion of a mode in research is not a guarantee that it will satisfy accuracy or availability requirements for release.

## 3. Confirmed product sequencing

- Group travel is the core distinguishing capability; develop and validate it before pursuing a fully standalone consumer individual-navigation experience.
- Individual routing must exist within the backend for fair baselines, solo access and egress, post-split travel and no-shared-route fallback.
- The first public beta should aim to include useful live navigation rather than remaining only a static journey plan. Research whether individual navigation capabilities can be phased without compromising the product target.
- Expand beyond London only after proving the London product. Midlands is an intended later region; exact city/region order remains open.
- Investigate the mathematical/data/infrastructure design comprehensively before implementation. The research outcome will inform a full, evidence-gated roadmap; only then begin incremental backend engineering. Do not hijack discovery into scaffolding a complete V1.

## 4. Future ambitions

- Standalone individual navigation with natural reuse of collective-routing infrastructure, eventually viable as an everyday travel app.
- Expansion to the Midlands and beyond when London works well.
- Potential mainstream adoption centred on the specific group-travel value proposition.

Longer-distance/intercity scope beyond the initial urban target, international expansion sequencing and revenue strategy are not confirmed.

## 5. Deferred secondary product requirements

The founder explicitly asked to stop expanding the questionnaire into secondary privacy/interface questions at this stage. They are not blockers to studying the routing architecture. Nonetheless, authenticated party and tracking design must address permission, data protection and security before actual deployment; this bank is not blanket approval to collect or share location data.

| Topic | Known direction | Open decisions |
|---|---|---|
| Platform | Consumer navigation app with low-friction group planning | Native vs PWA vs combination, platform order, feature support and background tracking limits |
| Home screen | Simple group planning; basic use without accounts | Unified planner vs separate entry points, visual identity, detailed flows |
| Account system | Accounts for advanced linked/live parties, not basic planning | Authentication, guest invitations, session lifetime, consent, removal |
| Location and address sharing | Permissioned current positions help live coordination; no real personal locations in repo | Exact vs approximate visibility, recipient controls, saved locations, retention, expiry, precision/privacy implementation |
| Companion visibility | Progress and estimated arrival after separation | Exact location visibility, scope, automatic expiry and arrival notifications |
| Preferences | Simple journey categories; strict companion request | Detailed overrides, availability inputs, detour/price limits, mode exclusion, how to interoperate with opt-outs |
| Accessibility | Not a core V1 development focus | Step-free and mobility constraints, inclusive UX and truthful limitations; unknown accessibility is not verified accessible |
| Safety/comfort | Companionship and accompaniment matter | Exposure metrics, optional solo-walk/wait preferences, late-night defaults, user control; no safety guarantee |
| Presentation | Explain alternatives, shared segments and individual cost | Number of visible cards, map vs timeline composition, mandatory vs expanded detail, precise wording |
| Other features | None confirmed | Journey history, favourite groups, crowding, cycling, fare products, offline policy, monetisation |
| Commercial/brand | Name Unison, London-first | Brand clearance, pricing, business model, launch channels, success/user adoption targets |

Secondary decisions can be opened at the point when they materially affect routing design or user welfare. Do not create a speculative full implementation from them.
