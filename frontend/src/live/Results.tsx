import { useEffect, useState } from "react";
import { AlertTriangle, ArrowLeft, Check, ChevronDown, Pencil } from "lucide-react";
import type { Option, Part, Places, PlanAnswer, Separate } from "./api";
import { moments, strands } from "./company";
import { checked, Lines } from "./Lines";
import { Face, Faces, Story } from "./Story";
import { clock, colourOf, fare, instruction, minutes, Names, people, pounds, saving, spare } from "./words";

const CATEGORIES: [string, string][] = [["Balanced", "Best for everyone"], ["Maximum Time Together", "Most together"], ["Fastest", "Fastest"], ["Cheapest", "Cheapest"]];
export const label = (category: string) => CATEGORIES.find(c => c[0] === category)?.[1] ?? category;
export type Choice = { key: string; labels: string[]; parts: Record<string, Part> };

/** The options on offer. Categories that chose the very same journeys are one option with several names. */
export function choices(answer: PlanAnswer): Choice[] {
  const out: (Choice & { sign: string })[] = [];
  for (const [key, name] of CATEGORIES) {
    const option: Option | undefined = answer.organiser?.categories[key];
    if (!option || !("travellers" in option)) continue;
    const sign = JSON.stringify(Object.values(option.travellers).map(p => p.rides.map(r => [r.vehicle, r.from_seq, r.to_seq])));
    const twin = out.find(o => o.sign === sign);
    if (twin) twin.labels.push(name);
    else out.push({ key, labels: [name], parts: option.travellers, sign });
  }
  return out;
}

const togetherSum = (parts: Record<string, Part>) => Object.values(parts).reduce((t, p) => t + (p.shared_minutes ?? 0), 0);
export const extra = (p: Part) => (p.extra_minutes === null ? "" : p.extra_minutes < 1 ? "no later than going alone" : `${Math.round(p.extra_minutes)} min later than going alone`);

/** What the plan gives you, in a sentence made only from its checked facts. */
export function headline(parts: Record<string, Part>, names: Names, places: Places): { title: string; text: string } {
  const mine = parts[names.you], every = moments(strands(names.you, mine, parts));
  if (!mine.companions.length) {
    const best = Object.entries(parts).sort((a, b) => (b[1].shared_minutes ?? 0) - (a[1].shared_minutes ?? 0))[0];
    return { title: `${people([best[0], ...best[1].companions], names)} share ${Math.round(best[1].shared_minutes ?? 0)} min`, text: "Your way doesn’t usefully overlap this time." };
  }
  const last = [...every].reverse().find(m => ["split", "part", "arrive"].includes(m.kind) && m.movers.length + m.others.length > 1 && [...m.movers, ...m.others].includes(names.you));
  const meet = every.find(m => m.kind === "join" && [...m.movers, ...m.others].includes(names.you));
  const place = (id: string) => places[id]?.name ?? "";
  return {
    title: `${Math.round(mine.shared_minutes ?? 0)} min together`,
    text: `With ${people(mine.companions, names, false)}${meet ? `, meeting at ${place(meet.stop)} at ${clock(meet.time)}` : ""}${last ? `. ${last.kind === "arrive" ? "You get off together" : "You part"} at ${place(last.stop)} at ${clock(last.time)}` : ""}.`,
  };
}

/** Where a change time comes from, in a few words. */
const basis = (evidence: string, provenance?: string) =>
  evidence === "published" ? "Official change time."
    : provenance === "tfl_station_values" ? "Based on TfL’s own time for this station, from about 2013."
      : provenance === "tfl_planner_model" ? "Based on TfL’s journey planner."
        : provenance === "traveller_timed" ? "Based on people timing this change."
          : provenance === "station_layout_model" ? "Our estimate from the station’s layout, with extra time added."
            : "The change time is an estimate.";
