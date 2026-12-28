import { useMemo, useState } from "react";
import type { Places } from "./api";
import { groups, laneOrder, moments, Moment, Strand } from "./company";
import { clock, colourOf, crowd, lineColour, lineName, Names, verb } from "./words";

const ROW = 80, TOP = 20;

function words(m: Moment, names: Names, places: Places, all: Strand[]): { title: string; detail: string } {
  const place = places[m.stop]?.name ?? "the stop";
  const who = crowd(m.movers, names, true, all.length), line = m.line ? lineName(m.line, m.mode!) : "";
  const v = (many: string, one: string) => verb(m.movers, names, many, one);
  const others = crowd(m.others, names, false);
  const partial = m.movers.every(i => all.find(s => s.id === i)?.partial);
  const next = m.next && `${lineName(m.next.line, m.next.mode)} at ${clock(m.next.time)}`;
  const elsewhere = m.next && places[m.next.stop]?.name !== place ? ` from ${places[m.next.stop]?.name}` : "";
  switch (m.kind) {
    case "start": return { title: `${who} ${v("set off", "sets off")}${m.movers.length > 1 ? " together" : ""}`, detail: `${place} · ${line}` };
    case "join": return m.others.length
      ? { title: `${who} ${v("join", "joins")} ${others}`, detail: `${place} · ${line}` }
      : { title: `${who} meet`, detail: `${place} · ${line}` };
    case "change": return { title: `${who} ${v("change", "changes")}${m.movers.length > 1 ? " together" : ""}`, detail: `${place} · ${next ?? ""}${elsewhere}` };
    case "stay": return { title: `${who} ${v("stay", "stays")} on board`, detail: `${place} · the train carries on` };
    case "split": return {
      title: `${who} ${m.next || partial ? v("leave", "leaves") : v("get off", "gets off")}${m.next || partial ? " " + others : ""}`,
      detail: next ? `${place} · then ${next}${elsewhere}` : place,
    };
    case "part": {
      const sides = [...m.sides!].sort((a, b) => Number(b.ids.includes(names.you)) - Number(a.ids.includes(names.you)) || b.ids.length - a.ids.length);
      const n = sides[0].next, mine = sides[0].ids.includes(names.you);
      return {
        title: sides.length > 2 ? `${who} go separate ways` : `${crowd(sides[0].ids, names)} ${verb(sides[0].ids, names, "part", "parts")} from ${crowd(sides[1].ids, names, false)}`,
        detail: n ? `${place} · ${mine ? "" : names.of[sides[0].ids[0]] + " "}then ${lineName(n.line, n.mode)} at ${clock(n.time)}` : place,
      };
    }
    case "arrive": return { title: m.movers.length > 1 ? `${who} get off together` : partial ? `${who} gets off` : `${who} ${v("reach your stop", "reaches their stop")}`, detail: place };
  }
}

