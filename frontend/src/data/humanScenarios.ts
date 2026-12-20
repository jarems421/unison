export type CategoryKey = "Balanced" | "Fastest" | "Cheapest" | "Most together";

export type LineId =
  | "central"
  | "jubilee"
  | "elizabeth"
  | "victoria"
  | "windrush"
  | "southeastern"
  | "bus";

export interface LineInfo {
  id: LineId;
  name: string;
  short: string;
  color: string;
  mode: "tube" | "rail" | "bus";
}

export const LINES: Record<LineId, LineInfo> = {
  central: { id: "central", name: "Central", short: "Central", color: "#E32017", mode: "tube" },
  jubilee: { id: "jubilee", name: "Jubilee", short: "Jubilee", color: "#868F98", mode: "tube" },
  elizabeth: { id: "elizabeth", name: "Elizabeth", short: "Elizabeth", color: "#6950A1", mode: "rail" },
  victoria: { id: "victoria", name: "Victoria", short: "Victoria", color: "#0098D4", mode: "tube" },
  windrush: { id: "windrush", name: "Windrush", short: "Windrush", color: "#E86A10", mode: "rail" },
  southeastern: { id: "southeastern", name: "Southeastern", short: "SE Rail", color: "#1B3B6F", mode: "rail" },
  bus: { id: "bus", name: "Bus 148", short: "Bus", color: "#D12026", mode: "bus" },
};

export interface Friend {
  id: string;
  name: string;
  initial: string;
  origin: string;
  destination: string;
}

export interface GraphicSegment {
  line: LineId;
  label?: string;
}

export interface VisualDiagramSpec {
  pattern: "split" | "converge";
  // For "split": shared trunk -> splitStation -> branches
  startStop?: string;
  startTime?: string;
  midStop?: string;
  trunkLines?: GraphicSegment[];
  splitStop?: string;
  splitTime?: string;
  branches?: {
    friendId: string;
    name: string;
    initial: string;
    destination: string;
    arriveTime: string;
    extraLabel: string; // "On time" | "+2 min"
    line: LineId;
    caution?: string;
  }[];
  // For "converge": incoming threads -> join nodes -> final destination
  joins?: {
    friendId: string;
    name: string;
    initial: string;
    fromStop: string;
    leaveTime: string;
    joinAtStop: string;
    joinTime: string;
    line: LineId;
    sharedDuration?: string;
  }[];
  finalStop?: string;
  finalTime?: string;
  finalLine?: LineId;
  directFriend?: {
    friendId: string;
    name: string;
    initial: string;
    fromStop: string;
    arriveTime: string;
    line: LineId;
  };
}

export interface PersonFareRow {
  friendId: string;
  name: string;
  initial: string;
  fare: string;
  estimated?: boolean;
  saving?: string; // e.g. "Save £2.35"
  extraLabel: string;
  arriveAt: string;
  leaveAt: string;
  steps: { time: string; line?: LineId; text: string }[];
}

export interface RouteOption {
  category: CategoryKey;
  tabStat: string; // immediate visual comparison under tab label: "26 min" / "£1.75" / "+0 min"
  eyebrow: string;
  togetherHeadline: string; // e.g. "26 min together"
  tradeoffLine: string; // concise 5-6 word summary: "Only 2 extra minutes for Alex"
  groupSaving?: string; // only when money is saved
  diagram: VisualDiagramSpec;
  fares: PersonFareRow[];
  whyShort: string;
  alternative?: string;
}

export interface LiveOptionCard {
  id: "wait" | "continue";
  title: string;
  delta: string; // "+5 min" | "+0 min"
  homeAt: string; // "Home at 20:22"
  outcome: string; // "Rejoin Sam" | "Travel separately"
  ctaLabel: string; // "Wait for Sam" | "Continue travelling"
}

