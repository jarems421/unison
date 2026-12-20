export type ModeId =
  | "central"
  | "jubilee"
  | "elizabeth"
  | "victoria"
  | "northern"
  | "windrush"
  | "southeastern"
  | "bus"
  | "walk";

export interface LineMeta {
  id: ModeId;
  name: string;
  short: string;
  color: string;
  textColor: string;
}

export const LINE_META: Record<ModeId, LineMeta> = {
  central: { id: "central", name: "Central", short: "CEN", color: "#E32017", textColor: "#FFFFFF" },
  jubilee: { id: "jubilee", name: "Jubilee", short: "JUB", color: "#868F98", textColor: "#FFFFFF" },
  elizabeth: { id: "elizabeth", name: "Elizabeth", short: "ELZ", color: "#6950A1", textColor: "#FFFFFF" },
  victoria: { id: "victoria", name: "Victoria", short: "VIC", color: "#0098D4", textColor: "#FFFFFF" },
  northern: { id: "northern", name: "Northern", short: "NOR", color: "#1C1E22", textColor: "#FFFFFF" },
  windrush: { id: "windrush", name: "Windrush", short: "WND", color: "#E86A10", textColor: "#FFFFFF" },
  southeastern: { id: "southeastern", name: "Southeastern", short: "SE", color: "#1B3B6F", textColor: "#FFFFFF" },
  bus: { id: "bus", name: "Bus 148", short: "148", color: "#D12026", textColor: "#FFFFFF" },
  walk: { id: "walk", name: "Walk", short: "WLK", color: "#64748B", textColor: "#FFFFFF" },
};

export interface Traveller {
  id: string;
  name: string;
  initials: string;
  color: string;
  origin: string;
  destination: string;
  lockedWith?: string[];
}

export interface JourneyStep {
  id: string;
  kind: "ride" | "transfer" | "walk";
  mode: ModeId;
  lineLabel: string;
  from: string;
  to: string;
  depart: string;
  arrive: string;
  durationMin: number;
  withTravellers: string[];
  marginNote?: string;
  fragile?: boolean;
}

export interface PersonOutcome {
  travellerId: string;
  leaveAt: string;
  arriveAt: string;
  soloArriveAt: string;
  extraMin: number; // >0 means slower than going alone, 0 means same speed
  fareText: string; // e.g. "£4.10" or "~£4.10"
  savingAmountText?: string; // only present if this person actually saves money, e.g. "Saves £2.35"
  savingNote: string; // plain summary e.g. "Same price as going alone" or "Rail fare may vary"
  sharedMin: number;
  aloneMin: number;
  changes: number;
  tightestNote?: string;
  fragile: boolean;
  steps: JourneyStep[];
}

export interface CoordinationNode {
  id: string;
  time: string;
  stop: string;
  kind: "start" | "join" | "split" | "handover" | "arrive";
  headline: string;
  detail: string;
  travellers: string[];
  x: number;
  y: number;
}

export type CategoryKey = "Balanced" | "Fastest" | "Cheapest" | "Max Together";

export type UnifiedBlock =
  | {
      kind: "together";
      id: string;
      travellers: string[];
      timeRange: string;
      durationText: string;
      fromStop: string;
      toStop: string;
      modes: ModeId[];
      note?: string;
    }
  | {
      kind: "event";
      id: string;
      eventType: "split" | "join";
      time: string;
      stop: string;
    }
  | {
      kind: "branches";
      id: string;
      title: string;
      items: {
        travellerId: string;
        modes: ModeId[];
        routeText: string;
        timeText: string;
        statusText: string;
        savingText?: string;
        warning?: string;
      }[];
    };

export interface CollectiveOption {
  id: string;
  category: CategoryKey;
  headline: string;
  plainSummary: string;
  whyRecommended: string;
  togetherMin: number;
  maxExtraMin: number;
  totalFareText: string;
  overallMoneySavedText?: string; // e.g. "Saves £4.70 vs going alone" — omitted if no money saved
  overallTimeNote: string; // e.g. "No extra time for Sam · +2 min for Alex"
  fareCaveat?: string;
  fragileWarning?: string;
  unifiedFlow?: UnifiedBlock[];
  nodes: CoordinationNode[];
  mapSegments: {
    id: string;
    from: [number, number];
    to: [number, number];
    mode: ModeId;
    shared: boolean;
    travellers: string[];
  }[];
  people: PersonOutcome[];
  alternativeSummary?: string;
}

export interface DisruptionPrompt {
  id: string;
  detectedAt: string;
  title: string;
  whatHappened: string;
  affectedIds: string[];
  unaffectedIds: string[];
  choices: {
    id: string;
    label: string;
    summary: string;
    impactBadges: { travellerId: string; text: string; tone: "neutral" | "warn" | "ok" }[];
    recommended?: boolean;
  }[];
}

export interface ScenarioData {
  id: string;
  shortTitle: string;
  subtitle: string;
  patternLabel: string;
  queryTime: string;
  travellers: Traveller[];
  options: Record<CategoryKey, CollectiveOption>;
  disruption?: DisruptionPrompt;
}

