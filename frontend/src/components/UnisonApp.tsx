import React, { useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Bus,
  Check,
  ChevronDown,
  List,
  TrainFront,
  Users,
} from "lucide-react";
import { LINES, LineId } from "../data/humanScenarios";
import {
  computeFareComparison,
  ContinuousLeg,
  NavScenario,
} from "../data/navigationData";
import { AppExperience, LondonLeafletMap } from "./LondonLeafletMap";
import "../styles/app.css";

export type ColorDirectionKey = "warm-charcoal" | "soft-violet" | "urban-blue";

export const COLOR_DIRECTIONS: Record<
  ColorDirectionKey,
  { name: string; tagline: string; description: string; accent: string }
> = {
  "warm-charcoal": {
    name: "Warm charcoal",
    tagline: "Editorial & focused",
    description:
      "Warm off-white canvas with charcoal controls so real London transport line colours carry the map and guidance cleanly.",
    accent: "#1C1917",
  },
  "soft-violet": {
    name: "Soft violet",
    tagline: "Social & approachable",
    description:
      "Porcelain surfaces with soft violet primary actions and clean London line colours.",
    accent: "#6D4AFF",
  },
  "urban-blue": {
    name: "Urban blue",
    tagline: "Confident & modern",
    description:
      "Crisp white surfaces with urban blue primary actions paired with real London line colours.",
    accent: "#2563EB",
  },
};

const ModeGlyph: React.FC<{ line: LineId }> = ({ line }) =>
  LINES[line].mode === "bus" ? <Bus size={13} /> : <TrainFront size={13} />;

/**
 * Renders one continuous vehicle leg in Journey Details.
 * Social events (e.g. Sam getting off at London Bridge) sit INSIDE the continuous bar
 * so the traveller immediately sees they stay on the same train.
 */
