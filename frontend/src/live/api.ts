/** The trial API (docs/engineering/19-trial-web-app.md). Plans follow the `unison-result/1` contract. */

export type Station = { id: string; name: string; also: string[]; lat: number; lon: number; lines: { mode: string; line: string }[] };
export type Health =
  | { state: "loading" | "failed" }
  | { state: "ready"; service_date: string; generation: string; stale: boolean; practice: boolean; window: [number, number]; max_extra_min: number };
export type Call = { seq: number; stop: string; station: string; arrive_sec: number; depart_sec: number; path?: string }; // path: to the next call, encoded
export type Ride = {
  vehicle: string; line: string; mode: string; from: string; to: string; from_seq: number; to_seq: number;
  depart_sec: number; arrive_sec: number; stay_seated: boolean; calls: Call[];
  with: { who: string[]; from_seq: number; to_seq: number; moving_sec: number }[];
};
export type Action = {
  action: string; vehicle?: string; line?: string; mode?: string; at?: string; from?: string; to?: string; time?: string;
  leave_by?: string; walk_sec?: number; minimum_sec?: number; typical_sec?: number; evidence?: string; provenance?: string; who?: string[];
  leaving?: string[]; joining?: string[]; boarding_with?: string[]; with?: string[]; staying_aboard?: string[]; companions_join_here?: string[];
};
export type Change = { spare_sec: number; at: string; evidence: string };
export type Missed = { at: string; departs: string; next_arrival: string | null; delay_sec: number | null; company_lost: string[]; exact: boolean };
export type Price = {
  pence: number | null; shown_pence: number | null; status: "decision-grade" | "estimate" | "unknown"; basis: string; notes: string[];
  saving_pence?: number | null; saving_withheld_because?: string;
};
export type Part = {
  leave_by_sec: number; arrive_sec: number; extra_minutes: number | null; shared_minutes: number | null; actions: Action[]; rides: Ride[];
  price: Price; companions: string[]; changes: Change[]; fragile_changes: Change[]; if_missed?: Missed[];
};
export type Separate = {
  leave_by_sec: number; arrive_sec: number; actions: Action[]; rides: Ride[]; price: Price; activatable: boolean; requires_agreement_from?: string[];
};
export type Places = Record<string, { name: string; lat: number | null; lon: number | null; mode: string }>;
export type Requirement = { travellers: string[]; mode: string; min_shared_sec: number; recipient: string | null };
export type Option = { travellers: Record<string, Part>; note?: string | null } | { plan_unavailable: string };
/** What TfL says about the lines used. A null age means nobody could check: never "no problems". */
export type LineStatus = {
  notices: { line: string; status: string; reason: string; planned: boolean; closed_on_route: boolean }[];
  planned_checked_sec: number | null; live_checked_sec: number | null; not_checked: string[];
};
/** The service's own words (`unison.service`): a request waits as "pending" while another is planned. */
export type PlanState = "pending" | "running" | "done" | "expired" | "cancelled" | "error" | "unknown";
export type PlanAnswer = {
  state: PlanState; status?: string; generation?: string; places: Places; group_changed: boolean; line_status?: Record<string, LineStatus>;
  organiser?: {
    categories: Record<string, Option>; conflicts: string[]; requirements: Requirement[];
    search: { complete: boolean; limits: string[] }; fallback: { activatable: boolean; travellers: Record<string, Separate> };
  };
};

export type Shape = "home" | "meet" | "mixed";
export type Spot = { id: string; name: string };
export type Promise_ = { kind: "together" | "home"; who: string[]; whose: string | null; minutes: number; broken?: boolean };
export type Invitation = {
  service_date: string; practice: boolean; shape: Shape; place: Spot | null; time: string; organiser: string; planned: boolean; full: boolean;
  people: { id: string; name: string }[];
};
export type Member = {
  id: string; name: string; coming: boolean; added: boolean; in_plan: boolean; answer: "in" | "out" | null;
  progress: "not started" | "travelling" | "arrived";
  from?: Spot | null; to?: Spot | null; time?: string | null; link?: string; // the organiser's view only
};
export type Going = {
  id: string; category: string; generation: string; plan: Part; done: number; answer: "in" | "out" | null; separate_journey: Separate | null;
  requirements: Requirement[]; ends: Record<string, { from: string; to: string }>; names: Record<string, string>; places: Places;
  plans?: Record<string, Part>; line_status: LineStatus | null;
};
export type GroupView = {
  service_date: string; practice: boolean; shape: Shape; place: Spot | null; time: string; invite: string; organiser: string; rev: number;
  you: string; stage: "gathering" | "going"; planned: boolean; searched: boolean; people: Member[]; promises: Promise_[]; trip?: Going;
  mine: { name: string; from: Spot | null; to: Spot | null; time: string | null; coming: boolean };
};
/** One person's own fields; stations are ids, and only the ones the group does not share. */
export type Me = { name: string; time: string | null; from?: string; to?: string };
export type Do =
  | { do: "answer"; answer: "in" | "out"; trip?: string } | { do: "done"; trip: string; steps: number } | { do: "timed"; trip: string; step: number; seconds: number } | ({ do: "edit" } & Me) | { do: "leave" }
  | ({ do: "add" } & Me) | { do: "remove"; person: string } | { do: "settings"; place: string | null; time: string }
  | { do: "promises"; promises: Omit<Promise_, "broken">[] } | { do: "choose"; category: string } | { do: "again" } | { do: "end" };

export class ApiProblem extends Error {
  constructor(public code: string, message: string) { super(message); }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch("/api/" + path, {
      method, cache: "no-store", signal: AbortSignal.timeout(20000),
      ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
    });
  } catch {
    throw new ApiProblem("offline", "Can’t reach Unison. Check your connection.");
  }
  const value = await response.json().catch(() => null);
  if (!response.ok || value === null) {
    // A static host answers /api/ with its own page: the planner is simply not there.
    throw new ApiProblem(value?.error?.code ?? "offline", value?.error?.message ?? "Can’t reach Unison.");
  }
  return value as T;
}

const id = encodeURIComponent;
export const api = {
  health: () => call<Health>("GET", "health"),
  stations: () => call<Station[]>("GET", "stations"),
  start: (body: { shape: Shape; place: string | null; time: string; you: Me }) => call<{ token: string }>("POST", "groups", body),
  invitation: (code: string) => call<Invitation>("GET", "invites/" + id(code)),
  join: (code: string, me: Me) => call<{ token: string }>("POST", "invites/" + id(code), me),
  trip: (token: string) => call<GroupView>("GET", "trips/" + id(token)),
  change: (token: string, change: Do) => call<GroupView>("POST", "trips/" + id(token), change),
  plan: (token: string) => call<{ rev: number }>("POST", `trips/${id(token)}/plan`, {}),
  poll: (token: string) => call<PlanAnswer>("GET", `trips/${id(token)}/plan`),
  cancel: (token: string) => call<unknown>("DELETE", `trips/${id(token)}/plan`),
};
