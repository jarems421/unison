import React, { useState } from "react";
import { AlertTriangle, ChevronDown, Map as MapIcon, GitBranch, Check } from "lucide-react";
import { CategoryKey, LINE_META, ScenarioData } from "../data/mockScenarios";
import { MetroRiver } from "../components/MetroRiver";
import { LondonMap } from "../components/LondonMap";
import "./paper.css";

const CATEGORIES: CategoryKey[] = ["Balanced", "Fastest", "Cheapest", "Max Together"];

export const PaperTimetable: React.FC<{ scenario: ScenarioData }> = ({ scenario }) => {
  const [category, setCategory] = useState<CategoryKey>("Balanced");
  const [showMap, setShowMap] = useState(false);
  const [selectedChoice, setSelectedChoice] = useState<string | null>(null);

  const option = scenario.options[category];
  const disruption = scenario.disruption;

  return (
    <div className="paper-app">
      {/* Compact single-row header */}
      <header className="paper-header">
        <div>
          <div className="paper-eyebrow">UNISON · {scenario.patternLabel}</div>
          <h1 className="paper-title">{scenario.subtitle}</h1>
        </div>
        {!disruption && (
          <button
            type="button"
            className="paper-icon-btn"
            onClick={() => setShowMap((v) => !v)}
            aria-pressed={showMap}
            title={showMap ? "Show schematic diagram" : "Show London map"}
          >
            {showMap ? <GitBranch size={15} /> : <MapIcon size={15} />}
            <span>{showMap ? "Diagram" : "Map"}</span>
          </button>
        )}
      </header>

      {/* Live disruption consent flow (Scenario 3) */}
      {disruption ? (
        <main className="paper-body">
          <div className="paper-live-status">
            <span className="paper-live-dot" aria-hidden="true" />
            <span className="tabular">{disruption.detectedAt}</span> · Alex aboard Jubilee (approaching Waterloo)
          </div>

          <section className="paper-consent-box" aria-label="Proposed route change">
            <div className="paper-consent-head">
              <AlertTriangle size={16} />
              <strong>{disruption.title}</strong>
            </div>
            <p className="paper-copy">{disruption.whatHappened}</p>

            <div className="paper-affected-row">
              <span>Approval required:</span>
              <div className="paper-avatars">
                {disruption.affectedIds.map((id) => {
                  const t = scenario.travellers.find((x) => x.id === id);
                  return t ? (
                    <span key={id} className="paper-chip">
                      <i style={{ background: t.color }} /> {t.name}
                    </span>
                  ) : null;
                })}
                <span className="paper-muted-note">Leo unaffected</span>
              </div>
            </div>

            <div className="paper-choice-list">
              {disruption.choices.map((c) => {
                const chosen = selectedChoice === c.id;
                return (
                  <button
                    key={c.id}
                    type="button"
                    className={`paper-choice-card ${chosen ? "is-chosen" : ""}`}
                    onClick={() => setSelectedChoice(c.id)}
                    aria-pressed={chosen}
                  >
                    <div className="paper-choice-top">
                      <strong>{c.label}</strong>
                      {chosen && (
                        <span className="paper-accepted-tag">
                          <Check size={12} /> You agreed
                        </span>
                      )}
                    </div>
                    <p>{c.summary}</p>
                    <div className="paper-impacts">
                      {c.impactBadges.map((b) => (
                        <span key={b.travellerId} className={`paper-impact tone-${b.tone}`}>
                          {b.text}
                        </span>
                      ))}
                    </div>
                  </button>
                );
              })}
            </div>
            {selectedChoice && (
              <div className="paper-wait-note">
                Waiting for Sam to confirm — active route won&apos;t change until both agree.
              </div>
            )}
          </section>
        </main>
      ) : (
        <>
          {/* Single-row category tabs with underline indicator */}
          <div className="paper-tablist" role="tablist" aria-label="Route priorities">
            {CATEGORIES.map((cat) => (
              <button
                key={cat}
                type="button"
                role="tab"
                className="paper-tab"
                aria-selected={category === cat}
                onClick={() => setCategory(cat)}
              >
                {cat === "Max Together" ? "Max together" : cat}
              </button>
            ))}
          </div>

          <main className="paper-body">
            {/* Hero Schematic OR Map */}
            <section className="paper-visual-box">
              {showMap ? (
                <div className="paper-map-wrap">
                  <LondonMap option={option} travellers={scenario.travellers} focusedTravellerId={null} />
                </div>
              ) : (
                <MetroRiver option={option} travellers={scenario.travellers} scenarioId={scenario.id} />
              )}
            </section>

            {/* Primary collective summary */}
            <section className="paper-summary">
              <div className="paper-metrics-row tabular">
                <div className="paper-metric">
                  <span className="paper-metric-val">{option.togetherMin} min</span>
                  <span className="paper-metric-lbl">together</span>
                </div>
                <div className="paper-metric">
                  <span className="paper-metric-val">
                    {option.maxExtraMin === 0 ? "0 min" : `+${option.maxExtraMin} min`}
                  </span>
                  <span className="paper-metric-lbl">max extra</span>
                </div>
                <div className="paper-metric">
                  <span className="paper-metric-val">{option.totalFareText}</span>
                  <span className="paper-metric-lbl">group fare</span>
                </div>
              </div>

              <p className="paper-headline">{option.headline}</p>
              <p className="paper-copy">{option.whyRecommended}</p>

              {(option.fragileWarning || option.fareCaveat) && (
                <div className="paper-notice">
                  <AlertTriangle size={14} />
                  <div>
                    {option.fragileWarning && <div>{option.fragileWarning}</div>}
                    {option.fareCaveat && <div className="paper-subnote">{option.fareCaveat}</div>}
                  </div>
                </div>
              )}
            </section>

            {/* Per-person expandable rows */}
            <section className="paper-people" aria-label="Each person's itinerary">
              <div className="paper-section-label">EACH TRAVELLER</div>
              {option.people.map((person) => {
                const trav = scenario.travellers.find((t) => t.id === person.travellerId);
                if (!trav) return null;
                return (
                  <details key={trav.id} className="clean-details paper-person-card">
                    <summary className="paper-person-summary">
                      <div className="paper-person-left">
                        <span className="avatar-dot" style={{ background: trav.color }}>
                          {trav.initials}
                        </span>
                        <div>
                          <div className="paper-person-name">
                            {trav.name}
                            {trav.lockedWith && <span className="paper-lock">Paired</span>}
                          </div>
                          <div className="paper-person-route">
                            {trav.origin} → {trav.destination}
                          </div>
                        </div>
                      </div>
                      <div className="paper-person-right tabular">
                        <div className="paper-person-time">
                          {person.leaveAt}–{person.arriveAt}
                          <span className={`paper-delta ${person.extraMin > 0 ? "is-late" : ""}`}>
                            {person.extraMin === 0 ? "on time" : `+${person.extraMin}m`}
                          </span>
                        </div>
                        <div className="paper-person-fare">
                          {person.fareText} · {person.savingAmountText ?? person.savingNote}
                        </div>
                      </div>
                      <ChevronDown size={15} className="chev" />
                    </summary>

                    <div className="paper-steps">
                      {person.steps.map((step) => {
                        const meta = LINE_META[step.mode];
                        const others = step.withTravellers
                          .filter((id) => id !== trav.id)
                          .map((id) => scenario.travellers.find((t) => t.id === id)?.name)
                          .filter(Boolean);
                        return (
                          <div key={step.id} className="paper-step-row">
                            <span className="paper-step-time tabular">{step.depart}</span>
                            <div className="paper-step-main">
                              <div className="paper-step-head">
                                <span
                                  className="line-badge"
                                  style={{ background: meta.color, color: meta.textColor }}
                                >
                                  {step.lineLabel}
                                </span>
                                {others.length > 0 && (
                                  <span className="paper-together-pill">
                                    with {others.join(", ")}
                                  </span>
                                )}
                              </div>
                              <div className="paper-step-stops">
                                {step.kind === "transfer" ? step.marginNote : `${step.from} → ${step.to} (${step.arrive})`}
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </details>
                );
              })}
            </section>

            {option.alternativeSummary && (
              <details className="clean-details paper-alt-box">
                <summary>
                  <span>1 more {category.toLowerCase()} option</span>
                  <ChevronDown size={15} className="chev" />
                </summary>
                <div className="paper-alt-body">{option.alternativeSummary}</div>
              </details>
            )}
          </main>
        </>
      )}
    </div>
  );
};
