import { useEffect, useMemo, useState } from "react";
import { Check, ChevronDown, Navigation, RotateCcw, Timer, Undo2, WifiOff } from "lucide-react";
import { api, type Member, type Station } from "./api";
import { company, moments, strands } from "./company";
import type { Ready } from "./Fields";
import { checked, Lines } from "./Lines";
import { Lobby, Sure } from "./Lobby";
import { PlanMap } from "./PlanMap";
import { Alone, Changes, headline, label, Steps } from "./Results";
import { linkTo, ShareButton } from "./Share";
import { Face, Story } from "./Story";
import { near } from "./near";
import { isChange, setTiming, tapped, timingOn } from "./timing";
import { Group, useGroup } from "./useGroup";
import { canLocate, useHere } from "./useHere";
import { clock, day, fare, instruction, londonNow, minutes, Names, people, saving, wall } from "./words";

/** One person's private link, from the first friend arriving to the last one home. */
export function Trip({ token, stations, ready, onNew }: { token: string; stations: Station[]; ready: Ready | null; onNew: () => void }) {
  const group = useGroup(token), { view, problem } = group;
  const [auto, setAuto] = useState(false);
  if (!view) return <div className="ua-shell live"><div className="ua-map-stage is-low" /><section className="ua-sheet"><div className="ua-sheet-scroll waiting">
    {problem ? <><h1>{problem.code === "unknown_trip" ? "This trip has ended" : "Can’t open this trip"}</h1><p>{problem.message}</p><button className="ua-btn-start" onClick={onNew}>Start a new trip</button></>
      : <p role="status">Opening your trip…</p>}</div></section></div>;
  return <>
    {view.practice && <p className="practice"><b>Practice only.</b> Please don’t travel on these times.</p>}
    {group.lost && <p className="practice" role="status"><WifiOff size={14} /> No connection. This is your trip as of {wall(group.at)}{group.unsent ? "; your last tap will be sent when you’re back" : ""}.</p>}
    {view.stage === "going" ? <Going token={token} group={group} onAgain={async () => { setAuto(true); if (!await group.change({ do: "again" })) setAuto(false); }} onEnd={async () => { if (await group.change({ do: "end" })) onNew(); }} />
      : <Lobby token={token} group={group} stations={stations} ready={ready} auto={auto} onAuto={() => setAuto(false)} onLeft={onNew} />}
  </>;
}

