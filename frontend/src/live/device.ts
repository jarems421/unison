/** What this phone remembers, instead of an account: you, friends you typed in yourself, your trips, and the last
 * view of each for when there is no signal. None of it is sent anywhere until you use it in a trip. */
import type { GroupView } from "./api";

export type KnownTrip = { token: string; title: string; date: string; invite?: string; seen?: number };
export type Tap = { trip: string; steps: number };
export type Kept = { view: GroupView; at: number; tapped: Tap | null };
const TRIPS = "unison-trips", NAME = "unison-name", VIEW = "unison-view-";

const read = (key: string): unknown => { try { return JSON.parse(localStorage.getItem(key) ?? "null"); } catch { return null; } };
const write = (key: string, value: unknown) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* Not kept on this device */ } };

export function knownTrips(): KnownTrip[] {
  const list = read(TRIPS);
  return Array.isArray(list) ? list.filter(t => typeof t?.token === "string" && typeof t.title === "string" && typeof t.date === "string") : [];
}
export const remember = (trip: KnownTrip) => write(TRIPS, [{ ...trip, seen: Date.now() }, ...knownTrips().filter(t => t.token !== trip.token)].slice(0, 20));
export function forget(token: string) {
  write(TRIPS, knownTrips().filter(t => t.token !== token));
  try { localStorage.removeItem(VIEW + token); } catch { /* Nothing kept */ }
}
export const joined = (invite: string) => knownTrips().find(t => t.invite === invite)?.token;

export const myName = () => { const n = read(NAME); return typeof n === "string" ? n : ""; };
const STOP = "unison-stop", FRIENDS = "unison-friends";
/** The station you get off at going home, or set off from when meeting up. */
export const myStop = () => { const s = read(STOP); return typeof s === "string" ? s : ""; };
let forgotten = false; // someone who has just asked to be forgotten is not saved again by the next button
export function keepMe(name: string, stop?: string) { if (forgotten) return; write(NAME, name); if (stop) write(STOP, stop); }

/** Only people this person added by hand. A friend who joined by link was told their details go when the trip does. */
export type Friend = { name: string; stop: string };
export function myFriends(): Friend[] {
  const list = read(FRIENDS);
  return Array.isArray(list) ? list.filter(f => typeof f?.name === "string" && typeof f.stop === "string") : [];
}
export const keepFriend = (f: Friend) => write(FRIENDS, [f, ...myFriends().filter(x => x.name.toLowerCase() !== f.name.toLowerCase())].slice(0, 11));
const drop = (...keys: string[]) => { try { keys.forEach(k => localStorage.removeItem(k)); } catch { /* Nothing kept */ } };
export const forgetFriends = () => drop(FRIENDS);
/** Everything about you and your friends. Trips stay: each has its own way out. */
export function forgetMe() { forgotten = true; drop(NAME, STOP, FRIENDS); }

export function kept(token: string): Kept | null {
  const k = read(VIEW + token) as Kept | null;
  return Array.isArray(k?.view?.people) && typeof k.at === "number" ? k : null;
}
export const keep = (token: string, k: Kept) => write(VIEW + token, k);
/** Trips whose day has gone are deleted here too, not only on the server. */
export function tidy(today: string) {
  for (const t of knownTrips()) if (t.date < today && (t.seen ?? 0) < Date.now() - 36 * 3600e3) forget(t.token);
}
