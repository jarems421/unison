/** Where this phone is against the next step. Worked out on the phone: nothing here is ever sent. */
import type { Action, Part, Places } from "./api";

/** One reading. `accuracy` is the phone's own radius in metres. */
export type Fix = { lat: number; lon: number; accuracy: number };
const VAGUE = 500; // beyond this a reading cannot tell one stop from the next

export function metres(a: { lat: number; lon: number }, b: { lat: number; lon: number }): number {
  const rad = Math.PI / 180, x = (b.lon - a.lon) * rad * Math.cos(((a.lat + b.lat) / 2) * rad), y = (b.lat - a.lat) * rad;
  return Math.hypot(x, y) * 6371000;
}
const far = (m: number) => (m < 1000 ? `${Math.max(50, Math.round(m / 50) * 50)} m` : `${(m / 1000).toFixed(1)} km`);

/** A hint for the next step, or null when there is nothing honest to say. It never completes a step. */
export function near(step: Action, rides: Part["rides"], places: Places, fix: Fix): string | null {
  const spot = (id?: string) => {
    const p = id ? places[id] : undefined;
    return p?.lat != null && p.lon != null ? { lat: p.lat, lon: p.lon, name: p.name } : null;
  };
  const riding = ["get_off", "companions_join", "stay_aboard", "stay_seated"].includes(step.action);
  const target = spot(["walk_to_stop", "change", "walk"].includes(step.action) ? step.to : riding || step.action === "board" ? step.at : undefined);
  if (!target) return null;
  if (fix.accuracy > VAGUE) return "Your phone can’t place you closely enough here.";
  const left = metres(fix, target);
  if (left <= Math.max(150, fix.accuracy)) return riding ? `You’re close to ${target.name}.` : `You’re at or near ${target.name}.`;
  const away = `${target.name} is about ${far(left)} away in a straight line.`;
  if (!riding) return away;
  const ride = rides.find(r => r.vehicle === step.vehicle && r.calls.some(c => c.stop === step.at))
    ?? rides.find(r => r.calls.some(c => c.stop === step.at));
  if (!ride) return away;
  const end = ride.calls.findIndex(c => c.stop === step.at);
  let best = -1, gap = Infinity;
  ride.calls.slice(0, end + 1).forEach((c, i) => {
    const s = spot(c.stop), d = s ? metres(fix, s) : Infinity;
    if (d < gap) { gap = d; best = i; }
  });
  // Between stops the count would be a guess, so only the distance is given.
  if (best < 0 || best === end || gap > Math.max(300, fix.accuracy)) return away;
  const stops = end - best;
  return `You’re near ${spot(ride.calls[best].stop)!.name}: ${stops} ${stops === 1 ? "stop" : "stops"} to ${target.name}.`;
}
