import { useEffect, useMemo, useState } from "react";
import { Check, ChevronDown, Copy, Share2, Undo2 } from "lucide-react";
import { api, ApiProblem, TripAnswer } from "./api";
import { company, moments, strands } from "./company";
import { PlanMap } from "./PlanMap";
import { Alone, Changes, headline, label, Steps } from "./Results";
import { Face, Story } from "./Story";
import { clock, day, fare, instruction, londonNow, minutes, Names, people, saving } from "./words";

/** A link made here would point every friend's phone at itself. */
const ONLY_HERE = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
const link = (token: string) => `${location.origin}${location.pathname}#trip=${token}`;

function Invite({ name, token, from }: { name: string; token: string; from: string }) {
  const [state, setState] = useState<"" | "copied" | "show">("");
  return <div className="invite"><button className="ua-btn-details" onClick={async () => {
    const message = { title: "Unison", text: `${name}, here’s your part of our trip`, url: link(token) };
    if (navigator.share) { try { await navigator.share(message); return; } catch (e) { if ((e as Error).name === "AbortError") return; } }
    try { await navigator.clipboard.writeText(link(token)); setState("copied"); } catch { setState("show"); }
  }}>{state === "copied" ? <Check size={16} /> : "share" in navigator ? <Share2 size={16} /> : <Copy size={16} />}{state === "copied" ? "Copied" : `Send ${name}’s link`}</button>
    {state === "show" && <input readOnly aria-label={`${name}’s link from ${from}`} value={link(token)} onFocus={e => e.target.select()} autoFocus />}</div>;
}

