/** Who is with whom, moment by moment. Everything here is read off the planner's dated rides:
 * two people are together while they ride the same vehicle between the same calls. */
import type { Part, Ride } from "./api";

/** `partial`: a companion seen from someone else's link, known only while they ride together. */
export type Strand = { id: string; rides: Stretch[]; partial: boolean };
/** Seen from someone else's link, a companion may already be on board where the sharing starts, or
 * stay on where it ends. The plan says so (`joining`, `staying_aboard`); it is never inferred. */
type Stretch = Ride & { aboardBefore?: boolean; aboardAfter?: boolean };
type Next = { line: string; mode: string; time: number; stop: string };
export type Moment = {
  key: string; kind: "start" | "join" | "change" | "split" | "part" | "arrive" | "stay";
  time: number; stop: string;
  movers: string[]; // who boards, changes or gets off here
  others: string[]; // who is on the vehicle and stays on it
  next?: Next;
  sides?: { ids: string[]; next?: Next }[]; // "part": everyone gets off here and goes different ways
  line?: string; mode?: string;
};
export type Group = { ids: string[]; key: string }; // people side by side between two moments

/** The organiser sees everyone's whole journey; a friend sees companions only while they share. */
export function strands(me: string, mine: Part, everyone?: Record<string, Part>): Strand[] {
  if (everyone) return Object.entries(everyone).map(([id, p]) => ({ id, rides: p.rides, partial: false }));
  const seen: Record<string, Stretch[]> = {};
  for (const ride of mine.rides) for (const run of ride.with) for (const id of run.who) {
    const list = (seen[id] ??= []);
    const last = list[list.length - 1];
    const calls = ride.calls.filter(c => c.seq >= run.from_seq && c.seq <= run.to_seq);
    if (last?.vehicle === ride.vehicle && last.to_seq === run.from_seq) {
      last.calls = [...last.calls, ...calls.slice(1)];
      last.to_seq = run.to_seq;
    } else list.push({ ...ride, calls, from_seq: run.from_seq, to_seq: run.to_seq, with: [] });
    const now = list[list.length - 1];
    now.from = now.calls[0].stop;
    now.to = now.calls[now.calls.length - 1].stop;
    now.depart_sec = now.calls[0].depart_sec;
    now.arrive_sec = now.calls[now.calls.length - 1].arrive_sec;
  }
  for (const a of mine.actions) for (const own of mine.rides) {
    if (own.vehicle !== a.vehicle) continue;
    const mark = (ids: string[] | undefined, at: (r: Ride) => boolean, flag: "aboardBefore" | "aboardAfter") =>
      ids?.forEach(id => { const r = seen[id]?.find(x => x.vehicle === own.vehicle && at(x)); if (r) r[flag] = true; });
    if (a.action === "board" && a.at === own.from) mark(a.joining, r => r.from_seq === own.from_seq, "aboardBefore");
    if (a.action === "get_off" && a.at === own.to) mark(a.staying_aboard, r => r.to_seq === own.to_seq, "aboardAfter");
  }
  return [{ id: me, rides: mine.rides, partial: false }, ...Object.entries(seen).map(([id, rides]) => ({ id, rides, partial: true }))];
}

