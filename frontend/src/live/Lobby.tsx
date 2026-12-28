import { useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, ArrowRight, Check, Clock, HeartHandshake, Pencil, UserPlus, X } from "lucide-react";
import { api, ApiProblem, GroupView, Member, PlanAnswer, Promise_, Station } from "./api";
import { strands } from "./company";
import { forgetFriends, keepFriend, myFriends } from "./device";
import { blank, filled, ownStop, PersonFields, Ready, TimeInput, toMe, what, when, wrong } from "./Fields";
import { PlanMap } from "./PlanMap";
import { Choice, choices, NoPlan, Results, Waiting } from "./Results";
import { InviteCard, ShareButton, linkTo } from "./Share";
import { StationField } from "./StationField";
import { Face } from "./Story";
import type { Group } from "./useGroup";
import { colourOf, Names, people, verb } from "./words";

const wait = (ms: number) => new Promise(r => setTimeout(r, ms));

/** A question in place, for the things that cannot be undone. */
export function Sure({ ask, yes, children, onYes }: { ask: string; yes: string; children: React.ReactNode; onYes: () => void }) {
  const [open, setOpen] = useState(false);
  return open ? <div className="sure" role="alertdialog" aria-label={ask}><p>{ask}</p><div>
    <button type="button" className="ua-btn-details" autoFocus onClick={() => setOpen(false)}>No</button>
    <button type="button" className="ua-btn-details is-yes" onClick={() => { setOpen(false); onYes(); }}>{yes}</button></div></div>
    : <button type="button" className="quiet" onClick={() => setOpen(true)}>{children}</button>;
}

function promiseWords(p: Promise_, names: Names): string {
  const who = people(p.who, names);
  return p.kind === "together" ? `${who} stay together for at least ${p.minutes} minutes`
    : `${who} ${verb(p.who, names, "keep", "keeps")} ${p.whose === names.you ? "you" : names.of[p.whose!]} company to ${p.whose === names.you ? "your" : "their"} stop`;
}

function NewPromise({ ids, names, maxExtra, onSave, onClose }: { ids: string[]; names: Names; maxExtra: number; onSave: (p: Omit<Promise_, "broken">) => void; onClose: () => void }) {
  const [p, set] = useState<Omit<Promise_, "broken">>({ kind: "together", who: ids.slice(0, 2), whose: null, minutes: 10 });
  const home = p.kind === "home", ready = home ? p.who.length > 0 : p.who.length > 1;
  const kind = (k: Promise_["kind"]) => set(k === "home" ? { kind: k, whose: ids[1], who: [ids[0]], minutes: 2 } : { kind: k, whose: null, who: ids.slice(0, 2), minutes: 10 });
  return <fieldset className="promise"><legend>New promise</legend>
    <div className="promise-head"><select aria-label="Kind of promise" value={p.kind} onChange={e => kind(e.target.value as Promise_["kind"])}>
      <option value="together">Stay together</option><option value="home">Keep someone company to their stop</option></select>
      <button type="button" className="round" aria-label="Don’t add this promise" onClick={onClose}><X size={16} /></button></div>
    {home && <label>Who shouldn’t travel their last stretch alone? <select value={p.whose!} onChange={e => set({ ...p, whose: e.target.value, who: p.who.filter(w => w !== e.target.value) })}>
      {ids.map(i => <option key={i} value={i}>{names.of[i]}</option>)}</select></label>}
    <div className="pick" role="group" aria-label={home ? "Who goes with them" : "Who stays together"}>{ids.filter(i => i !== p.whose).map(i =>
      <button type="button" key={i} aria-pressed={p.who.includes(i)} onClick={() => set({ ...p, who: p.who.includes(i) ? p.who.filter(w => w !== i) : [...p.who, i] })}><Face id={i} names={names} />{names.of[i]}</button>)}</div>
    {!home && <label>for at least <select value={p.minutes} onChange={e => set({ ...p, minutes: Number(e.target.value) })}>
      {[5, 10, 15, 20, 30].map(m => <option key={m} value={m}>{m} minutes</option>)}</select></label>}
    <small>{home ? "They’ll ride the last train or bus together. It doesn’t cover the walk home. " : ""}A promise is never quietly dropped. If keeping it would cost someone more than {maxExtra} extra minutes, we’ll tell you.</small>
    <button type="button" className="ua-btn-details" disabled={!ready} onClick={() => onSave(p)}>Promise it</button>
  </fieldset>;
}

