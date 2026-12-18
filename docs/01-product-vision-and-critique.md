# Product Vision, Differentiation, and Independent Critique

## 1. Interpreting the Vision

Most journey planners solve a **single-traveller point-to-point shortest-path problem (`1 -> 1`)**: move one person from origin $O$ to destination $D$ as quickly or cheaply as possible. Even collaborative "meet in the middle" tools only solve **convergent venue selection (`N -> 1`)**.

**Unison** addresses an overlooked everyday transport problem: **collective dispersal (`1 -> N`, generalising later to `M -> N`)**. When friends, couples, colleagues, or families leave the same place—a dinner, pub, office, concert, or stadium—and head home to different parts of a city, they do not treat time spent together on transit as dead weight. Travelling together for 25–40 minutes has genuine social and safety value, provided nobody suffers an unreasonable detour, fare penalty, stressful interchange, or awkward late-night solo wait.

Today, people solve this mentally using rough network heuristics: *"Let's both take the Tube to Canada Water and split there."* Because human memory only indexes a handful of major Zone 1–2 interchanges, travellers routinely miss better collective journeys:

1. **Parallel-corridor substitution:** Two travellers diverge at the origin station onto different lines even though one line reaches a shared downstream cross-platform interchange with zero or near-zero time penalty (for example, riding the Victoria line together from King's Cross to Stockwell instead of separating immediately onto the Victoria and Northern lines).
2. **Downstream split extension and en-route accompaniment:** Instead of splitting symmetrically at a familiar hub ($O \to S$, then $S \to D_1$ and $S \to D_2$), staying together further along a branch—or accompanying Traveller A all the way to their home station before Traveller B makes a short local hop ($O \to D_1 \to D_2$).
3. **Orbital and fare-arbitrage corridors:** Using orbital links (such as the London Overground Mildmay and Windrush lines with pink route-validator taps) that add only a few minutes overall while keeping the group on a single continuous train and avoiding Zone 1 fares.

### Core Value Proposition

> **Stay together longer on the way home—discovering collective routes and optimal separation points that keep your group together without unfair detours or hidden fare penalties.**

---

## 2. How Users Should Interact With It

At 22:30 outside a venue, a group will not configure multi-criteria optimisation weights before walking to a station. The interaction model must absorb mathematical complexity behind fast, low-friction defaults:

1. **Instant Shared Origin & Quick Group Assembly:** One person opens Unison (origin auto-detected or selected). They tap saved companions' home areas—or share an ephemeral session link/QR code so companions can join without revealing exact street addresses to the whole group.
2. **Simple Guardrails, Not Weight Sliders:** Each participant has a sensible default detour budget (e.g., *"up to +10 min vs my fastest route home"*), adjustable with one tap (`Strict +5m`, `Balanced +10m`, `Relaxed +20m`) plus hard constraints (`Step-free`, `Avoid buses`, `Minimise solo night wait`).
3. **Distinct Pareto Archetypes, Not Timetable Clutter:** Rather than listing 15 minor variations, Unison presents 3–4 clearly differentiated collective options:
   - **Minimal Delay Split:** Maximum shared time achievable within $\le 3$–$5$ minutes of everyone's individual fastest trip.
   - **Recommended Unison Journey:** Best trade-off between continuous shared travel time, convenience, and modest detour.
   - **Maximum Accompaniment:** Keeps the group together as far as possible within detour caps (often accompanying one member directly to their station).
   - **Lower-Fare / Zone-1-Free Option:** Surfaced whenever avoiding Zone 1 or mixed National Rail tariffs saves meaningful money, including explicit **pink card-reader reminders** at the interchange.
4. **Clear Split Choreography:** At the separation station, each person sees exact platform/exit directions and live departure countdowns for their solo onward leg before the group parts ways.

---

## 3. Ambiguities, Hidden Assumptions, and Independent Critique

Exercising independent judgement requires challenging several assumptions embedded in the initial concept before writing production code.

### 3.1 Station Resolution vs. Neighbourhood Privacy ("The 600-Metre Sensitivity Problem")

Thinking in terms of neighbourhoods (*"Deptford"* and *"Peckham"*) masks acute sensitivity to last-mile walking geometry. Deptford is served by **Deptford Rail**, **Deptford Bridge DLR**, **New Cross**, and **Cutty Sark**; Peckham is served by **Peckham Rye** and **Queens Road Peckham**. As verified in [Experiment 01](../experiments/01_london_split_point_probe/README.md), shifting one traveller's target by 650 metres from Deptford Rail to Deptford Bridge DLR alters both individual baselines and candidate split rankings.

Conversely, asking casual acquaintances or coworkers in a group session to share exact home street addresses creates a real privacy barrier.

- **Proposed resolution:** Route internally from exact coordinates or **fuzzy home clusters** (e.g., a 250m street-intersection pin or pre-computed set of walkable home stops + walk times stored privately on the user's device), while displaying only the **alighting station or broad neighbourhood** to other group members.

### 3.2 Raw "Shared Minutes" Is a Flawed Objective Function

Not all shared minutes have equal social value:
- **30 continuous minutes** seated together on one Overground carriage is high-quality shared time.
- **30 fragmented minutes** spent rushing down crowded Zone 1 escalators across two noisy deep-tube interchanges—or walking 14 minutes in heavy rain to force a shared bus—is poor shared time, even if the stopwatch reads 30 minutes.

- **Proposed resolution:** Optimise **effective shared utility** rather than raw shared duration, discounting stressful interchanges, overcrowded corridors, and long exposed walks, and rewarding continuous in-vehicle segments.

### 3.3 Symmetric Fairness vs. Asymmetric Late-Night Accompaniment

Mathematical formulations default to symmetric objectives (minimising total or maximum detour across travellers). In reality, one of the strongest motivations for travelling home together—especially at night—is **asymmetric safety and comfort**: ensuring one person does not face a 15-minute wait alone on a deserted outer-zone platform or a long solo walk, even if another person voluntarily takes a +12-minute detour to see them safely onto their final train or station.

- **Proposed resolution:** Support an explicit **"Prioritise accompanying [Person / Everyone] to safe handover"** mode (penalising solo waiting time at the split station and solo post-split transfers), rather than assuming every traveller weights solo time identically.

### 3.4 London Fare Optimisation Is Stateful and Non-Additive

London's Oyster and Contactless fare system is **not** a simple sum of leg prices:
- **Daily and weekly capping:** A commuter who has already hit their Zone 1–2 daily cap pays **£0.00 marginal fare** for travelling through Zone 1 that evening; avoiding Zone 1 for them sacrifices time for zero monetary gain.
- **Mixed TfL vs. National Rail scales:** Routing White City $\to$ Bond Street $\to$ London Bridge $\to$ Southeastern to Deptford triggers a £5.10 mixed off-peak single fare, whereas White City $\to$ Bond Street $\to$ Canada Water $\to$ Overground stays on the £3.10 TfL scale, and orbital Overground via Shepherd's Bush + Clapham Junction (tapping pink readers) drops to £2.20.
- **Bus Hopper Fare:** Unlimited bus/tram boardings within 60 minutes cost £1.75 total, independent of rail zones.

Because banking/contactless capping history is private and inaccessible via TfL APIs, Unison cannot automatically know a user's remaining cap budget.

- **Proposed resolution:** Model exact uncapped Oyster/Contactless single fares (including Zone 1 default assumptions, pink-reader overrides, National Rail mixed scales, and Hopper rules), and give each user a simple toggle: `Pay-as-you-go single` vs `Already capped / Travelcard` vs `Railcard linked`.

### 3.5 Scope Discipline: Do Not Compete Head-On With Citymapper in V1

The longer-term vision includes standalone individual journey planning, continuous live tracking, automatic wrong-vehicle recovery, and multi-city expansion. Building all of these early creates severe execution risk:

1. **Individual journey planning (`1 -> 1`):** Citymapper, Google Maps, Apple Maps, and TfL Go have spent over a decade polishing `1 -> 1` navigation UX. Offering commodity `1 -> 1` planning will not persuade users to switch apps, whereas **nailing `1 -> N` group dispersal** creates an immediate category of one (every shared session also organically introduces $N - 1$ friends to the product). Individual routing should initially exist strictly as the $k=1$ baseline and the post-split solo leg of a collective journey.
2. **Continuous underground GPS tracking & wrong-vehicle auto-detection:** Deep-level London Underground tunnels still have discontinuous mobile/GPS positioning between stations. Relying on continuous background GPS telemetry for automatic wrong-train detection in early versions will drain battery, demand invasive OS permissions, and fail underground. **Station-check-in / one-tap re-optimisation** (*"I'm at X / Missed connection — re-plan group or solo leg"*) delivers 85% of the practical recovery value at 10% of the engineering fragility, while full telemetry fusion is validated later.

### 3.6 Group Size Scaling ($k = 2$ vs. $k \ge 3$)

For $k = 2$, every shared journey has a single separation hub $S$. For $k \ge 3$, optimal collective travel is a **branching tree (hierarchical splitting)**: four friends may travel together to Stockwell, split into $(3 + 1)$, and the remaining three split again at Brixton or Herne Hill. However, groups larger than 5–6 people rarely execute choreographed three-tier transit splits in practice.

- **Proposed resolution:** Design the core algorithm around **hierarchical tree routing for $k \in \{2, \dots, 6\}$** (allowing progressive sub-group splits rather than forcing all $k$ people to separate at a single station), while keeping the UI focused on small groups where coordination is genuinely valued.