export function moments(all: Strand[]): Moment[] {
  type Stop = { time: number; stop: string; ride: Ride; index: number; who: Strand };
  const boards = new Map<string, Stop[]>(), leaves = new Map<string, Stop[]>();
  const add = (m: Map<string, Stop[]>, k: string, s: Stop) => m.set(k, [...(m.get(k) ?? []), s]);
  for (const who of all) who.rides.forEach((ride, index) => {
    if (!ride.aboardBefore) add(boards, `${ride.vehicle}|${ride.from_seq}`, { time: ride.depart_sec, stop: ride.from, ride, index, who });
    if (!ride.aboardAfter) add(leaves, `${ride.vehicle}|${ride.to_seq}`, { time: ride.arrive_sec, stop: ride.to, ride, index, who });
  });
  // On board both before and after this call: neither boarding nor getting off here.
  const staying = (vehicle: string, seq: number) =>
    all.filter(s => s.rides.some(r => r.vehicle === vehicle &&
      (r.from_seq < seq || (r.aboardBefore && r.from_seq === seq)) && (seq < r.to_seq || (r.aboardAfter && r.to_seq === seq)))).map(s => s.id);
  const ids = (list: Stop[]) => list.map(s => s.who.id);
  const out: Moment[] = [];
  const told = new Set<string>(); // boardings already told as part of a change

  for (const [key, off] of leaves) {
    const { ride, time, stop } = off[0];
    const others = staying(ride.vehicle, ride.to_seq);
    // Split those getting off by what they do next, so people changing together read as one step.
    const by = new Map<string, Stop[]>();
    for (const s of off) {
      const next = s.who.rides[s.index + 1];
      add(by, !next ? "" : next.aboardBefore ? "met again later" : `${next.vehicle}|${next.from_seq}`, s);
    }
    const apart = by.size > 1 && !others.length;
    const sides: Moment["sides"] = [];
    for (const [then, group] of by) {
      const next = group[0].who.rides[group[0].index + 1];
      const boarding = boards.get(then) ?? [];
      const whole = next && boarding.length === group.length && !staying(next.vehicle, next.from_seq).length;
      const elsewhere = off.length > group.length || others.length > 0;
      if (next && whole) told.add(then);
      const onward = next && whole ? { line: next.line, mode: next.mode, time: next.depart_sec, stop: next.from } : undefined;
      if (apart) { sides.push({ ids: ids(group), next: onward }); continue; }
      if (next && !whole && !elsewhere && !next.stay_seated) continue; // told where they meet the others
      out.push({
        key: `off|${key}|${then}`, time, stop, movers: ids(group), line: ride.line, mode: ride.mode,
        others: [...others, ...ids(off).filter(i => !ids(group).includes(i))],
        kind: next?.stay_seated ? "stay" : elsewhere ? "split" : next ? "change" : "arrive",
        next: onward,
      });
    }
    if (apart) out.push({ key: `off|${key}`, time, stop, movers: ids(off), others: [], line: ride.line, mode: ride.mode, kind: "part", sides });
  }
  for (const [key, on] of boards) {
    if (told.has(key)) continue;
    const { ride, time, stop } = on[0];
    const others = staying(ride.vehicle, ride.from_seq);
    const origins = new Set(on.map(s => (s.index ? `${s.who.rides[s.index - 1].vehicle}|${s.who.rides[s.index - 1].to_seq}` : "start")));
    out.push({ key: `on|${key}`, time, stop, movers: ids(on), others, line: ride.line, mode: ride.mode,
      kind: others.length || origins.size > 1 ? "join" : "start" });
  }
  const order = { arrive: 0, split: 0, part: 0, stay: 0, change: 0, start: 1, join: 1 };
  return out.sort((a, b) => a.time - b.time || order[a.kind] - order[b.kind] || a.key.localeCompare(b.key));
}

/** Who you meet or leave at this moment; empty when your company doesn't change. */
export function company(m: Moment, you: string): string[] {
  if (m.sides) return m.sides.some(s => s.ids.includes(you)) ? m.sides.filter(s => !s.ids.includes(you)).flatMap(s => s.ids) : [];
  if (m.kind !== "join" && m.kind !== "split") return [];
  return m.movers.includes(you) ? (m.others.length ? m.others : m.movers.filter(i => i !== you)) : m.others.includes(you) ? m.movers : [];
}

/** The groups standing side by side after each shown moment, from the last ride each person began. */
export function groups(all: Strand[], shown: Moment[]): Group[][] {
  return shown.slice(0, -1).map((m, i) => {
    const from = m.time, to = shown[i + 1].time, by = new Map<string, string[]>();
    for (const s of all) {
      const first = s.rides[0], last = s.rides[s.rides.length - 1];
      if (first.depart_sec > from || last.arrive_sec < to || last.arrive_sec <= from) continue;
      const mid = (from + to) / 2;
      const riding = s.rides.find(r => r.depart_sec <= mid && mid <= r.arrive_sec);
      const before = [...s.rides].reverse().find(r => r.arrive_sec <= mid), after = s.rides.find(r => r.depart_sec >= mid);
      const key = riding ? `${riding.vehicle}` : `${before?.vehicle}>${after?.vehicle}`;
      by.set(key, [...(by.get(key) ?? []), s.id]);
    }
    return [...by].map(([key, ids]) => ({ key, ids }));
  });
}

/** Lanes: people who share the most time stand next to each other, starting from you. */
export function laneOrder(all: Strand[], you: string): string[] {
  const rides = (s: Strand) => new Set(s.rides.flatMap(r => r.calls.slice(0, -1).map(c => `${r.vehicle}|${c.seq}`)));
  const sets = Object.fromEntries(all.map(s => [s.id, rides(s)]));
  const shared = (a: string, b: string) => [...sets[a]].filter(k => sets[b].has(k)).length;
  const order = [all.some(s => s.id === you) ? you : all[0].id];
  const left = all.map(s => s.id).filter(i => i !== order[0]);
  while (left.length) {
    const last = order[order.length - 1];
    left.sort((a, b) => shared(last, b) - shared(last, a) || a.localeCompare(b));
    order.push(left.shift()!);
  }
  return order;
}