function PersonForm({ group, stations, ready, member, onClose }: { group: Group; stations: Station[]; ready: Ready; member?: GroupView["mine"]; onClose: () => void }) {
  const view = group.view!, whose = member ? "your" as const : "their" as const;
  const [f, set] = useState(() => (member ? { name: member.name, from: member.from?.id ?? "", to: member.to?.id ?? "", time: member.time ?? "" } : blank()));
  const [asked, setAsked] = useState(false), missing = wrong(view.shape, view.place?.id ?? "", f, whose);
  const here = new Set(view.people.map(p => p.name.toLowerCase()));
  const [friends, setFriends] = useState(() => (member ? [] : myFriends().filter(x => !here.has(x.name.toLowerCase()) && stations.some(s => s.id === x.stop))));
  return <form className="panel" onSubmit={async e => {
    e.preventDefault(); setAsked(true);
    if (!missing && await group.change({ do: member ? "edit" : "add", ...toMe(view.shape, f) })) {
      if (!member) keepFriend({ name: f.name.trim(), stop: ownStop(view.shape, f) });
      onClose();
    }
  }}>{friends.length > 0 && <div className="known"><p className="fine">Added before, saved on this phone only</p>
      <div className="pick" role="group" aria-label="Friends you’ve added before">{friends.map(x => <button type="button" key={x.name} aria-pressed={f.name === x.name} onClick={() => set(filled(view.shape, x.name, x.stop))}>{x.name}</button>)}</div>
      <button type="button" className="quiet" onClick={() => { forgetFriends(); setFriends([]); }}>Forget these friends</button></div>}
    <PersonFields shape={view.shape} value={f} onChange={set} stations={stations} health={ready} time={view.time} whose={whose} />
    {asked && missing && <p role="alert" className="problem">{missing}</p>}
    <div className="pair"><button type="button" className="ua-btn-details" onClick={onClose}>Cancel</button><button className="ua-btn-start" disabled={group.busy}>{member ? "Save" : "Add them"}</button></div></form>;
}

function TripForm({ group, stations, ready, onClose }: { group: Group; stations: Station[]; ready: Ready; onClose: () => void }) {
  const view = group.view!, [place, setPlace] = useState(view.place?.id ?? ""), [time, setTime] = useState(view.time);
  return <form className="panel" onSubmit={async e => {
    e.preventDefault();
    if ((place || view.shape === "mixed") && await group.change({ do: "settings", place: place || null, time })) onClose();
  }}>{view.shape !== "mixed" && <label className="field"><span>{view.shape === "home" ? "Everyone leaves from" : "Everyone’s going to"}</span>
    <StationField stations={stations} value={place} onChange={setPlace} label="Search stations" /></label>}
    <label className="field when"><span><Clock size={14} />From</span><TimeInput health={ready} value={time} onChange={setTime} label="Leave from" /></label>
    <div className="pair"><button type="button" className="ua-btn-details" onClick={onClose}>Cancel</button><button className="ua-btn-start" disabled={group.busy}>Save</button></div></form>;
}