export interface LiveScenarioData {
  nextStop: string;
  lineName: string;
  lineId: LineId;
  etaToStop: string;
  friendBehindTitle: string;
  question: string;
  options: [LiveOptionCard, LiveOptionCard];
  reassurance: string;
  otherFriends: {
    friendId: string;
    name: string;
    initial: string;
    line: LineId;
    status: string;
    homeAt: string;
  }[];
}

export interface HumanScenario {
  id: string;
  tabLabel: string;
  headerTitle: string;
  friends: Friend[];
  options: Record<CategoryKey, RouteOption>;
  live?: LiveScenarioData;
}

export const HUMAN_SCENARIOS: HumanScenario[] = [
  {
    id: "s1-split",
    tabLabel: "2 heading home",
    headerTitle: "White City → Home",
    friends: [
      { id: "A", name: "Alex", initial: "A", origin: "White City", destination: "Peckham Rye" },
      { id: "B", name: "Sam", initial: "S", origin: "White City", destination: "Deptford" },
    ],
    options: {
      Balanced: {
        category: "Balanced",
        tabStat: "26m · +2m",
        eyebrow: "Recommended journey",
        togetherHeadline: "26 min together",
        tradeoffLine: "Only 2 extra minutes for Alex · Sam on time",
        diagram: {
          pattern: "split",
          startStop: "White City",
          startTime: "19:32",
          midStop: "Bond St",
          trunkLines: [{ line: "central" }, { line: "jubilee" }],
          splitStop: "London Bridge",
          splitTime: "19:58",
          branches: [
            {
              friendId: "B",
              name: "Sam",
              initial: "S",
              destination: "Deptford",
              arriveTime: "20:12",
              extraLabel: "On time",
              line: "southeastern",
            },
            {
              friendId: "A",
              name: "Alex",
              initial: "A",
              destination: "Peckham Rye",
              arriveTime: "20:17",
              extraLabel: "+2 min",
              line: "windrush",
              caution: "Quick 3m change at Canada Water",
            },
          ],
        },
        fares: [
          {
            friendId: "A",
            name: "Alex",
            initial: "A",
            fare: "~£4.10",
            estimated: true,
            extraLabel: "+2 min",
            leaveAt: "19:32",
            arriveAt: "20:17",
            steps: [
              { time: "19:32", line: "central", text: "White City → Bond Street (with Sam)" },
              { time: "19:49", line: "jubilee", text: "Bond Street → Canada Water (Sam alights at London Bridge)" },
              { time: "20:05", line: "windrush", text: "Canada Water → Peckham Rye (quick 3 min change)" },
            ],
          },
          {
            friendId: "B",
            name: "Sam",
            initial: "S",
            fare: "£4.10",
            extraLabel: "On time",
            leaveAt: "19:32",
            arriveAt: "20:12",
            steps: [
              { time: "19:32", line: "central", text: "White City → Bond Street (with Alex)" },
              { time: "19:49", line: "jubilee", text: "Bond Street → London Bridge (with Alex)" },
              { time: "20:06", line: "southeastern", text: "London Bridge → Deptford" },
            ],
          },
        ],
        whyShort: "21 min on trains + 5 min changing together at Bond Street. Sam arrives at the fastest time.",
        alternative: "Calmer connection: Alex can take the 20:10 Windrush at Canada Water (+5 min).",
      },
      Fastest: {
        category: "Fastest",
        tabStat: "12m · +0m",
        eyebrow: "Fastest journey",
        togetherHeadline: "12 min together",
        tradeoffLine: "Fastest arrival for both · split earlier",
        diagram: {
          pattern: "split",
          startStop: "White City",
          startTime: "19:32",
          trunkLines: [{ line: "central" }],
          splitStop: "Bond Street",
          splitTime: "19:44",
          branches: [
            {
              friendId: "B",
              name: "Sam",
              initial: "S",
              destination: "Deptford",
              arriveTime: "20:12",
              extraLabel: "On time",
              line: "southeastern",
            },
            {
              friendId: "A",
              name: "Alex",
              initial: "A",
              destination: "Peckham Rye",
              arriveTime: "20:15",
              extraLabel: "On time",
              line: "windrush",
            },
          ],
        },
        fares: [
          {
            friendId: "A",
            name: "Alex",
            initial: "A",
            fare: "~£4.10",
            estimated: true,
            extraLabel: "On time",
            leaveAt: "19:32",
            arriveAt: "20:15",
            steps: [
              { time: "19:32", line: "central", text: "White City → Bond Street (with Sam)" },
              { time: "19:46", line: "jubilee", text: "Bond Street → Canada Water" },
              { time: "20:03", line: "windrush", text: "Canada Water → Peckham Rye" },
            ],
          },
          {
            friendId: "B",
            name: "Sam",
            initial: "S",
            fare: "£4.10",
            extraLabel: "On time",
            leaveAt: "19:32",
            arriveAt: "20:12",
            steps: [
              { time: "19:32", line: "central", text: "White City → Bond Street (with Alex)" },
              { time: "19:49", line: "jubilee", text: "Bond Street → London Bridge" },
              { time: "20:06", line: "southeastern", text: "London Bridge → Deptford" },
            ],
          },
        ],
        whyShort: "Zero extra minutes for either traveller.",
      },
      Cheapest: {
        category: "Cheapest",
        tabStat: "£1.75 each",
        eyebrow: "Cheapest journey",
        togetherHeadline: "34 min together",
        tradeoffLine: "Save £4.70 total · 18–19 min slower",
        groupSaving: "Save £4.70 total",
        diagram: {
          pattern: "split",
          startStop: "White City",
          startTime: "19:34",
          trunkLines: [{ line: "bus", label: "Bus 148" }],
          splitStop: "Elephant & Castle",
          splitTime: "20:08",
          branches: [
            {
              friendId: "B",
              name: "Sam",
              initial: "S",
              destination: "Deptford",
              arriveTime: "20:30",
              extraLabel: "+18 min",
              line: "bus",
            },
            {
              friendId: "A",
              name: "Alex",
              initial: "A",
              destination: "Peckham Rye",
              arriveTime: "20:34",
              extraLabel: "+19 min",
              line: "bus",
            },
          ],
        },
        fares: [
          {
            friendId: "A",
            name: "Alex",
            initial: "A",
            fare: "£1.75",
            saving: "Save £2.35",
            extraLabel: "+19 min",
            leaveAt: "19:34",
            arriveAt: "20:34",
            steps: [
              { time: "19:34", line: "bus", text: "Bus 148: White City → Elephant & Castle (with Sam)" },
              { time: "20:14", line: "bus", text: "Bus 63: Elephant & Castle → Peckham Rye" },
            ],
          },
          {
            friendId: "B",
            name: "Sam",
            initial: "S",
            fare: "£1.75",
            saving: "Save £2.35",
            extraLabel: "+18 min",
            leaveAt: "19:34",
            arriveAt: "20:30",
            steps: [
              { time: "19:34", line: "bus", text: "Bus 148: White City → Elephant & Castle (with Alex)" },
              { time: "20:13", line: "bus", text: "Bus 453: Elephant & Castle → Deptford" },
            ],
          },
        ],
        whyShort: "£1.75 Hopper bus fare saves £2.35 per person.",
      },
      "Most together": {
        category: "Most together",
        tabStat: "40m · +15m",
        eyebrow: "Most time together",
        togetherHeadline: "40 min together",
        tradeoffLine: "Stay on buses past Elephant · Save £4.70 total",
        groupSaving: "Save £4.70 total",
        diagram: {
          pattern: "split",
          startStop: "White City",
          startTime: "19:34",
          midStop: "Elephant",
          trunkLines: [{ line: "bus", label: "Bus 148 + 36" }],
          splitStop: "New Cross Gate",
          splitTime: "20:20",
          branches: [
            {
              friendId: "B",
              name: "Sam",
              initial: "S",
              destination: "Deptford",
              arriveTime: "20:31",
              extraLabel: "+19 min",
              line: "bus",
            },
            {
              friendId: "A",
              name: "Alex",
              initial: "A",
              destination: "Peckham Rye",
              arriveTime: "20:30",
              extraLabel: "+15 min",
              line: "bus",
            },
          ],
        },
        fares: [
          {
            friendId: "A",
            name: "Alex",
            initial: "A",
            fare: "£1.75",
            saving: "Save £2.35",
            extraLabel: "+15 min",
            leaveAt: "19:34",
            arriveAt: "20:30",
            steps: [
              { time: "19:34", line: "bus", text: "Bus 148: White City → Elephant & Castle (with Sam)" },
              { time: "20:12", line: "bus", text: "Bus 171: Elephant & Castle → New Cross Gate (with Sam)" },
              { time: "20:23", line: "bus", text: "Bus 36: New Cross Gate → Peckham Rye" },
            ],
          },
          {
            friendId: "B",
            name: "Sam",
            initial: "S",
            fare: "£1.75",
            saving: "Save £2.35",
            extraLabel: "+19 min",
            leaveAt: "19:34",
            arriveAt: "20:31",
            steps: [
              { time: "19:34", line: "bus", text: "Bus 148: White City → Elephant & Castle (with Alex)" },
              { time: "20:12", line: "bus", text: "Bus 171: Elephant & Castle → New Cross Gate (with Alex)" },
              { time: "20:24", line: "bus", text: "Bus 453: New Cross Gate → Deptford" },
            ],
          },
        ],
        whyShort: "Longest shared ride (40 min together) using the £1.75 Hopper fare.",
      },
    },
  },
  {
    id: "s2-converge",
    tabLabel: "4 meeting in Soho",
    headerTitle: "4 friends → Soho",
    friends: [
      { id: "A", name: "Alex", initial: "A", origin: "Stratford", destination: "Tottenham Court Rd" },
      { id: "M", name: "Maya", initial: "M", origin: "Mile End", destination: "Tottenham Court Rd" },
      { id: "L", name: "Liam", initial: "L", origin: "Paddington", destination: "Tottenham Court Rd" },
      { id: "P", name: "Priya", initial: "P", origin: "Brixton", destination: "Tottenham Court Rd" },
    ],
    options: {
      Balanced: {
        category: "Balanced",
        tabStat: "14m · 19:03",
        eyebrow: "Recommended journey",
        togetherHeadline: "14 min together",
        tradeoffLine: "Alex & Maya meet at Mile End · Liam joins at Bond St",
        diagram: {
          pattern: "converge",
          joins: [
            { friendId: "A", name: "Alex", initial: "A", fromStop: "Stratford", leaveTime: "18:45", joinAtStop: "Mile End", joinTime: "18:49", line: "central", sharedDuration: "14 min" },
            { friendId: "M", name: "Maya", initial: "M", fromStop: "Mile End", leaveTime: "18:49", joinAtStop: "Mile End", joinTime: "18:49", line: "central" },
            { friendId: "L", name: "Liam", initial: "L", fromStop: "Paddington", leaveTime: "18:55", joinAtStop: "Bond Street", joinTime: "19:01", line: "elizabeth", sharedDuration: "2 min" },
          ],
          finalStop: "Tottenham Court Rd",
          finalTime: "19:03",
          finalLine: "elizabeth",
          directFriend: {
            friendId: "P",
            name: "Priya",
            initial: "P",
            fromStop: "Brixton",
            arriveTime: "19:04",
            line: "victoria",
          },
        },
        fares: [
          {
            friendId: "A",
            name: "Alex",
            initial: "A",
            fare: "£3.40",
            extraLabel: "+2 min",
            leaveAt: "18:45",
            arriveAt: "19:03",
            steps: [
              { time: "18:45", line: "central", text: "Stratford → Bond Street (Maya joins at Mile End)" },
              { time: "19:01", line: "elizabeth", text: "Bond Street → Tottenham Court Rd (with Maya & Liam)" },
            ],
          },
          {
            friendId: "M",
            name: "Maya",
            initial: "M",
            fare: "£3.10",
            extraLabel: "+3 min",
            leaveAt: "18:49",
            arriveAt: "19:03",
            steps: [
              { time: "18:49", line: "central", text: "Mile End → Bond Street (joins Alex)" },
              { time: "19:01", line: "elizabeth", text: "Bond Street → Tottenham Court Rd (with Alex & Liam)" },
            ],
          },
          {
            friendId: "L",
            name: "Liam",
            initial: "L",
            fare: "£3.10",
            extraLabel: "+2 min",
            leaveAt: "18:55",
            arriveAt: "19:03",
            steps: [
              { time: "18:55", line: "elizabeth", text: "Paddington → Tottenham Court Rd (joins at Bond St)" },
            ],
          },
          {
            friendId: "P",
            name: "Priya",
            initial: "P",
            fare: "£3.00",
            extraLabel: "On time",
            leaveAt: "18:46",
            arriveAt: "19:04",
            steps: [
              { time: "18:46", line: "victoria", text: "Brixton → Oxford Circus" },
              { time: "19:02", line: "central", text: "Oxford Circus → Tottenham Court Rd" },
            ],
          },
        ],
        whyShort: "All 4 arrive within 1 minute without sending Priya out of her way.",
        alternative: "All 4 on the final train: meet at Oxford Circus (+6 min for Alex & Maya).",
      },
      Fastest: {
        category: "Fastest",
        tabStat: "9m · +0m",
        eyebrow: "Fastest journey",
        togetherHeadline: "9 min together",
        tradeoffLine: "No extra time · Alex & Maya stay direct",
        diagram: {
          pattern: "converge",
          joins: [
            { friendId: "A", name: "Alex", initial: "A", fromStop: "Stratford", leaveTime: "18:45", joinAtStop: "Mile End", joinTime: "18:49", line: "central", sharedDuration: "9 min" },
            { friendId: "M", name: "Maya", initial: "M", fromStop: "Mile End", leaveTime: "18:49", joinAtStop: "Mile End", joinTime: "18:49", line: "central" },
          ],
          finalStop: "Tottenham Court Rd",
          finalTime: "19:00",
          finalLine: "central",
          directFriend: {
            friendId: "P",
            name: "Liam & Priya",
            initial: "L",
            fromStop: "Direct routes",
            arriveTime: "19:01–04",
            line: "victoria",
          },
        },
        fares: [],
        whyShort: "Fastest arrival for all 4 while keeping Alex and Maya paired.",
      },
      Cheapest: {
        category: "Cheapest",
        tabStat: "Same fare",
        eyebrow: "Same Tube fares",
        togetherHeadline: "14 min together",
        tradeoffLine: "All Tube routes cost £3.00–£3.40 here",
        diagram: {
          pattern: "converge",
          joins: [
            { friendId: "A", name: "Alex", initial: "A", fromStop: "Stratford", leaveTime: "18:45", joinAtStop: "Mile End", joinTime: "18:49", line: "central", sharedDuration: "14 min" },
            { friendId: "M", name: "Maya", initial: "M", fromStop: "Mile End", leaveTime: "18:49", joinAtStop: "Mile End", joinTime: "18:49", line: "central" },
            { friendId: "L", name: "Liam", initial: "L", fromStop: "Paddington", leaveTime: "18:55", joinAtStop: "Bond Street", joinTime: "19:01", line: "elizabeth", sharedDuration: "2 min" },
          ],
          finalStop: "Tottenham Court Rd",
          finalTime: "19:03",
          finalLine: "elizabeth",
          directFriend: {
            friendId: "P",
            name: "Priya",
            initial: "P",
            fromStop: "Brixton",
            arriveTime: "19:04",
            line: "victoria",
          },
        },
        fares: [],
        whyShort: "Same TfL fare across fast routes.",
      },
      "Most together": {
        category: "Most together",
        tabStat: "All 4 · 19:06",
        eyebrow: "Most time together",
        togetherHeadline: "All 4 ride together",
        tradeoffLine: "Meet at Oxford Circus · +6 min for Alex & Maya",
        diagram: {
          pattern: "converge",
          joins: [
            { friendId: "A", name: "Alex", initial: "A", fromStop: "Stratford", leaveTime: "18:45", joinAtStop: "Mile End", joinTime: "18:49", line: "central", sharedDuration: "18 min" },
            { friendId: "M", name: "Maya", initial: "M", fromStop: "Mile End", leaveTime: "18:49", joinAtStop: "Mile End", joinTime: "18:49", line: "central" },
            { friendId: "L", name: "Liam + Priya", initial: "L", fromStop: "Paddington / Brixton", leaveTime: "18:55", joinAtStop: "Oxford Circus", joinTime: "19:01", line: "victoria", sharedDuration: "5 min" },
          ],
          finalStop: "Tottenham Court Rd",
          finalTime: "19:06",
          finalLine: "central",
        },
        fares: [],
        whyShort: "All four friends share the final stretch into Soho.",
      },
    },
  },
  {
    id: "s3-live",
    tabLabel: "Live update",
    headerTitle: "Jubilee line → Home",
    friends: [
      { id: "A", name: "Alex", initial: "A", origin: "Waterloo", destination: "Peckham Rye" },
      { id: "B", name: "Sam", initial: "S", origin: "Bond Street", destination: "Deptford" },
      { id: "C", name: "Leo", initial: "L", origin: "Charing Cross", destination: "Lewisham" },
    ],
    options: {
      Balanced: { category: "Balanced", tabStat: "", eyebrow: "", togetherHeadline: "", tradeoffLine: "", diagram: { pattern: "split" }, fares: [], whyShort: "" },
      Fastest: { category: "Fastest", tabStat: "", eyebrow: "", togetherHeadline: "", tradeoffLine: "", diagram: { pattern: "split" }, fares: [], whyShort: "" },
      Cheapest: { category: "Cheapest", tabStat: "", eyebrow: "", togetherHeadline: "", tradeoffLine: "", diagram: { pattern: "split" }, fares: [], whyShort: "" },
      "Most together": { category: "Most together", tabStat: "", eyebrow: "", togetherHeadline: "", tradeoffLine: "", diagram: { pattern: "split" }, fares: [], whyShort: "" },
    },
    live: {
      nextStop: "Next stop: Southwark",
      lineName: "Jubilee line",
      lineId: "jubilee",
      etaToStop: "1 min",
      friendBehindTitle: "Sam is 4 minutes behind",
      question: "Wait for Sam at London Bridge?",
      options: [
        {
          id: "wait",
          title: "Wait",
          delta: "+5 min",
          homeAt: "Home at 20:22",
          outcome: "Rejoin Sam",
          ctaLabel: "Wait for Sam",
        },
        {
          id: "continue",
          title: "Continue",
          delta: "+0 min",
          homeAt: "Home at 20:17",
          outcome: "Travel separately",
          ctaLabel: "Continue travelling",
        },
      ],
      reassurance: "Sam still arrives at 20:12 either way. Nothing changes until Sam agrees too.",
      otherFriends: [
        { friendId: "B", name: "Sam", initial: "S", line: "jubilee", status: "Next train · 4 min behind", homeAt: "20:12" },
        { friendId: "C", name: "Leo", initial: "L", line: "southeastern", status: "Still on time", homeAt: "20:18" },
      ],
    },
  },
];

// Share S2 fares cleanly across secondary tabs
for (const sc of HUMAN_SCENARIOS) {
  const baseFares = sc.options.Balanced.fares;
  for (const k of ["Fastest", "Cheapest", "Most together"] as CategoryKey[]) {
    if (sc.options[k].fares.length === 0) {
      sc.options[k].fares = baseFares;
    }
  }
}
