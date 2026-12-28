/** The trial API (docs/engineering/19-trial-web-app.md). Fields follow the `unison-result/1` contract. */

export type Station = { id: string; name: string; also: string[]; lat: number; lon: number; lines: { mode: string; line: string }[] };
export type Health =
  | { state: "loading" | "failed" }
  | { state: "ready"; service_date: string; generation: string; stale: boolean; practice: boolean; window: [number, number]; max_extra_min: number };
export type Call = { seq: number; stop: string; arrive_sec: number; depart_sec: number };
export type Ride = {
  vehicle: string; line: string; mode: string; from: string; to: string; from_seq: number; to_seq: number;
  depart_sec: number; arrive_sec: number; stay_seated: boolean; calls: Call[];
  with: { who: string[]; from_seq: number; to_seq: number; moving_sec: number }[];
};
export type Action = {
  action: string; vehicle?: string; line?: string; mode?: string; at?: string; from?: string; to?: string; time?: string;
  leave_by?: string; walk_sec?: number; minimum_sec?: number; typical_sec?: number; evidence?: string; who?: string[];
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
/** The service's own words (`unison.service`): a request waits as "pending" while another is planned. */
export type PlanState = "pending" | "running" | "done" | "expired" | "cancelled" | "error" | "unknown";
export type PlanAnswer = {
  request_id: string; state: PlanState; status?: string; generation?: string; places: Places;
  organiser?: {
    categories: Record<string, Option>; conflicts: string[]; requirements: Requirement[];
    search: { complete: boolean; limits: string[] }; fallback: { activatable: boolean; travellers: Record<string, Separate> };
  };
};
export type Ends = { from: string; to: string };
export type TripAnswer = {
  service_date: string; generation: string; category: string; practice: boolean; requirements: Requirement[];
  you: string; organiser: string; answer: "in" | "out" | null; done: number; plan: Part; separate_journey: Separate | null;
  people: { id: string; name: string; answer: "in" | "out" | null; progress: "not started" | "travelling" | "arrived" }[];
  ends: Record<string, Ends>; places: Places; links?: Record<string, string>; plans?: Record<string, Part>;
};
export type PlanRequest = {
  service_date: string;
  travellers: { id: string; from: string; to: string; ready_at: string }[];
  requirements: { travellers: string[]; mode: string; min_shared_sec: number; recipient?: string }[];
};

export class ApiProblem extends Error {
  constructor(public code: string, message: string) { super(message); }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch("/api/" + path, {
      method, cache: "no-store",
      ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
    });
  } catch {
    throw new ApiProblem("offline", "Can’t reach the planner. Check your connection.");
  }
  const value = await response.json().catch(() => null);
  if (!response.ok || value === null) {
    // A static host answers /api/ with its own page: the planner is simply not there.
    throw new ApiProblem(value?.error?.code ?? "offline", value?.error?.message ?? "Can’t reach the planner.");
  }
  return value as T;
}

const id = encodeURIComponent;
export const api = {
  health: () => call<Health>("GET", "health"),
  stations: () => call<Station[]>("GET", "stations"),
  plan: (request: PlanRequest) => call<{ request_id: string }>("POST", "plans", request),
  poll: (request: string) => call<PlanAnswer>("GET", "plans/" + id(request)),
  cancel: (request: string) => call<unknown>("DELETE", "plans/" + id(request)),
  share: (request: string, body: { category: string; you: string; names: Record<string, string> }) =>
    call<{ token: string }>("POST", `plans/${id(request)}/trip`, body),
  trip: (token: string) => call<TripAnswer>("GET", "trips/" + id(token)),
  update: (token: string, change: { answer: "in" | "out" } | { done: number }) =>
    call<TripAnswer>("POST", "trips/" + id(token), change),
};