/** The journey as strands: one colour a person, side by side while they share a vehicle. */
export function Story({ all, names, places, now }: { all: Strand[]; names: Names; places: Places; now?: number }) {
  const [everything, setEverything] = useState(false);
  const every = useMemo(() => moments(all), [all]);
  const shared = every.filter(m => m.movers.includes(names.you) || m.others.includes(names.you) || m.movers.length + m.others.length > 1);
  const hidden = every.length - shared.length;
  const shown = everything || all.length < 4 || shared.length < 2 ? every : shared;
  const order = useMemo(() => laneOrder(all, names.you), [all, names.you]);
  const between = useMemo(() => groups(all, shown), [all, shown]);

  const n = order.length, lane = n > 1 ? Math.min(30, 84 / (n - 1)) : 0, thick = n > 8 ? 5 : n > 4 ? 7 : 10;
  const width = Math.max(lane * (n - 1), 0) + 34, y = (i: number) => TOP + i * ROW;
  // People side by side touch; separate groups keep at least a clear gap.
  const layout = between.map(list => {
    const at: Record<string, number> = {};
    const placed = list.map(g => {
      const ids = [...g.ids].sort((a, b) => order.indexOf(a) - order.indexOf(b));
      return { ids, mid: ids.reduce((t, i) => t + order.indexOf(i) * lane, 0) / ids.length + 17, half: (ids.length * thick) / 2 };
    }).sort((a, b) => a.mid - b.mid);
    placed.forEach((g, i) => { if (i) g.mid = Math.max(g.mid, placed[i - 1].mid + placed[i - 1].half + g.half + 5); });
    for (let i = placed.length - 1, edge = width - 4; i >= 0; i--) {
      placed[i].mid = Math.min(placed[i].mid, edge - placed[i].half);
      edge = placed[i].mid - placed[i].half - 5;
    }
    for (const g of placed) g.ids.forEach((id, i) => (at[id] = g.mid - g.half + thick * (i + 0.5)));
    return { at, placed };
  });
  const paths = order.map(id => {
    const spans = layout.map((l, i) => [i, l.at[id]] as const).filter(([, x]) => x !== undefined);
    if (!spans.length) return null;
    let d = `M${spans[0][1]} ${y(spans[0][0])}`;
    spans.forEach(([i, x], k) => {
      const next = spans[k + 1];
      d += ` L${x} ${y(i + 1) - (next ? 15 : 0)}`;
      if (next) d += ` C${x} ${y(i + 1) + 2} ${next[1]} ${y(i + 1) - 2} ${next[1]} ${y(i + 1) + 15}`;
    });
    const last = spans[spans.length - 1];
    // Still travelling, or out of sight, when the shown moments end: the strand trails off.
    const s = all.find(x => x.id === id)!, home = !s.partial && s.rides[s.rides.length - 1].arrive_sec <= shown[last[0] + 1].time;
    return { home, id, d, from: [spans[0][1], y(spans[0][0])], to: [last[1], y(last[0] + 1)] };
  });
  const nowAt = now === undefined ? -1 : shown.findIndex((m, i) => i < shown.length - 1 && m.time <= now && now < shown[i + 1].time);
  const nowY = nowAt < 0 ? null : y(nowAt) + (ROW * (now! - shown[nowAt].time)) / Math.max(1, shown[nowAt + 1].time - shown[nowAt].time);

  const onward = (m: Moment) => m.next ?? m.sides?.find(s => s.ids.includes(names.you))?.next;
  return <div className="story">
    <ol style={{ paddingLeft: width + 12 }}>
      <svg width={width} height={y(shown.length - 1) + TOP} aria-hidden="true">
        {layout.map((l, i) => l.placed.filter(g => g.ids.length > 1).map(g =>
          <rect key={i + g.ids.join()} className="halo" x={g.mid - g.half - 6} y={y(i) + 3} width={g.half * 2 + 12} height={ROW - 6} rx={Math.min(18, g.half + 6)} />))}
        {paths.map(p => p && <g key={p.id} stroke={colourOf(p.id)} fill={colourOf(p.id)}>
          <path className="strand" pathLength={1} d={p.d} strokeWidth={thick - 1.5} fill="none" strokeLinecap="round" />
          <circle cx={p.from[0]} cy={p.from[1]} r={thick / 2 + 2} stroke="none" />
          {p.home ? <circle cx={p.to[0]} cy={p.to[1]} r={thick / 2 + 1} className="tip" strokeWidth={3} />
            : <path className="trail" d={`M${p.to[0]} ${p.to[1]}v26`} strokeWidth={thick - 1.5} strokeDasharray={`0.1 ${thick + 1}`} strokeLinecap="round" />}
        </g>)}
        {nowY !== null && <line className="now" x1={2} x2={width - 2} y1={nowY} y2={nowY} />}
      </svg>
      {shown.map((m, i) => {
        const w = words(m, names, places, all);
        return <li key={m.key} className={`is-${m.kind}${i === nowAt ? " is-now" : ""}`} style={{ height: ROW }}>
          <div><b>{w.title}</b><span><time>{clock(m.time)}</time>{m.line && <i style={{ background: lineColour(onward(m)?.line ?? m.line, onward(m)?.mode ?? m.mode!) }} />}{w.detail}</span></div>
        </li>;
      })}
    </ol>
    {all.length > 3 && hidden > 0 && shared.length > 1 && <button className="quiet" onClick={() => setEverything(!everything)}>
      {everything ? "Show only shared moments" : `Show everyone’s own steps (${hidden} more)`}</button>}
  </div>;
}

export const Face = ({ id, names, state }: { id: string; names: Names; state?: string }) =>
  <span className={`who${state ? " is-" + state : ""}`} style={{ "--c": colourOf(id) } as React.CSSProperties} aria-hidden="true">
    {(names.of[id] ?? id).trim().charAt(0).toUpperCase()}</span>;
export const Faces = ({ ids, names }: { ids: string[]; names: Names }) =>
  <span className="whos" aria-hidden="true">{ids.map(i => <Face key={i} id={i} names={names} />)}</span>;
