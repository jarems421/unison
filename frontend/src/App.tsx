import React, { useState } from "react";
import { NAV_SCENARIOS } from "./data/navigationData";
import { AppExperience } from "./components/LondonLeafletMap";
import {
  COLOR_DIRECTIONS,
  ColorDirectionKey,
  UnisonApp,
} from "./components/UnisonApp";

const DIRECTIONS: ColorDirectionKey[] = [
  "warm-charcoal",
  "soft-violet",
  "urban-blue",
];

const EXPERIENCES: { key: AppExperience; label: string; desc: string }[] = [
  {
    key: "plan",
    label: "1 · Plan together",
    desc: "Map-first route choice with real TfL line colours, consistent 3-metric comparison tabs, station-labelled spine, and sticky Start journey button.",
  },
  {
    key: "navigate",
    label: "2 · Navigate together",
    desc: "Distinct live guidance mode zoomed on you: current train, next stop, companion milestone, onward instruction, plus an optional missed-train preview.",
  },
  {
    key: "details",
    label: "3 · Journey details",
    desc: "Focused personal itinerary with a simple person selector (Alex (You) / Sam / etc.) so you never read four routes at once.",
  },
];

export const App: React.FC = () => {
  const [experience, setExperience] = useState<AppExperience>("plan");
  const [scenarioId, setScenarioId] = useState<string>(NAV_SCENARIOS[0].id);
  const [direction, setDirection] = useState<ColorDirectionKey>("warm-charcoal");

  const scenario =
    NAV_SCENARIOS.find((s) => s.id === scenarioId) ?? NAV_SCENARIOS[0];
  const expMeta =
    EXPERIENCES.find((e) => e.key === experience) ?? EXPERIENCES[0];

  return (
    <div className="studio-shell">
      <header className="studio-bar">
        <div className="studio-brand">
          <strong>Unison</strong>
          <span>Three-experience architecture</span>
        </div>

        <div className="studio-controls">
          <div className="segmented-row" role="tablist" aria-label="Experience">
            {EXPERIENCES.map((ex) => (
              <button
                key={ex.key}
                type="button"
                role="tab"
                className="seg-btn"
                aria-selected={experience === ex.key}
                onClick={() => setExperience(ex.key)}
              >
                {ex.label}
              </button>
            ))}
          </div>

          <div className="segmented-row" role="group" aria-label="Scenario">
            {NAV_SCENARIOS.map((sc) => (
              <button
                key={sc.id}
                type="button"
                className="seg-btn"
                aria-pressed={scenario.id === sc.id}
                onClick={() => setScenarioId(sc.id)}
              >
                {sc.label}
              </button>
            ))}
          </div>

          <div className="segmented-row" role="group" aria-label="Colour direction">
            {DIRECTIONS.map((d) => (
              <button
                key={d}
                type="button"
                className="seg-btn"
                aria-pressed={direction === d}
                onClick={() => setDirection(d)}
              >
                {COLOR_DIRECTIONS[d].name}
              </button>
            ))}
          </div>
        </div>
      </header>

      <div className="studio-stage studio-stage--with-notes">
        <aside className="studio-notes" aria-label="Experience purpose">
          <span className="meta-tag">{expMeta.label}</span>
          <h2>{COLOR_DIRECTIONS[direction].name}</h2>
          <p>{expMeta.desc}</p>
          <ul>
            <li>
              <strong>Verified London map tiles:</strong> switched from blocked Carto tiles to
              ArcGIS World Topo tiles with authentic TfL line colours directly on the map.
            </li>
            <li>
              <strong>Interactive flow:</strong> tap <em>Start journey</em> or <em>Details</em>{" "}
              inside the phone to move naturally between all three modes.
            </li>
            <li>
              <strong>Built around you:</strong> your route is solid and prominent; companions stay
              visible as dashed context until you select them in Details.
            </li>
          </ul>
        </aside>

        <div className="phone-frame" aria-label="Mobile PWA preview">
          <UnisonApp
            key={scenario.id}
            scenario={scenario}
            direction={direction}
            experience={experience}
            onExperienceChange={setExperience}
          />
        </div>
      </div>
    </div>
  );
};

export default App;
