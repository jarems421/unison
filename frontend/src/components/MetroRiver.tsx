import React from "react";
import { CollectiveOption, LINE_META, Traveller } from "../data/mockScenarios";

interface MetroRiverProps {
  option: CollectiveOption;
  travellers: Traveller[];
  scenarioId: string;
}

/**
 * Clean schematic "metro-river" diagram showing travellers converging into shared segments
 * and branching apart at split points. Purpose-built per pattern rather than a cluttered node soup.
 */
export const MetroRiver: React.FC<MetroRiverProps> = ({
  option,
  travellers,
  scenarioId,
}) => {
  if (scenarioId === "s2-converge") {
    // 4-person convergence schematic
    return (
      <div className="river-card" aria-label="Shared route diagram">
        <svg viewBox="0 0 340 164" style={{ width: "100%", height: "auto", display: "block" }}>
          {/* Alex & Maya merge at Mile End -> Central -> Bond St -> Elizabeth -> TCR */}
          <path d="M 24 28 L 98 44" stroke={LINE_META.central.color} strokeWidth="3" fill="none" strokeLinecap="round" />
          <path d="M 24 58 L 98 44" stroke={LINE_META.central.color} strokeWidth="3" strokeDasharray="4 3" fill="none" strokeLinecap="round" />
          <path d="M 98 44 L 210 44" stroke={LINE_META.central.color} strokeWidth="5.5" fill="none" strokeLinecap="round" />

          {/* Liam joins at Bond St */}
          <path d="M 24 94 C 130 94, 155 44, 210 44" stroke={LINE_META.elizabeth.color} strokeWidth="3" fill="none" strokeLinecap="round" />
          <path d="M 210 44 L 306 44" stroke={LINE_META.elizabeth.color} strokeWidth="6.5" fill="none" strokeLinecap="round" />

          {/* Priya takes Victoria solo to TCR */}
          <path d="M 24 134 C 160 134, 230 134, 306 44" stroke={LINE_META.victoria.color} strokeWidth="3" fill="none" strokeLinecap="round" />

          {/* Station nodes */}
          {[
            { x: 24, y: 28, label: "Stratford", sub: "Alex 18:45", color: travellers[0].color },
            { x: 24, y: 58, label: "Mile End", sub: "Maya 18:47", color: travellers[1].color },
            { x: 98, y: 44, label: "Join · 18:49", sub: "A + M", color: "#1A56DB", major: true },
            { x: 24, y: 94, label: "Paddington", sub: "Liam 18:52", color: travellers[2].color },
            { x: 210, y: 44, label: "Bond St · 19:01", sub: "A + M + L", color: "#1A56DB", major: true },
            { x: 24, y: 134, label: "Brixton", sub: "Priya 18:46", color: travellers[3].color },
            { x: 306, y: 44, label: "TCR · 19:03", sub: "All 4 arrive", color: "#111820", major: true },
          ].map((pt, idx) => (
            <g key={idx}>
              <circle
                cx={pt.x}
                cy={pt.y}
                r={pt.major ? 5.5 : 4}
                fill="#FFFFFF"
                stroke={pt.color}
                strokeWidth={pt.major ? 2.5 : 2}
              />
              <text
                x={pt.x}
                y={pt.y - 10}
                textAnchor={pt.x < 40 ? "start" : pt.x > 290 ? "end" : "middle"}
                fontSize="9.5"
                fontWeight="600"
                fill="#111820"
              >
                {pt.label}
              </text>
              <text
                x={pt.x}
                y={pt.y + 16}
                textAnchor={pt.x < 40 ? "start" : pt.x > 290 ? "end" : "middle"}
                fontSize="8.5"
                fill="#5B636E"
              >
                {pt.sub}
              </text>
            </g>
          ))}
        </svg>
      </div>
    );
  }

  // 2-person origin -> split schematic (adapts cleanly to Balanced, Fastest, Cheapest, Max Together)
  const isCheapest = option.category === "Cheapest";
  const isFastest = option.category === "Fastest";
  const isMax = option.category === "Max Together";

  const splitStation = isCheapest
    ? "Elephant"
    : isFastest
    ? "Bond St"
    : isMax
    ? "Canada Water"
    : "London Bridge";
  const splitTime = isCheapest
    ? "20:08"
    : isFastest
    ? "19:44"
    : isMax
    ? "20:02"
    : "19:58";

  const trunkColor = isCheapest
    ? LINE_META.bus.color
    : isFastest
    ? LINE_META.central.color
    : LINE_META.jubilee.color;

  return (
    <div className="river-card" aria-label="Shared route diagram">
      <svg viewBox="0 0 340 124" style={{ width: "100%", height: "auto", display: "block" }}>
        {/* Shared trunk */}
        {!isCheapest && (
          <path
            d="M 28 62 L 106 62"
            stroke={LINE_META.central.color}
            strokeWidth="6"
            fill="none"
            strokeLinecap="round"
          />
        )}
        <path
          d={isCheapest ? "M 28 62 L 194 62" : "M 106 62 L 194 62"}
          stroke={trunkColor}
          strokeWidth="6"
          fill="none"
          strokeLinecap="round"
        />

        {/* Branch A (top) & Branch B (bottom) */}
        <path
          d="M 194 62 C 232 62, 240 30, 304 30"
          stroke={isCheapest ? LINE_META.bus.color : LINE_META.windrush.color}
          strokeWidth="3.2"
          fill="none"
          strokeLinecap="round"
        />
        <path
          d="M 194 62 C 232 62, 240 94, 304 94"
          stroke={isCheapest ? LINE_META.bus.color : isMax ? LINE_META.windrush.color : LINE_META.southeastern.color}
          strokeWidth="3.2"
          fill="none"
          strokeLinecap="round"
        />

        {/* Start node */}
        <circle cx="28" cy="62" r="5" fill="#FFFFFF" stroke="#111820" strokeWidth="2.5" />
        <text x="24" y="45" fontSize="10" fontWeight="600" fill="#111820">White City</text>
        <text x="24" y="81" fontSize="9" fill="#5B636E" className="tabular">
          {isCheapest ? "19:34" : "19:32"}
        </text>

        {/* Change together node */}
        {!isCheapest && !isFastest && (
          <g>
            <circle cx="106" cy="62" r="4.5" fill="#FFFFFF" stroke="#111820" strokeWidth="2" />
            <text x="106" y="45" textAnchor="middle" fontSize="9.5" fontWeight="600" fill="#111820">Bond St</text>
            <text x="106" y="81" textAnchor="middle" fontSize="8.5" fill="#5B636E">19:49</text>
          </g>
        )}

        {/* Split node */}
        <circle cx="194" cy="62" r="6" fill="#FFFFFF" stroke="#1A56DB" strokeWidth="2.8" />
        <text x="194" y="44" textAnchor="middle" fontSize="10" fontWeight="700" fill="#1A56DB">
          Split · {splitStation}
        </text>
        <text x="194" y="82" textAnchor="middle" fontSize="9" fill="#5B636E" className="tabular">
          {splitTime}
        </text>

        {/* Destination A */}
        <circle cx="304" cy="30" r="4.5" fill="#FFFFFF" stroke={travellers[0]?.color ?? "#1A56DB"} strokeWidth="2.4" />
        <text x="312" y="27" textAnchor="end" fontSize="9.5" fontWeight="600" fill="#111820">
          Alex · Peckham
        </text>
        <text x="312" y="41" textAnchor="end" fontSize="8.5" fill="#5B636E" className="tabular">
          {option.people[0]?.arriveAt ?? "20:17"} ({option.people[0]?.extraMin ? `+${option.people[0].extraMin}m` : "on time"})
        </text>

        {/* Destination B */}
        <circle cx="304" cy="94" r="4.5" fill="#FFFFFF" stroke={travellers[1]?.color ?? "#0F766E"} strokeWidth="2.4" />
        <text x="312" y="91" textAnchor="end" fontSize="9.5" fontWeight="600" fill="#111820">
          Sam · Deptford
        </text>
        <text x="312" y="105" textAnchor="end" fontSize="8.5" fill="#5B636E" className="tabular">
          {option.people[1]?.arriveAt ?? "20:12"} ({option.people[1]?.extraMin ? `+${option.people[1].extraMin}m` : "on time"})
        </text>
      </svg>
    </div>
  );
};