/** Every change: the time allowed, the spare, how good the evidence is, and what missing it costs. */
export function Changes({ part, places, names }: { part: Part; places: Places; names: Names }) {
  if (!part.changes.length) return <p>No changes to worry about.</p>;
  const steps = part.actions.filter(a => a.action === "change" || a.action === "walk");
  return <ul className="changes">{part.changes.map((c, i) => {
    const step = steps.find(s => s.to === c.at) ?? steps[i];
    const miss = part.if_missed?.find(m => m.at === c.at);
    const tight = part.fragile_changes.some(f => f.at === c.at && f.spare_sec === c.spare_sec);
    return <li key={i} className={tight ? "is-tight" : ""}>
      <b>{places[c.at]?.name}{tight && <em>Tight</em>}</b>
      <span>{step?.minimum_sec ? `We allow ${minutes(step.minimum_sec)}, enough for a slower walker${step.typical_sec && step.typical_sec < step.minimum_sec ? ` (usually ${minutes(step.typical_sec)})` : ""}. ` : ""}
        {spare(c.spare_sec)} to spare after that. {basis(c.evidence, step?.provenance)}</span>
      <span>{!miss ? "We couldn’t work out what missing it would cost."
        : miss.delay_sec === null || !miss.exact ? "If you miss it: we can’t say what runs later than this timetable covers."
          : `If you miss it: ${miss.delay_sec <= 0 ? "you’d still arrive by then" : `you’d arrive ${minutes(miss.delay_sec)} later`}${miss.company_lost.length ? `, without ${people(miss.company_lost, names, false)}` : ""}.`}</span>
    </li>;
  })}</ul>;
}

export function Steps({ part, places, names, to, done = -1 }: { part: Pick<Part, "actions">; places: Places; names: Names; to: string; done?: number }) {
  return <ol className="steps">{part.actions.map((a, i) => {
    const w = instruction(a, places, names, to);
    return <li key={i} className={i < done ? "is-done" : i === done ? "is-next" : ""}><b>{w.title}</b><span>{w.detail}</span></li>;
  })}</ol>;
}

export function Alone({ part, names, id, places, to }: { part: Separate; names: Names; id: string; places: Places; to: string }) {
  return <details className="fold"><summary>{id === names.you ? "Your" : names.of[id] + "’s"} own fastest way<span>{clock(part.arrive_sec)}</span><ChevronDown size={16} /></summary>
    {!part.activatable && <p>This breaks a promise. Only use it if {people(part.requires_agreement_from ?? [], names, false)} {(part.requires_agreement_from ?? []).length === 2 ? "both" : "all"} agree to drop it.</p>}
    <Steps part={part} places={places} names={names} to={to} /></details>;
}

