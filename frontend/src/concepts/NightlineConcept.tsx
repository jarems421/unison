import React, { useState } from "react";
import { Check, ChevronDown, ChevronRight, Clock, Radio } from "lucide-react";
import { CategoryKey, LINE_META, ScenarioData } from "../data/mockScenarios";
import { RealLondonMap } from "../components/RealLondonMap";
import "./nightline.css";

const CATEGORIES: { key: CategoryKey; label: string }[] = [
  { key: "Balanced", label: "Balanced" },
  { key: "Fastest", label: "Fastest" },
  { key: "Cheapest", label: "Cheapest" },
  { key: "Max Together", label: "Together" },
];

export const NightlineConcept: React.FC<{ scenario: ScenarioData }> = ({ scenario }) => {
  const [category, setCategory] = useState<CategoryKey>("Balanced");
  const [focusedId, setFocusedId] = useState<string | null>(null);
  const [sheetTall, setSheetTall] = useState(false);
  const [selectedAction, setSelectedAction] = useState<"wait" | "keep" | null>(null);

  const option = scenario.options[category];
  const disruption = scenario.disruption;
  const flow = option.unifiedFlow ?? scenario.options.Balanced.unifiedFlow ?? [];
  const togetherBlock = flow.find((b) => b.kind === "together");
  const eventBlock = flow.find((b) => b.kind === "event");
  const isConverge = scenario.id === "s2-converge";

  return (
    <div className="nl-app">
      {/* Real Dark Matter London Map */}
      <div className={`nl-map ${sheetTall ? "is-compact" : ""}`}>
        <RealLondonMap
          scenarioId={scenario.id}
          category={category}
          travellers={scenario.travellers}
          focusedTravellerId={focusedId}
          variant="dark"
          accentColor="#F5A623"
        />

        <div className="nl-top-bar">
          <div className="nl-pill">
            <span className="nl-glow-dot" />
            <span className="nl-brand">unison</span>
            <span className="nl-route">{scenario.subtitle}</span>
          </div>
        </div>
      </div>

      {/* Dusk Graphite Sheet */}
      <section className={`nl-sheet ${sheetTall ? "is-tall" : ""}`}>
        <button
          type="button"
          className="nl-grab-btn"
          onClick={() => setSheetTall((v) => !v)}
          aria-label="Resize sheet"
        >
          <span className="nl-grabber" />
        </button>

        {disruption ? (
          <div className="nl-scroll">
            {/* Live Active Header */}
            <div className="nl-live-bar">
              <span className="nl-live-pill">
                <Radio size={12} /> Live · 19:53
              </span>
              <span className="nl-live-next">Next stop: Southwark (1 min)</span>
            </div>

            {/* Post-split companion tracker — keeps everyone connected */}
            <div className="nl-companions-row">
              <div className="nl-comp-chip is-warn">
                <span className="avatar-dot nl-xs" style={{ background: "#0F766E" }}>SM</span>
                <div>
                  <strong>Sam · +4m</strong>
                  <span>Bond St → 19:54</span>
                </div>
              </div>
              <div className="nl-comp-chip">
                <span className="avatar-dot nl-xs" style={{ background: "#B45309" }}>LE</span>
                <div>
                  <strong>Leo · On time</strong>
                  <span>20:18 · Unaffected</span>
                </div>
              </div>
            </div>

            {/* Side-by-side Decision Comparison */}
            <div className="nl-decision-head">
              <h2>Sam missed the 19:49 train</h2>
              <div className="nl-vote-row">
                <span className={`nl-vote ${selectedAction ? "is-done" : ""}`}>
                  You: {selectedAction === "wait" ? "Wait" : selectedAction === "keep" ? "Keep train" : "Pending"}
                </span>
                <span className="nl-vote is-wait">
                  <Clock size={11} /> Sam: Waiting
                </span>
              </div>
            </div>

            <div className="nl-compare-grid">
              <button
                type="button"
                className={`nl-opt-card ${selectedAction === "wait" ? "is-picked" : ""}`}
                onClick={() => setSelectedAction("wait")}
              >
                <div className="nl-opt-top">
                  <strong>Wait 4m at London Bridge</strong>
                  {selectedAction === "wait" && <Check size={14} />}
                </div>
                <div className="nl-opt-meta tabular">
                  <span>You: 20:22 (+5m)</span>
                  <span>Sam: 20:12 (on time)</span>
                </div>
                <div className="nl-opt-tag">Meet on platform</div>
              </button>

              <button
                type="button"
                className={`nl-opt-card ${selectedAction === "keep" ? "is-picked" : ""}`}
                onClick={() => setSelectedAction("keep")}
              >
                <div className="nl-opt-top">
                  <strong>Stay on current train</strong>
                  {selectedAction === "keep" && <Check size={14} />}
                </div>
                <div className="nl-opt-meta tabular">
                  <span>You: 20:17 (on time)</span>
                  <span>Sam: 20:12 (on time)</span>
                </div>
                <div className="nl-opt-tag is-muted">Continue separately</div>
              </button>
            </div>

            <p className="nl-fallback-note">
              {selectedAction === "wait"
                ? "Your choice is recorded. Your route won't change until Sam also agrees — if declined, you stay on your current train."
                : selectedAction === "keep"
                ? "Keeping your active train to Canada Water (20:17). You'll still see Sam's live ETA to Deptford."
                : "Declining keeps your active Jubilee train to Canada Water (20:17) unchanged."}
            </p>
          </div>
        ) : (
          <div className="nl-scroll">
            {/* Category Switcher */}
            <div className="nl-cats" role="tablist">
              {CATEGORIES.map((c) => (
                <button
                  key={c.key}
                  type="button"
                  role="tab"
                  className="nl-cat"
                  aria-selected={category === c.key}
                  onClick={() => setCategory(c.key)}
                >
                  {c.label}
                </button>
              ))}
            </div>

            {/* Luminous Shared Corridor Hero */}
            <div className="nl-corridor-card">
              <div className="nl-corridor-top">
                <div>
                  <div className="nl-eyebrow">
                    {isConverge ? "SUBGROUP JOURNEY" : "SHARED CORRIDOR"}
                  </div>
                  <h2 className="nl-display tabular">
                    {isConverge
                      ? "Alex + Maya (14m) · +Liam (2m)"
                      : `${option.togetherMin} min together`}
                  </h2>
                </div>
                {option.overallMoneySavedText && (
                  <span className="nl-mint-pill">{option.overallMoneySavedText}</span>
                )}
              </div>

              {togetherBlock && togetherBlock.kind === "together" && (
                <div className="nl-corridor-route">
                  <div className="nl-stops tabular">
                    <span>{togetherBlock.fromStop}</span>
                    <ChevronRight size={13} />
                    <span>{togetherBlock.toStop}</span>
                    <span className="nl-time-badge">{togetherBlock.timeRange}</span>
                  </div>
                  <div className="nl-lines">
                    {togetherBlock.modes.map((m, i) => {
                      const meta = LINE_META[m];
                      return (
                        <span
                          key={`${m}-${i}`}
                          className="line-badge"
                          style={{ background: meta.color, color: meta.textColor }}
                        >
                          {meta.name}
                        </span>
                      );
                    })}
                    {eventBlock && eventBlock.kind === "event" && (
                      <span className="nl-event-txt">
                        {eventBlock.eventType === "split" ? "Split" : "Join"} at {eventBlock.stop} ({eventBlock.time})
                      </span>
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* Friend Presence Dock — Individual Fares & Outcomes Prominent */}
            <div className="nl-dock-label">Each person · Tap to spotlight on map</div>
            <div className="nl-friend-dock">
              {option.people.map((p) => {
                const t = scenario.travellers.find((x) => x.id === p.travellerId);
                if (!t) return null;
                const focused = focusedId === t.id;
                return (
                  <button
                    key={t.id}
                    type="button"
                    className={`nl-friend-tile ${focused ? "is-focused" : ""}`}
                    aria-pressed={focused}
                    onClick={() => setFocusedId((cur) => (cur === t.id ? null : t.id))}
                  >
                    <div className="nl-ft-top">
                      <span className="avatar-dot nl-xs" style={{ background: t.color }}>
                        {t.initials}
                      </span>
                      <strong>{t.name}</strong>
                      <span className="nl-ft-fare tabular">{p.fareText}</span>
                    </div>
                    <div className="nl-ft-mid tabular">
                      <span>{t.destination}</span>
                      <strong>{p.arriveAt}</strong>
                    </div>
                    <div className="nl-ft-foot">
                      <span className={p.extraMin > 0 ? "nl-amber" : "nl-mint"}>
                        {p.extraMin === 0 ? "On time" : `+${p.extraMin}m`}
                      </span>
                      {p.savingAmountText && (
                        <span className="nl-mint">{p.savingAmountText}</span>
                      )}
                      {p.fragile && <span className="nl-amber">Quick 3m change</span>}
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Progressive details */}
            <details className="clean-details nl-details">
              <summary>
                <span>Why recommended &amp; alternatives</span>
                <ChevronDown size={14} className="chev" />
              </summary>
              <div className="nl-details-body">
                <p>{option.whyRecommended}</p>
                {option.alternativeSummary && (
                  <p className="nl-alt">{option.alternativeSummary}</p>
                )}
              </div>
            </details>
          </div>
        )}
      </section>
    </div>
  );
};
