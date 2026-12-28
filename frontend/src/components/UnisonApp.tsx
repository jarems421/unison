import React, { useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Bookmark,
  Bus,
  Check,
  ChevronDown,
  List,
  TrainFront,
  ChevronRight,
  ArrowLeftRight,
} from "lucide-react";
import { LINES, LineId } from "../data/humanScenarios";
import { computeFareComparison, ContinuousLeg, NavScenario, PlanOption } from "../data/navigationData";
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
                  {leg.line === "bus"
                    ? "Selected stops"
                    : stopCount === 1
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
  option: PlanOption;
  selectOption: (option: PlanOption) => void;
  saved: boolean;
  bookmark: () => void;
  direction: ColorDirectionKey;
  experience: AppExperience;
  onExperienceChange: (exp: AppExperience) => void;
}

export const UnisonApp: React.FC<UnisonAppProps> = ({
  scenario, option, selectOption, saved, bookmark,
  direction,
  experience,
  onExperienceChange,
}) => {
  const [compareOpen, setCompareOpen] = useState(false);
  const [selectedPersonId, setSelectedPersonId] = useState<string>(scenario.youId);
  const [disruptionActive, setDisruptionActive] = useState(false);
  const [disruptionChoice, setDisruptionChoice] = useState<"wait" | "continue" | null>(null);

  const activeNav = scenario.activeNav;
  const accent = COLOR_DIRECTIONS[direction].accent;
  const yourFare = computeFareComparison(option.yourFareInput);

  const activeItinerary =
    option.itineraries.find((it) => it.id === selectedPersonId) ?? option.itineraries[0];
  const activePersonFare = activeItinerary
    ? computeFareComparison(activeItinerary.fareInput)
    : null;

  const hasPreview = option === scenario.options[0];
  const split = option.visualStops.find((stop) => stop.tag === "Separate");
  const people = option.itineraries;
  const groupSavings = people.map((person) => computeFareComparison(person.fareInput).savingPence);
  const savingsPence = groupSavings.every((value) => value !== null)
    ? groupSavings.reduce((total, value) => total + value, 0)
    : null;
  const showDetails = (id: string) => {
    setSelectedPersonId(id);
    onExperienceChange("details");
  };

  return (
    <div className={`ua-shell theme-${direction}`}>
      {/* PRIMARY NAVIGATION SURFACE: Real Interactive London Map */}
      <div className={`ua-map-stage stage-${experience}`}>
        <LondonLeafletMap
          scenarioId={scenario.id}
          option={option}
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
                <span>Journey preview</span>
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
          ) : null}
        </div>
      </div>

      {/* BOTTOM ACTIONABLE SHEET */}
      <section className={`ua-sheet stage-${experience}`}>
        {experience === "plan" && (
          <>
            <div className="ua-sheet-scroll" key={compareOpen ? "choices" : option.id}>
              <div className="route-tools">
                <strong>{compareOpen ? "Compare routes" : option.displayLabel}<small>Demo · {scenario.label}</small></strong>
                {!compareOpen && <button type="button" aria-pressed={saved} className="save-route"
                  aria-label={saved ? "Remove from saved routes" : "Save route"} onClick={bookmark}>
                  <Bookmark size={17} fill={saved ? "currentColor" : "none"}/>
                </button>}
                <button
                  type="button"
                  aria-expanded={compareOpen}
                  onClick={() => setCompareOpen(!compareOpen)}
                >
                  {compareOpen ? <ArrowLeft size={15} /> : <ArrowLeftRight size={15} />}
                  {compareOpen ? "Back to route" : "Compare routes"}
                </button>
              </div>
              {!compareOpen && (
                <div className="trip-summary">
                  <div className="trip-title">
                    <h1>{option.togetherMin} min together</h1>
                    <div className="faces" aria-hidden="true">
                      {(people.length ? people : scenario.options[0].itineraries).map((person) => (
                        <span className="face" data-id={person.id} key={person.id}>
                          {person.name[0]}
                        </span>
                      ))}
                    </div>
                  </div>
                  <p>
                    {split ? (
                      <>
                        You and {people.find((person) => !person.isYou)?.name} split at{" "}
                        <b>{split.stop}</b> at <b>{split.time}</b>
                      </>
                    ) : (
                      option.friendsSummaryLine
                    )}
                  </p>
                  <div className="trip-stats tabular">
                    <div>
                      Leave at<b>{option.visualStops[0].time}</b>
                    </div>
                    <div>
                      Arrive at<b>{option.visualStops[option.visualStops.length - 1].time}</b>
                    </div>
                    <div>
                      Your fare<b>{yourFare.displayFare}</b>
                    </div>
                  </div>
                  <p>
                    {option.totalJourneyMin} min · {option.extraTravelLine}
                  </p>
                  <p className={`tone-${yourFare.tone}`}>{yourFare.comparisonLine}</p>
                </div>
              )}

              {/* Expandable Comparison List */}
              {compareOpen && (
                <div className="ua-route-picker" role="group" aria-label="Compare route options">
                  {scenario.id === "s1-split" && (
                    <div className="bus-note">
                      Buses leave from White City Bus Station. Sam gets off at Deptford Bridge on
                      the bus routes and Deptford station on the rail routes.
                    </div>
                  )}
                  {scenario.options.map((opt) => {
                    const selected = opt.id === option.id;
                    const fare = computeFareComparison(opt.yourFareInput);
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        aria-pressed={selected}
                        className={`ua-route-row ${selected ? "is-selected" : ""}`}
                        onClick={() => {
                          selectOption(opt);
                          setCompareOpen(false);
                        }}
                      >
                        <div className="ua-rr-left">
                          <div className="ua-rr-title">
                            {opt.displayLabel}
                            {opt.badgeText && <span className="ua-rr-badge">{opt.badgeText}</span>}
                          </div>
                          <div className="ua-rr-sub tabular">
                            <strong>{opt.totalJourneyMin} min total</strong> · {opt.togetherMin} min
                            together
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
                              {fare.tone === "neutral" ? "Same fare" : "No comparison"}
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

              {!compareOpen && (
                <>
                  {!hasPreview && (
                    <small>
                      {people.length ? "Navigation" : "Personal details and navigation"} available
                      on the Balanced demo only.
                    </small>
                  )}
                  {people.length > 0 && (
                    <div className="arrivals">
                      <div className="arrival-heading">
                        <strong>Group arrivals</strong>
                        {savingsPence !== null && savingsPence > 0 && (
                          <span className="tone-saving">
                            Group saves £{(savingsPence / 100).toFixed(2)}
                          </span>
                        )}
                      </div>
                      {people.map((person) => (
                        <button key={person.id} onClick={() => showDetails(person.id)}>
                          <span className="face" data-id={person.id}>
                            {person.name[0]}
                          </span>
                          <span>
                            <b>{person.isYou ? "You" : person.name}</b> · {person.destination}
                          </span>
                          <span className="tabular">
                            {computeFareComparison(person.fareInput).displayFare}
                          </span>
                          <b className="tabular">{person.arrival}</b>
                          <ChevronRight size={16} />
                        </button>
                      ))}
                    </div>
                  )}
                  <div className="route-heading">
                    <strong>Your route</strong>
                    <span>{option.transportSummary.complexityText}</span>
                  </div>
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
                                <ModeGlyph line={st.lineOut} />
                                <span>
                                  {st.lineOut === "bus"
                                    ? option.transportSummary.lines[
                                        Math.min(idx, option.transportSummary.lines.length - 1)
                                      ].label
                                    : LINES[st.lineOut].name}
                                  {st.sharedOut ? " · Together" : " · On your own"}
                                </span>
                              </div>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </>
              )}
            </div>

            {!compareOpen && (
              <div className="ua-sticky-footer">
                {people.length > 0 && (
                  <button className="ua-btn-details" onClick={() => showDetails(scenario.youId)}>
                    <List size={17} /> Details
                  </button>
                )}
                {hasPreview ? (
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
                ) : (
                  <button
                    className="ua-btn-start"
                    onClick={() => selectOption(scenario.options[0])}
                  >
                    View Balanced route
                  </button>
                )}
              </div>
            )}
          </>
        )}

        {/* ============ EXPERIENCE 2: NAVIGATING TOGETHER ============ */}
        {experience === "navigate" && (
          <>
            <div className="ua-sheet-scroll" key={String(disruptionActive)}>
              {!disruptionActive ? (
                <>
                  <div className="ua-nav-header">
                    <span className="ua-nav-sub">Your arrival</span>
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
                      <span>{activeNav.afterHeader}:</span> <strong>{activeNav.afterAction}</strong>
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
                      aria-pressed={disruptionChoice === "wait"}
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
                      aria-pressed={disruptionChoice === "continue"}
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

                  <div role="status" className="choice-status">
                    {disruptionChoice === "wait"
                      ? "Waiting for your friend to confirm. Your route hasn’t changed."
                      : disruptionChoice === "continue"
                        ? "You’ll travel separately and keep your original arrival time."
                        : "Choose an option to preview the outcome."}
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
                {disruptionActive ? "Return to active guidance" : "Preview: friend misses train"}
              </button>
            </div>
          </>
        )}

        {/* ============ EXPERIENCE 3: VIEWING JOURNEY DETAILS (ONE CONTINUOUS TIMELINE) ============ */}
        {experience === "details" && activeItinerary && activePersonFare && (
          <>
            <div className="ua-sheet-scroll">
              {/* Person selector */}
              <div className="ua-person-tabs" role="group" aria-label="Select traveller">
                {option.itineraries.map((person) => (
                  <button
                    key={person.id}
                    type="button"
                    className="ua-ptab"
                    aria-pressed={selectedPersonId === person.id}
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
                      {" "}
                      · {activePersonFare.savingShort}
                    </span>
                  )}
                </div>
                <div className="ua-dh-sub">
                  {activeItinerary.extraTravelSentence}
                  {activePersonFare.tone === "uncertain" && ` · ${activePersonFare.comparisonLine}`}
                </div>
              </div>

              {/* ONE Continuous Vertical Timeline (Social events sit inside the same vehicle leg!) */}
              <div key={selectedPersonId} className="ua-continuous-timeline">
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

            {hasPreview && (
              <div className="ua-sticky-footer">
                <button
                  type="button"
                  className="ua-btn-start"
                  onClick={() => {
                    setDisruptionActive(false);
                    onExperienceChange("navigate");
                  }}
                >
                  <span>Start your journey</span>
                  <ArrowRight size={16} />
                </button>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
};
