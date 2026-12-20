import React, { useState } from "react";
import { Check, ChevronDown, ChevronRight, Moon, SlidersHorizontal, Sun } from "lucide-react";
import { CategoryKey, LINE_META, ScenarioData } from "../data/mockScenarios";
import { LondonMap } from "../components/LondonMap";
import "./quietmap.css";

const CATEGORIES: { key: CategoryKey; label: string }[] = [
  { key: "Balanced", label: "Balanced" },
  { key: "Fastest", label: "Fastest" },
  { key: "Cheapest", label: "Cheapest" },
  { key: "Max Together", label: "Together" },
];

export const QuietMap: React.FC<{ scenario: ScenarioData }> = ({ scenario }) => {
  const [category, setCategory] = useState<CategoryKey>("Balanced");
  const [focusedTravellerId, setFocusedTravellerId] = useState<string | null>(null);
  const [expandedSheet, setExpandedSheet] = useState(false);
  const [darkMode, setDarkMode] = useState(false);
  const [selectedChoice, setSelectedChoice] = useState<string | null>(null);

  const option = scenario.options[category];
  const disruption = scenario.disruption;
  const flow = option.unifiedFlow ?? scenario.options.Balanced.unifiedFlow ?? [];

  const togetherBlock = flow.find((b) => b.kind === "together");
  const eventBlock = flow.find((b) => b.kind === "event");
  const branchBlocks = flow.filter((b) => b.kind === "branches");

  // Compute average share % for the proportional "Together Bar"
  const activeSharedPeople = option.people.filter((p) => p.sharedMin > 0);
  const sharedPct = activeSharedPeople.length
    ? Math.round(
        (activeSharedPeople.reduce((acc, p) => acc + p.sharedMin, 0) /
          Math.max(
            1,
            activeSharedPeople.reduce((acc, p) => acc + p.sharedMin + p.aloneMin, 0)
          )) *
          100
      )
    : 65;

  const isConverge = scenario.id === "s2-converge";
  const togetherMembers = (
    togetherBlock && togetherBlock.kind === "together"
      ? togetherBlock.travellers
      : scenario.travellers.map((t) => t.id)
  )
    .map((id) => scenario.travellers.find((t) => t.id === id))
    .filter(Boolean);

  // Per-person money savers (only people who actually save money)
  const moneySavers = option.people
    .filter((p) => p.savingAmountText)
    .map((p) => {
      const t = scenario.travellers.find((x) => x.id === p.travellerId);
      return t ? `${t.name} ${p.savingAmountText?.replace("Saves ", "−")}` : null;
    })
    .filter(Boolean);

  const focusedPerson = focusedTravellerId
    ? option.people.find((p) => p.travellerId === focusedTravellerId)
    : null;
  const focusedTraveller = focusedTravellerId
    ? scenario.travellers.find((t) => t.id === focusedTravellerId)
    : null;

  return (
    <div className={`qm-app ${darkMode ? "is-dark" : ""}`}>
      {/* Top Map Canvas */}
      <div className={`qm-map-area ${expandedSheet ? "is-compact" : ""}`}>
        <LondonMap
          option={option}
          travellers={scenario.travellers}
          focusedTravellerId={focusedTravellerId}
          dark={darkMode}
          livePosition={disruption ? { x: 48, y: 52, label: "Alex" } : null}
        />

        {/* Compact top trip pill + theme toggle */}
        <div className="qm-top-bar">
          <div className="qm-trip-pill">
            <span className="qm-brand-mark" aria-hidden="true" />
            <span className="qm-trip-text">{scenario.subtitle}</span>
            <SlidersHorizontal size={13} className="qm-edit-ico" />
          </div>
          <button
            type="button"
            className="qm-theme-btn"
            onClick={() => setDarkMode((v) => !v)}
            aria-label={darkMode ? "Switch to light mode" : "Switch to dark mode"}
          >
            {darkMode ? <Sun size={14} /> : <Moon size={14} />}
          </button>
        </div>
      </div>

      {/* Bottom Sheet */}
      <section className={`qm-sheet ${expandedSheet ? "is-tall" : ""}`} aria-label="Collective journey">
        <button
          type="button"
          className="qm-grab-btn"
          onClick={() => setExpandedSheet((v) => !v)}
          aria-label={expandedSheet ? "Show more map" : "Expand journey sheet"}
        >
          <span className="qm-grabber" />
        </button>

        {disruption ? (
          <div className="qm-scroll">
            <div className="qm-live-head">
              <span className="qm-live-badge">Live · {disruption.detectedAt}</span>
              <span className="qm-live-scope">Alex &amp; Sam decide · Leo unaffected</span>
            </div>

            <h2 className="qm-hero-title">{disruption.title}</h2>

            <div className="qm-choices">
              {disruption.choices.map((c) => {
                const chosen = selectedChoice === c.id;
                return (
                  <button
                    key={c.id}
                    type="button"
                    className={`qm-choice ${chosen ? "is-chosen" : ""}`}
                    onClick={() => setSelectedChoice(c.id)}
                  >
                    <div className="qm-choice-row">
                      <strong>{c.label}</strong>
                      {chosen && <Check size={15} />}
                    </div>
                    <div className="qm-choice-sub">
                      {c.impactBadges.map((b) => b.text).join("  ·  ")}
                    </div>
                  </button>
                );
              })}
            </div>

            {selectedChoice && (
              <div className="qm-wait-msg">Saved. Route only changes once Sam agrees too.</div>
            )}
          </div>
        ) : (
          <div className="qm-scroll">
            {/* 4 clean route presets */}
            <div className="qm-cats" role="tablist" aria-label="Route style">
              {CATEGORIES.map((c) => (
                <button
                  key={c.key}
                  type="button"
                  role="tab"
                  className="qm-cat"
                  aria-selected={category === c.key}
                  onClick={() => setCategory(c.key)}
                >
                  {c.label}
                </button>
              ))}
            </div>

            {/* HERO: Unison USP — Travelling Together + Proportional Ribbon + Sold Benefits */}
            <div className="qm-usp-hero">
              <div className="qm-usp-top">
                <div className="qm-avatar-stack">
                  {togetherMembers.map((m) =>
                    m ? (
                      <span
                        key={m.id}
                        className="avatar-dot qm-stack-dot"
                        style={{ background: m.color }}
                        title={m.name}
                      >
                        {m.initials}
                      </span>
                    ) : null
                  )}
                </div>
                <div className="qm-usp-headline tabular">
                  <strong>{option.togetherMin} min together</strong>
                  <span className="qm-pct-tag">{sharedPct}% of trip</span>
                </div>
                <span className="qm-fare-total tabular">{option.totalFareText}</span>
              </div>

              {/* Proportional "Together vs Solo" Visual Bar */}
              <div className="qm-ribbon" aria-label={`${sharedPct}% of journey spent together`}>
                {isConverge && (
                  <div className="qm-ribbon-solo" style={{ width: `${Math.max(14, 100 - sharedPct)}%` }}>
                    <span>Meet up</span>
                  </div>
                )}
                <div className="qm-ribbon-shared" style={{ width: `${sharedPct}%` }}>
                  <span>Together · {option.togetherMin}m</span>
                </div>
                {!isConverge && (
                  <div className="qm-ribbon-solo" style={{ width: `${Math.max(14, 100 - sharedPct)}%` }}>
                    <span>Solo finish</span>
                  </div>
                )}
              </div>

              {/* Sold Benefits Strip — only shows real wins */}
              <div className="qm-benefits">
                {option.overallMoneySavedText && (
                  <span className="qm-benefit is-money">
                    <Check size={12} />
                    {option.overallMoneySavedText}
                    {moneySavers.length > 0 && (
                      <em> ({moneySavers.join(" · ")})</em>
                    )}
                  </span>
                )}
                <span className="qm-benefit is-time">
                  {option.overallTimeNote}
                </span>
              </div>
            </div>

            {/* SHARED JOURNEY CARD (Main Event) */}
            {togetherBlock && togetherBlock.kind === "together" && (
              <div className="qm-shared-card">
                <div className="qm-shared-head">
                  <span className="qm-shared-label">
                    {togetherBlock.fromStop} → {togetherBlock.toStop}
                  </span>
                  <span className="qm-shared-clock tabular">{togetherBlock.timeRange}</span>
                </div>

                <div className="qm-shared-lines">
                  {togetherBlock.modes.map((m, idx) => {
                    const meta = LINE_META[m];
                    return (
                      <React.Fragment key={`${m}-${idx}`}>
                        {idx > 0 && <ChevronRight size={12} className="qm-arrow" />}
                        <span
                          className="line-badge"
                          style={{ background: meta.color, color: meta.textColor }}
                        >
                          {meta.name}
                        </span>
                      </React.Fragment>
                    );
                  })}
                  {eventBlock && eventBlock.kind === "event" && (
                    <span className="qm-split-inline">
                      · {eventBlock.eventType === "split" ? "Split" : "Join"} {eventBlock.stop} ({eventBlock.time})
                    </span>
                  )}
                </div>
              </div>
            )}

            {/* COMPACT SUBORDINATE BRANCH PILLS (Tap any person to isolate on map & peek their tail) */}
            {branchBlocks.length > 0 && (
              <div className="qm-tails-section">
                <div className="qm-tails-caption">
                  {isConverge ? "Before & after · Tap a person to highlight" : "Short solo finish · Tap to inspect"}
                </div>
                <div className="qm-tail-grid">
                  {branchBlocks.flatMap((blk) =>
                    blk.kind === "branches"
                      ? blk.items.map((item) => {
                          const trav = scenario.travellers.find((t) => t.id === item.travellerId);
                          if (!trav) return null;
                          const isFocused = focusedTravellerId === trav.id;
                          return (
                            <button
                              key={`${blk.id}-${trav.id}`}
                              type="button"
                              className={`qm-tail-pill ${isFocused ? "is-active" : ""}`}
                              aria-pressed={isFocused}
                              onClick={() =>
                                setFocusedTravellerId((cur) => (cur === trav.id ? null : trav.id))
                              }
                            >
                              <div className="qm-tail-top">
                                <span className="avatar-dot qm-mini-dot" style={{ background: trav.color }}>
                                  {trav.initials}
                                </span>
                                <strong>{trav.name}</strong>
                                <span className="qm-tail-time tabular">{item.timeText}</span>
                              </div>
                              <div className="qm-tail-sub">
                                <span>{item.statusText}</span>
                                {item.savingText && (
                                  <span className="qm-tail-save">{item.savingText}</span>
                                )}
                              </div>
                              {item.warning && (
                                <div className="qm-tail-warn">{item.warning}</div>
                              )}
                            </button>
                          );
                        })
                      : []
                  )}
                </div>

                {/* Focused person quick preview when tapped */}
                {focusedPerson && focusedTraveller && (
                  <div className="qm-focus-drawer">
                    <div className="qm-focus-head tabular">
                      <strong>
                        {focusedTraveller.name}: {focusedTraveller.origin} → {focusedTraveller.destination}
                      </strong>
                      <span>
                        {focusedPerson.fareText} · {focusedPerson.savingNote}
                      </span>
                    </div>
                    <div className="qm-focus-steps">
                      {focusedPerson.steps.map((s) => {
                        const meta = LINE_META[s.mode];
                        return (
                          <div key={s.id} className="qm-focus-step tabular">
                            <span className="qm-focus-clock">{s.depart}</span>
                            <span
                              className="line-badge"
                              style={{ background: meta.color, color: meta.textColor }}
                            >
                              {meta.short}
                            </span>
                            <span>
                              {s.kind === "transfer" ? s.marginNote : `${s.from} → ${s.to}`}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Quiet disclosure for alternatives & full times */}
            <details className="clean-details qm-more">
              <summary>
                <span>More details &amp; alternatives</span>
                <ChevronDown size={14} className="chev" />
              </summary>
              <div className="qm-more-body">
                <p>{option.whyRecommended}</p>
                {option.alternativeSummary && (
                  <p className="qm-alt-link">{option.alternativeSummary}</p>
                )}
              </div>
            </details>
          </div>
        )}
      </section>
    </div>
  );
};
