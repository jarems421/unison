import React, { useState } from "react";
import { Check, ChevronDown, ChevronRight, Clock, GitFork, GitMerge, X } from "lucide-react";
import { CategoryKey, LINE_META, ScenarioData } from "../data/mockScenarios";
import { RealLondonMap } from "../components/RealLondonMap";
import "./hearth.css";

const CATEGORIES: { key: CategoryKey; label: string }[] = [
  { key: "Balanced", label: "Balanced" },
  { key: "Fastest", label: "Fastest" },
  { key: "Cheapest", label: "Cheapest" },
  { key: "Max Together", label: "Together" },
];

export const HearthConcept: React.FC<{ scenario: ScenarioData }> = ({ scenario }) => {
  const [category, setCategory] = useState<CategoryKey>("Balanced");
  const [focusedId, setFocusedId] = useState<string | null>(null);
  const [sheetTall, setSheetTall] = useState(false);
  const [decision, setDecision] = useState<"accepted" | "declined" | null>(null);

  const option = scenario.options[category];
  const disruption = scenario.disruption;
  const flow = option.unifiedFlow ?? scenario.options.Balanced.unifiedFlow ?? [];
  const togetherBlock = flow.find((b) => b.kind === "together");
  const eventBlock = flow.find((b) => b.kind === "event");
  const isConverge = scenario.id === "s2-converge";

  const sharedPeople = option.people.filter((p) => p.sharedMin > 0);
  const sharedPct = sharedPeople.length
    ? Math.round(
        (sharedPeople.reduce((s, p) => s + p.sharedMin, 0) /
          Math.max(1, sharedPeople.reduce((s, p) => s + p.sharedMin + p.aloneMin, 0))) *
          100
      )
    : 65;

  return (
    <div className="hearth-app">
      {/* Real Interactive London Map */}
      <div className={`hearth-map ${sheetTall ? "is-compact" : ""}`}>
        <RealLondonMap
          scenarioId={scenario.id}
          category={category}
          travellers={scenario.travellers}
          focusedTravellerId={focusedId}
          variant="voyager"
          accentColor="#C8553D"
        />

        {/* Floating warm trip header */}
        <div className="hearth-top-overlay">
          <div className="hearth-trip-bar">
            <span className="hearth-wordmark">Unison</span>
            <span className="hearth-sep" />
            <span className="hearth-route-title">{scenario.subtitle}</span>
          </div>
        </div>
      </div>

      {/* Warm Editorial Bottom Sheet */}
      <section className={`hearth-sheet ${sheetTall ? "is-tall" : ""}`}>
        <button
          type="button"
          className="hearth-grab-zone"
          onClick={() => setSheetTall((v) => !v)}
          aria-label="Resize sheet"
        >
          <span className="hearth-grab" />
        </button>

        {disruption ? (
          <div className="hearth-scroll">
            {/* Persistent Group Presence Strip — stays connected even after splitting */}
            <div className="hearth-presence-strip" aria-label="Live group status">
              <div className="hearth-presence-item is-you">
                <span className="avatar-dot" style={{ background: "#1A56DB" }}>AL</span>
                <div>
                  <strong>You · Jubilee</strong>
                  <span>Southwark in 1m</span>
                </div>
              </div>
              <div className="hearth-presence-item is-alert">
                <span className="avatar-dot" style={{ background: "#0F766E" }}>SM</span>
                <div>
                  <strong>Sam · +4m</strong>
                  <span>Boarding 19:54</span>
                </div>
              </div>
              <div className="hearth-presence-item">
                <span className="avatar-dot" style={{ background: "#B45309" }}>LE</span>
                <div>
                  <strong>Leo · OK</strong>
                  <span>20:18 Lewisham</span>
                </div>
              </div>
            </div>

            {/* Clear Decision Card */}
            <div className="hearth-decision-card">
              <div className="hearth-decision-eyebrow">Decision needed · Alex &amp; Sam</div>
              <h2 className="hearth-serif-title">Wait 4 mins for Sam at London Bridge?</h2>

              <div className="hearth-approval-track">
                <span className={`hearth-approver ${decision === "accepted" ? "is-ok" : ""}`}>
                  You: {decision === "accepted" ? "Agreed" : decision === "declined" ? "Declined" : "Your turn"}
                </span>
                <span className="hearth-approver is-waiting">
                  <Clock size={11} /> Sam: Waiting
                </span>
                <span className="hearth-unaffected">Leo unaffected</span>
              </div>

              <div className="hearth-consequences">
                <div className="hearth-conseq-row">
                  <span className="avatar-dot hearth-xs" style={{ background: "#1A56DB" }}>AL</span>
                  <span>Arrive 20:22 <strong>(+5 min)</strong> · Ride together from London Bridge</span>
                </div>
                <div className="hearth-conseq-row">
                  <span className="avatar-dot hearth-xs" style={{ background: "#0F766E" }}>SM</span>
                  <span>Arrive 20:12 <strong>(on time)</strong> · Still catches 20:06 train</span>
                </div>
              </div>

              <div className="hearth-decision-actions">
                <button
                  type="button"
                  className={`hearth-btn-primary ${decision === "accepted" ? "is-done" : ""}`}
                  onClick={() => setDecision("accepted")}
                >
                  <Check size={15} />
                  {decision === "accepted" ? "Agreed · Waiting for Sam" : "Wait at London Bridge"}
                </button>
                <button
                  type="button"
                  className={`hearth-btn-secondary ${decision === "declined" ? "is-done" : ""}`}
                  onClick={() => setDecision("declined")}
                >
                  <X size={15} />
                  Stay on my train
                </button>
              </div>

              <p className="hearth-decline-note">
                {decision === "declined"
                  ? "Kept your current route: stay aboard to Canada Water (20:17). Sam will continue to Deptford (20:12)."
                  : "If either person declines, your current train to Canada Water (20:17) stays active unchanged."}
              </p>
            </div>
          </div>
        ) : (
          <div className="hearth-scroll">
            {/* Category Tabs */}
            <div className="hearth-tabs" role="tablist" aria-label="Journey priority">
              {CATEGORIES.map((c) => (
                <button
                  key={c.key}
                  type="button"
                  role="tab"
                  className="hearth-tab"
                  aria-selected={category === c.key}
                  onClick={() => setCategory(c.key)}
                >
                  {c.label}
                </button>
              ))}
            </div>

            {/* Hero Editorial Headline + Honest Subgroup Clarity */}
            <div className="hearth-hero">
              <div className="hearth-hero-top">
                <h2 className="hearth-serif-title tabular">
                  {isConverge ? "Meet along the way" : `${option.togetherMin} mins together`}
                </h2>
                {option.overallMoneySavedText && (
                  <span className="hearth-save-tag">{option.overallMoneySavedText}</span>
                )}
              </div>

              {/* Subgroup breakdown — avoids ambiguous group-wide metrics */}
              <div className="hearth-subgroups">
                {isConverge ? (
                  <>
                    <span className="hearth-sub-pill">Alex + Maya · 14 min</span>
                    <span className="hearth-sub-pill">+ Liam at Bond St · 2 min</span>
                    <span className="hearth-sub-pill is-solo">Priya direct · on time</span>
                  </>
                ) : (
                  <div className="hearth-ribbon" aria-label={`${sharedPct}% together`}>
                    <div className="hearth-ribbon-fill" style={{ width: `${sharedPct}%` }}>
                      Together · {option.togetherMin}m ({sharedPct}%)
                    </div>
                    <div className="hearth-ribbon-tail" style={{ width: `${100 - sharedPct}%` }}>
                      Solo
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* The Shared Chapter Card */}
            {togetherBlock && togetherBlock.kind === "together" && (
              <div className="hearth-chapter-card">
                <div className="hearth-chapter-top">
                  <div className="hearth-av-row">
                    {togetherBlock.travellers.map((id) => {
                      const t = scenario.travellers.find((x) => x.id === id);
                      return t ? (
                        <span key={id} className="avatar-dot hearth-av" style={{ background: t.color }}>
                          {t.initials}
                        </span>
                      ) : null;
                    })}
                    <span className="hearth-chapter-who">
                      {togetherBlock.fromStop} → {togetherBlock.toStop}
                    </span>
                  </div>
                  <span className="hearth-clock tabular">{togetherBlock.timeRange}</span>
                </div>

                <div className="hearth-lines-row">
                  {togetherBlock.modes.map((m, i) => {
                    const meta = LINE_META[m];
                    return (
                      <React.Fragment key={`${m}-${i}`}>
                        {i > 0 && <ChevronRight size={12} className="hearth-chev" />}
                        <span className="line-badge" style={{ background: meta.color, color: meta.textColor }}>
                          {meta.name}
                        </span>
                      </React.Fragment>
                    );
                  })}
                  {eventBlock && eventBlock.kind === "event" && (
                    <span className="hearth-event-tag">
                      {eventBlock.eventType === "split" ? <GitFork size={11} /> : <GitMerge size={11} />}
                      {eventBlock.eventType === "split" ? "Split" : "Join"} {eventBlock.stop} · {eventBlock.time}
                    </span>
                  )}
                </div>
              </div>
            )}

            {/* Individual Travellers — Individual Fares Prominent, Tap to Focus Map */}
            <div className="hearth-people-grid">
              {option.people.map((p) => {
                const t = scenario.travellers.find((x) => x.id === p.travellerId);
                if (!t) return null;
                const isFocused = focusedId === t.id;
                return (
                  <button
                    key={t.id}
                    type="button"
                    className={`hearth-person-card ${isFocused ? "is-focused" : ""}`}
                    aria-pressed={isFocused}
                    onClick={() => setFocusedId((cur) => (cur === t.id ? null : t.id))}
                  >
                    <div className="hearth-p-head">
                      <span className="avatar-dot hearth-xs" style={{ background: t.color }}>
                        {t.initials}
                      </span>
                      <strong>{t.name}</strong>
                      <span className="hearth-p-fare tabular">{p.fareText}</span>
                    </div>

                    <div className="hearth-p-dest">{t.destination}</div>

                    <div className="hearth-p-foot tabular">
                      <span className="hearth-p-arr">{p.arriveAt}</span>
                      <span className={`hearth-p-delta ${p.extraMin > 0 ? "is-plus" : ""}`}>
                        {p.extraMin === 0 ? "On time" : `+${p.extraMin} min`}
                      </span>
                    </div>

                    {p.savingAmountText && (
                      <div className="hearth-p-save">{p.savingAmountText}</div>
                    )}
                    {p.fragile && (
                      <div className="hearth-p-warn">Quick 3m change · Canada Water</div>
                    )}
                  </button>
                );
              })}
            </div>

            {/* Progressive disclosure: Why recommended & alternatives */}
            <details className="clean-details hearth-details">
              <summary>
                <span>Why this option &amp; alternatives</span>
                <ChevronDown size={14} className="chev" />
              </summary>
              <div className="hearth-details-body">
                <p>{option.whyRecommended}</p>
                {option.alternativeSummary && (
                  <p className="hearth-alt">{option.alternativeSummary}</p>
                )}
              </div>
            </details>
          </div>
        )}
      </section>
    </div>
  );
};
