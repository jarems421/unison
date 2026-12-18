# Mathematical Formulation & Algorithmic Design for Collective Transit Routing

## 1. Problem Definition: Time-Dependent Collective Dispersal (`1 -> k`)

Let a transit network be represented over a set of physical stops/stations $V$, footpath transfers $E_{\text{walk}} \subseteq V \times V$, and a timetable of elementary vehicle connections $\mathcal{C}$, where each connection $c \in \mathcal{C}$ is a tuple:

$$c = \big(u_c,\, v_c,\, \tau_{\text{dep}}(c),\, \tau_{\text{arr}}(c),\, \theta_c,\, m_c\big)$$

denoting a vehicle of trip $\theta_c$ and mode $m_c$ departing stop $u_c \in V$ at time $\tau_{\text{dep}}(c)$ and arriving at stop $v_c \in V$ at time $\tau_{\text{arr}}(c)$.

### Inputs

- **Shared origin and departure time:** $(O, t_0)$ where $O$ is a spatial coordinate (resolved to walkable access stops) or station cluster.
- **Traveller group:** $U = \{1, 2, \dots, k\}$ with distinct target locations $D_1, D_2, \dots, D_k$.
- **Individual optimal baselines:** For each $i \in U$, the minimum achievable individual duration $T_i^*$ and baseline fare $F_i^*$ from $(O, t_0)$ to $D_i$.
- **Individual guardrail constraints:** Maximum acceptable delay $\Delta T_i^{\max} \ge 0$, maximum total walking time $W_i^{\max}$, maximum fare increase $\Delta F_i^{\max}$, and accessibility/mode filters.

### Structural Output: Time-Dependent Directed Steiner Arborescence

A collective journey is a **time-consistent directed arborescence (branching tree)** $\mathcal{T}$ rooted at $(O, t_0)$ whose leaves reach $D_1, \dots, D_k$, where each directed edge $e \in E(\mathcal{T})$ carries a non-empty traveller subset $G(e) \subseteq U$:

