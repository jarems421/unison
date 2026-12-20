import React, { useState } from "react";
import { AlertTriangle, ChevronUp, ChevronDown, Moon, Sun, Check } from "lucide-react";
import { CategoryKey, LINE_META, ScenarioData } from "../data/mockScenarios";
import { LondonMap } from "../components/LondonMap";
import "./mapfirst.css";

const CATEGORIES: CategoryKey[] = ["Balanced", "Fastest", "Cheapest", "Max Together"];
type Detent = "peek" | "half" | "full";

export const MapFirst: React.FC<{ scenario: ScenarioData }> = ({ scenario }) => {
  const [category, setCategory] = useState<CategoryKey>("Balanced");
  const [focusedTravellerId, setFocusedTravellerId] = useState<string | null>(null);
  const [detent, setDetent] = useState<Detent>("half");
  const [darkMap, setDarkMap] = useState(false);
  const [selectedChoice, setSelectedChoice] = useState<string | null>(null);

  const option = scenario.options[category];
  const disruption = scenario.disruption;

  const cycleDetent = () => {
    setDetent((d) => (d === "peek" ? "half" : d === "half" ? "full" : "peek"));
  };

  return (
    <div className={`mapfirst-app ${darkMap ? "is-dark" : ""}`}>
      {/* Full-bleed Map Canvas */}
      <div className="mapfirst-canvas">
        <LondonMap
          option={option}
          travellers={scenario.travellers}
          focusedTravellerId={focusedTravellerId}
          dark={darkMap}
          livePosition={disruption ? { x: 48, y: 52, label: "Alex" } : null}
        />

        {/* Floating compact top bar: traveller filter + day/evening toggle */}
        <div className="mapfirst-overlay-top">
          <div className="mapfirst-filter-row" role="group" aria-label="Filter by traveller">
            <button
              type="button"
              className="mapfirst-chip"
              aria-pressed={focusedTravellerId === null}
              onClick={() => setFocusedTravellerId(null)}
            >
              All ({scenario.travellers.length})
            </button>
            {scenario.travellers.map((t) => (
              <button
                key={t.id}
                type="button"
                className="mapfirst-chip"
                aria-pressed={focusedTravellerId === t.id}
                onClick={() =>
                  setFocusedTravellerId((cur) => (cur === t.id ? null : t.id))
                }
              >
                <i style={{ background: t.color }} />
                {t.name}
              </button>
            ))}
          </div>

          <button
            type="button"
            className="mapfirst-theme-btn"
            onClick={() => setDarkMap((v) => !v)}
            aria-label={darkMap ? "Switch to day view" : "Switch to evening view"}
            title={darkMap ? "Day view" : "Evening view"}
          >
            {darkMap ? <Sun size={15} /> : <Moon size={15} />}
          </button>
        </div>
      </div>

      {/* Bottom Sheet */}
      <section className={`mapfirst-sheet detent-${detent}`} aria-label="Route details">
        <button
          type="button"
          className="mapfirst-handle-btn"
          onClick={cycleDetent}
          aria-label="Resize route sheet"
        >
          <span className="mapfirst-grabber" />
          <span className="mapfirst-detent-hint">
            {detent === "full" ? <ChevronDown size={13} /> : <ChevronUp size={13} />}
            {detent === "peek" ? "Expand" : detent === "half" ? "Full view" : "Map view"}
          </span>
        </button>

        {disruption ? (
          <div className="mapfirst-sheet-scroll">
            <div className="mapfirst-live-pill">
              <span className="mapfirst-pulse" />
              Live · Alex approaching Waterloo · Sam 4m behind
            </div>
            <h2 className="mapfirst-title">{disruption.title}</h2>
            <p className="mapfirst-sub">{disruption.whatHappened}</p>

            <div className="mapfirst-choices">
              {disruption.choices.map((c) => {
                const chosen = selectedChoice === c.id;
                return (
                  <button
                    key={c.id}
                    type="button"
                    className={`mapfirst-choice ${chosen ? "is-chosen" : ""}`}
                    onClick={() => setSelectedChoice(c.id)}
                  >
                    <div className="mapfirst-choice-top">
                      <strong>{c.label}</strong>
                      {chosen && <Check size={14} />}
                    </div>
                    <p>{c.summary}</p>
                    <div className="mapfirst-choice-meta">
                      {c.impactBadges.map((b) => b.text).join(" · ")}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        ) : (
          <div className="mapfirst-sheet-scroll">
            {/* Compact category strip */}
            <div className="mapfirst-cats" role="tablist" aria-label="Route categories">
              {CATEGORIES.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  role="tab"
                  className="mapfirst-cat"
                  aria-selected={category === cat}
                  onClick={() => setCategory(cat)}
                >
                  {cat === "Max Together" ? "Together" : cat}
                </button>
              ))}
            </div>

            {/* Hero line */}
            <div className="mapfirst-hero">
              <div>
                <h2 className="mapfirst-title">{option.headline}</h2>
                <div className="mapfirst-kpis tabular">
                  <span>{option.togetherMin}m together</span>
                  <span>·</span>
                  <span>{option.maxExtraMin === 0 ? "0m extra" : `+${option.maxExtraMin}m max`}</span>
                  <span>·</span>
                  <span>{option.totalFareText}</span>
                </div>
              </div>
            </div>

            {detent !== "peek" && (
              <>
                <p className="mapfirst-sub">{option.plainSummary}</p>

                {(option.fragileWarning || option.fareCaveat) && (
                  <div className="mapfirst-warn">
                    <AlertTriangle size={14} />
                    <span>{option.fragileWarning ?? option.fareCaveat}</span>
                  </div>
                )}

                {/* Per-person cards filtered by focusedTravellerId if selected */}
                <div className="mapfirst-people">
                  {option.people
                    .filter((p) => !focusedTravellerId || p.travellerId === focusedTravellerId)
                    .map((person) => {
                      const trav = scenario.travellers.find((t) => t.id === person.travellerId);
                      if (!trav) return null;
                      return (
                        <div key={trav.id} className="mapfirst-person">
                          <div className="mapfirst-person-top">
                            <div className="mapfirst-person-id">
                              <span className="avatar-dot" style={{ background: trav.color }}>
                                {trav.initials}
                              </span>
                              <div>
                                <strong>{trav.name}</strong>
                                <span className="mapfirst-route-mini">
                                  {trav.origin} → {trav.destination}
                                </span>
                              </div>
                            </div>
                            <div className="mapfirst-person-times tabular">
                              <strong>
                                {person.leaveAt}–{person.arriveAt}
                              </strong>
                              <span>
                                {person.extraMin === 0 ? "Fastest" : `+${person.extraMin}m`} ·{" "}
                                {person.fareText}
                              </span>
                            </div>
                          </div>

                          <div className="mapfirst-legs">
                            {person.steps
                              .filter((s) => s.kind === "ride")
                              .map((s) => {
                                const meta = LINE_META[s.mode];
                                return (
                                  <div key={s.id} className="mapfirst-leg-pill">
                                    <span
                                      className="line-badge"
                                      style={{ background: meta.color, color: meta.textColor }}
                                    >
                                      {meta.short}
                                    </span>
                                    <span>
                                      {s.from} → {s.to}
                                    </span>
                                    {s.withTravellers.length > 1 && <em>shared</em>}
                                  </div>
                                );
                              })}
                          </div>
                        </div>
                      );
                    })}
                </div>
              </>
            )}
          </div>
        )}
      </section>
    </div>
  );
};