export const SCENARIOS: ScenarioData[] = [
  {
    id: "s1-split",
    shortTitle: "2 leaving together",
    subtitle: "White City to Peckham Rye & Deptford",
    patternLabel: "Same start · Different homes",
    queryTime: "19:30",
    travellers: [
      { id: "A", name: "Alex", initials: "AL", color: "#1A56DB", origin: "White City", destination: "Peckham Rye" },
      { id: "B", name: "Sam", initials: "SM", color: "#0F766E", origin: "White City", destination: "Deptford" },
    ],
    options: {
      Balanced: {
        id: "s1-balanced",
        category: "Balanced",
        headline: "Ride together to London Bridge",
        plainSummary: "Take the Central and Jubilee lines together for 21 mins, then split at London Bridge.",
        whyRecommended: "Best balance: Sam gets home at the usual time, and Alex only takes 2 mins longer to stay together past Bond Street.",
        togetherMin: 21,
        maxExtraMin: 2,
        totalFareText: "~£8.20 total",
        overallTimeNote: "Sam on time · Alex +2 min",
        fareCaveat: "No money saved (about the same cost as going alone). Alex's rail price is an estimate.",
        fragileWarning: "Quick 3 min change for Alex at Canada Water.",
        alternativeSummary: "Take a 5 min easier change at Canada Water (Alex arrives 5 min later).",
        unifiedFlow: [
          {
            kind: "together",
            id: "u1-bal-t",
            travellers: ["A", "B"],
            timeRange: "19:32 – 19:58",
            durationText: "21 min riding together",
            fromStop: "White City",
            toStop: "London Bridge",
            modes: ["central", "jubilee"],
          },
          { kind: "event", id: "u1-bal-e", eventType: "split", time: "19:58", stop: "London Bridge" },
          {
            kind: "branches",
            id: "u1-bal-b",
            title: "Onward separately",
            items: [
              { travellerId: "B", modes: ["southeastern"], routeText: "London Bridge → Deptford", timeText: "20:12", statusText: "On time" },
              { travellerId: "A", modes: ["jubilee", "windrush"], routeText: "Stay 1 stop → Peckham Rye", timeText: "20:17", statusText: "+2 min", warning: "Quick 3m change at Canada Water" },
            ],
          },
        ],
        nodes: [
          {
            id: "n1",
            time: "19:32",
            stop: "White City",
            kind: "start",
            headline: "Start together on Central line",
            detail: "Eastbound platform 1",
            travellers: ["A", "B"],
            x: 16,
            y: 34,
          },
          {
            id: "n2",
            time: "19:44",
            stop: "Bond Street",
            kind: "join",
            headline: "Switch together to Jubilee",
            detail: "Board 19:49 eastbound",
            travellers: ["A", "B"],
            x: 40,
            y: 38,
          },
          {
            id: "n3",
            time: "19:58",
            stop: "London Bridge",
            kind: "split",
            headline: "Split at London Bridge",
            detail: "Sam gets off for Deptford · Alex stays on 1 stop",
            travellers: ["A", "B"],
            x: 62,
            y: 54,
          },
          {
            id: "n4",
            time: "20:02",
            stop: "Canada Water",
            kind: "handover",
            headline: "Alex switches to Windrush",
            detail: "Quick 3 min walk to Overground",
            travellers: ["A"],
            x: 78,
            y: 62,
          },
          {
            id: "n5",
            time: "20:12",
            stop: "Deptford / Peckham",
            kind: "arrive",
            headline: "Sam arrives 20:12 · Alex 20:17",
            detail: "21 mins together",
            travellers: ["A", "B"],
            x: 84,
            y: 84,
          },
        ],
        mapSegments: [
          { id: "m1", from: [16, 34], to: [40, 38], mode: "central", shared: true, travellers: ["A", "B"] },
          { id: "m2", from: [40, 38], to: [62, 54], mode: "jubilee", shared: true, travellers: ["A", "B"] },
          { id: "m3", from: [62, 54], to: [88, 78], mode: "southeastern", shared: false, travellers: ["B"] },
          { id: "m4", from: [62, 54], to: [78, 62], mode: "jubilee", shared: false, travellers: ["A"] },
          { id: "m5", from: [78, 62], to: [68, 86], mode: "windrush", shared: false, travellers: ["A"] },
        ],
        people: [
          {
            travellerId: "A",
            leaveAt: "19:32",
            arriveAt: "20:17",
            soloArriveAt: "20:15",
            extraMin: 2,
            fareText: "~£4.10",
            savingNote: "Rail fare is estimated",
            sharedMin: 21,
            aloneMin: 15,
            changes: 2,
            tightestNote: "Quick 3 min change at Canada Water",
            fragile: true,
            steps: [
              { id: "a1", kind: "ride", mode: "central", lineLabel: "Central", from: "White City", to: "Bond Street", depart: "19:32", arrive: "19:44", durationMin: 12, withTravellers: ["A", "B"] },
              { id: "a2", kind: "transfer", mode: "walk", lineLabel: "Walk", from: "Bond Street", to: "Bond Street", depart: "19:44", arrive: "19:49", durationMin: 5, withTravellers: ["A", "B"], marginNote: "Walk to Jubilee platform (5 min)" },
              { id: "a3", kind: "ride", mode: "jubilee", lineLabel: "Jubilee", from: "Bond Street", to: "Canada Water", depart: "19:49", arrive: "20:02", durationMin: 13, withTravellers: ["A", "B"] },
              { id: "a4", kind: "transfer", mode: "walk", lineLabel: "Walk", from: "Canada Water", to: "Canada Water", depart: "20:02", arrive: "20:05", durationMin: 3, withTravellers: ["A"], fragile: true, marginNote: "Quick 3 min change to Overground" },
              { id: "a5", kind: "ride", mode: "windrush", lineLabel: "Windrush", from: "Canada Water", to: "Peckham Rye", depart: "20:05", arrive: "20:17", durationMin: 12, withTravellers: ["A"] },
            ],
          },
          {
            travellerId: "B",
            leaveAt: "19:32",
            arriveAt: "20:12",
            soloArriveAt: "20:12",
            extraMin: 0,
            fareText: "~£4.10",
            savingNote: "Same price as going alone",
            sharedMin: 21,
            aloneMin: 6,
            changes: 2,
            tightestNote: "Comfortable 8 min change at London Bridge",
            fragile: false,
            steps: [
              { id: "b1", kind: "ride", mode: "central", lineLabel: "Central", from: "White City", to: "Bond Street", depart: "19:32", arrive: "19:44", durationMin: 12, withTravellers: ["A", "B"] },
              { id: "b2", kind: "transfer", mode: "walk", lineLabel: "Walk", from: "Bond Street", to: "Bond Street", depart: "19:44", arrive: "19:49", durationMin: 5, withTravellers: ["A", "B"], marginNote: "Walk to Jubilee platform (5 min)" },
              { id: "b3", kind: "ride", mode: "jubilee", lineLabel: "Jubilee", from: "Bond Street", to: "London Bridge", depart: "19:49", arrive: "19:58", durationMin: 9, withTravellers: ["A", "B"] },
              { id: "b4", kind: "transfer", mode: "walk", lineLabel: "Walk", from: "London Bridge", to: "London Bridge", depart: "19:58", arrive: "20:06", durationMin: 8, withTravellers: ["B"], marginNote: "8 min walk to National Rail" },
              { id: "b5", kind: "ride", mode: "southeastern", lineLabel: "Southeastern", from: "London Bridge", to: "Deptford", depart: "20:06", arrive: "20:12", durationMin: 6, withTravellers: ["B"] },
            ],
          },
        ],
      },
      Fastest: {
        id: "s1-fastest",
        category: "Fastest",
        headline: "Fastest arrival for both",
        plainSummary: "Ride Central together to Bond Street, then take separate trains south.",
        whyRecommended: "Both get home as fast as going alone, with 12 mins together at the start.",
        togetherMin: 12,
        maxExtraMin: 0,
        totalFareText: "~£8.20 total",
        overallTimeNote: "No extra time for either",
        fareCaveat: "No money saved (same cost as going alone).",
        unifiedFlow: [
          {
            kind: "together",
            id: "u1-fst-t",
            travellers: ["A", "B"],
            timeRange: "19:32 – 19:44",
            durationText: "12 min riding together",
            fromStop: "White City",
            toStop: "Bond Street",
            modes: ["central"],
          },
          { kind: "event", id: "u1-fst-e", eventType: "split", time: "19:44", stop: "Bond Street" },
          {
            kind: "branches",
            id: "u1-fst-b",
            title: "Onward separately",
            items: [
              { travellerId: "B", modes: ["jubilee", "southeastern"], routeText: "Bond St → Deptford", timeText: "20:12", statusText: "On time" },
              { travellerId: "A", modes: ["jubilee", "windrush"], routeText: "Bond St → Peckham Rye", timeText: "20:15", statusText: "On time" },
            ],
          },
        ],
        nodes: [
          { id: "f1", time: "19:32", stop: "White City", kind: "start", headline: "Start together on Central line", detail: "Eastbound platform 1", travellers: ["A", "B"], x: 16, y: 34 },
          { id: "f2", time: "19:44", stop: "Bond Street", kind: "split", headline: "Split at Bond Street", detail: "Alex catches earlier Jubilee · Sam takes the next", travellers: ["A", "B"], x: 40, y: 38 },
          { id: "f3", time: "20:12", stop: "Destinations", kind: "arrive", headline: "Sam 20:12 · Alex 20:15", detail: "12 mins together", travellers: ["A", "B"], x: 84, y: 84 },
        ],
        mapSegments: [
          { id: "mf1", from: [16, 34], to: [40, 38], mode: "central", shared: true, travellers: ["A", "B"] },
          { id: "mf2", from: [40, 38], to: [78, 62], mode: "jubilee", shared: false, travellers: ["A"] },
          { id: "mf3", from: [40, 38], to: [62, 54], mode: "jubilee", shared: false, travellers: ["B"] },
          { id: "mf4", from: [62, 54], to: [88, 78], mode: "southeastern", shared: false, travellers: ["B"] },
          { id: "mf5", from: [78, 62], to: [68, 86], mode: "windrush", shared: false, travellers: ["A"] },
        ],
        people: [
          {
            travellerId: "A",
            leaveAt: "19:32",
            arriveAt: "20:15",
            soloArriveAt: "20:15",
            extraMin: 0,
            fareText: "~£4.10",
            savingNote: "Same price as going alone",
            sharedMin: 12,
            aloneMin: 24,
            changes: 2,
            tightestNote: "4 min change at Canada Water",
            fragile: false,
            steps: [
              { id: "fa1", kind: "ride", mode: "central", lineLabel: "Central", from: "White City", to: "Bond Street", depart: "19:32", arrive: "19:44", durationMin: 12, withTravellers: ["A", "B"] },
              { id: "fa2", kind: "ride", mode: "jubilee", lineLabel: "Jubilee", from: "Bond Street", to: "Canada Water", depart: "19:46", arrive: "19:59", durationMin: 13, withTravellers: ["A"] },
              { id: "fa3", kind: "ride", mode: "windrush", lineLabel: "Windrush", from: "Canada Water", to: "Peckham Rye", depart: "20:03", arrive: "20:15", durationMin: 12, withTravellers: ["A"] },
            ],
          },
          {
            travellerId: "B",
            leaveAt: "19:32",
            arriveAt: "20:12",
            soloArriveAt: "20:12",
            extraMin: 0,
            fareText: "~£4.10",
            savingNote: "Same price as going alone",
            sharedMin: 12,
            aloneMin: 15,
            changes: 2,
            tightestNote: "8 min change at London Bridge",
            fragile: false,
            steps: [
              { id: "fb1", kind: "ride", mode: "central", lineLabel: "Central", from: "White City", to: "Bond Street", depart: "19:32", arrive: "19:44", durationMin: 12, withTravellers: ["A", "B"] },
              { id: "fb2", kind: "ride", mode: "jubilee", lineLabel: "Jubilee", from: "Bond Street", to: "London Bridge", depart: "19:49", arrive: "19:58", durationMin: 9, withTravellers: ["B"] },
              { id: "fb3", kind: "ride", mode: "southeastern", lineLabel: "Southeastern", from: "London Bridge", to: "Deptford", depart: "20:06", arrive: "20:12", durationMin: 6, withTravellers: ["B"] },
            ],
          },
        ],
      },
      Cheapest: {
        id: "s1-cheapest",
        category: "Cheapest",
        headline: "Bus route via Elephant & Castle",
        plainSummary: "Ride Bus 148 together across central London, then switch to local buses.",
        whyRecommended: "Uses London's £1.75 Hopper bus fare instead of Tube & rail — saves £4.70 total across the group, adding 18–19 mins.",
        togetherMin: 34,
        maxExtraMin: 19,
        totalFareText: "£3.50 total",
        overallMoneySavedText: "Saves £4.70 total",
        overallTimeNote: "+18 min Sam · +19 min Alex",
        unifiedFlow: [
          {
            kind: "together",
            id: "u1-chp-t",
            travellers: ["A", "B"],
            timeRange: "19:34 – 20:08",
            durationText: "34 min riding together",
            fromStop: "White City",
            toStop: "Elephant & Castle",
            modes: ["bus"],
          },
          { kind: "event", id: "u1-chp-e", eventType: "split", time: "20:08", stop: "Elephant & Castle" },
          {
            kind: "branches",
            id: "u1-chp-b",
            title: "Local buses onward",
            items: [
              { travellerId: "B", modes: ["bus"], routeText: "Bus 453 → Deptford", timeText: "20:30", statusText: "+18 min", savingText: "Saves £2.35" },
              { travellerId: "A", modes: ["bus"], routeText: "Bus 63 → Peckham Rye", timeText: "20:34", statusText: "+19 min", savingText: "Saves £2.35" },
            ],
          },
        ],
        nodes: [
          { id: "c1", time: "19:34", stop: "White City", kind: "start", headline: "Both board Bus 148", detail: "Stop C · £1.75 Hopper fare", travellers: ["A", "B"], x: 16, y: 34 },
          { id: "c2", time: "20:08", stop: "Elephant & Castle", kind: "split", headline: "Split at Elephant & Castle", detail: "Alex takes Bus 63 · Sam takes Bus 453", travellers: ["A", "B"], x: 56, y: 66 },
          { id: "c3", time: "20:34", stop: "Destinations", kind: "arrive", headline: "Sam 20:30 · Alex 20:34", detail: "34 mins together", travellers: ["A", "B"], x: 84, y: 84 },
        ],
        mapSegments: [
          { id: "mc1", from: [16, 34], to: [56, 66], mode: "bus", shared: true, travellers: ["A", "B"] },
          { id: "mc2", from: [56, 66], to: [68, 86], mode: "bus", shared: false, travellers: ["A"] },
          { id: "mc3", from: [56, 66], to: [88, 78], mode: "bus", shared: false, travellers: ["B"] },
        ],
        people: [
          {
            travellerId: "A",
            leaveAt: "19:34",
            arriveAt: "20:34",
            soloArriveAt: "20:15",
            extraMin: 19,
            fareText: "£1.75",
            savingAmountText: "Saves £2.35",
            savingNote: "£1.75 Hopper vs ~£4.10 rail",
            sharedMin: 34,
            aloneMin: 20,
            changes: 1,
            tightestNote: "6 min change at Elephant",
            fragile: false,
            steps: [
              { id: "ca1", kind: "ride", mode: "bus", lineLabel: "Bus 148", from: "White City", to: "Elephant & Castle", depart: "19:34", arrive: "20:08", durationMin: 34, withTravellers: ["A", "B"] },
              { id: "ca2", kind: "ride", mode: "bus", lineLabel: "Bus 63", from: "Elephant & Castle", to: "Peckham Rye", depart: "20:14", arrive: "20:34", durationMin: 20, withTravellers: ["A"] },
            ],
          },
          {
            travellerId: "B",
            leaveAt: "19:34",
            arriveAt: "20:30",
            soloArriveAt: "20:12",
            extraMin: 18,
            fareText: "£1.75",
            savingAmountText: "Saves £2.35",
            savingNote: "£1.75 Hopper vs ~£4.10 rail",
            sharedMin: 34,
            aloneMin: 17,
            changes: 1,
            tightestNote: "5 min change at Elephant",
            fragile: false,
            steps: [
              { id: "cb1", kind: "ride", mode: "bus", lineLabel: "Bus 148", from: "White City", to: "Elephant & Castle", depart: "19:34", arrive: "20:08", durationMin: 34, withTravellers: ["A", "B"] },
              { id: "cb2", kind: "ride", mode: "bus", lineLabel: "Bus 453", from: "Elephant & Castle", to: "Deptford", depart: "20:13", arrive: "20:30", durationMin: 17, withTravellers: ["B"] },
            ],
          },
        ],
      },
      "Max Together": {
        id: "s1-max",
        category: "Max Together",
        headline: "Stay together to Canada Water",
        plainSummary: "Sam stays on past London Bridge to Canada Water so you share 26 mins.",
        whyRecommended: "Gives you 5 extra mins together, while saving Sam £0.40 by avoiding Southeastern rail — adds 10 mins for Sam.",
        togetherMin: 26,
        maxExtraMin: 10,
        totalFareText: "£7.80 total",
        overallMoneySavedText: "Saves £0.40 total",
        overallTimeNote: "Alex +2 min · Sam +10 min",
        fragileWarning: "Quick 3 min change for Alex at Canada Water.",
        unifiedFlow: [
          {
            kind: "together",
            id: "u1-max-t",
            travellers: ["A", "B"],
            timeRange: "19:32 – 20:02",
            durationText: "26 min riding together",
            fromStop: "White City",
            toStop: "Canada Water",
            modes: ["central", "jubilee"],
          },
          { kind: "event", id: "u1-max-e", eventType: "split", time: "20:02", stop: "Canada Water" },
          {
            kind: "branches",
            id: "u1-max-b",
            title: "Onward separately",
            items: [
              { travellerId: "A", modes: ["windrush"], routeText: "Canada Water → Peckham Rye", timeText: "20:17", statusText: "+2 min", warning: "Quick 3m change" },
              { travellerId: "B", modes: ["windrush"], routeText: "Canada Water → Deptford", timeText: "20:22", statusText: "+10 min", savingText: "Saves £0.40" },
            ],
          },
        ],
        nodes: [
          { id: "x1", time: "19:32", stop: "White City", kind: "start", headline: "Start together on Central line", detail: "Eastbound platform 1", travellers: ["A", "B"], x: 16, y: 34 },
          { id: "x2", time: "19:49", stop: "Bond Street", kind: "join", headline: "Switch together to Jubilee", detail: "Board 19:49 eastbound", travellers: ["A", "B"], x: 40, y: 38 },
          { id: "x3", time: "20:02", stop: "Canada Water", kind: "split", headline: "Split at Canada Water", detail: "Both switch to Windrush lines", travellers: ["A", "B"], x: 78, y: 62 },
        ],
        mapSegments: [
          { id: "mx1", from: [16, 34], to: [40, 38], mode: "central", shared: true, travellers: ["A", "B"] },
          { id: "mx2", from: [40, 38], to: [78, 62], mode: "jubilee", shared: true, travellers: ["A", "B"] },
          { id: "mx3", from: [78, 62], to: [68, 86], mode: "windrush", shared: false, travellers: ["A"] },
          { id: "mx4", from: [78, 62], to: [88, 78], mode: "windrush", shared: false, travellers: ["B"] },
        ],
        people: [
          {
            travellerId: "A",
            leaveAt: "19:32",
            arriveAt: "20:17",
            soloArriveAt: "20:15",
            extraMin: 2,
            fareText: "~£4.10",
            savingNote: "Same price as going alone",
            sharedMin: 26,
            aloneMin: 12,
            changes: 2,
            tightestNote: "Quick 3 min change at Canada Water",
            fragile: true,
            steps: [
              { id: "xa1", kind: "ride", mode: "central", lineLabel: "Central", from: "White City", to: "Bond Street", depart: "19:32", arrive: "19:44", durationMin: 12, withTravellers: ["A", "B"] },
              { id: "xa2", kind: "ride", mode: "jubilee", lineLabel: "Jubilee", from: "Bond Street", to: "Canada Water", depart: "19:49", arrive: "20:02", durationMin: 13, withTravellers: ["A", "B"] },
              { id: "xa3", kind: "ride", mode: "windrush", lineLabel: "Windrush", from: "Canada Water", to: "Peckham Rye", depart: "20:05", arrive: "20:17", durationMin: 12, withTravellers: ["A"] },
            ],
          },
          {
            travellerId: "B",
            leaveAt: "19:32",
            arriveAt: "20:22",
            soloArriveAt: "20:12",
            extraMin: 10,
            fareText: "£3.70",
            savingAmountText: "Saves £0.40",
            savingNote: "TfL-only fare saves £0.40",
            sharedMin: 26,
            aloneMin: 14,
            changes: 2,
            tightestNote: "6 min change at Canada Water",
            fragile: false,
            steps: [
              { id: "xb1", kind: "ride", mode: "central", lineLabel: "Central", from: "White City", to: "Bond Street", depart: "19:32", arrive: "19:44", durationMin: 12, withTravellers: ["A", "B"] },
              { id: "xb2", kind: "ride", mode: "jubilee", lineLabel: "Jubilee", from: "Bond Street", to: "Canada Water", depart: "19:49", arrive: "20:02", durationMin: 13, withTravellers: ["A", "B"] },
              { id: "xb3", kind: "ride", mode: "windrush", lineLabel: "Windrush", from: "Canada Water", to: "Deptford", depart: "20:08", arrive: "20:22", durationMin: 14, withTravellers: ["B"] },
            ],
          },
        ],
      },
    },
  },
  {
    id: "s2-converge",
    shortTitle: "4 meeting in Soho",
    subtitle: "Different origins -> Tottenham Court Rd",
    patternLabel: "Different starts · Same place",
    queryTime: "18:45",
    travellers: [
      { id: "A", name: "Alex", initials: "AL", color: "#1A56DB", origin: "Stratford", destination: "Tottenham Court Rd", lockedWith: ["M"] },
      { id: "M", name: "Maya", initials: "MY", color: "#B45309", origin: "Mile End", destination: "Tottenham Court Rd", lockedWith: ["A"] },
      { id: "L", name: "Liam", initials: "LM", color: "#0F766E", origin: "Paddington", destination: "Tottenham Court Rd" },
      { id: "P", name: "Priya", initials: "PR", color: "#7C3AED", origin: "Brixton", destination: "Tottenham Court Rd" },
    ],
    options: {
      Balanced: {
        id: "s2-balanced",
        category: "Balanced",
        headline: "Meet on the way into Soho",
        plainSummary: "Maya catches Alex's train at Mile End, Liam joins at Bond Street, and Priya arrives straight from Brixton.",
        whyRecommended: "Keeps Alex and Maya together as requested and brings Liam in cleanly, without sending Priya out of her way.",
        togetherMin: 16,
        maxExtraMin: 3,
        totalFareText: "£12.60 total",
        overallTimeNote: "Everyone arrives 19:03–19:04",
        alternativeSummary: "All 4 meet at Oxford Circus (7 min later for Alex & Maya).",
        unifiedFlow: [
          {
            kind: "branches",
            id: "u2-bal-pre",
            title: "Starting separately",
            items: [
              { travellerId: "A", modes: ["central"], routeText: "Stratford 18:45 → Mile End", timeText: "18:49", statusText: "Meets Maya" },
              { travellerId: "M", modes: ["central"], routeText: "Mile End (leave 2m later)", timeText: "18:49", statusText: "Catches Alex's train" },
              { travellerId: "L", modes: ["elizabeth"], routeText: "Paddington 18:55 → Bond St", timeText: "19:01", statusText: "Meets at Bond St" },
            ],
          },
          { kind: "event", id: "u2-bal-e", eventType: "join", time: "18:49", stop: "Mile End & Bond St" },
          {
            kind: "together",
            id: "u2-bal-t",
            travellers: ["A", "M", "L"],
            timeRange: "18:49 – 19:03",
            durationText: "Alex + Maya (14m) · Liam joins at Bond St",
            fromStop: "Mile End",
            toStop: "Tottenham Court Rd",
            modes: ["central", "elizabeth"],
          },
          {
            kind: "branches",
            id: "u2-bal-post",
            title: "Direct to meeting",
            items: [
              { travellerId: "P", modes: ["victoria", "central"], routeText: "Brixton 18:46 → Tottenham Ct Rd", timeText: "19:04", statusText: "On time (no detour)" },
            ],
          },
        ],
        nodes: [
          { id: "c2-1", time: "18:45", stop: "Stratford", kind: "start", headline: "Alex starts on Central line", detail: "Priya starts at Brixton 18:46", travellers: ["A", "P"], x: 86, y: 24 },
          { id: "c2-2", time: "18:49", stop: "Mile End", kind: "join", headline: "Maya joins Alex's train", detail: "Maya leaves 2 min later to catch the same train", travellers: ["A", "M"], x: 70, y: 34 },
          { id: "c2-3", time: "19:01", stop: "Bond Street", kind: "join", headline: "Liam joins Alex & Maya", detail: "All 3 take Elizabeth line 1 stop", travellers: ["A", "M", "L"], x: 34, y: 40 },
          { id: "c2-4", time: "19:04", stop: "Tottenham Court Rd", kind: "arrive", headline: "Everyone meets at 19:04", detail: "Priya arrives 1 min after", travellers: ["A", "M", "L", "P"], x: 46, y: 40 },
        ],
        mapSegments: [
          { id: "m2-1", from: [86, 24], to: [70, 34], mode: "central", shared: false, travellers: ["A"] },
          { id: "m2-2", from: [70, 34], to: [46, 40], mode: "central", shared: true, travellers: ["A", "M"] },
          { id: "m2-3", from: [18, 38], to: [34, 40], mode: "elizabeth", shared: false, travellers: ["L"] },
          { id: "m2-4", from: [34, 40], to: [46, 40], mode: "elizabeth", shared: true, travellers: ["A", "M", "L"] },
          { id: "m2-5", from: [44, 84], to: [46, 40], mode: "victoria", shared: false, travellers: ["P"] },
        ],
        people: [
          {
            travellerId: "A",
            leaveAt: "18:45",
            arriveAt: "19:03",
            soloArriveAt: "19:01",
            extraMin: 2,
            fareText: "£3.40",
            savingNote: "Same price as going alone",
            sharedMin: 14,
            aloneMin: 4,
            changes: 1,
            tightestNote: "3 min change at Bond Street",
            fragile: false,
            steps: [
              { id: "s2a1", kind: "ride", mode: "central", lineLabel: "Central", from: "Stratford", to: "Bond Street", depart: "18:45", arrive: "18:58", durationMin: 13, withTravellers: ["A", "M"] },
              { id: "s2a2", kind: "ride", mode: "elizabeth", lineLabel: "Elizabeth", from: "Bond Street", to: "Tottenham Court Rd", depart: "19:01", arrive: "19:03", durationMin: 2, withTravellers: ["A", "M", "L"] },
            ],
          },
          {
            travellerId: "M",
            leaveAt: "18:47",
            arriveAt: "19:03",
            soloArriveAt: "19:00",
            extraMin: 3,
            fareText: "£3.10",
            savingNote: "Same price as going alone",
            sharedMin: 14,
            aloneMin: 0,
            changes: 1,
            tightestNote: "Leave 2 min later to meet Alex on board",
            fragile: false,
            steps: [
              { id: "s2m1", kind: "ride", mode: "central", lineLabel: "Central", from: "Mile End", to: "Bond Street", depart: "18:49", arrive: "18:58", durationMin: 9, withTravellers: ["A", "M"] },
              { id: "s2m2", kind: "ride", mode: "elizabeth", lineLabel: "Elizabeth", from: "Bond Street", to: "Tottenham Court Rd", depart: "19:01", arrive: "19:03", durationMin: 2, withTravellers: ["A", "M", "L"] },
            ],
          },
          {
            travellerId: "L",
            leaveAt: "18:52",
            arriveAt: "19:03",
            soloArriveAt: "19:01",
            extraMin: 2,
            fareText: "£3.10",
            savingNote: "Same price as going alone",
            sharedMin: 2,
            aloneMin: 6,
            changes: 0,
            tightestNote: "Wait 2 min at Bond St platform",
            fragile: false,
            steps: [
              { id: "s2l1", kind: "ride", mode: "elizabeth", lineLabel: "Elizabeth", from: "Paddington", to: "Tottenham Court Rd", depart: "18:55", arrive: "19:03", durationMin: 8, withTravellers: ["A", "M", "L"] },
            ],
          },
          {
            travellerId: "P",
            leaveAt: "18:46",
            arriveAt: "19:04",
            soloArriveAt: "19:04",
            extraMin: 0,
            fareText: "£3.00",
            savingNote: "Same price as going alone",
            sharedMin: 0,
            aloneMin: 18,
            changes: 1,
            tightestNote: "3 min change at Oxford Circus",
            fragile: false,
            steps: [
              { id: "s2p1", kind: "ride", mode: "victoria", lineLabel: "Victoria", from: "Brixton", to: "Oxford Circus", depart: "18:46", arrive: "18:59", durationMin: 13, withTravellers: ["P"] },
              { id: "s2p2", kind: "ride", mode: "central", lineLabel: "Central", from: "Oxford Circus", to: "Tottenham Court Rd", depart: "19:02", arrive: "19:04", durationMin: 2, withTravellers: ["P"] },
            ],
          },
        ],
      },
      Fastest: {
        id: "s2-fastest",
        category: "Fastest",
        headline: "Everyone takes their fastest route",
        plainSummary: "Alex and Maya stay on Central; Liam and Priya travel direct.",
        whyRecommended: "Fastest arrival for all 4, keeping Alex + Maya together.",
        togetherMin: 9,
        maxExtraMin: 0,
        totalFareText: "£12.60 total",
        overallTimeNote: "No extra time for anyone",
        unifiedFlow: [
          {
            kind: "branches",
            id: "u2-fst-pre",
            title: "Starting separately",
            items: [
              { travellerId: "A", modes: ["central"], routeText: "Stratford 18:45 → Mile End", timeText: "18:49", statusText: "Meets Maya" },
              { travellerId: "M", modes: ["central"], routeText: "Mile End (leave 2m later)", timeText: "18:49", statusText: "Joins Alex" },
            ],
          },
          { kind: "event", id: "u2-fst-e", eventType: "join", time: "18:49", stop: "Mile End" },
          {
            kind: "together",
            id: "u2-fst-t",
            travellers: ["A", "M"],
            timeRange: "18:49 – 19:00",
            durationText: "Alex + Maya stay on Central together",
            fromStop: "Mile End",
            toStop: "Tottenham Court Rd",
            modes: ["central"],
          },
          {
            kind: "branches",
            id: "u2-fst-post",
            title: "Direct to meeting",
            items: [
              { travellerId: "L", modes: ["elizabeth"], routeText: "Paddington → Tottenham Ct Rd", timeText: "19:01", statusText: "On time" },
              { travellerId: "P", modes: ["victoria", "central"], routeText: "Brixton → Tottenham Ct Rd", timeText: "19:04", statusText: "On time" },
            ],
          },
        ],
        nodes: [
          { id: "f2-1", time: "18:49", stop: "Mile End", kind: "join", headline: "Maya joins Alex", detail: "Direct on Central line", travellers: ["A", "M"], x: 70, y: 34 },
          { id: "f2-2", time: "19:01", stop: "Tottenham Court Rd", kind: "arrive", headline: "Arrive 19:00–19:04", detail: "Alex & Maya 19:00 · Liam 19:01 · Priya 19:04", travellers: ["A", "M", "L", "P"], x: 46, y: 40 },
        ],
        mapSegments: [
          { id: "mf2-1", from: [86, 24], to: [46, 40], mode: "central", shared: true, travellers: ["A", "M"] },
          { id: "mf2-2", from: [18, 38], to: [46, 40], mode: "elizabeth", shared: false, travellers: ["L"] },
          { id: "mf2-3", from: [44, 84], to: [46, 40], mode: "victoria", shared: false, travellers: ["P"] },
        ],
        people: [],
      },
      Cheapest: {
        id: "s2-cheapest",
        category: "Cheapest",
        headline: "Same Tube fare across options",
        plainSummary: "All quick rail routes cost the same here (£12.60 total).",
        whyRecommended: "No extra savings available without switching everyone to slow buses.",
        togetherMin: 16,
        maxExtraMin: 3,
        totalFareText: "£12.60 total",
        overallTimeNote: "Same cost as going alone",
        unifiedFlow: [
          {
            kind: "branches",
            id: "u2-chp-pre",
            title: "Starting separately",
            items: [
              { travellerId: "A", modes: ["central"], routeText: "Stratford 18:45 → Mile End", timeText: "18:49", statusText: "Meets Maya" },
              { travellerId: "M", modes: ["central"], routeText: "Mile End 18:49", timeText: "18:49", statusText: "Joins Alex" },
              { travellerId: "L", modes: ["elizabeth"], routeText: "Paddington → Bond St", timeText: "19:01", statusText: "Meets at Bond St" },
            ],
          },
          { kind: "event", id: "u2-chp-e", eventType: "join", time: "18:49", stop: "Mile End & Bond St" },
          {
            kind: "together",
            id: "u2-chp-t",
            travellers: ["A", "M", "L"],
            timeRange: "18:49 – 19:03",
            durationText: "16 min together (same Tube fare)",
            fromStop: "Mile End",
            toStop: "Tottenham Court Rd",
            modes: ["central", "elizabeth"],
          },
        ],
        nodes: [
          { id: "ch2-1", time: "18:49", stop: "Mile End", kind: "join", headline: "Maya joins Alex", detail: "Central line", travellers: ["A", "M"], x: 70, y: 34 },
          { id: "ch2-2", time: "19:03", stop: "Tottenham Court Rd", kind: "arrive", headline: "Arrive together", detail: "Same rail fare", travellers: ["A", "M", "L", "P"], x: 46, y: 40 },
        ],
        mapSegments: [
          { id: "mc2-1", from: [86, 24], to: [46, 40], mode: "central", shared: true, travellers: ["A", "M"] },
          { id: "mc2-2", from: [18, 38], to: [46, 40], mode: "elizabeth", shared: false, travellers: ["L"] },
          { id: "mc2-3", from: [44, 84], to: [46, 40], mode: "victoria", shared: false, travellers: ["P"] },
        ],
        people: [],
      },
      "Max Together": {
        id: "s2-max",
        category: "Max Together",
        headline: "All 4 meet at Oxford Circus",
        plainSummary: "Priya waits 4 mins at Oxford Circus to ride the last stop with everyone.",
        whyRecommended: "Puts all 4 people on the same train for the finish, adding 6 mins for Alex & Maya.",
        togetherMin: 18,
        maxExtraMin: 6,
        totalFareText: "£12.60 total",
        overallTimeNote: "Up to +6 min",
        unifiedFlow: [
          {
            kind: "branches",
            id: "u2-max-pre",
            title: "Heading to Oxford Circus",
            items: [
              { travellerId: "A", modes: ["central"], routeText: "Stratford → Oxford Circus", timeText: "19:01", statusText: "With Maya" },
              { travellerId: "L", modes: ["elizabeth"], routeText: "Paddington → Bond St", timeText: "19:01", statusText: "Joins" },
              { travellerId: "P", modes: ["victoria"], routeText: "Brixton → Oxford Circus", timeText: "19:01", statusText: "Waits 2m" },
            ],
          },
          { kind: "event", id: "u2-max-e", eventType: "join", time: "19:01", stop: "Oxford Circus (All 4)" },
          {
            kind: "together",
            id: "u2-max-t",
            travellers: ["A", "M", "L", "P"],
            timeRange: "19:01 – 19:06",
            durationText: "All 4 ride the last stop together",
            fromStop: "Oxford Circus",
            toStop: "Tottenham Court Rd",
            modes: ["central"],
          },
        ],
        nodes: [
          { id: "mx2-1", time: "19:01", stop: "Oxford Circus", kind: "join", headline: "All 4 meet", detail: "Board Central line together", travellers: ["A", "M", "L", "P"], x: 38, y: 40 },
          { id: "mx2-2", time: "19:06", stop: "Tottenham Court Rd", kind: "arrive", headline: "All 4 arrive together", detail: "Exit together at 19:06", travellers: ["A", "M", "L", "P"], x: 46, y: 40 },
        ],
        mapSegments: [
          { id: "mm2-1", from: [86, 24], to: [38, 40], mode: "central", shared: true, travellers: ["A", "M"] },
          { id: "mm2-2", from: [18, 38], to: [38, 40], mode: "elizabeth", shared: false, travellers: ["L"] },
          { id: "mm2-3", from: [44, 84], to: [38, 40], mode: "victoria", shared: false, travellers: ["P"] },
          { id: "mm2-4", from: [38, 40], to: [46, 40], mode: "central", shared: true, travellers: ["A", "M", "L", "P"] },
        ],
        people: [],
      },
    },
  },
  {
    id: "s3-live",
    shortTitle: "Live reroute & consent",
    subtitle: "Active trip · Sam missed train",
    patternLabel: "Live update",
    queryTime: "19:53",
    travellers: [
      { id: "A", name: "Alex", initials: "AL", color: "#1A56DB", origin: "Aboard Jubilee", destination: "Peckham Rye" },
      { id: "B", name: "Sam", initials: "SM", color: "#0F766E", origin: "Bond Street", destination: "Deptford" },
      { id: "C", name: "Leo", initials: "LE", color: "#B45309", origin: "Charing Cross", destination: "Lewisham" },
    ],
    options: {
      Balanced: {
        id: "s3-active",
        category: "Balanced",
        headline: "Alex near Waterloo · Sam 4 mins behind",
        plainSummary: "Sam missed the 19:49 Jubilee train. Choose whether Alex waits at London Bridge.",
        whyRecommended: "Only Alex & Sam need to agree — Leo is unaffected.",
        togetherMin: 12,
        maxExtraMin: 4,
        totalFareText: "No extra cost",
        overallTimeNote: "Wait 4 min or continue alone",
        nodes: [
          { id: "l1", time: "19:53", stop: "Waterloo", kind: "start", headline: "Alex on Jubilee", detail: "Next: Southwark", travellers: ["A"], x: 48, y: 52 },
          { id: "l2", time: "19:58", stop: "London Bridge", kind: "split", headline: "Meet or split here", detail: "Needs Alex & Sam's say", travellers: ["A", "B"], x: 62, y: 54 },
        ],
        mapSegments: [
          { id: "ml1", from: [40, 38], to: [62, 54], mode: "jubilee", shared: true, travellers: ["A", "B"] },
          { id: "ml2", from: [62, 54], to: [78, 62], mode: "jubilee", shared: false, travellers: ["A"] },
          { id: "ml3", from: [62, 54], to: [88, 78], mode: "southeastern", shared: false, travellers: ["B"] },
        ],
        people: [],
      },
      Fastest: {
        id: "s3-f",
        category: "Fastest",
        headline: "Continue separately",
        plainSummary: "Alex stays on the train; Sam catches the next Jubilee.",
        whyRecommended: "Zero delay for Alex.",
        togetherMin: 0,
        maxExtraMin: 0,
        totalFareText: "No extra cost",
        overallTimeNote: "Both on time",
        nodes: [],
        mapSegments: [],
        people: [],
      },
      Cheapest: {
        id: "s3-c",
        category: "Cheapest",
        headline: "Same price either way",
        plainSummary: "Waiting or splitting doesn't change the fare.",
        whyRecommended: "Same cost.",
        togetherMin: 12,
        maxExtraMin: 4,
        totalFareText: "No extra cost",
        overallTimeNote: "No extra cost",
        nodes: [],
        mapSegments: [],
        people: [],
      },
      "Max Together": {
        id: "s3-m",
        category: "Max Together",
        headline: "Wait 4 mins at London Bridge",
        plainSummary: "Alex waits on the platform for Sam's next train.",
        whyRecommended: "Ride the rest together.",
        togetherMin: 15,
        maxExtraMin: 4,
        totalFareText: "No extra cost",
        overallTimeNote: "Alex +5 min",
        nodes: [],
        mapSegments: [],
        people: [],
      },
    },
    disruption: {
      id: "dis-1",
      detectedAt: "19:53",
      title: "Sam missed the 19:49 train",
      whatHappened: "Sam is catching the 19:54 train behind you. Leo isn't affected.",
      affectedIds: ["A", "B"],
      unaffectedIds: ["C"],
      choices: [
        {
          id: "wait",
          label: "Wait 4 min at London Bridge",
          summary: "Meet Sam on the platform before heading south.",
          recommended: true,
          impactBadges: [
            { travellerId: "A", text: "Alex +5 min (20:22)", tone: "warn" },
            { travellerId: "B", text: "Sam on time (20:12)", tone: "ok" },
          ],
        },
        {
          id: "solo",
          label: "Continue separately",
          summary: "Alex stays aboard to Canada Water; Sam meets at Deptford.",
          impactBadges: [
            { travellerId: "A", text: "Alex on time (20:17)", tone: "ok" },
            { travellerId: "B", text: "Sam on time (20:12)", tone: "ok" },
          ],
        },
      ],
    },
  },
];

for (const sc of SCENARIOS) {
  const basePeople = sc.options.Balanced.people;
  for (const key of ["Fastest", "Cheapest", "Max Together"] as CategoryKey[]) {
    if (sc.options[key].people.length === 0) {
      sc.options[key].people = basePeople;
    }
  }
}