export function Results({ answer, names, ends, selected, onSelect, onChoose, onEdit, onAgain, changed, busy, problem }: {
  answer: PlanAnswer; names: Names; ends: Record<string, { from: string; to: string }>; selected: Choice; onSelect: (c: Choice) => void;
  onChoose: () => void; onEdit: () => void; onAgain: () => void; changed: boolean; busy: boolean; problem: string | null;
}) {
  const all = choices(answer), parts = selected.parts, places = answer.places;
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => setOpen(null), [selected.key]);
  const h = headline(parts, names, places);
  const ids = Object.keys(parts).sort((a, b) => Number(b === names.you) - Number(a === names.you) || parts[a].arrive_sec - parts[b].arrive_sec);
  // The same measure on every card, or they cannot be compared: yours if you share in all of them.
  const mine = all.every(c => c.parts[names.you].shared_minutes);
  const known = ids.every(i => parts[i].price.pence !== null);
  const promised = answer.organiser!.requirements;
  return <>
    <div className="ua-sheet-scroll results">
      <div className="top"><button className="quiet" onClick={onEdit}><Pencil size={14} />Change the group</button><Faces ids={ids} names={names} /></div>
      <div className="hero"><h1>{h.title}</h1><p>{h.text}</p></div>
      {changed && <p className="problem" role="status">The group has changed since this was planned.</p>}
      {all.length > 1 && <div className="options" role="radiogroup" aria-label="Ways to go">{all.map(c => {
        const last = Math.max(...Object.values(c.parts).map(p => p.arrive_sec));
        return <button key={c.key} role="radio" aria-checked={c.key === selected.key} onClick={() => onSelect(c)}>
          <b>{c.labels[0]}</b>{c.labels.length > 1 && <span>Also {people(c.labels.slice(1).map(l => l.toLowerCase()), { you: "", of: {} })}</span>}
          <span>{Math.round(mine ? c.parts[names.you].shared_minutes! : togetherSum(c.parts) / ids.length)} min {mine ? "together" : "each on average"}</span>
          <span>All there by {clock(last)}</span></button>;
      })}</div>}
      {promised.length > 0 && <p className="kept"><Check size={15} />{promised.length === 1 ? "Your promise is kept" : `All ${promised.length} promises are kept`} in this plan.</p>}
      <Lines status={answer.line_status?.[selected.key]} />
      <Story all={strands(names.you, parts[names.you], parts)} names={names} places={places} />
      <section><h2>Everyone’s journey</h2><div className="folk">{ids.map(id => {
        const p = parts[id], on = open === id, save = saving(p.price);
        const whole = p.rides.reduce((t, r) => t + r.arrive_sec - r.depart_sec, 0) / 60;
        return <div key={id} className={on ? "is-open" : ""} style={{ "--c": colourOf(id) } as React.CSSProperties}>
          <button aria-expanded={on} onClick={() => setOpen(on ? null : id)}><Face id={id} names={names} />
            <span><b>{id === names.you ? "You" : names.of[id]}</b><small>{ends[id].to} · {extra(p)}</small>
              <i className="share" title={`${Math.round(p.shared_minutes ?? 0)} minutes with company`}><i style={{ width: `${Math.min(100, (100 * (p.shared_minutes ?? 0)) / Math.max(1, whole))}%` }} /></i></span>
            <span className="end"><b>{clock(p.arrive_sec)}</b><small>{fare(p.price)}</small></span></button>
          {on && <div className="more">
            <Steps part={p} places={places} names={{ you: id, of: names.of }} to={ends[id].to} />
            <h3>Changes</h3><Changes part={p} places={places} names={{ you: id, of: names.of }} />
            <h3>Fare</h3><p>{fare(p.price)}{save ? `, ${save}` : p.price.saving_pence === 0 ? ", the same as going alone" : ""}. {p.price.pence === null ? "We don’t have a fare we can rely on for this trip." : p.price.saving_pence == null ? "We can’t compare it with going alone: a fare is missing." : ""}</p>
          </div>}
        </div>;
      })}</div>
        {known && <p className="total">{pounds(ids.reduce((t, i) => t + parts[i].price.pence!, 0))} for everyone</p>}</section>
      <details className="fold"><summary>If you’d rather go separately<ChevronDown size={16} /></summary><div className="inner">{ids.map(id => answer.organiser!.fallback.travellers[id] &&
        <Alone key={id} id={id} part={answer.organiser!.fallback.travellers[id]} names={names} places={places} to={ends[id].to} />)}</div></details>
      <About answer={answer} lines={checked(answer.line_status?.[selected.key])} />
    </div>
    <div className="ua-sticky-footer stack">{problem && <p role="alert" className="problem">{problem}</p>}
      {changed ? <button className="ua-btn-start" onClick={onAgain}>Plan again</button>
        : <button className="ua-btn-start" disabled={busy} onClick={onChoose}>{busy ? "Sharing…" : "Share this plan with everyone"}</button>}</div>
  </>;
}