/** A chosen plan. Each person sees their own part and how the others are doing. */
function Going({ token, group, onAgain, onEnd }: { token: string; group: Group; onAgain: () => void; onEnd: () => void }) {
  const view = group.view!, trip = view.trip!, { busy, problem, done } = group;
  const [now, setNow] = useState<number>(), here = useHere(), [timing, setOn] = useState(timingOn);
  useEffect(() => {
    if (view.practice) return;
    const tick = () => setNow(londonNow(view.service_date));
    tick();
    const t = setInterval(tick, 15000);
    return () => clearInterval(t);
  }, [view.service_date, view.practice]);
  // A plan never changes under its id, so the map is only redrawn when there is a new one.
  const { names, all, mine, places } = useMemo(() => ({
    names: { you: view.you, of: { ...Object.fromEntries(view.people.map(p => [p.id, p.name])), ...trip.names } } as Names,
    all: strands(view.you, trip.plan, trip.plans), mine: strands(view.you, trip.plan), places: trip.places,
  }), [trip.id, view.people.map(p => p.name).join()]);

  const { plan } = trip, host = view.you === view.organiser, boss = names.of[view.organiser];
  const crew = view.people.filter(p => p.in_plan), late = view.people.filter(p => !p.in_plan && p.coming);
  const out = crew.filter(p => p.answer === "out"), waiting = crew.filter(p => p.answer === null && p.id !== view.you);
  const away = crew.some(p => p.progress !== "not started"), ids = (list: Member[]) => list.map(p => p.id);
  const to = trip.ends[view.you]?.to ?? "your stop", steps = plan.actions, step = steps[done];
  const next = step && instruction(step, places, names, to);
  // The next time your company changes, by the timetable.
  const ahead = now === undefined ? undefined : moments(mine).find(m => m.time > now && company(m, view.you).length > 0);
  const canTime = !view.practice && trip.answer === "in" && steps.some((_, i) => i >= done && isChange(steps, i));
  const finish = () => {
    const seconds = timing && canTime ? tapped(steps, trip.id, done, Date.now()) : null;
    group.step(done + 1);
    if (seconds !== null) api.change(token, { do: "timed", trip: trip.id, step: done, seconds }).catch(() => { /* Only a help to others: never worth an error */ });
  };
  const h = headline(trip.plans ?? { [view.you]: plan }, names, places), save = saving(plan.price);
  const state = (p: Member) => (p.answer === "out" ? "Can’t make it" : p.progress === "arrived" ? "Arrived" : p.progress === "travelling" ? "On the way" : p.answer === "in" ? "In" : "Not answered yet");
  return <div className="ua-shell live">
    <div className="ua-map-stage stage-plan is-tall"><PlanMap all={all} names={names} places={places} here={here.fix} /></div>
    <section className="ua-sheet">
      <div className="ua-sheet-scroll results">
        <div className="crew-line">{crew.map(p => <div key={p.id}><Face id={p.id} names={names} state={p.answer === "out" ? "out" : p.progress === "arrived" ? "home" : p.answer === "in" ? "in" : "asked"} />
          <b>{p.id === view.you ? "You" : p.name}</b><small>{state(p)}</small></div>)}</div>
        {out.length > 0 ? <p className="problem">{people(ids(out), names)} can’t make this one. {away ? "Some of you have already set off, so Unison can’t plan again from here. Your own trains haven’t changed." : host ? "Plan again and everyone else gets a new route to agree to." : `${boss} can plan again without them.`}</p>
          : waiting.length === 0 && <p className="kept"><Check size={15} />Everyone’s in.</p>}
        {late.length > 0 && <p className="problem">{people(ids(late), names)} joined after this was planned{away ? "." : host ? ". Plan again to include them." : `. ${boss} can plan again to include them.`}</p>}
        {host && !away && (out.length > 0 || late.length > 0) && <button className="ua-btn-details" disabled={busy} onClick={onAgain}><RotateCcw size={16} />Plan again for {crew.length - out.length + late.length}</button>}
        <Lines status={trip.line_status} />

        {trip.answer === null ? <div className="hero"><h1>{h.title}</h1><p>{boss} planned this for {day(view.service_date)}. {h.text}</p></div>
          : step && next ? <div className="next"><small>{done === 0 ? "First" : "Next"}</small><h1>{next.title}</h1><p>{next.detail}</p>
            {ahead && <p className="ahead">{ahead.kind === "join" ? "Meeting" : "Parting from"} {people(company(ahead, view.you), names, false)} at {places[ahead.stop]?.name} in {minutes(Math.max(60, ahead.time - now!))}</p>}
            {here.on ? <p className="here" role="status"><Navigation size={14} /><span>{here.fix ? near(step, plan.rides, places, here.fix) ?? "Your location is on." : here.state === "lost" ? "No location here, as often happens underground. Your steps still work." : "Finding you…"} <button className="quiet" onClick={() => here.turn(false)}>Turn off</button></span></p>
              : canLocate() && trip.answer === "in" && <p className="here"><Navigation size={14} /><span>{here.state === "refused" ? "Your phone has blocked location for this page. You can allow it in the browser’s settings." : <><button className="quiet" onClick={() => here.turn(true)}>Use my location</button> to see how far you have to go. It stays on this phone.</>}</span></p>}
            {canTime && <p className="here"><Timer size={14} />{timing ? <span>{isChange(steps, done) ? "Timing this change. Tap when you reach the next platform." : "Your changes will be timed."} <button className="quiet" onClick={() => { setTiming(false); setOn(false); }}>Turn off</button></span>
              : <span><button className="quiet" onClick={() => { setTiming(true); setOn(true); }}>Time my changes</button> to make them more accurate for everyone. We’d keep the station, platforms, lines, seconds, month and hour, but not your name or trip. Because of that, we can’t find yours to delete later.</span>}</p>}
            <div className="next-do"><button className="ua-btn-start" disabled={trip.answer === "out" || (out.length > 0 && !away)} onClick={finish}>{next.done}<Check size={17} /></button>
              {done > 0 && <button className="round" aria-label="Undo the last step" onClick={() => group.step(done - 1)}><Undo2 size={17} /></button>}</div></div>
            : <div className="hero"><h1>You made it</h1><p>{Math.round(plan.shared_minutes ?? 0)} minutes with {people(plan.companions, names, false) || "good company"}. <button className="quiet" onClick={() => group.step(done - 1)}>Not there yet?</button></p></div>}
        {problem && <p role="alert" className="problem">{problem.message}</p>}

        {host && waiting.length > 0 && <section><h2>Still to answer</h2><p>Each link is private to that person and opens their own part.</p>
          <div className="invites">{waiting.map(p => <ShareButton key={p.id} url={linkTo("trip", p.link!)} text={`${p.name}, here’s your part of our trip:`}>{`Send ${p.name}’s link`}</ShareButton>)}</div></section>}
        <Story all={all} names={names} places={places} now={now} />
        <details className="fold"><summary>Your steps<span>{clock(plan.arrive_sec)}</span><ChevronDown size={16} /></summary><Steps part={plan} places={places} names={names} to={to} done={done} /></details>
        <details className="fold"><summary>Your changes<span>{plan.fragile_changes.length ? `${plan.fragile_changes.length} tight` : ""}</span><ChevronDown size={16} /></summary><Changes part={plan} places={places} names={names} /></details>
        <details className="fold"><summary>Your fare<span>{fare(plan.price)}</span><ChevronDown size={16} /></summary><p>{save ? `This ${save.replace("alone", "going alone")}${save.startsWith("saves") ? " against going alone" : ""}.` : plan.price.saving_pence === 0 ? "The same as going alone." : "We can’t compare this with going alone: a fare is missing."}</p></details>
        {trip.separate_journey && <Alone id={view.you} part={trip.separate_journey} names={names} places={places} to={to} />}
        <p className="fine">{label(trip.category)}. Times come from the timetable, not live running, so check the boards. {checked(trip.line_status)} Progress is what people tap. If you turn on your location, it stays on your phone: nobody else sees it. This trip is deleted when the day ends. Powered by TfL Open Data.</p>
        {host && <Sure ask="End this trip for everyone? The links stop working and it’s deleted." yes="End it" onYes={onEnd}>End this trip</Sure>}
        {!host && trip.answer === "in" && done === 0 && <button className="quiet" disabled={busy} onClick={() => void group.change({ do: "answer", trip: trip.id, answer: "out" })}>I can’t make it any more</button>}
      </div>
      {!host && trip.answer !== "in" && <div className="ua-sticky-footer">
        {trip.answer === null && <button className="ua-btn-details" disabled={busy} onClick={() => void group.change({ do: "answer", trip: trip.id, answer: "out" })}>Can’t make it</button>}
        <button className="ua-btn-start" disabled={busy} onClick={() => void group.change({ do: "answer", trip: trip.id, answer: "in" })}>{trip.answer === null ? "I’m in" : "I can make it after all"}</button></div>}
    </section>
  </div>;
}
