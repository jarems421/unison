import type { Action, Places, Price } from "./api";

/** Everyone keeps one colour everywhere: strand, face and map. Twelve, because a group has at most twelve. */
export const COLOURS = ["#f0673f", "#7560d8", "#1e9482", "#c98a0c", "#d2558c", "#3b7dd4", "#5a9440", "#a5673c", "#4d51b3", "#c4434d", "#1a90ab", "#7d7189"];
export const IDS = "ABCDEFGHIJKL".split("");
export const colourOf = (id: string) => COLOURS[Math.max(0, IDS.indexOf(id)) % COLOURS.length];

const LINE_COLOURS: Record<string, string> = {
  Bakerloo: "#b26300", Central: "#dc241f", Circle: "#e0b400", District: "#007d32", "Hammersmith & City": "#e58ba6",
  Jubilee: "#868f98", Metropolitan: "#9b0058", Northern: "#3b3b42", Piccadilly: "#0019a8", Victoria: "#0098d8",
  "Waterloo & City": "#6bbfa3", "Elizabeth line": "#6950a1", DLR: "#00a39c", Tram: "#5fb526",
  Lioness: "#e39c00", Mildmay: "#437ec1", Windrush: "#dc4a2f", Weaver: "#9b4a78", Suffragette: "#3f9a5b", Liberty: "#6f777b",
};
export const lineColour = (line: string, mode: string) => LINE_COLOURS[line] ?? (mode === "bus" ? "#d12026" : "#3a4a78");
export const lineName = (line: string, mode: string) =>
  mode === "bus" ? "bus " + line
    : mode === "national-rail" ? line + " train"
      : ["DLR", "Tram"].includes(line) || line.endsWith("line") ? line : line + " line";

