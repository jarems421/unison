import { useState } from "react";
import { Clock } from "lucide-react";
import type { Health, Me, Shape, Spot, Station } from "./api";
import { myName, myStop } from "./device";
import { StationField } from "./StationField";
import { clock, day, londonNow } from "./words";

export type Ready = Extract<Health, { state: "ready" }>;
export type Fields = { name: string; from: string; to: string; time: string };
export const blank = (name = ""): Fields => ({ name, from: "", to: "", time: "" });

/** The station that is a person's own in this kind of trip. */
export const ownStop = (shape: Shape, f: Fields) => (shape === "meet" ? f.from : f.to);
/** Someone remembered, with their station where this kind of trip asks for it. */
export const filled = (shape: Shape, name: string, stop: string): Fields => ({ ...blank(name), [shape === "meet" ? "from" : "to"]: stop });
/** You, as this phone remembers you. A station the timetable no longer has is left out. */
export const remembered = (shape: Shape, stations: Station[]) => filled(shape, myName(), stations.some(s => s.id === myStop()) ? myStop() : "");

/** Shown only when something was filled in from memory. */
export function Remembered({ onForget }: { onForget: () => void }) {
  return <p className="fine">Filled in from last time. It’s saved on this phone only. <button type="button" className="quiet" onClick={onForget}>Forget me</button></p>;
}

/** Now if the timetable is for today and it is running, otherwise half past seven. */
export function firstTime(health: Ready): string {
  const now = londonNow(health.service_date) + 300;
  const [lo, hi] = health.window;
  return clock(!health.practice && now > lo && now < hi - 3600 ? now : Math.max(lo, 19.5 * 3600));
}
export const toMe = (shape: Shape, f: Fields): Me => ({
  name: f.name.trim(), time: f.time || null, ...(shape !== "home" && { from: f.from }), ...(shape !== "meet" && { to: f.to }),
});
/** What still needs filling in, in words, or null. */
export function wrong(shape: Shape, place: string, f: Fields, whose: "your" | "their"): string | null {
  const from = shape === "home" ? place : f.from, to = shape === "meet" ? place : f.to;
  return !f.name.trim() ? `Add ${whose} name.` : !from || !to ? "Choose each station from the list as you type."
    : from === to ? `${whose === "your" ? "You start and finish" : "They start and finish"} at the same station.` : null;
}

export function PersonFields({ shape, value, onChange, stations, health, time, whose }: {
  shape: Shape; value: Fields; onChange: (f: Fields) => void; stations: Station[]; health: Ready; time: string; whose: "your" | "their";
}) {
  const [own, setOwn] = useState(Boolean(value.time));
  const you = whose === "your", ask = you ? "do you" : "do they";
  const set = (patch: Partial<Fields>) => onChange({ ...value, ...patch });
  return <>
    <label className="field"><span>{you ? "Your name" : "Their name"}</span>
      <input maxLength={24} autoComplete={you ? "given-name" : "off"} value={value.name} onChange={e => set({ name: e.target.value })} placeholder={you ? "What your friends call you" : "Name"} /></label>
    {shape !== "home" && <label className="field"><span>{`Where ${ask} set off from?`}</span>
      <StationField stations={stations} value={value.from} onChange={from => set({ from })} label="Search stations" /></label>}
    {shape !== "meet" && <label className="field"><span>{`Where ${ask} get off?`}</span>
      <StationField stations={stations} value={value.to} onChange={to => set({ to })} label="Search stations" /></label>}
    {own ? <label className="field when"><span><Clock size={14} />{you ? "You’re" : "They’re"} ready at</span>
      <TimeInput health={health} value={value.time || time} onChange={t => set({ time: t })} label="Ready at" /></label>
      : <button type="button" className="quiet" onClick={() => setOwn(true)}><Clock size={14} />{you ? "I’ll" : "They’ll"} be ready at a different time</button>}
  </>;
}

export function TimeInput({ health, value, onChange, label }: { health: Ready; value: string; onChange: (t: string) => void; label: string }) {
  const [lo, hi] = health.window.map(clock);
  return <input type="time" required min={lo} max={hi <= lo ? "23:59" : hi} value={value} onChange={e => onChange(e.target.value)} aria-label={label} />;
}

/** "Heading home from White City", in the group's own terms. */
export const what = (shape: Shape, place: Spot | null) =>
  shape === "home" ? `Heading home from ${place?.name}` : shape === "meet" ? `Meeting at ${place?.name}` : "Travelling together";
export const when = (date: string, time: string) => `${day(date)}, from ${time}`;
