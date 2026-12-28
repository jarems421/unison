import { useId, useMemo, useState } from "react";
import { ArrowRight, Clock, HeartHandshake, Plus, X } from "lucide-react";
import type { Health, PlanRequest, Station } from "./api";
import { Face } from "./Story";
import { clock, colourOf, day, IDS, lineColour, londonNow, Names } from "./words";

export type Person = { id: string; name: string; from: string; to: string; time: string };
export type Promise_ = { kind: "together" | "home"; who: string[]; whose: string; minutes: number };
export type Shape = "home" | "meet" | "mixed";
export type Draft = { shape: Shape; place: string; time: string; people: Person[]; promises: Promise_[] };

const person = (id: string): Person => ({ id, name: "", from: "", to: "", time: "" });
export const emptyDraft = (): Draft => ({ shape: "home", place: "", time: "", people: [person("A"), person("B")], promises: [] });
export const nameOf = (p: Person, i: number) => p.name.trim() || (i ? `Friend ${i}` : "Me");
export const namesOf = (d: Draft): Names => ({ you: d.people[0].id, of: Object.fromEntries(d.people.map((p, i) => [p.id, nameOf(p, i)])) });
export const endsOf = (d: Draft, p: Person) => ({ from: d.shape === "home" ? d.place : p.from, to: d.shape === "meet" ? d.place : p.to });

type Ready = Extract<Health, { state: "ready" }>;
/** Now if the timetable is for today and it is running, otherwise half past seven. */
export function firstTime(health: Ready): string {
  const now = londonNow(health.service_date) + 300;
  const [lo, hi] = health.window;
  return clock(!health.practice && now > lo && now < hi - 3600 ? now : Math.max(lo, 19.5 * 3600));
}

export function toRequest(d: Draft, health: Ready): PlanRequest {
  return {
    service_date: health.service_date,
    travellers: d.people.map(p => ({ id: p.id, ...endsOf(d, p), ready_at: `${health.service_date}T${p.time || d.time}` })),
    requirements: d.promises.map(r => r.kind === "together"
      ? { travellers: r.who, mode: "shared_segment", min_shared_sec: r.minutes * 60 }
      : { travellers: [...new Set([r.whose, ...r.who])], mode: "final_ride", min_shared_sec: 120, recipient: r.whose }),
  };
}

function StationField({ stations, value, onChange, label }: { stations: Station[]; value: string; onChange: (id: string) => void; label: string }) {
  const chosen = stations.find(s => s.id === value);
  const [text, setText] = useState<string | null>(null);
  const [active, setActive] = useState(0);
  const list = useId();
  const found = useMemo(() => {
    const plain = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
    const q = plain(text ?? "");
    if (!q) return [];
    const score = (s: Station) => Math.min(...[s.name, ...s.also].map(plain).map(n => (n === q ? 0 : n.startsWith(q) ? 1 : (" " + n).includes(" " + q) ? 2 : 9)));
    return stations.map(s => [score(s), s] as const).filter(([n]) => n < 9)
      .sort(([a, s], [b, t]) => a - b || t.lines.length - s.lines.length || s.name.localeCompare(t.name)).slice(0, 7).map(([, s]) => s);
  }, [text, stations]);
  const open = text !== null && text.trim() !== "";
  const pick = (s: Station) => { onChange(s.id); setText(null); };
  return <div className="station">
    <input role="combobox" aria-label={label} aria-expanded={open} aria-controls={list} aria-autocomplete="list" autoComplete="off" spellCheck={false}
      aria-activedescendant={open && found[active] ? `${list}-${active}` : undefined}
      placeholder={label} value={text ?? chosen?.name ?? ""}
      onFocus={e => e.target.select()}
      onChange={e => { setText(e.target.value); setActive(0); if (value) onChange(""); }}
      onBlur={() => { if (found.length === 1 && !value) pick(found[0]); else setText(value ? null : text); }}
      onKeyDown={e => {
        if (!open || !found.length) return;
        if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setActive((active + (e.key === "ArrowDown" ? 1 : found.length - 1)) % found.length); }
        else if (e.key === "Enter") { e.preventDefault(); pick(found[active]); }
        else if (e.key === "Escape") setText(null);
      }} />
    {open && !value && <ul id={list} role="listbox" aria-label={label}>
      {found.map((s, i) => <li key={s.id} id={`${list}-${i}`} role="option" aria-selected={i === active} onPointerDown={e => { e.preventDefault(); pick(s); }}>
        <span>{s.name}{s.also.length > 0 && <small>{s.also.join(", ")}</small>}</span>
        <span className="dots">{s.lines.slice(0, 6).map(l => <i key={l.line} title={l.line} style={{ background: lineColour(l.line, l.mode) }} />)}</span>
      </li>)}
      {!found.length && <li className="none">No station with that name</li>}
    </ul>}
  </div>;
}