/** A chosen plan, shared. Each person sees their own part and how the others are doing. */
export function Trip({ token, onNew, onSeen, onEnded }: { token: string; onNew: () => void; onSeen: (t: TripAnswer) => void; onEnded: () => void }) {
  const [trip, setTrip] = useState<TripAnswer | null>(null);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [busy, setBusy] = useState(false);
  const [now, setNow] = useState<number>();
  useEffect(() => {
    let live = true;
    const load = () => api.trip(token).then(t => { if (live) { setTrip(t); setProblem(null); onSeen(t); } }, e => { if (live) { setProblem(e); if (e.code === "unknown_trip") onEnded(); } });
    load();
    const poll = setInterval(() => { if (!document.hidden) load(); }, 6000);
    return () => { live = false; clearInterval(poll); };
  }, [token, onSeen, onEnded]);
  useEffect(() => {
    if (!trip || trip.practice) return;
    const tick = () => setNow(londonNow(trip.service_date));
    tick();
    const t = setInterval(tick, 15000);
    return () => clearInterval(t);
  }, [trip?.service_date, trip?.practice]);
  // Kept stable between polls, so the map is only redrawn when the journey itself changes.
  const shape = trip && JSON.stringify([trip.plan.rides, trip.plans && Object.values(trip.plans).map(p => p.rides), trip.people.map(p => p.name)]);
  const view = useMemo(() => trip && {
    names: { you: trip.you, of: Object.fromEntries(trip.people.map(p => [p.id, p.name])) } as Names,
    all: strands(trip.you, trip.plan, trip.plans), places: trip.places,
  }, [shape]);
  const mine = useMemo(() => trip && strands(trip.you, trip.plan), [shape]);
  if (!trip || !view || !mine) return <div className="ua-shell"><div className="ua-map-stage" /><section className="ua-sheet"><div className="ua-sheet-scroll waiting">
    {problem ? <><h1>{problem.code === "unknown_trip" ? "This trip has ended" : "Can’t open this trip"}</h1><p>{problem.message}</p><button className="ua-btn-start" onClick={onNew}>Plan a new trip</button></> : <p role="status">Opening your trip…</p>}</div></section></div>;

  const { names, all, places } = view, { plan, people: crew } = trip;
  const change = async (c: Parameters<typeof api.update>[1]) => {
    setBusy(true);
    try { setTrip(await api.update(token, c)); setProblem(null); } catch (e) { setProblem(e as ApiProblem); } finally { setBusy(false); }
  };
  const to = trip.ends[trip.you]?.to ?? "your stop", steps = plan.actions, step = steps[trip.done];
  const next = step && instruction(step, places, names, to);
  const out = crew.filter(p => p.answer === "out"), waiting = crew.filter(p => p.answer === null && p.id !== trip.you);
  const host = trip.you === trip.organiser;
  // The next time your company changes, by the timetable.
  const ahead = now === undefined ? undefined : moments(mine).find(m => m.time > now && company(m, trip.you).length > 0);
  const h = headline(trip.plans ?? { [trip.you]: plan }, names, places), save = saving(plan.price);
  const state = (p: TripAnswer["people"][number]) => (p.answer === "out" ? "Can’t make it" : p.progress === "arrived" ? "Arrived" : p.progress === "travelling" ? "On the way" : p.answer === "in" ? "In" : "Not answered yet");
  return <div className="ua-shell live">
    <div className="ua-map-stage stage-plan"><PlanMap all={all} names={names} places={places} /></div>
    <section className="ua-sheet">
      <div className="ua-sheet-scroll results">
        <div className="crew-line">{crew.map(p => <div key={p.id}><Face id={p.id} names={names} state={p.answer === "out" ? "out" : p.progress === "arrived" ? "home" : p.answer === "in" ? "in" : "asked"} />
          <b>{p.id === trip.you ? "You" : p.name}</b><small>{state(p)}</small></div>)}</div>
        {out.length > 0 ? <p className="problem">{people(out.map(p => p.id), names)} can’t make this one, so this plan no longer works as it stands. {host ? "Plan again without them." : `Ask ${names.of[trip.organiser]} for a new plan.`}</p>
          : waiting.length === 0 && <p className="kept"><Check size={15} />Everyone’s in.</p>}

        {trip.answer === null ? <div className="hero"><h1>{h.title}</h1><p>{names.of[trip.organiser]} planned this for {day(trip.service_date)}. {h.text}</p></div>
          : step && next ? <div className="next"><small>{trip.done === 0 ? "First" : "Next"}</small><h1>{next.title}</h1><p>{next.detail}</p>
            {ahead && <p className="ahead">{ahead.kind === "join" ? "Meeting" : "Parting from"} {people(company(ahead, trip.you), names, false)} at {places[ahead.stop]?.name} in {minutes(Math.max(60, ahead.time - now!))}</p>}
            <div className="next-do"><button className="ua-btn-start" disabled={busy || out.length > 0} onClick={() => change({ done: trip.done + 1 })}>{next.done}<Check size={17} /></button>
              {trip.done > 0 && <button className="round" aria-label="Undo the last step" disabled={busy} onClick={() => change({ done: trip.done - 1 })}><Undo2 size={17} /></button>}</div></div>
            : <div className="hero"><h1>You made it</h1><p>{Math.round(plan.shared_minutes ?? 0)} minutes with {people(plan.companions, names, false) || "good company"}. <button className="quiet" onClick={() => change({ done: trip.done - 1 })}>Not there yet?</button></p></div>}
        {problem && <p role="alert" className="problem">{problem.message}</p>}

        {trip.links && waiting.length > 0 && <section><h2>Bring them in</h2><p>Each link shows only that person’s part.</p>
          {ONLY_HERE && <p className="problem">These links only open on this computer. To send them, open Unison at its network address instead.</p>}
          <div className="invites">{waiting.map(p => <Invite key={p.id} name={p.name} token={trip.links![p.id]} from={trip.ends[p.id]?.from ?? ""} />)}</div></section>}
        <Story all={all} names={names} places={places} now={now} />
        <details className="fold"><summary>Your steps<span>{clock(plan.arrive_sec)}</span><ChevronDown size={16} /></summary><Steps part={plan} places={places} names={names} to={to} done={trip.done} /></details>
        <details className="fold"><summary>Your changes<span>{plan.fragile_changes.length ? `${plan.fragile_changes.length} tight` : ""}</span><ChevronDown size={16} /></summary><Changes part={plan} places={places} names={names} /></details>
        <details className="fold"><summary>Your fare<span>{fare(plan.price)}</span><ChevronDown size={16} /></summary><p>{save ? `This ${save.replace("alone", "going alone")}${save.startsWith("saves") ? " against going alone" : ""}.` : plan.price.saving_pence === 0 ? "The same as going alone." : "We can’t compare this with going alone: a fare is missing."}</p></details>
        {trip.separate_journey && <Alone id={trip.you} part={trip.separate_journey} names={names} places={places} to={to} />}
        <p className="fine">{label(trip.category)} plan. Times come from the timetable, not live running, so check the boards. Progress is what people tap: Unison never tracks anyone’s location. This trip is deleted when the day ends.</p>
      </div>
      {trip.answer === null || (trip.answer === "out" && !host) ? <div className="ua-sticky-footer">
        {trip.answer === null && <button className="ua-btn-details" disabled={busy} onClick={() => change({ answer: "out" })}>Can’t make it</button>}
        <button className="ua-btn-start" disabled={busy} onClick={() => change({ answer: "in" })}>{trip.answer === null ? "I’m in" : "I can make it after all"}</button></div>
        : out.length > 0 && host && <div className="ua-sticky-footer"><button className="ua-btn-start" onClick={onNew}>Plan again</button></div>}
    </section>
  </div>;
}
