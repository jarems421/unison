import React from "react";
import { Bus, TrainFront } from "lucide-react";
import { LINES, LineId, VisualDiagramSpec } from "../data/humanScenarios";

interface JourneyGraphicProps {
  spec: VisualDiagramSpec;
  focusedFriendId: string | null;
  onFocusFriend: (id: string) => void;
}

const ModeIcon: React.FC<{ line: LineId }> = ({ line }) => {
  const info = LINES[line];
  return info.mode === "bus" ? <Bus size={12} /> : <TrainFront size={12} />;
};

export const JourneyGraphic: React.FC<JourneyGraphicProps> = ({
  spec,
  focusedFriendId,
  onFocusFriend,
}) => {
  if (spec.pattern === "converge" && spec.joins) {
    const first = spec.joins[0];
    const second = spec.joins[1];
    const third = spec.joins[2];
    const line1Color = LINES[first?.line ?? "central"].color;
    const finalColor = LINES[spec.finalLine ?? "elizabeth"].color;

    return (
      <div className="jg-card" aria-label="Merging group route diagram">
        {/* Top incoming friends */}
        <div className="jg-top-inputs">
          {first && (
            <button
              type="button"
              className={`jg-end-chip ${focusedFriendId === first.friendId ? "is-active" : ""}`}
              onClick={() => onFocusFriend(first.friendId)}
            >
              <span className="jg-av">{first.initial}</span>
              <div>
                <strong>{first.name}</strong>
                <span className="tabular">{first.fromStop} · {first.leaveTime}</span>
              </div>
            </button>
          )}
          {second && (
            <button
              type="button"
              className={`jg-end-chip ${focusedFriendId === second.friendId ? "is-active" : ""}`}
              onClick={() => onFocusFriend(second.friendId)}
            >
              <span className="jg-av">{second.initial}</span>
              <div>
                <strong>{second.name}</strong>
                <span className="tabular">{second.fromStop} · {second.leaveTime}</span>
              </div>
            </button>
          )}
        </div>

        {/* Visual SVG Merge Graphic */}
        <svg viewBox="0 0 320 116" className="jg-svg" aria-hidden="true">
          {/* Two incoming threads merging into Mile End */}
          <path
            d="M 78 4 C 78 24, 160 16, 160 34"
            fill="none"
            stroke={line1Color}
            strokeWidth="3.5"
            strokeDasharray="4 4"
            strokeLinecap="round"
          />
          <path
            d="M 242 4 C 242 24, 160 16, 160 34"
            fill="none"
            stroke={line1Color}
            strokeWidth="3.5"
            strokeDasharray="4 4"
            strokeLinecap="round"
          />

          {/* Thick united trunk */}
          <line
            x1="160"
            y1="34"
            x2="160"
            y2={third ? 74 : 104}
            stroke={line1Color}
            strokeWidth="7"
            strokeLinecap="round"
          />

          {/* Optional 3rd join (Liam at Bond St) */}
          {third && (
            <>
              <path
                d="M 52 54 C 95 54, 130 74, 160 74"
                fill="none"
                stroke={LINES[third.line].color}
                strokeWidth="3.5"
                strokeDasharray="4 4"
                strokeLinecap="round"
              />
              <line
                x1="160"
                y1="74"
                x2="160"
                y2="106"
                stroke={finalColor}
                strokeWidth="8"
                strokeLinecap="round"
              />
              <circle cx="160" cy="74" r="5.5" fill="#FFFFFF" stroke={finalColor} strokeWidth="3" />
            </>
          )}

          {/* First meet node */}
          <circle cx="160" cy="34" r="5.5" fill="#FFFFFF" stroke={line1Color} strokeWidth="3" />
          {/* Final destination node */}
          <circle cx="160" cy="106" r="6" fill={finalColor} stroke="#FFFFFF" strokeWidth="2.5" />
        </svg>

        {/* Clean visual milestone labels aligned cleanly below */}
        <div className="jg-milestones">
          {first && (
            <div className="jg-ms-row">
              <span className="jg-line-pill" style={{ background: line1Color }}>
                <ModeIcon line={first.line} />
                {LINES[first.line].short}
              </span>
              <strong>Meet · {first.joinAtStop}</strong>
              <span className="jg-ms-time tabular">{first.joinTime}</span>
            </div>
          )}
          {third && (
            <div className="jg-ms-row">
              <span className="jg-line-pill" style={{ background: LINES[third.line].color }}>
                <ModeIcon line={third.line} />
                {LINES[third.line].short}
              </span>
              <strong>{third.name} joins · {third.joinAtStop}</strong>
              <span className="jg-ms-time tabular">{third.joinTime}</span>
            </div>
          )}
          <div className="jg-ms-row is-dest">
            <span className="jg-dest-dot" style={{ background: finalColor }} />
            <strong>Arrive · {spec.finalStop}</strong>
            <span className="jg-ms-time tabular">{spec.finalTime}</span>
          </div>
        </div>

        {/* Direct traveller (Priya) shown cleanly with line colour */}
        {spec.directFriend && (
          <button
            type="button"
            className={`jg-direct-bar ${focusedFriendId === spec.directFriend.friendId ? "is-active" : ""}`}
            onClick={() => onFocusFriend(spec.directFriend!.friendId)}
          >
            <span className="jg-av">{spec.directFriend.initial}</span>
            <span className="jg-line-dot" style={{ background: LINES[spec.directFriend.line].color }} />
            <span className="jg-direct-name">
              <strong>{spec.directFriend.name}</strong> · {spec.directFriend.fromStop} (direct)
            </span>
            <span className="jg-ms-time tabular">{spec.directFriend.arriveTime}</span>
          </button>
        )}
      </div>
    );
  }

  // Pattern: SPLIT (Start united -> thick coloured trunk -> clean Y-fork -> 2 branches)
  const trunk = spec.trunkLines ?? [{ line: "central" as LineId }];
  const firstColor = LINES[trunk[0].line].color;
  const secondColor = LINES[trunk[trunk.length - 1].line].color;
  const leftBranch = spec.branches?.[0];
  const rightBranch = spec.branches?.[1];
  const leftColor = LINES[leftBranch?.line ?? "southeastern"].color;
  const rightColor = LINES[rightBranch?.line ?? "windrush"].color;

  return (
    <div className="jg-card" aria-label="Shared to separate route diagram">
      {/* Start Node: United */}
      <div className="jg-origin-row">
        <div className="jg-origin-left">
          <div className="jg-av-stack">
            {spec.branches?.map((b) => (
              <span key={b.friendId} className="jg-av is-united">
                {b.initial}
              </span>
            ))}
          </div>
          <strong>{spec.startStop}</strong>
        </div>
        <span className="jg-clock tabular">{spec.startTime}</span>
      </div>

      {/* Central Visual Graphic: United Trunk -> Y-Fork */}
      <div className="jg-split-visual">
        <svg viewBox="0 0 320 116" className="jg-svg" aria-hidden="true">
          {/* United top segment */}
          <line
            x1="160"
            y1="4"
            x2="160"
            y2={trunk.length > 1 ? 34 : 62}
            stroke={firstColor}
            strokeWidth="8"
            strokeLinecap="round"
          />

          {/* Optional second shared line (e.g. Jubilee after Bond St) */}
          {trunk.length > 1 && (
            <>
              <line
                x1="160"
                y1="34"
                x2="160"
                y2="64"
                stroke={secondColor}
                strokeWidth="8"
                strokeLinecap="round"
              />
              <circle cx="160" cy="34" r="4.5" fill="#FFFFFF" stroke="#0F172A" strokeWidth="2" />
            </>
          )}

          {/* Left solo branch */}
          <path
            d="M 160 64 C 160 90, 76 80, 76 110"
            fill="none"
            stroke={leftColor}
            strokeWidth="3.8"
            strokeDasharray="5 4"
            strokeLinecap="round"
            opacity={focusedFriendId && focusedFriendId !== leftBranch?.friendId ? 0.25 : 1}
          />

          {/* Right solo branch */}
          <path
            d="M 160 64 C 160 90, 244 80, 244 110"
            fill="none"
            stroke={rightColor}
            strokeWidth="3.8"
            strokeDasharray="5 4"
            strokeLinecap="round"
            opacity={focusedFriendId && focusedFriendId !== rightBranch?.friendId ? 0.25 : 1}
          />

          {/* Fork node (Separation point) */}
          <circle cx="160" cy="64" r="6.5" fill="#FFFFFF" stroke="#0F172A" strokeWidth="3" />
        </svg>

        {/* Floating crisp line badges beside the united trunk (zero sentences!) */}
        <div className="jg-trunk-badges">
          {trunk.map((seg, i) => {
            const info = LINES[seg.line];
            return (
              <span key={`${seg.line}-${i}`} className="jg-line-pill" style={{ background: info.color }}>
                <ModeIcon line={seg.line} />
                {seg.label ?? info.short}
              </span>
            );
          })}
        </div>

        {/* Split station callout beside the fork */}
        <div className="jg-fork-label tabular">
          <strong>{spec.splitStop}</strong>
          <span>{spec.splitTime}</span>
        </div>
      </div>

      {/* Two clean destination endpoints directly under the fork */}
      <div className="jg-branches-grid">
        {spec.branches?.map((b) => {
          const info = LINES[b.line];
          const active = focusedFriendId === b.friendId;
          return (
            <button
              key={b.friendId}
              type="button"
              className={`jg-branch-end ${active ? "is-active" : ""}`}
              aria-pressed={active}
              onClick={() => onFocusFriend(b.friendId)}
            >
              <div className="jg-be-top">
                <span className="jg-av">{b.initial}</span>
                <strong>{b.name}</strong>
                <span className="jg-line-dot" style={{ background: info.color }} title={info.name} />
              </div>
              <div className="jg-be-dest">{b.destination}</div>
              <div className="jg-be-times tabular">
                <strong>{b.arriveTime}</strong>
                <span className={b.extraLabel === "On time" ? "is-good" : ""}>{b.extraLabel}</span>
              </div>
              {b.caution && <div className="jg-be-caution">{b.caution}</div>}
            </button>
          );
        })}
      </div>
    </div>
  );
};
