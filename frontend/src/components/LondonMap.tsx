import React from "react";
import { CollectiveOption, LINE_META, Traveller } from "../data/mockScenarios";

interface LondonMapProps {
  option: CollectiveOption;
  travellers: Traveller[];
  focusedTravellerId: string | null;
  dark?: boolean;
  livePosition?: { x: number; y: number; label: string } | null;
}

export const LondonMap: React.FC<LondonMapProps> = ({
  option,
  travellers,
  focusedTravellerId,
  dark = false,
  livePosition = null,
}) => {
  const bg = dark ? "#141820" : "#F3F2EE";
  const park = dark ? "#1B2821" : "#E3EDD9";
  const thames = dark ? "#1D2E42" : "#D0E3F6";
  const road = dark ? "rgba(255,255,255,0.045)" : "rgba(20,24,31,0.045)";
  const labelBg = dark ? "#1E2430" : "#FFFFFF";
  const labelInk = dark ? "#EEF2F7" : "#14181F";
  const labelStroke = dark ? "rgba(255,255,255,0.14)" : "rgba(20,24,31,0.1)";

  // Find a midpoint on the shared trunk to place a clean "Together" callout pill
  const sharedSegs = option.mapSegments.filter((s) => s.shared);
  const midShared = sharedSegs[Math.floor(sharedSegs.length / 2)];
  const trunkMid = midShared
    ? {
        x: (midShared.from[0] + midShared.to[0]) / 2,
        y: (midShared.from[1] + midShared.to[1]) / 2 - 2,
      }
    : null;

  // Endpoint pins per traveller
  const destPins = travellers.map((t) => {
    const soloSegs = option.mapSegments.filter(
      (s) => !s.shared && s.travellers.includes(t.id)
    );
    const lastSeg = soloSegs[soloSegs.length - 1];
    if (lastSeg) {
      const isConverge = option.nodes.some(
        (n) => n.kind === "arrive" && n.x === lastSeg.to[0] && n.y === lastSeg.to[1] && n.travellers.length > 2
      );
      return {
        traveller: t,
        x: isConverge ? lastSeg.from[0] : lastSeg.to[0],
        y: isConverge ? lastSeg.from[1] : lastSeg.to[1],
      };
    }
    const node = option.nodes.find((n) => n.travellers.includes(t.id));
    return {
      traveller: t,
      x: node?.x ?? 50,
      y: node?.y ?? 50,
    };
  });

  return (
    <svg
      viewBox="0 0 100 100"
      preserveAspectRatio="xMidYMid meet"
      style={{ width: "100%", height: "100%", display: "block", background: bg }}
      aria-label="London collective route map"
    >
      {/* Subtle arterial context */}
      <path d="M 0 36 L 100 39" fill="none" stroke={road} strokeWidth="0.6" />
      <path d="M 46 0 L 44 100" fill="none" stroke={road} strokeWidth="0.55" />

      {/* Parks */}
      <ellipse cx="29" cy="40" rx="7.2" ry="4.4" fill={park} />
      <ellipse cx="40" cy="23" rx="5.8" ry="3.6" fill={park} />
      <ellipse cx="89" cy="84" rx="6.2" ry="4.2" fill={park} />

      {/* River Thames */}
      <path
        d="M -2 62 C 16 61, 28 65, 39 58 C 48 51, 56 49, 68 55 C 78 60, 88 53, 104 58"
        fill="none"
        stroke={thames}
        strokeWidth="4.8"
        strokeLinecap="round"
      />

      {/* 1. Render quiet solo branches first (subordinate visual weight) */}
      {option.mapSegments
        .filter((s) => !s.shared)
        .map((seg) => {
          const trav = travellers.find((t) => seg.travellers.includes(t.id));
          const active =
            !focusedTravellerId || seg.travellers.includes(focusedTravellerId);
          const mx = (seg.from[0] + seg.to[0]) / 2;
          const my = (seg.from[1] + seg.to[1]) / 2 + 1.4;
          const d = `M ${seg.from[0]} ${seg.from[1]} Q ${mx} ${my} ${seg.to[0]} ${seg.to[1]}`;
          return (
            <path
              key={seg.id}
              d={d}
              fill="none"
              stroke={trav?.color ?? LINE_META[seg.mode].color}
              strokeWidth={focusedTravellerId === trav?.id ? "1.8" : "1.1"}
              strokeDasharray="1.8 1.5"
              strokeLinecap="round"
              opacity={active ? 0.65 : 0.14}
            />
          );
        })}

      {/* 2. Render the hero SHARED corridor on top (bold unified ribbon) */}
      {sharedSegs.map((seg) => {
        const meta = LINE_META[seg.mode];
        const active =
          !focusedTravellerId || seg.travellers.includes(focusedTravellerId);
        const mx = (seg.from[0] + seg.to[0]) / 2;
        const my = (seg.from[1] + seg.to[1]) / 2 - 2;
        const d = `M ${seg.from[0]} ${seg.from[1]} Q ${mx} ${my} ${seg.to[0]} ${seg.to[1]}`;
        return (
          <g key={seg.id} opacity={active ? 1 : 0.2}>
            <path
              d={d}
              fill="none"
              stroke="#1A56DB"
              strokeWidth="5.4"
              strokeLinecap="round"
              opacity="0.18"
            />
            <path
              d={d}
              fill="none"
              stroke={labelBg}
              strokeWidth="3.6"
              strokeLinecap="round"
            />
            <path
              d={d}
              fill="none"
              stroke={meta.color}
              strokeWidth="2.3"
              strokeLinecap="round"
            />
          </g>
        );
      })}

      {/* Floating "Together" pill right on the shared corridor */}
      {trunkMid && !livePosition && option.togetherMin > 0 && (
        <g transform={`translate(${Math.min(Math.max(trunkMid.x, 24), 74)}, ${trunkMid.y + 6.5})`}>
          <rect
            x="-14.5"
            y="-3.3"
            width="29"
            height="5.2"
            rx="2.6"
            fill="#13161B"
            opacity="0.92"
          />
          <text
            x="0"
            y="0.1"
            textAnchor="middle"
            fontSize="2.2"
            fontWeight="700"
            fill="#FFFFFF"
            style={{ fontFamily: "var(--font-human)" }}
          >
            Together · {option.togetherMin}m
          </text>
        </g>
      )}

      {/* Key station nodes (only start, split/join, and shared finish — zero clutter) */}
      {option.nodes
        .filter((n) => n.kind === "split" || n.kind === "join" || n.kind === "start")
        .map((node) => {
          const active =
            !focusedTravellerId || node.travellers.includes(focusedTravellerId);
          const isSplitOrJoin = node.kind === "split" || node.kind === "join";
          return (
            <g key={node.id} opacity={active ? 1 : 0.25}>
              {isSplitOrJoin && (
                <circle cx={node.x} cy={node.y} r="3.6" fill="#1A56DB" opacity="0.18" />
              )}
              <circle
                cx={node.x}
                cy={node.y}
                r={isSplitOrJoin ? 2.1 : 1.5}
                fill={labelBg}
                stroke={isSplitOrJoin ? "#1A56DB" : labelInk}
                strokeWidth={isSplitOrJoin ? "0.95" : "0.75"}
              />
              <g transform={`translate(${Math.min(Math.max(node.x, 15), 76)}, ${node.y - 4.4})`}>
                <rect
                  x="-12.5"
                  y="-3.0"
                  width="25"
                  height="4.5"
                  rx="1.6"
                  fill={isSplitOrJoin ? "#1A56DB" : labelBg}
                  stroke={isSplitOrJoin ? "#1A56DB" : labelStroke}
                  strokeWidth="0.25"
                />
                <text
                  x="0"
                  y="0"
                  textAnchor="middle"
                  fontSize="2.1"
                  fontWeight="700"
                  fill={isSplitOrJoin ? "#FFFFFF" : labelInk}
                  style={{ fontFamily: "var(--font-human)" }}
                >
                  {isSplitOrJoin
                    ? `${node.kind === "split" ? "Split" : "Join"} · ${node.stop.split(" /")[0].slice(0, 9)}`
                    : node.stop.split(" /")[0].slice(0, 14)}
                </text>
              </g>
            </g>
          );
        })}

      {/* Subtle traveller destination initials */}
      {!livePosition &&
        destPins.map(({ traveller, x, y }) => {
          const active = !focusedTravellerId || focusedTravellerId === traveller.id;
          return (
            <g key={traveller.id} opacity={active ? 1 : 0.2}>
              <circle
                cx={x}
                cy={y}
                r="2.4"
                fill={traveller.color}
                stroke="#FFFFFF"
                strokeWidth="0.65"
              />
              <text
                x={x}
                y={y + 0.8}
                textAnchor="middle"
                fontSize="1.75"
                fontWeight="700"
                fill="#FFFFFF"
                style={{ fontFamily: "var(--font-human)" }}
              >
                {traveller.initials}
              </text>
            </g>
          );
        })}

      {/* Live traveller markers (Scenario 3) */}
      {livePosition && (
        <g>
          <circle cx={livePosition.x} cy={livePosition.y} r="4.8" fill="#1A56DB" opacity="0.2" />
          <circle
            cx={livePosition.x}
            cy={livePosition.y}
            r="2.6"
            fill="#1A56DB"
            stroke="#FFFFFF"
            strokeWidth="0.7"
          />
          <text
            x={livePosition.x}
            y={livePosition.y + 0.85}
            textAnchor="middle"
            fontSize="1.9"
            fontWeight="700"
            fill="#FFFFFF"
          >
            AL
          </text>
          <circle cx={40} cy={38} r="2.4" fill="#0F766E" stroke="#FFFFFF" strokeWidth="0.65" />
          <text x={40} y={38.8} textAnchor="middle" fontSize="1.8" fontWeight="700" fill="#FFFFFF">
            SM
          </text>
        </g>
      )}
    </svg>
  );
};