export function Builder({ draft, setDraft, stations, health, onPlan, problem }: {
  draft: Draft; setDraft: (d: Draft) => void; stations: Station[]; health: Ready; onPlan: (d: Draft) => void; problem: string | null;
}) {
  const names = namesOf(draft);
  const [asked, setAsked] = useState(false);
  const [times, setTimes] = useState(draft.people.some(p => p.time));
  const time = draft.time || firstTime(health);
  const edit = (i: number, patch: Partial<Person>) => setDraft({ ...draft, people: draft.people.map((p, n) => (n === i ? { ...p, ...patch } : p)) });
  const promise = (i: number, patch: Partial<Promise_>) => setDraft({ ...draft, promises: draft.promises.map((r, n) => (n === i ? { ...r, ...patch } : r)) });
  const missing = draft.people.some(p => { const e = endsOf(draft, p); return !e.from || !e.to; });
  const same = draft.people.find(p => { const e = endsOf(draft, p); return e.from && e.from === e.to; });
  const weak = draft.promises.some(r => (r.kind === "together" ? r.who.length < 2 : !r.who.some(w => w !== r.whose)));
  const said = draft.people.map((p, i) => nameOf(p, i).toLowerCase());
  const twice = draft.people.find((_, i) => said.indexOf(said[i]) !== i);
  const wrong = !draft.people[0].name.trim() ? "Add your name, so your friends know whose trip it is."
    : twice ? `Two people are called ${names.of[twice.id]}. Add an initial to tell them apart.` : missing ? "Choose a station from the list for everyone." : same ? `${names.of[same.id]} starts and finishes at the same station.`
    : weak ? "Choose who each promise is between." : null;
  const [lo, hi] = health.window.map(clock);
  const add = () => {
    const id = IDS.find(i => !draft.people.some(p => p.id === i))!;
    setDraft({ ...draft, people: [...draft.people, person(id)] });
  };
  const remove = (id: string) => setDraft({
    ...draft, people: draft.people.filter(p => p.id !== id),
    promises: draft.promises.filter(r => r.whose !== id).map(r => ({ ...r, who: r.who.filter(w => w !== id) })),
  });
  const toggle = (r: Promise_, i: number, id: string) => promise(i, { who: r.who.includes(id) ? r.who.filter(w => w !== id) : [...r.who, id] });
  return <form className="builder" onSubmit={e => { e.preventDefault(); setAsked(true); if (!wrong) onPlan({ ...draft, time }); }}>
    <div className="ua-sheet-scroll">
      <div><h1>Who’s going?</h1><p>Unison finds the route that keeps you together for as long as it’s worth it.</p></div>
      <div className="shape" role="radiogroup" aria-label="Kind of trip">
        {([["home", "Heading home", "Same start"], ["meet", "Meeting up", "Same finish"], ["mixed", "Mixed", "All different"]] as const).map(([k, a, b]) =>
          <button type="button" key={k} role="radio" aria-checked={draft.shape === k} onClick={() => setDraft({ ...draft, shape: k })}>{a}<small>{b}</small></button>)}
      </div>
      <div className="setting">
        {draft.shape !== "mixed" && <label className="field"><span>{draft.shape === "home" ? "Everyone leaves from" : "Everyone’s going to"}</span>
          <StationField key={draft.shape} stations={stations} value={draft.place} onChange={place => setDraft({ ...draft, place })} label="Search stations" /></label>}
        <label className="field when"><span><Clock size={14} /> {day(health.service_date)}, from</span>
          <input type="time" required min={lo} max={hi === "00:00" ? "23:59" : hi} value={time} onChange={e => setDraft({ ...draft, time: e.target.value })} aria-label="Leave from" /></label>
      </div>
      <ul className="crew">{draft.people.map((p, i) => <li key={p.id} style={{ "--c": colourOf(p.id) } as React.CSSProperties}>
        <Face id={p.id} names={names} />
        <div>
          <input className="name" aria-label={`Name of traveller ${i + 1}`} placeholder={i ? `Friend ${i}` : "Your name"} maxLength={24} autoComplete="off" value={p.name} onChange={e => edit(i, { name: e.target.value })} />
          {draft.shape !== "home" && <StationField stations={stations} value={p.from} onChange={from => edit(i, { from })} label="Leaving from" />}
          {draft.shape !== "meet" && <StationField stations={stations} value={p.to} onChange={to => edit(i, { to })} label="Going to" />}
          {times && <label className="own-time">Ready at <input type="time" min={lo} max="23:59" value={p.time || time} onChange={e => edit(i, { time: e.target.value })} /></label>}
        </div>
        {draft.people.length > 2 && i > 0 && <button type="button" className="round" aria-label={`Remove ${names.of[p.id]}`} onClick={() => remove(p.id)}><X size={16} /></button>}
      </li>)}</ul>
      <div className="extras">
        {draft.people.length < 12 && <button type="button" onClick={add}><Plus size={16} />Add a friend</button>}
        {!times && <button type="button" onClick={() => setTimes(true)}><Clock size={16} />Different times</button>}
        <button type="button" onClick={() => setDraft({ ...draft, promises: [...draft.promises, { kind: "together", who: draft.people.map(p => p.id).slice(0, 2), whose: draft.people[1].id, minutes: 10 }] })}><HeartHandshake size={16} />Make a promise</button>
      </div>
      {draft.promises.map((r, i) => <fieldset className="promise" key={i}>
        <legend>Promise</legend>
        <div className="promise-head">
          <select aria-label="Kind of promise" value={r.kind} onChange={e => promise(i, { kind: e.target.value as Promise_["kind"] })}>
            <option value="together">Stay together</option><option value="home">Keep someone company to their stop</option></select>
          <button type="button" className="round" aria-label="Remove this promise" onClick={() => setDraft({ ...draft, promises: draft.promises.filter((_, n) => n !== i) })}><X size={16} /></button>
        </div>
        {r.kind === "home" && <label>Who shouldn’t travel their last stretch alone? <select value={r.whose} onChange={e => promise(i, { whose: e.target.value })}>
          {draft.people.map(p => <option key={p.id} value={p.id}>{names.of[p.id]}</option>)}</select></label>}
        <div className="pick" role="group" aria-label={r.kind === "home" ? "Who goes with them" : "Who stays together"}>
          {draft.people.filter(p => r.kind === "together" || p.id !== r.whose).map(p =>
            <button type="button" key={p.id} aria-pressed={r.who.includes(p.id)} onClick={() => toggle(r, i, p.id)}><Face id={p.id} names={names} />{names.of[p.id]}</button>)}
        </div>
        {r.kind === "together" && <label>for at least <select value={r.minutes} onChange={e => promise(i, { minutes: Number(e.target.value) })}>
          {[5, 10, 15, 20, 30].map(m => <option key={m} value={m}>{m} minutes</option>)}</select></label>}
        <small>{r.kind === "home" ? "They’ll ride the last train or bus together. It doesn’t cover the walk home. " : ""}A promise is never quietly dropped. If keeping it would cost someone more than {health.max_extra_min} extra minutes, we’ll tell you.</small>
      </fieldset>)}
    </div>
    <div className="ua-sticky-footer stack">
      {(problem || (asked && wrong)) && <p role="alert" className="problem">{(asked && wrong) || problem}</p>}
      <button className="ua-btn-start">Plan together<ArrowRight size={18} /></button>
    </div>
  </form>;
}