const ContinuousLegBlock: React.FC<{ leg: ContinuousLeg }> = ({ leg }) => {
  const color = LINES[leg.line].color;
  const stopCount = leg.intermediateStops.length;

  return (
    <div className="ua-cleg-wrap">
      <div className="ua-cleg">
        <div className="ua-cleg-rail" aria-hidden="true">
          <span className="ua-cleg-dot" style={{ borderColor: color }} />
          <span className="ua-cleg-bar" style={{ background: color }} />
          <span className="ua-cleg-dot is-end" style={{ borderColor: color }} />
        </div>

        <div className="ua-cleg-content">
          <div className="ua-cleg-top">
            <span className="ua-cleg-name">
              <ModeGlyph line={leg.line} />
              <strong>{leg.lineLabel}</strong>
            </span>
            <span className="ua-cleg-time tabular">{leg.departTime}</span>
          </div>

          <div className="ua-cleg-route">
            {leg.fromStop} → {leg.toStop}
          </div>

          {leg.withNote && <div className="ua-cleg-with">{leg.withNote}</div>}

          {/* Embedded Social Event INSIDE the same continuous train leg */}
          {leg.socialEvent && (
            <div className="ua-inleg-event">
              <div className="ua-ile-top">
                <strong>{leg.socialEvent.title}</strong>
                <span className="tabular">{leg.socialEvent.time}</span>
              </div>
              <div className="ua-ile-instr">{leg.socialEvent.instruction}</div>
            </div>
          )}

          {/* Expandable intermediate stops */}
          {stopCount > 0 && (
            <details className="clean-details ua-stops-toggle">
              <summary>
                <span>
                  {stopCount === 1
                    ? leg.intermediateStops[0]
                    : `${stopCount} intermediate stops`}
                </span>
                <ChevronDown size={13} className="chev" />
              </summary>
              <ul className="ua-stops-list">
                {leg.intermediateStops.map((s, idx) => (
                  <li key={idx}>{s}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      </div>

      {/* Vehicle transfer walking note between legs */}
      {leg.transferAfter && (
        <div className={`ua-transfer-row ${leg.transferAfter.tight ? "is-tight" : ""}`}>
          <span className="ua-transfer-dots" aria-hidden="true" />
          <span>{leg.transferAfter.text}</span>
        </div>
      )}
    </div>
  );
};

interface UnisonAppProps {
  scenario: NavScenario;
  direction: ColorDirectionKey;
  experience: AppExperience;
  onExperienceChange: (exp: AppExperience) => void;
}

export const UnisonApp: React.FC<UnisonAppProps> = ({
  scenario,
  direction,
  experience,
  onExperienceChange,
}) => {
  const [selectedOptionId, setSelectedOptionId] = useState<string>(scenario.options[0].id);
  const [compareOpen, setCompareOpen] = useState(false);
  const [selectedPersonId, setSelectedPersonId] = useState<string>(scenario.youId);
  const [disruptionActive, setDisruptionActive] = useState(false);
  const [disruptionChoice, setDisruptionChoice] = useState<"wait" | "continue" | null>(null);

  const option =
    scenario.options.find((o) => o.id === selectedOptionId) ?? scenario.options[0];
  const activeNav = scenario.activeNav;
  const accent = COLOR_DIRECTIONS[direction].accent;
  const yourFare = computeFareComparison(option.yourFareInput);

  const activeItinerary =
    option.itineraries.find((it) => it.id === selectedPersonId) ??
    option.itineraries[0];
  const activePersonFare = activeItinerary
    ? computeFareComparison(activeItinerary.fareInput)
    : null;

  const otherCount = scenario.options.length - 1;

  return (
    <div className={`ua-shell theme-${direction}`}>
      {/* PRIMARY NAVIGATION SURFACE: Real Interactive London Map */}
      <div className={`ua-map-stage stage-${experience}`}>
        <LondonLeafletMap
          scenarioId={scenario.id}
          category={option.category}
          experience={experience}
          selectedPersonId={experience === "details" ? selectedPersonId : scenario.youId}
          disruptionActive={disruptionActive}
          accentColor={accent}
        />

        {/* Minimal floating header over map */}
        <div className="ua-map-chrome">
          {experience === "details" ? (
            <button
              type="button"
              className="ua-float-back"
              onClick={() => onExperienceChange("plan")}
            >
              <ArrowLeft size={15} />
              <span>Back to route</span>
            </button>
          ) : experience === "navigate" ? (
            <div className="ua-nav-chrome-row">
              <div className="ua-nav-pill">
                <span className="ua-live-pulse" aria-hidden="true" />
                <span>{activeNav.title}</span>
              </div>
              <button
                type="button"
                className="ua-end-btn"
                onClick={() => {
                  setDisruptionActive(false);
                  setDisruptionChoice(null);
                  onExperienceChange("plan");
                }}
              >
                End
              </button>
            </div>
          ) : (
            <div className="ua-search-pill">
              <span className="ua-wordmark">Unison</span>
              <span className="ua-sep" aria-hidden="true" />
              <span className="ua-search-route">{scenario.routeTitle}</span>
            </div>
          )}
        </div>
      </div>

      {/* BOTTOM ACTIONABLE SHEET */}
      <section className={`ua-sheet stage-${experience}`}>
        <div className="ua-grab" aria-hidden="true" />

        {/* ============ EXPERIENCE 1: PLANNING TOGETHER ============ */}
        {experience === "plan" && (
          <>
            <div className="ua-sheet-scroll">
              {/* Compact Active Route Summary */}
              <div className="ua-selected-summary">
                <div className="ua-ss-head">
                  <strong>{option.displayLabel}</strong>
                  {option.badgeText && (
                    <span className="ua-ss-badge">{option.badgeText}</span>
                  )}
                </div>

                {/* 3 Core Numbers: Total journey | Time together | Your fare */}
                <div className="ua-kpi-strip tabular">
                  <div className="ua-kpi">
                    <span>Total journey</span>
                    <strong>{option.totalJourneyMin} min</strong>
                  </div>
                  <div className="ua-kpi">
                    <span>Time together</span>
                    <strong>{option.togetherMin} min</strong>
                  </div>
                  <div className="ua-kpi">
                    <span>Your fare</span>
                    <strong>{yourFare.displayFare}</strong>
                  </div>
                </div>

                {/* Transport Summary (Line chips + complexity with walking minutes) */}
                <div className="ua-transport-summary">
                  <div className="ua-ts-lines">
                    {option.transportSummary.lines.map((ln, idx) => (
                      <span
                        key={`${ln.id}-${idx}`}
                        className="ua-line-chip"
                        style={{ background: LINES[ln.id].color }}
                      >
                        {ln.label}
                      </span>
                    ))}
                  </div>
                  <span className="ua-ts-complexity">
                    {option.transportSummary.complexityText}
                  </span>
                </div>

                {/* Extra travel + Honest Computed Saving / Fare Status */}
                <div className="ua-ss-notes">
                  <div>{option.extraTravelLine}</div>
                  <div className={`ua-fare-status tone-${yourFare.tone}`}>
                    {yourFare.comparisonLine}
                  </div>
                </div>

                {/* Compare Other Routes Toggle */}
                <button
                  type="button"
                  className="ua-compare-toggle"
                  aria-expanded={compareOpen}
                  onClick={() => setCompareOpen((v) => !v)}
                >
                  <span>
                    {compareOpen
                      ? "Hide other routes"
                      : `Compare other routes (${otherCount})`}
                  </span>
                  <ChevronDown
                    size={15}
                    className={`ua-chev ${compareOpen ? "is-open" : ""}`}
                  />
                </button>
              </div>

              {/* Expandable Comparison List */}
              {compareOpen && (
                <div
                  className="ua-route-picker"
                  role="radiogroup"
                  aria-label="Compare route options"
                >
                  {scenario.options.map((opt) => {
                    const selected = opt.id === option.id;
                    const fare = computeFareComparison(opt.yourFareInput);
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        role="radio"
                        aria-checked={selected}
                        className={`ua-route-row ${selected ? "is-selected" : ""}`}
                        onClick={() => {
                          setSelectedOptionId(opt.id);
                          setCompareOpen(false);
                        }}
                      >
                        <div className="ua-rr-left">
                          <div className="ua-rr-title">
                            {opt.displayLabel}
                            {opt.badgeText && (
                              <span className="ua-rr-badge">{opt.badgeText}</span>
                            )}
                          </div>
                          <div className="ua-rr-sub tabular">
                            <strong>{opt.totalJourneyMin} min total</strong> ·{" "}
                            {opt.togetherMin} min together
                          </div>
                          <div className="ua-rr-extra">
                            {opt.extraTravelShort} · {opt.transportSummary.complexityText}
                          </div>
                        </div>
                        <div className="ua-rr-right tabular">
                          <strong>{fare.displayFare}</strong>
                          {fare.savingShort ? (
                            <span className={`ua-rr-save tone-${fare.tone}`}>
                              {fare.savingShort}
                            </span>
                          ) : (
                            <span className="ua-rr-neutral">
                              {fare.tone === "neutral" ? "Same fare" : "Est. fare"}
                            </span>
                          )}
                        </div>
                      </button>
                    );
                  })}
                  <div className="ua-picker-footnote">
                    Extra travel and savings are compared with your fastest independent journey.
                  </div>
                </div>
              )}

              {/* Station-Labelled Visual Route Spine */}
              <div className="ua-route-spine" aria-label="Selected route stations">
                {option.visualStops.map((st, idx) => {
                  const isLast = idx === option.visualStops.length - 1;
                  const outColor = st.lineOut ? LINES[st.lineOut].color : undefined;
                  return (
                    <div key={`${st.stop}-${idx}`} className="ua-spine-row">
                      <div className="ua-spine-rail" aria-hidden="true">
                        <span
                          className={`ua-node ${st.tag ? "is-key" : ""}`}
                          style={outColor ? { borderColor: outColor } : undefined}
                        />
                        {!isLast && (
                          <span
                            className={`ua-seg ${st.sharedOut ? "is-shared" : "is-solo"}`}
                            style={{ background: outColor }}
                          />
                        )}
                      </div>

                      <div className="ua-spine-content">
                        <div className="ua-spine-top">
                          <span className="ua-spine-stop">{st.stop}</span>
                          {st.tag && <span className="ua-spine-tag">{st.tag}</span>}
                          <span className="ua-spine-time tabular">{st.time}</span>
                        </div>
                        {!isLast && st.lineOut && (
                          <div className="ua-spine-line">
                            <span
                              className="ua-line-dot"
                              style={{ background: LINES[st.lineOut].color }}
                            />
                            <span>
                              {LINES[st.lineOut].name}
                              {st.sharedOut ? " · Together" : " · On your own"}
                            </span>
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Companion Awareness Line */}
              <div className="ua-friend-awareness">
                <Users size={14} />
                <span>{option.friendsSummaryLine}</span>
              </div>
            </div>

            {/* Sticky Bottom Bar */}
            <div className="ua-sticky-footer">
              <button
                type="button"
                className="ua-btn-details"
                onClick={() => {
                  setSelectedPersonId(scenario.youId);
                  onExperienceChange("details");
                }}
              >
                <List size={16} />
                <span>Details</span>
              </button>
              <button
                type="button"
                className="ua-btn-start"
                onClick={() => {
                  setDisruptionActive(false);
                  onExperienceChange("navigate");
                }}
              >
                <span>Start journey</span>
                <ArrowRight size={16} />
              </button>
            </div>
          </>
        )}

        {/* ============ EXPERIENCE 2: NAVIGATING TOGETHER ============ */}
        {experience === "navigate" && (
          <>
            <div className="ua-sheet-scroll">
              {!disruptionActive ? (
                <>
                  <div className="ua-nav-header">
                    <span className="ua-nav-sub">{activeNav.title}</span>
                    <div className="ua-nav-eta-group tabular">
                      <strong className="ua-nav-eta">{activeNav.arrivalTime}</strong>
                      <span className="ua-nav-rem">{activeNav.remainingText}</span>
                    </div>
                  </div>

                  <div className="ua-live-instruction">
                    <span
                      className="ua-live-stripe"
                      style={{ background: LINES[activeNav.lineId].color }}
                      aria-hidden="true"
                    />
                    <div className="ua-live-instr-body">
                      <div className="ua-live-line-name">
                        <TrainFront size={14} />
                        <span>{activeNav.lineDirection}</span>
                      </div>
                      <div className="ua-live-action">{activeNav.instruction}</div>
                      <div className="ua-live-next">
                        <strong>{activeNav.nextStop}</strong> · {activeNav.nextStopEta}
                      </div>
                    </div>
                  </div>

                  <div className="ua-live-milestone">
                    <div className="ua-lm-row">
                      <span className="ua-lm-who">{activeNav.companionLabel}</span>
                      <span className="ua-lm-eta tabular">{activeNav.milestoneEta}</span>
                    </div>
                    <div className="ua-lm-event">{activeNav.milestoneLabel}</div>
                    <div className="ua-lm-after">
                      <span>{activeNav.afterHeader}:</span>{" "}
                      <strong>{activeNav.afterAction}</strong>
                    </div>
                  </div>
                </>
              ) : (
                <div className="ua-disruption">
                  <div className="ua-dis-top">
                    <span
                      className="ua-line-dot"
                      style={{ background: LINES[activeNav.lineId].color }}
                    />
                    <span>
                      {activeNav.nextStop} · {activeNav.nextStopEta}
                    </span>
                  </div>

                  <h1 className="ua-h1">{activeNav.disruption.headline}</h1>
                  <div className="ua-dis-q">{activeNav.disruption.question}</div>

                  <div className="ua-dis-grid">
                    <button
                      type="button"
                      className={`ua-dis-opt ${disruptionChoice === "wait" ? "is-selected" : ""}`}
                      onClick={() => setDisruptionChoice("wait")}
                    >
                      <div className="ua-do-head">
                        <span>Wait</span>
                        {disruptionChoice === "wait" && <Check size={14} />}
                      </div>
                      <strong className="tabular">{activeNav.disruption.waitDelta}</strong>
                      <div className="ua-do-home tabular">{activeNav.disruption.waitHome}</div>
                      <div className="ua-do-sub">{activeNav.disruption.waitOutcome}</div>
                    </button>

                    <button
                      type="button"
                      className={`ua-dis-opt ${disruptionChoice === "continue" ? "is-selected" : ""}`}
                      onClick={() => setDisruptionChoice("continue")}
                    >
                      <div className="ua-do-head">
                        <span>Continue</span>
                        {disruptionChoice === "continue" && <Check size={14} />}
                      </div>
                      <strong className="tabular">{activeNav.disruption.contDelta}</strong>
                      <div className="ua-do-home tabular">{activeNav.disruption.contHome}</div>
                      <div className="ua-do-sub">{activeNav.disruption.contOutcome}</div>
                    </button>
                  </div>

                  <div className="ua-dis-buttons">
                    <button
                      type="button"
                      className="ua-btn-start"
                      onClick={() => setDisruptionChoice("wait")}
                    >
                      {disruptionChoice === "wait" ? "Waiting for confirmation" : "Wait for Sam"}
                    </button>
                    <button
                      type="button"
                      className="ua-btn-secondary-full"
                      onClick={() => setDisruptionChoice("continue")}
                    >
                      {disruptionChoice === "continue" ? "Continuing separately" : "Continue travelling"}
                    </button>
                  </div>

                  <div className="ua-dis-reassure">{activeNav.disruption.reassurance}</div>
                </div>
              )}
            </div>

            <div className="ua-nav-footer">
              <button
                type="button"
                className="ua-sim-toggle"
                onClick={() => {
                  setDisruptionActive((v) => !v);
                  setDisruptionChoice(null);
                }}
              >
                {disruptionActive
                  ? "Return to active guidance"
                  : "Preview: friend misses train"}
              </button>
            </div>
          </>
        )}

        {/* ============ EXPERIENCE 3: VIEWING JOURNEY DETAILS (ONE CONTINUOUS TIMELINE) ============ */}
        {experience === "details" && activeItinerary && activePersonFare && (
          <>
            <div className="ua-sheet-scroll">
              {/* Person selector */}
              <div className="ua-person-tabs" role="tablist" aria-label="Select traveller">
                {option.itineraries.map((person) => (
                  <button
                    key={person.id}
                    type="button"
                    role="tab"
                    className="ua-ptab"
                    aria-selected={selectedPersonId === person.id}
                    onClick={() => setSelectedPersonId(person.id)}
                  >
                    {person.isYou ? `${person.name} (You)` : person.name}
                  </button>
                ))}
              </div>

              {/* Left-aligned prominent Arrival Hero (No long right-aligned rows!) */}
              <div className="ua-details-hero">
                <div className="ua-dh-top">
                  <span className="ua-dh-label">
                    {activeItinerary.isYou
                      ? `Your journey to ${activeItinerary.destination}`
                      : `${activeItinerary.name}'s journey to ${activeItinerary.destination}`}
                  </span>
                  <strong className="ua-dh-arrival tabular">{activeItinerary.arrival}</strong>
                </div>
                <div className="ua-dh-meta tabular">
                  <strong>{activeItinerary.totalMinutes} min</strong> ·{" "}
                  <strong>{activePersonFare.displayFare}</strong>
                  {activePersonFare.savingShort && (
                    <span className={`tone-${activePersonFare.tone}`}>
                      {" "}· {activePersonFare.savingShort}
                    </span>
                  )}
                </div>
                <div className="ua-dh-sub">
                  {activeItinerary.extraTravelSentence}
                  {activePersonFare.tone === "uncertain" &&
                    ` · ${activePersonFare.comparisonLine}`}
                </div>
              </div>

              {/* ONE Continuous Vertical Timeline (Social events sit inside the same vehicle leg!) */}
              <div className="ua-continuous-timeline">
                {activeItinerary.legs.map((leg) => (
                  <ContinuousLegBlock key={leg.id} leg={leg} />
                ))}

                <div className="ua-arrive-end">
                  <span className="ua-arrive-dot" aria-hidden="true" />
                  <strong>Arrive at {activeItinerary.destination}</strong>
                  <span className="ua-arrive-time tabular">{activeItinerary.arrival}</span>
                </div>
              </div>
            </div>

            <div className="ua-sticky-footer">
              <button
                type="button"
                className="ua-btn-start"
                onClick={() => {
                  setDisruptionActive(false);
                  onExperienceChange("navigate");
                }}
              >
                <span>Start journey</span>
                <ArrowRight size={16} />
              </button>
            </div>
          </>
        )}
      </section>
    </div>
  );
};
