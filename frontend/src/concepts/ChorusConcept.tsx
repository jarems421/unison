import React, { useState } from "react";
import { Check, ChevronDown, ChevronRight, Clock, Navigation, X } from "lucide-react";
import { CategoryKey, LINE_META, ScenarioData } from "../data/mockScenarios";
import { RealLondonMap } from "../components/RealLondonMap";
import "./chorus.css";

const CATEGORIES: { key: CategoryKey; label: string }[] = [
  { key: "Balanced", label: "Balanced" },
  { key: "Fastest", label: "Fastest" },
  { key: "Cheapest", label: "Cheapest" },
  { key: "Max Together", label: "Together" },
];

export const ChorusConcept: React.FC<{ scenario: ScenarioData }> = ({ scenario }) => {
  const [category, setCategory] = useState<CategoryKey>("Balanced");
  const [focusedId, setFocusedId] = useState<string | null>(null);
  const [sheetTall, setSheetTall] = useState(false);
  const [reply, setReply] = useState<"accept" | "decline" | null>(null);

  const option = scenario.options[category];
  const disruption = scenario.disruption;
  const flow = option.unifiedFlow ?? scenario.options.Balanced.unifiedFlow ?? [];
  const togetherBlock = flow.find((b) => b.kind === "together");
  const eventBlock = flow.find((b) => b.kind === "event");
  const isConverge = scenario.id === "s2-converge";

  const focusedPerson = focusedId
    ? option.people.find((p) => p.travellerId === focusedId)
    : null;
  const focusedTrav = focusedId
    ? scenario.travellers.find((t) => t.id === focusedId)
    : null;

  return (
    <div className="ch-app">
      {/* Positron Minimalist London Map */}
      <div className={`ch-map ${sheetTall ? "is-compact" : ""}`}>
        <RealLondonMap
          scenarioId={scenario.id}
          category={category}
          travellers={scenario.travellers}
          focusedTravellerId={focusedId}
          variant="positron"
          accentColor="#0F766E"
        />

        <div className="ch-top-bar">
          <div className="ch-trip-chip">
            <span className="ch-logo">unison</span>
            <span className="ch-subtitle">{scenario.subtitle}</span>
          </div>
        </div>
      </div>

      {/* Fresh Studio White Sheet */}
      <section className={`ch-sheet ${sheetTall ? "is-tall" : ""}`}>
        <button
          type="button"
          className="ch-grab-btn"
          onClick={() => setSheetTall((v) => !v)}
          aria-label="Resize sheet"
        >
          <span className="ch-grab" />
        </button>

        {disruption ? (
          <div className="ch-scroll">
            {/* Personal Active Guidance Hero */}
            <div className="ch-active-hero">
              <div className="ch-active-next">
                <Navigation size={15} />
                <div>
                  <strong>Approaching Southwark · 1 min</strong>
                  <span>Jubilee eastbound · Stay aboard to London Bridge</span>
                </div>
              </div>
            </div>

            {/* Action Required Decision Panel */}
            <div className="ch-alert-panel">
              <div className="ch-alert-top">
                <span className="ch-urgent-pill">Action needed</span>
                <span className="ch-alert-who">Alex &amp; Sam · Leo unaffected</span>
              </div>
              <h2 className="ch-alert-title">Sam missed the 19:49 — wait 4 min at London Bridge?</h2>
              <div className="ch-approval-row">
                <span className={`ch-ap-badge ${reply === "accept" ? "is-yes" : ""}`}>
                  Alex (You): {reply === "accept" ? "Accepted" : reply === "decline" ? "Declined" : "Decide"}
                </span>
                <span className="ch-ap-badge is-pending">
                  <Clock size={11} /> Sam: Pending
                </span>
              </div>

              <div className="ch-impact-list tabular">
                <div><strong>If accepted:</strong> Alex 20:22 (+5m) · Sam 20:12 (on time)</div>
                <div><strong>If declined:</strong> Alex stays on train (20:17) · Sam rides next train (20:12)</div>
              </div>

              <div className="ch-btn-row">
                <button
                  type="button"
                  className={`ch-btn-accept ${reply === "accept" ? "is-active" : ""}`}
                  onClick={() => setReply("accept")}
                >
                  <Check size={14} /> {reply === "accept" ? "Accepted" : "Accept wait"}
                </button>
                <button
                  type="button"
                  className={`ch-btn-decline ${reply === "decline" ? "is-active" : ""}`}
                  onClick={() => setReply("decline")}
                >
                  <X size={14} /> Decline
                </button>
              </div>
            </div>

            {/* Companion Progress Bars (Connected even after splitting) */}
            <div className="ch-progress-card">
              <div className="ch-prog-title">Companion progress</div>
              <div className="ch-prog-row">
                <span className="avatar-dot ch-xs" style={{ background: "#0F766E" }}>SM</span>
                <div className="ch-prog-mid">
                  <div className="ch-prog-head">
                    <strong>Sam</strong>
                    <span className="tabular">ETA 20:12 · Deptford</span>
                  </div>
                  <div className="ch-bar"><i style={{ width: "38%", background: "#0F766E" }} /></div>
                </div>
              </div>
              <div className="ch-prog-row">
                <span className="avatar-dot ch-xs" style={{ background: "#B45309" }}>LE</span>
                <div className="ch-prog-mid">
                  <div className="ch-prog-head">
                    <strong>Leo (separate route)</strong>
                    <span className="tabular">ETA 20:18 · Lewisham</span>
                  </div>
                  <div className="ch-bar"><i style={{ width: "62%", background: "#B45309" }} /></div>
                </div>
              </div>
            </div>
          </div>
        ) : (
          <div className="ch-scroll">
            {/* Friend Presence Strip — Human faces/initials first with individual fares */}
            <div className="ch-presence-row" role="group" aria-label="Travellers">
              {option.people.map((p) => {
                const t = scenario.travellers.find((x) => x.id === p.travellerId);
                if (!t) return null;
                const active = focusedId === t.id;
                return (
                  <button
                    key={t.id}
                    type="button"
                    className={`ch-friend-pill ${active ? "is-active" : ""}`}
                    aria-pressed={active}
                    onClick={() => setFocusedId((cur) => (cur === t.id ? null : t.id))}
                  >
                    <span className="avatar-dot ch-av" style={{ background: t.color }}>
                      {t.initials}
                    </span>
                    <div className="ch-fp-text">
                      <strong>{t.name}</strong>
                      <span className="tabular">
                        {p.fareText} · {p.extraMin === 0 ? "0m" : `+${p.extraMin}m`}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Category Tabs */}
            <div className="ch-tabs" role="tablist">
              {CATEGORIES.map((c) => (
                <button
                  key={c.key}
                  type="button"
                  role="tab"
                  className="ch-tab"
                  aria-selected={category === c.key}
                  onClick={() => setCategory(c.key)}
                >
                  {c.label}
                </button>
              ))}
            </div>

            {/* Together Story Box */}
            <div className="ch-story-card">
              <div className="ch-story-top">
                <div>
                  <div className="ch-story-kicker">
                    {isConverge ? "SUBGROUP COORDINATION" : "TOGETHER"}
                  </div>
                  <h2 className="ch-story-num tabular">
                    {isConverge
                      ? "Alex & Maya 14m · +Liam 2m"
                      : `${option.togetherMin} min riding together`}
                  </h2>
                </div>
                {option.overallMoneySavedText && (
                  <span className="ch-save-chip">{option.overallMoneySavedText}</span>
                )}
              </div>

              {togetherBlock && togetherBlock.kind === "together" && (
                <div className="ch-journey-strip">
                  <div className="ch-strip-stops">
                    <strong>{togetherBlock.fromStop} → {togetherBlock.toStop}</strong>
                    <span className="ch-mono tabular">{togetherBlock.timeRange}</span>
                  </div>
                  <div className="ch-strip-lines">
                    {togetherBlock.modes.map((m, i) => {
                      const meta = LINE_META[m];
                      return (
                        <React.Fragment key={`${m}-${i}`}>
                          {i > 0 && <ChevronRight size={12} />}
                          <span className="line-badge" style={{ background: meta.color, color: meta.textColor }}>
                            {meta.name}
                          </span>
                        </React.Fragment>
                      );
                    })}
                    {eventBlock && eventBlock.kind === "event" && (
                      <span className="ch-event-badge">
                        {eventBlock.eventType === "split" ? "Split" : "Join"} {eventBlock.stop} · {eventBlock.time}
                      </span>
                    )}
                  </div>
                </div>
              )}

              {/* Honest per-person savings / tight-change summary */}
              <div className="ch-facts-row">
                {option.people.map((p) => {
                  const t = scenario.travellers.find((x) => x.id === p.travellerId);
                  if (!t) return null;
                  return (
                    <div key={t.id} className="ch-fact-line tabular">
                      <span>
                        <strong>{t.name}</strong> → {t.destination}
                      </span>
                      <span className="ch-fact-right">
                        {p.savingAmountText && <em className="ch-save-inline">{p.savingAmountText}</em>}
                        {p.fragile && <em className="ch-warn-inline">Quick 3m change</em>}
                        <strong>{p.arriveAt}</strong>
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Spotlight drawer when a friend is tapped */}
            {focusedPerson && focusedTrav && (
              <div className="ch-spotlight">
                <div className="ch-spot-head">
                  <strong>{focusedTrav.name}&apos;s full route ({focusedPerson.fareText})</strong>
                  <span>{focusedPerson.savingNote}</span>
                </div>
                {focusedPerson.steps.map((s) => (
                  <div key={s.id} className="ch-spot-step tabular">
                    <span className="ch-mono">{s.depart}</span>
                    <span>{s.lineLabel}</span>
                    <span className="ch-spot-muted">
                      {s.kind === "transfer" ? s.marginNote : `${s.from} → ${s.to}`}
                    </span>
                  </div>
                ))}
              </div>
            )}

            <details className="clean-details ch-more">
              <summary>
                <span>Why recommended &amp; other options</span>
                <ChevronDown size={14} className="chev" />
              </summary>
              <div className="ch-more-body">
                <p>{option.whyRecommended}</p>
                {option.alternativeSummary && <p className="ch-alt">{option.alternativeSummary}</p>}
              </div>
            </details>
          </div>
        )}
      </section>
    </div>
  );
};
