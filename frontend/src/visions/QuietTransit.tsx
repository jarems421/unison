import React, { useState } from "react";
import { ChevronDown, Lock, SlidersHorizontal, Users, Check, AlertCircle } from "lucide-react";
import { CategoryKey, LINE_META, ScenarioData } from "../data/mockScenarios";
import "./quiet.css";

const CATEGORY_LABELS: Record<CategoryKey, string> = {
  Balanced: "Best balance",
  Fastest: "Fastest",
  Cheapest: "Cheapest",
  "Max Together": "Most together",
};

export const QuietTransit: React.FC<{ scenario: ScenarioData }> = ({ scenario }) => {
  const [category, setCategory] = useState<CategoryKey>("Balanced");
  const [editingGroup, setEditingGroup] = useState(false);
  const [lockedPair, setLockedPair] = useState(true);
  const [selectedChoice, setSelectedChoice] = useState<string | null>(null);

  const option = scenario.options[category];
  const disruption = scenario.disruption;

  return (
    <div className="quiet-app">
      {/* Simple conversational header */}
      <header className="quiet-header">
        <div className="quiet-header-top">
          <span className="quiet-brand">unison</span>
          <button
            type="button"
            className="quiet-pill-btn"
            onClick={() => setEditingGroup((v) => !v)}
            aria-expanded={editingGroup}
          >
            <Users size={13} />
            <span>{scenario.travellers.length} people</span>
            <SlidersHorizontal size={12} />
          </button>
        </div>

        <h1 className="quiet-title">{scenario.subtitle}</h1>

        {/* Optional lightweight inline group editor preview */}
        {editingGroup && (
          <div className="quiet-drawer" aria-label="Group setup preview">
            <div className="quiet-drawer-list">
              {scenario.travellers.map((t) => (
                <div key={t.id} className="quiet-drawer-row">
                  <span className="avatar-dot" style={{ background: t.color }}>
                    {t.initials}
                  </span>
                  <div className="quiet-drawer-text">
                    <strong>{t.name}</strong>
                    <span>
                      {t.origin} → {t.destination}
                    </span>
                  </div>
                </div>
              ))}
            </div>
            <button
              type="button"
              className={`quiet-lock-toggle ${lockedPair ? "is-on" : ""}`}
              onClick={() => setLockedPair((v) => !v)}
              aria-pressed={lockedPair}
            >
              <Lock size={13} />
              <span>
                {lockedPair
                  ? `Require ${scenario.travellers[0]?.name} & ${scenario.travellers[1]?.name} to share a ride`
                  : "No strict companion lock"}
              </span>
            </button>
          </div>
        )}
      </header>

      <main className="quiet-body">
        {disruption ? (
          <section className="quiet-card quiet-disruption">
            <div className="quiet-tag">Needs your say</div>
            <h2 className="quiet-card-title">{disruption.title}</h2>
            <p className="quiet-sub">{disruption.whatHappened}</p>

            <div className="quiet-options">
              {disruption.choices.map((c) => {
                const chosen = selectedChoice === c.id;
                return (
                  <button
                    key={c.id}
                    type="button"
                    className={`quiet-option-btn ${chosen ? "is-chosen" : ""}`}
                    onClick={() => setSelectedChoice(c.id)}
                  >
                    <div className="quiet-option-head">
                      <span>{c.label}</span>
                      {chosen && <Check size={16} />}
                    </div>
                    <p>{c.summary}</p>
                    <div className="quiet-impact-line">
                      {c.impactBadges.map((b) => b.text).join(" · ")}
                    </div>
                  </button>
                );
              })}
            </div>

            {selectedChoice && (
              <p className="quiet-confirm-note">
                Your vote is saved. We&apos;ll update the trip only once Sam confirms too.
              </p>
            )}
          </section>
        ) : (
          <>
            {/* Simple rounded pill selector */}
            <div className="quiet-pills" role="tablist" aria-label="Journey style">
              {(Object.keys(CATEGORY_LABELS) as CategoryKey[]).map((key) => (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  className="quiet-pill"
                  aria-selected={category === key}
                  onClick={() => setCategory(key)}
                >
                  {CATEGORY_LABELS[key]}
                </button>
              ))}
            </div>

            {/* Calm primary narrative card */}
            <section className="quiet-card">
              <div className="quiet-hero-meta tabular">
                <span>{option.togetherMin} mins together</span>
                <span>·</span>
                <span>
                  {option.maxExtraMin === 0 ? "No extra delay" : `Up to +${option.maxExtraMin} min`}
                </span>
                <span>·</span>
                <span>{option.totalFareText}</span>
              </div>

              <h2 className="quiet-card-title">{option.headline}</h2>
              <p className="quiet-sub">{option.plainSummary}</p>

              {/* Simple human moments (3–4 clean rows, no clutter) */}
              <ol className="quiet-moments">
                {option.nodes.map((node) => (
                  <li key={node.id} className="quiet-moment">
                    <span className="quiet-moment-time tabular">{node.time}</span>
                    <div className="quiet-moment-dot" data-kind={node.kind} />
                    <div className="quiet-moment-body">
                      <div className="quiet-moment-head">{node.headline}</div>
                      <div className="quiet-moment-detail">{node.detail}</div>
                    </div>
                  </li>
                ))}
              </ol>

              {/* Honest warning/caveat, calm and single-line unless tapped */}
              {(option.fragileWarning || option.fareCaveat) && (
                <div className="quiet-honest-note">
                  <AlertCircle size={15} />
                  <span>{option.fragileWarning ?? option.fareCaveat}</span>
                </div>
              )}
            </section>

            {/* Progressive disclosure 1: Why this plan? */}
            <details className="clean-details quiet-accordion">
              <summary>
                <span>Why we suggest this</span>
                <ChevronDown size={16} className="chev" />
              </summary>
              <div className="quiet-acc-body">
                <p>{option.whyRecommended}</p>
                {option.fareCaveat && <p className="quiet-caveat">{option.fareCaveat}</p>}
                {option.alternativeSummary && (
                  <p className="quiet-alt-hint">Alternative: {option.alternativeSummary}</p>
                )}
              </div>
            </details>

            {/* Progressive disclosure 2: Individual breakdown */}
            <details className="clean-details quiet-accordion" open>
              <summary>
                <span>Each person&apos;s trip ({option.people.length})</span>
                <ChevronDown size={16} className="chev" />
              </summary>
              <div className="quiet-people-list">
                {option.people.map((person) => {
                  const trav = scenario.travellers.find((t) => t.id === person.travellerId);
                  if (!trav) return null;
                  return (
                    <details key={trav.id} className="clean-details quiet-person">
                      <summary>
                        <div className="quiet-person-id">
                          <span className="avatar-dot" style={{ background: trav.color }}>
                            {trav.initials}
                          </span>
                          <div>
                            <div className="quiet-person-name">{trav.name}</div>
                            <div className="quiet-person-sub">
                              Arrives {person.arriveAt}{" "}
                              {person.extraMin === 0 ? "(fastest)" : `(+${person.extraMin}m)`}
                            </div>
                          </div>
                        </div>
                        <div className="quiet-person-fare tabular">
                          <span>{person.fareText}</span>
                          <ChevronDown size={14} className="chev" />
                        </div>
                      </summary>
                      <div className="quiet-person-steps">
                        {person.steps.map((s) => {
                          const meta = LINE_META[s.mode];
                          return (
                            <div key={s.id} className="quiet-step-line">
                              <span
                                className="line-badge"
                                style={{ background: meta.color, color: meta.textColor }}
                              >
                                {meta.short}
                              </span>
                              <span>
                                {s.kind === "transfer"
                                  ? s.marginNote
                                  : `${s.from} ${s.depart} → ${s.to} ${s.arrive}`}
                              </span>
                            </div>
                          );
                        })}
                        <div className="quiet-person-meta">
                          {person.savingAmountText ? `${person.savingAmountText} (${person.savingNote})` : person.savingNote} · {person.tightestNote}
                        </div>
                      </div>
                    </details>
                  );
                })}
              </div>
            </details>
          </>
        )}
      </main>
    </div>
  );
};