1. **Flow conservation of subgroups:** At the root $(O, t_0)$, the active group is $U$ (or splits immediately at $O$ if $O$ itself is the divergence point). At any separation event $(S, t_S, \theta)$, an arriving group $G \subseteq U$ ($|G| \ge 2$) partitions into $m \ge 2$ disjoint non-empty subgroups $G_1 \sqcup \dots \sqcup G_m = G$.
2. **Timetable feasibility & Trip Continuity:** For each subgroup $G_j$:
   - **Same-vehicle continuation (Zero-cost split):** If $G_j$ continues on the *same* physical vehicle trip $\theta$ past stop $S$, its departure time from $S$ equals the scheduled departure of $\theta$ at $S$ with **zero transfer buffer and zero transfer penalty**.
   - **Alighting & transfer:** If $G_j$ leaves vehicle $\theta$ at $S$ to board another trip $\theta' \ne \theta$ (possibly at a linked stop $S'$ via footpath), $\tau_{\text{dep}}(\theta') \ge t_S + \tau_{\text{transfer}}(S, S', \theta, \theta')$.

Note that this formulation naturally unifies four distinct geometric patterns without special-casing:
- **Immediate divergence ($S = O$):** Zero shared transit time (degenerate baseline).
- **Symmetric Y-split ($S \notin \{O, D_1, \dots, D_k\}$):** Classic shared trunk to an interchange hub followed by solo branches.
- **Full accompaniment / Steiner path ($S = D_i$ for some $i$):** The group travels all the way to Traveller $i$'s home stop together before the remaining traveller(s) continue onward.
- **Hierarchical cascading split ($k \ge 3$):** A group of 4 splits $(4 \to 3 + 1)$ at hub $S_1$, and the subgroup of 3 splits $(3 \to 2 + 1)$ downstream at $S_2$.

---

## 2. Multi-Criteria Objective Structure

Maximising raw clock minutes spent together produces pathological routes (e.g., slow circuitous walks or multi-interchange zig-zags). Instead, we define **Quality-Weighted Shared Utility** alongside individual cost vectors.

### 2.1 Quality-Weighted Shared Utility

$$U_{\text{shared}}(\mathcal{T}) = \sum_{\substack{e \in E(\mathcal{T}) \\ |G(e)| \ge 2}} \phi\big(|G(e)|\big) \cdot w_{\text{mode}}(e) \cdot \text{dur}(e) \;-\; \sum_{\substack{v \in \text{Transfers}(\mathcal{T}) \\ |G(v)| \ge 2}} \pi_{\text{transfer}}(v)$$

where:
- $\phi(g)$ weights group cohesion size (for $k=2$, $\phi(2)=1, \phi(1)=0$; for $k \ge 3$, $\phi(g) = g - 1$ rewards keeping larger subsets together longer).
- $w_{\text{mode}}(e) \in [0, 1]$ reflects conversational/social comfort by mode (e.g., $1.0$ for continuous Overground/rail/DLR/bus seating, $0.85$ for high-noise deep-level Tube sections, $0.35$ for short pleasant access walks, $0.0$ for walk segments beyond a comfort threshold so the solver never invents walking detours to inflate shared time).
- $\pi_{\text{transfer}}(v) \ge 0$ penalises shared corridor/escalator changes so one continuous 28-minute ride strictly dominates two fragmented 14-minute rides with a stressful Zone 1 change.

### 2.2 Individual Cost Vector & Guardrails

For each traveller $i \in U$:

- **Individual Detour:** $\Delta T_i(\mathcal{T}) = \big(\tau_{\text{arr}}(D_i) - t_0\big) - T_i^* \le \Delta T_i^{\max}$
- **Solo Post-Split Friction:** $P_i^{\text{solo}}(\mathcal{T}) = \alpha_{\text{wait}} \cdot t_{i,\text{wait}}^{\text{solo}} + \alpha_{\text{ walk}} \cdot t_{i,\text{walk}}^{\text{solo}} + \alpha_{\text{xfer}} \cdot n_{i,\text{xfer}}^{\text{solo}}$ (weighted higher in late-night / safety accompaniment mode)
- **Effective Fare:** $F_i(\mathcal{T}) = \text{FareEngine}\big(\text{legs}_i(\mathcal{T}),\, \text{validators}_i(\mathcal{T}),\, \text{capState}_i\big)$

### 2.3 Pareto Frontier Selection & Archetype Extraction

Rather than collapsing everything into one opaque scalar score, the solver retains the **Pareto-undominated frontier** over:

$$\Big(-U_{\text{shared}}(\mathcal{T}),\; \max_{i \in U} \Delta T_i(\mathcal{T}),\; \sum_{i \in U} \Delta T_i(\mathcal{T}),\; \sum_{i \in U} F_i(\mathcal{T}),\; \max_{i \in U} P_i^{\text{solo}}(\mathcal{T})\Big)$$

subject to hard feasibility $\Delta T_i(\mathcal{T}) \le \Delta T_i^{\max}$ and $W_i(\mathcal{T}) \le W_i^{\max}$ for all $i \in U$. From this frontier, a post-filter selects 3–4 maximally distinct **user-facing archetypes** (Minimal Delay, Best Balance, Maximum Accompaniment, Lowest Fare).

---

## 3. Candidate Algorithmic Architectures

We evaluated four distinct algorithmic approaches for solving this problem at interactive latency ($< 300\text{ ms}$ per query).

### Approach A: External Journey-Planner API Stitching (Candidate-Hub Wrapper)

Query an existing HTTP endpoint (e.g., TfL `/Journey/JourneyResults`) for $O \to S$ and $S \to D_i$ over a curated list of major hubs $S \in V_{\text{hubs}}$.

- **Complexity:** $O\big(|V_{\text{hubs}}| \cdot (k + 1)\big)$ network requests.
- **Fatal limitations (empirically verified in Experiment 01):**
  1. Cannot discover non-hub local splits or arbitrary accompaniment stops without exploding HTTP calls ($|V| \approx 650$ rail stations $\Rightarrow \sim 2,000$ HTTP calls).
  2. **Through-train blindness:** Treating $O \to S$ and $S \to D_i$ as separate queries forces virtual alighting and next-train waiting at $S$ even when Traveller $i$ remains on the same physical train.
  3. Rate limits (50–500 req/min) and $\sim 0.75\text{ s}$ per-request latency prevent multi-user scaling.
- **Verdict:** Useful only for Phase 0 benchmarking; **rejected** for production routing.

### Approach B: Forward–Backward Meet-in-the-Middle over RAPTOR / CSA ($k = 2$ Exact Solver)

Run an in-memory timetable scan over static GTFS/TransXChange schedules overlaid with real-time delays:

1. **Forward Multi-Criteria Scan (1 pass from $(O, t_0)$):** Run McRAPTOR or Profile CSA forward from $(O, t_0)$ to compute Pareto arrival states $(t_{\text{arr}}, U_{\text{shared}}, \text{transfers}, \text{zones}, \theta_{\text{arr}})$ at **every stop $v \in V$ simultaneously**.
2. **Backward Profile Scan ($k$ passes, one per destination $D_i$):** Using reverse CSA (scanning connections in descending departure order from upper time bound $t_0 + T_i^* + \Delta T_i^{\max}$ down to $t_0$), compute the Pareto-optimal onward completion profile from **every stop $v \in V$ (and every active trip $\theta$ passing through $v$)** to $D_i$.
3. **Temporal-Ellipsoid Pruning & Join:** For every stop $S \in V$ where forward arrival + backward minimum duration satisfies $\Delta T_i \le \Delta T_i^{\max}$ for both travellers:
   - Combine forward trunk label at $S$ with each traveller's onward label from $S$ (granting zero transfer wait/penalty if $\theta_{\text{onward}} = \theta_{\text{arr}}$!).
   - Filter global Pareto frontier.

- **Complexity ($k=2$):** Exactly $1 + 2 = 3$ linear/round timetable scans plus a local label join over feasible stops ($|V_{\text{feasible}}| \ll |V|$). On a metropolitan network the size of Greater London ($\sim 20,000$ stops including buses, or $\sim 1,000$ rail/tube/DLR/tram stations), CSA/RAPTOR scans typically execute in **5–40 ms per pass** in compiled languages (Rust/C++/Go/Java).
- **Verdict:** **Optimal core engine for $k = 2$**—exact across all stations in London, naturally handles same-vehicle continuation, and requires zero precomputed hub heuristics.

### Approach C: Time-Dependent Dreyfus–Wagner (Subset Dynamic Programming for $3 \le k \le 6$)

Generalising Approach B from $k = 2$ to small groups $3 \le k \le 6$ with hierarchical splitting:

1. Run $k$ backward CSA profile scans (one to each destination $D_i$), yielding singleton completion profiles $\mathcal{B}_{\{i\}}(v, t, \theta)$ for every stop $v \in V$ and traveller $i \in U$.
2. Compute lower-bound earliest arrival $t_i^{\min}(v)$ from $v$ to $D_i$; a stop $v$ is **feasible for subset $G \subseteq U$** at time $t$ iff $\forall i \in G,\; (t - t_0) + \text{dur}_{\min}(v \to D_i) \le T_i^* + \Delta T_i^{\max}$.
3. By ascending subset size $|G| = 2, \dots, k$ (bottom-up Dreyfus–Wagner lifting):
   - **Split transition at stop $v$:** Combine sub-profiles for partitions $G = G_1 \sqcup G_2$ ($\mathcal{B}_{G_1}$ and $\mathcal{B}_{G_2}$) at $(v, t, \theta)$.
   - **Backward shared propagation:** Propagate $\mathcal{B}_G$ backward through connections/rounds valid within $G$'s feasible temporal ellipsoid, accumulating shared utility $\phi(|G|) \cdot w_{\text{mode}}(e) \cdot \text{dur}(e)$.
4. Read off the full-group Pareto frontier $\mathcal{B}_U(O, t_0)$.

- **Complexity:** The $3^k$ subset-partition factor is only $27$ for $k=3$, $81$ for $k=4$, and $243$ for $k=5$, and operates *only* on the pruned intersection of temporal ellipsoids $\bigcap_{i \in G} V_{\text{feasible}}(i)$ (which shrinks rapidly as $|G|$ grows!). For $k > 6$, directional destination clustering reduces travellers into $\le 5$ subgroups first.
- **Verdict:** **Recommended unified mathematical framework**—exact for $k=2$ (reducing directly to Approach B) and cleanly supports multi-stage hierarchical group splits for $3 \le k \le 6$.

### Approach D: Subgraph ILP / Mixed-Integer Linear Programming

Formulate the time-expanded network flow as a Multi-Commodity Flow / Steiner Arborescence MILP and solve with HiGHS/Gurobi.

- **Pros:** Useful **offline ground-truth oracle** on pruned subgraphs to verify heuristic/RAPTOR optimality in automated tests.
- **Cons:** Time-expanded transit graphs have $10^5$–$10^6$ edges; MILP branch-and-bound latency is too unpredictable ($0.5\text{ s}$ to $>30\text{ s}$) for real-time consumer mobile queries.
- **Verdict:** Use strictly as an **offline verification oracle** in the test suite, not in the live request path.