/** Service-day seconds as a wall clock. */
export const clock = (sec: number) => {
  const m = Math.floor(sec / 60);
  return `${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
};
export const minutes = (sec: number) => {
  const m = Math.round(sec / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
};
export const spare = (sec: number) => (sec < 60 ? `${sec} seconds` : sec < 120 ? "1 minute" : `${Math.floor(sec / 60)} minutes`);
export const ago = (sec: number) => (sec < 60 ? "just now" : `${Math.floor(sec / 60)} min ago`);
export const day = (iso: string) =>
  new Date(iso + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
/** Today in London. */
export const londonToday = () => new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/London" }).format();
/** When something was last heard, on London's clock. */
export const wall = (ms: number) => new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/London", hour: "2-digit", minute: "2-digit" }).format(ms);
/** Seconds into the service day, by London's clock, whatever the phone's own time zone is. */
export function londonNow(serviceDate: string): number {
  const parts = Object.fromEntries(new Intl.DateTimeFormat("en-GB", {
    timeZone: "Europe/London", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
  }).formatToParts(new Date()).map(p => [p.type, p.value]));
  const today = Date.parse(`${parts.year}-${parts.month}-${parts.day}T00:00:00Z`);
  return (today - Date.parse(serviceDate + "T00:00:00Z")) / 1000 + Number(parts.hour) * 3600 + Number(parts.minute) * 60 + Number(parts.second);
}

export const pounds = (pence: number) => `£${(pence / 100).toFixed(2)}`;
/** An unknown price stays unknown, and an estimate says so. */
export const fare = (p: Price) => (p.pence !== null ? pounds(p.pence) : p.shown_pence !== null ? `about ${pounds(p.shown_pence)}` : "Fare unknown");
export const saving = (p: Price) =>
  p.saving_pence == null || p.saving_pence === 0 ? null
    : p.saving_pence > 0 ? `saves ${pounds(p.saving_pence)}` : `${pounds(-p.saving_pence)} more than alone`;

export type Names = { you: string; of: Record<string, string> };
/** "You", "You and Sam", "Ana, Ben and Sam": you always come first. */
export function people(ids: string[], names: Names, start = true): string {
  const sorted = [...ids].sort((a, b) => Number(b === names.you) - Number(a === names.you) || a.localeCompare(b));
  const list = sorted.map((i, n) => (i === names.you ? (start && n === 0 ? "You" : "you") : names.of[i] ?? i));
  return list.length < 2 ? list[0] ?? "" : list.slice(0, -1).join(", ") + " and " + list[list.length - 1];
}
/** The same, short enough for a heading when the group is big. */
export function crowd(ids: string[], names: Names, start = true, everyone = 0): string {
  if (start && everyone > 2 && ids.length === everyone && ids.includes(names.you)) return "You all";
  if (ids.length < 5) return people(ids, names, start);
  const first = [...ids].sort((a, b) => Number(b === names.you) - Number(a === names.you) || a.localeCompare(b)).slice(0, 2);
  return people(first, names, start).replace(" and ", ", ") + ` and ${ids.length - 2} others`;
}
/** "get off" for you or several people, "gets off" for one friend. */
export const verb = (ids: string[], names: Names, many: string, one: string) => (ids.length === 1 && ids[0] !== names.you ? one : many);

/** One instruction in plain words, and the words on its button. Null: nothing for the person to do. */
export function instruction(a: Action, places: Places, names: Names, destination: string): { title: string; detail: string; done: string } {
  const place = (id?: string) => (id && places[id]?.name) || "the stop";
  const line = lineName(a.line ?? "", a.mode ?? "");
  const who = (ids?: string[]) => people(ids ?? [], names, false);
  const walk = (sec = 0) => (sec < 60 ? "under a minute" : minutes(sec));
  switch (a.action) {
    case "walk_to_stop": return { title: `Walk to ${place(a.to)}`, detail: `Leave by ${a.leave_by} · ${walk(a.walk_sec)}`, done: "I’m there" };
    case "board": return {
      title: `Get on the ${line}`,
      detail: [`${a.time} from ${place(a.at)}`, a.boarding_with && `with ${who(a.boarding_with)}`, a.joining && `${who(a.joining)} will be on board`].filter(Boolean).join(" · "),
      done: "I’m on",
    };
    case "already_aboard": return { title: `You’re on the ${line}`, detail: "Stay on", done: "OK" };
    case "stay_seated": return { title: "Stay on board", detail: `${a.time} at ${place(a.at)} · it carries on as the ${line}`, done: "Still on" };
    case "companions_join": return { title: `${people(a.who ?? [], names)} ${verb(a.who ?? [], names, "join", "joins")} you`, detail: `${a.time} at ${place(a.at)} · stay on`, done: "We’ve met" };
    case "stay_aboard": return { title: `Say bye to ${who(a.leaving)}`, detail: `${a.time} at ${place(a.at)} · you stay on`, done: "Still on" };
    case "get_off": return {
      title: `Get off at ${place(a.at)}`,
      detail: [a.time, a.with && `with ${who(a.with)}`, a.staying_aboard && `${who(a.staying_aboard)} ${verb(a.staying_aboard, names, "stay", "stays")} on`].filter(Boolean).join(" · "),
      done: "I’m off",
    };
    case "change": case "walk": return {
      title: place(a.from) === place(a.to) ? `Change at ${place(a.to)}` : `Walk to ${place(a.to)}`,
      detail: `Allow ${walk(a.minimum_sec)}`, done: "I’m there",
    };
    case "walk_to_destination": return a.walk_sec
      ? { title: `Walk to ${destination}`, detail: walk(a.walk_sec), done: "Nearly there" }
      : { title: `Leave ${destination} station`, detail: "You’re at your stop", done: "I’m out" };
    case "arrive": return { title: `Reach ${destination}`, detail: `about ${a.time}`, done: "I’ve arrived" };
    default: return { title: a.action.replaceAll("_", " "), detail: a.time ?? "", done: "Done" };
  }
}