/** Everyone arriving. The organiser sees stations and plans; a friend sees who is here and their own details. */
export function Lobby({ token, group, stations, ready, auto, onAuto, onLeft }: {
  token: string; group: Group; stations: Station[]; ready: Ready | null; auto: boolean; onAuto: () => void; onLeft: () => void;
}) {
  const view = group.view!, host = view.you === view.organiser;
  const [open, setOpen] = useState<"" | "trip" | "me" | "add" | "promise">("");
  const [phase, setPhase] = useState<"gather" | "waiting" | "answer">("gather");
  const [answer, setAnswer] = useState<PlanAnswer | null>(null), [selected, setSelected] = useState<Choice | null>(null);
  const [rev, setRev] = useState(-1), [problem, setProblem] = useState<string | null>(null);
  const run = useRef(0);
  useEffect(() => () => { run.current++; }, []);

  const key = JSON.stringify([view.people.map(p => [p.id, p.name, p.coming, p.from?.id, p.to?.id]), view.place?.id, view.mine]);
  const names = useMemo((): Names => ({ you: view.you, of: Object.fromEntries(view.people.map(p => [p.id, p.name])) }), [key]);
  const known = (p: Member) => (p.id === view.you ? view.mine : host ? p : null);
  const spots = (p: Member) => { const k = known(p); return { from: view.shape === "home" ? view.place : k?.from ?? null, to: view.shape === "meet" ? view.place : k?.to ?? null }; };
  const ends = useMemo(() => Object.fromEntries(view.people.map(p => { const s = spots(p); return [p.id, { from: s.from?.name ?? "", to: s.to?.name ?? "" }]; })), [key]);
  const chosen = useMemo(() => {
    const at = new Map<string, { station: Station; ids: string[]; start: boolean }>();
    for (const p of view.people) if (p.coming) for (const [k, s] of Object.entries(spots(p))) {
      const station = s && stations.find(x => x.id === s.id);
      if (!station) continue;
      const spot = at.get(k + s.id) ?? { station, ids: [], start: k === "from" };
      spot.ids.push(p.id);
      at.set(k + s.id, spot);
    }
    return [...at.values()];
  }, [key, stations]);
  const shown = useMemo(() => (phase === "answer" && selected ? strands(names.you, selected.parts[names.you], selected.parts) : []), [phase, selected, names]);
  const coming = view.people.filter(p => p.coming), away = view.people.filter(p => !p.coming);

  async function follow(mine: number, wanted: number) {
    for (let tries = 0, lost = 0; ; tries++) {
      await wait(tries < 6 ? 500 : 1000);
      if (mine !== run.current) return;
      let a: PlanAnswer;
      try { a = await api.poll(token); lost = 0; } catch (e) {
        if ((e as ApiProblem).code === "offline" && ++lost < 8) continue;
        throw e;
      }
      if (mine !== run.current) return;
      if (a.state === "pending" || a.state === "running") continue;
      if (wanted < 0 && a.group_changed) { setPhase("gather"); return; }
      const c = a.state === "done" && a.status === "ok" ? choices(a) : [];
      setAnswer(a); setSelected(c[0] ?? null); setPhase("answer");
      return;
    }
  }
  async function plan(resume = false) {
    const mine = ++run.current;
    setProblem(null); setOpen(""); setPhase("waiting");
    try {
      const wanted = resume ? -1 : (await api.plan(token)).rev;
      if (mine !== run.current) return;
      setRev(resume ? view.rev : wanted);
      await follow(mine, wanted);
    } catch (e) { if (mine === run.current) { setProblem((e as Error).message); setPhase("gather"); } }
  }
  // After "plan again", or a page reopened while a search was under way.
  useEffect(() => { if (host && auto) { onAuto(); void plan(); } else if (host && view.searched) void plan(true); }, []);
  const edit = () => { setPhase("gather"); setProblem(null); };
  const promise = async (list: Promise_[], add?: Omit<Promise_, "broken">) => {
    if (await group.change({ do: "promises", promises: [...list.map(({ kind, who, whose, minutes }) => ({ kind, who, whose, minutes })), ...(add ? [add] : [])] })) setOpen("");
  };

  const map = <div className={`ua-map-stage stage-plan${phase === "answer" && selected ? " is-tall" : " is-low"}`}>
    <PlanMap all={shown} names={names} places={answer?.places ?? {}} ends={phase === "answer" && selected ? undefined : chosen} /></div>;
  const sheet = (inside: React.ReactNode) => <div className="ua-shell live">{map}<section className="ua-sheet">{inside}</section></div>;
  if (phase === "waiting") return sheet(<Waiting names={names} ids={coming.map(p => p.id)} onCancel={() => { run.current++; api.cancel(token).catch(() => {}); edit(); }} />);
  if (phase === "answer" && answer) {
    const changed = view.rev !== rev || answer.group_changed;
    return sheet(selected
      ? <Results answer={answer} names={names} ends={ends} selected={selected} onSelect={setSelected} onEdit={edit} busy={group.busy} problem={group.problem?.message ?? null}
        changed={changed} onAgain={() => void plan()} onChoose={() => void group.change({ do: "choose", category: selected.key })} />
      : <NoPlan maxExtra={ready?.max_extra_min ?? 0} answer={answer} names={names} ends={ends} onEdit={edit} onAgain={() => void plan()} />);
  }

  const summary = <div><h1>{host ? (coming.length < 2 ? "Bring your friends in" : "Who’s here") : view.mine.coming ? "You’re in" : "You’re not coming"}</h1>
    <p>{what(view.shape, view.place)}. {when(view.service_date, view.time)}.
      {host && ready && open !== "trip" && <> <button className="quiet" onClick={() => setOpen("trip")}><Pencil size={13} />Change</button></>}</p></div>;
  const leave = async (c: { do: "end" } | { do: "leave" }) => { if (await group.change(c)) onLeft(); };
  const detail = (p: Member) => {
    const k = known(p), s = [view.shape !== "home" && k?.from && `from ${k.from.name}`, view.shape !== "meet" && k?.to && `to ${k.to.name}`, k?.time && `ready at ${k.time}`].filter(Boolean).join(", ");
    return !p.coming ? "Can’t make it" : s ? s.charAt(0).toUpperCase() + s.slice(1) : p.id === view.organiser ? "Planning the trip" : "Coming";
  };
  return sheet(<><div className="ua-sheet-scroll lobby">
    {summary}
    {host && open === "trip" && ready && <TripForm group={group} stations={stations} ready={ready} onClose={() => setOpen("")} />}
    {!host && view.mine.coming && (view.planned ? <p className="problem">The group already has a plan without you. Ask {names.of[view.organiser]} to plan again.</p>
      : <p className="kept"><Check size={15} />{names.of[view.organiser]} will plan once everyone’s here. Keep this page: it’s your link.</p>)}
    {host && coming.length < 2 && <InviteCard code={view.invite} what={what(view.shape, view.place)} />}
    <ul className="crew" aria-live="polite">{view.people.map(p => <li key={p.id} className={p.coming ? "" : "is-away"} style={{ "--c": colourOf(p.id) } as React.CSSProperties}>
      <Face id={p.id} names={names} state={p.coming ? undefined : "out"} />
      <div><b>{p.name}{p.id === view.you && " (you)"}</b><small>{detail(p)}</small></div>
      {p.id === view.you ? ready && !view.planned && <button className="round" aria-label="Change your details" onClick={() => setOpen(open === "me" ? "" : "me")}><Pencil size={15} /></button>
        : host && <button className="round" aria-label={`Remove ${p.name}`} disabled={group.busy} onClick={() => void group.change({ do: "remove", person: p.id })}><X size={16} /></button>}
    </li>)}</ul>
    {open === "me" && ready && <PersonForm group={group} stations={stations} ready={ready} member={view.mine} onClose={() => setOpen("")} />}
    {host && open === "add" && ready && <PersonForm group={group} stations={stations} ready={ready} onClose={() => setOpen("")} />}
    {view.promises.length > 0 && <ul className="promises">{view.promises.map((p, i) => <li key={i} className={p.broken ? "is-broken" : ""}>
      {p.broken ? <AlertTriangle size={17} /> : <HeartHandshake size={17} />}<span>{p.broken ? "Someone in this promise has left. Remove it, and make a new one if you still need it." : promiseWords(p, names)}</span>
      {host && <button className="round" aria-label="Remove this promise" disabled={group.busy} onClick={() => void promise(view.promises.filter((_, n) => n !== i))}><X size={16} /></button>}</li>)}</ul>}
    {host && open === "promise" && ready && <NewPromise ids={coming.map(p => p.id)} names={names} maxExtra={ready.max_extra_min} onClose={() => setOpen("")}
      onSave={p => void promise(view.promises, p)} />}
    {host && ready && <div className="extras">
      {view.people.length < 12 && open !== "add" && <button type="button" onClick={() => setOpen("add")}><UserPlus size={16} />Add someone yourself</button>}
      {coming.length > 1 && open !== "promise" && view.promises.length < 6 && !view.promises.some(p => p.broken) && <button type="button" onClick={() => setOpen("promise")}><HeartHandshake size={16} />Make a promise</button>}
    </div>}
    {host && coming.length > 1 && <InviteCard code={view.invite} what={what(view.shape, view.place)} />}
    {!host && <ShareButton url={linkTo("join", view.invite)} text={`${what(view.shape, view.place)}. Add your station and we’ll find the way to go together:`}>Invite someone else</ShareButton>}
    {away.length > 0 && host && <p>{people(away.map(p => p.id), names)} won’t be in the plan.</p>}
    {host ? <Sure ask="End this trip for everyone? The links stop working and it’s deleted." yes="End it" onYes={() => void leave({ do: "end" })}>End this trip</Sure>
      : <Sure ask="Leave this trip? Your details are deleted." yes="Leave" onYes={() => void leave({ do: "leave" })}>Leave this trip</Sure>}
  </div>
    {(host || !view.mine.coming || group.problem) && <div className="ua-sticky-footer stack">
      {(problem || group.problem) && <p role="alert" className="problem">{problem ?? group.problem!.message}</p>}
      {host ? <button className="ua-btn-start" disabled={coming.length < 2 || group.busy || !ready} onClick={() => void plan()}>{coming.length < 2 ? "Waiting for your friends" : `Plan for ${coming.length}`}{coming.length > 1 && <ArrowRight size={18} />}</button>
        : !view.mine.coming && <button className="ua-btn-start" disabled={group.busy} onClick={() => void group.change({ do: "answer", answer: "in" })}>I can make it after all</button>}
    </div>}</>);
}