const About = ({ answer, lines }: { answer: PlanAnswer; lines: string }) => <details className="fold about"><summary>How this was planned<ChevronDown size={16} /></summary>
  <p>From the published timetable, not live running. Always check the boards. {answer.organiser!.search.complete ? "" : "We searched many combinations, but not every one, so a better plan could exist."}</p>
  <p>{lines}</p>
  <p>“Best for everyone” is our best guess at a fair trade-off, and we’re still testing it. Timetable: {answer.generation}. Powered by TfL Open Data.</p></details>;

/** Every answer holds only within the extra time each person is allowed, so that limit is part of it. */
const reasons = (extra: number): Record<string, [string, string]> => ({
  no_worthwhile_shared_route: ["Better off separately this time", "We didn’t find a shared route where the company is worth someone’s extra time."],
  constraint_conflict_proven: ["That promise can’t be kept", `No journey keeps it without someone arriving more than ${extra} min later than they could alone. You could change the promise or the time, or agree to go separately.`],
  no_plan_found: ["We couldn’t find a way to do that", `We looked for journeys where nobody arrives more than ${extra} min later than they could alone. There might be one we missed. Try leaving at the same time, or an easier promise.`],
  unreachable_traveller: ["Someone can’t get there", "At least one person can’t reach their station tonight. Try leaving earlier."],
  unsupported_request: ["We can’t plan that yet", "Try changing the stations or the promises."],
});

/** No shared plan. Each reason is different, and separate journeys are offered as exactly that. */
export function NoPlan({ answer, names, ends, maxExtra, onEdit, onAgain }: { onAgain: () => void; answer: PlanAnswer; maxExtra: number; names: Names; ends: Record<string, { from: string; to: string }>; onEdit: () => void }) {
  const reason = answer.state === "done" && reasons(maxExtra)[answer.status ?? ""];
  const [title, text] = answer.state === "expired" ? ["That took too long", "Nothing was decided. Try again, or plan for fewer people."]
    : reason || ["Something went wrong", "That’s on us, not your trip. Nothing was planned."];
  const alone = answer.organiser?.fallback.travellers ?? {};
  return <><div className="ua-sheet-scroll results">
    <span className="badge"><AlertTriangle size={20} /></span><div className="hero"><h1>{title}</h1><p>{text}</p></div>
    {Object.keys(alone).length > 0 && <section><h2>Going separately</h2>{Object.entries(alone).map(([id, p]) =>
      <Alone key={id} id={id} part={p} names={names} places={answer.places} to={ends[id].to} />)}</section>}
  </div><div className="ua-sticky-footer">{reason ? <button className="ua-btn-start" onClick={onEdit}><ArrowLeft size={17} />Change the trip</button>
    : <><button className="ua-btn-details" onClick={onEdit}>Change the trip</button><button className="ua-btn-start" onClick={onAgain}>Try again</button></>}</div></>;
}

/** Strands weaving while the planner works. */
export function Waiting({ names, ids, onCancel }: { names: Names; ids: string[]; onCancel: () => void }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => { const t = setInterval(() => setSeconds(s => s + 1), 1000); return () => clearInterval(t); }, []);
  const show = ids.slice(0, 5);
  return <><div className="ua-sheet-scroll waiting" role="status">
    <svg viewBox="0 0 300 130" aria-hidden="true">{show.map((id, i) => {
      const y = 65 + (i - (show.length - 1) / 2) * 26, m = 65 + (i - (show.length - 1) / 2) * 9;
      return <path key={id} pathLength={1} style={{ animationDelay: `${i * 0.13}s` }} stroke={colourOf(id)} d={`M6 ${y} C70 ${y} 70 ${m} 120 ${m} L190 ${m} C235 ${m} 235 ${130 - y} 294 ${130 - y}`} />;
    })}</svg>
    <h1>Weaving your routes together</h1>
    <p>{seconds < 8 ? `Looking for where ${people(ids, names, false)} can share the way.` : seconds < 25 ? "Checking every change leaves enough time." : "Bigger groups can take up to a minute."}</p>
  </div><div className="ua-sticky-footer"><button className="ua-btn-details" onClick={onCancel}>Cancel</button></div></>;
}
