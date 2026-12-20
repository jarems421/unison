import { LineId } from "./humanScenarios";

export type CategoryKey = "Balanced" | "Fastest" | "Cheapest" | "Most time together";

export interface FareInput {
  farePence: number | null;
  fareVerified: boolean;
  soloFarePence: number | null;
  soloFareVerified: boolean;
}

export interface ComputedFare {
  displayFare: string;
  savingPence: number | null;
  savingShort?: string;
  comparisonLine: string;
  tone: "saving" | "neutral" | "extra" | "uncertain";
}

function formatPounds(pence: number): string {
  return `£${(Math.abs(pence) / 100).toFixed(2)}`;
}

export function computeFareComparison(input: FareInput): ComputedFare {
  const { farePence, fareVerified, soloFarePence, soloFareVerified } = input;
  const displayFare =
    farePence === null
      ? "Fare unknown"
      : fareVerified
      ? formatPounds(farePence)
      : `~${formatPounds(farePence)}`;

  if (
    farePence !== null &&
    soloFarePence !== null &&
    fareVerified &&
    soloFareVerified
  ) {
    const diff = soloFarePence - farePence;
    if (diff > 0) {
      return {
        displayFare,
        savingPence: diff,
        savingShort: `Saves ${formatPounds(diff)}`,
        comparisonLine: `Saves ${formatPounds(diff)} compared with travelling alone`,
        tone: "saving",
      };
    }
    if (diff < 0) {
      return {
        displayFare,
        savingPence: diff,
        savingShort: `${formatPounds(diff)} more`,
        comparisonLine: `${formatPounds(diff)} more than travelling alone`,
        tone: "extra",
      };
    }
    return {
      displayFare,
      savingPence: 0,
      comparisonLine: "Same fare as travelling alone",
      tone: "neutral",
    };
  }

  return {
    displayFare,
    savingPence: null,
    comparisonLine:
      farePence === null
        ? "Fare unavailable for this route"
        : "Estimated fare — exact saving unavailable",
    tone: "uncertain",
  };
}

export interface InLegSocialEvent {
  title: string; // e.g. "Sam gets off at London Bridge" | "Maya joins at Mile End"
  time: string;
  instruction: string; // e.g. "Stay on your train · Continue to Canada Water"
}

export interface ContinuousLeg {
  id: string;
  line: LineId;
  lineLabel: string;
  departTime: string;
  arriveTime: string;
  fromStop: string;
  toStop: string;
  withNote?: string; // e.g. "With Sam"
  socialEvent?: InLegSocialEvent; // Embedded INSIDE the continuous vehicle leg!
  transferAfter?: {
    text: string; // e.g. "5 min walk to Jubilee line eastbound"
    tight?: boolean;
  };
  intermediateStops: string[];
}

export interface PersonItinerary {
  id: string;
  name: string;
  isYou?: boolean;
  destination: string;
  totalMinutes: number;
  arrival: string;
  extraTravelSentence: string; // e.g. "2 minutes longer than travelling alone"
  fareInput: FareInput;
  legs: ContinuousLeg[];
}

export interface TransportSummary {
  lines: { id: LineId; label: string }[];
  complexityText: string; // e.g. "3 trains · 2 changes · 4 min walking"
}

export interface PlanOption {
  id: string;
  category: CategoryKey;
  displayLabel: string;
  badgeText?: string;
  totalJourneyMin: number;
  togetherMin: number;
  extraMinutes: number;
  extraTravelLine: string;
  extraTravelShort: string;
  yourFareInput: FareInput;
  transportSummary: TransportSummary;
  visualStops: {
    stop: string;
    time: string;
    lineOut?: LineId;
    sharedOut?: boolean;
    tag?: string;
  }[];
  friendsSummaryLine: string;
  itineraries: PersonItinerary[];
}

export interface ActiveGuidance {
  title: string;
  arrivalTime: string;
  remainingText: string; // e.g. "24 min left"
  lineId: LineId;
  lineDirection: string;
  instruction: string;
  nextStop: string;
  nextStopEta: string;
  companionLabel: string;
  milestoneLabel: string;
  milestoneEta: string;
  afterHeader: string;
  afterAction: string;
  disruption: {
    headline: string;
    question: string;
    waitDelta: string;
    waitHome: string;
    waitOutcome: string;
    contDelta: string;
    contHome: string;
    contOutcome: string;
    reassurance: string;
  };
}

export interface NavScenario {
  id: string;
  label: string;
  routeTitle: string;
  youId: string;
  options: PlanOption[];
  activeNav: ActiveGuidance;
}

export const NAV_SCENARIOS: NavScenario[] = [
  {
    id: "s1-split",
    label: "2 heading home",
    routeTitle: "White City → Peckham Rye",
    youId: "A",
    options: [
      {
        id: "s1-balanced",
        category: "Balanced",
        displayLabel: "Balanced",
        badgeText: "Recommended",
        totalJourneyMin: 45,
        togetherMin: 26,
        extraMinutes: 2,
        extraTravelLine: "Only 2 minutes longer than travelling alone",
        extraTravelShort: "2 min extra travel",
        yourFareInput: { farePence: 410, fareVerified: false, soloFarePence: null, soloFareVerified: false },
        transportSummary: {
          lines: [
            { id: "central", label: "Central" },
            { id: "jubilee", label: "Jubilee" },
            { id: "windrush", label: "Windrush" },
          ],
          complexityText: "3 trains · 2 changes · 8 min walking",
        },
        visualStops: [
          { stop: "White City", time: "19:32", lineOut: "central", sharedOut: true, tag: "With Sam" },
          { stop: "Bond Street", time: "19:49", lineOut: "jubilee", sharedOut: true },
          { stop: "London Bridge", time: "19:58", lineOut: "jubilee", sharedOut: false, tag: "Separate" },
          { stop: "Canada Water", time: "20:05", lineOut: "windrush", sharedOut: false },
          { stop: "Peckham Rye", time: "20:17" },
        ],
        friendsSummaryLine: "Sam arrives at Deptford at 20:12 — same time as travelling alone (£4.10)",
        itineraries: [
          {
            id: "A",
            name: "Alex",
            isYou: true,
            destination: "Peckham Rye",
            totalMinutes: 45,
            arrival: "20:17",
            extraTravelSentence: "2 minutes longer than travelling alone",
            fareInput: { farePence: 410, fareVerified: false, soloFarePence: null, soloFareVerified: false },
            legs: [
              {
                id: "a1",
                line: "central",
                lineLabel: "Central line",
                departTime: "19:32",
                arriveTime: "19:44",
                fromStop: "White City",
                toStop: "Bond Street",
                withNote: "With Sam",
                intermediateStops: ["Shepherd's Bush", "Holland Park", "Notting Hill Gate", "Queensway", "Lancaster Gate", "Marble Arch"],
                transferAfter: { text: "5 min walk to Jubilee line eastbound platform" },
              },
              {
                id: "a2",
                line: "jubilee",
                lineLabel: "Jubilee line",
                departTime: "19:49",
                arriveTime: "20:02",
                fromStop: "Bond Street",
                toStop: "Canada Water",
                withNote: "With Sam until London Bridge",
                socialEvent: {
                  title: "Sam gets off at London Bridge",
                  time: "19:58",
                  instruction: "Stay on your train · Continue to Canada Water",
                },
                intermediateStops: ["Green Park", "Westminster", "Waterloo", "Southwark", "London Bridge", "Bermondsey"],
                transferAfter: { text: "Tight 3-minute connection to Windrush line platform", tight: true },
              },
              {
                id: "a3",
                line: "windrush",
                lineLabel: "Windrush line",
                departTime: "20:05",
                arriveTime: "20:17",
                fromStop: "Canada Water",
                toStop: "Peckham Rye",
                intermediateStops: ["Surrey Quays", "Queens Road Peckham"],
              },
            ],
          },
          {
            id: "B",
            name: "Sam",
            destination: "Deptford",
            totalMinutes: 40,
            arrival: "20:12",
            extraTravelSentence: "Same time as travelling alone",
            fareInput: { farePence: 410, fareVerified: true, soloFarePence: 410, soloFareVerified: true },
            legs: [
              {
                id: "b1",
                line: "central",
                lineLabel: "Central line",
                departTime: "19:32",
                arriveTime: "19:44",
                fromStop: "White City",
                toStop: "Bond Street",
                withNote: "With Alex",
                intermediateStops: ["Shepherd's Bush", "Holland Park", "Notting Hill Gate", "Queensway", "Lancaster Gate", "Marble Arch"],
                transferAfter: { text: "5 min walk to Jubilee line eastbound platform" },
              },
              {
                id: "b2",
                line: "jubilee",
                lineLabel: "Jubilee line",
                departTime: "19:49",
                arriveTime: "19:58",
                fromStop: "Bond Street",
                toStop: "London Bridge",
                withNote: "With Alex",
                socialEvent: {
                  title: "Separate from Alex at London Bridge",
                  time: "19:58",
                  instruction: "Get off here · Alex stays on the Jubilee line",
                },
                intermediateStops: ["Green Park", "Westminster", "Waterloo", "Southwark"],
                transferAfter: { text: "8 min walk to National Rail Platform 3" },
              },
              {
                id: "b3",
                line: "southeastern",
                lineLabel: "Southeastern",
                departTime: "20:06",
                arriveTime: "20:12",
                fromStop: "London Bridge",
                toStop: "Deptford",
                intermediateStops: ["Direct train — no intermediate stops"],
              },
            ],
          },
        ],
      },
      {
        id: "s1-fastest",
        category: "Fastest",
        displayLabel: "Fastest",
        totalJourneyMin: 43,
        togetherMin: 12,
        extraMinutes: 0,
        extraTravelLine: "Same time as travelling alone",
        extraTravelShort: "No extra travel",
        yourFareInput: { farePence: 410, fareVerified: false, soloFarePence: null, soloFareVerified: false },
        transportSummary: {
          lines: [
            { id: "central", label: "Central" },
            { id: "jubilee", label: "Jubilee" },
            { id: "windrush", label: "Windrush" },
          ],
          complexityText: "3 trains · 2 changes · 6 min walking",
        },
        visualStops: [
          { stop: "White City", time: "19:32", lineOut: "central", sharedOut: true, tag: "With Sam" },
          { stop: "Bond Street", time: "19:44", lineOut: "jubilee", sharedOut: false, tag: "Separate" },
          { stop: "Canada Water", time: "20:03", lineOut: "windrush", sharedOut: false },
          { stop: "Peckham Rye", time: "20:15" },
        ],
        friendsSummaryLine: "Sam arrives at Deptford at 20:12 — same time as travelling alone (£4.10)",
        itineraries: [
          {
            id: "A",
            name: "Alex",
            isYou: true,
            destination: "Peckham Rye",
            totalMinutes: 43,
            arrival: "20:15",
            extraTravelSentence: "Same time as travelling alone",
            fareInput: { farePence: 410, fareVerified: false, soloFarePence: null, soloFareVerified: false },
            legs: [
              {
                id: "fa1",
                line: "central",
                lineLabel: "Central line",
                departTime: "19:32",
                arriveTime: "19:44",
                fromStop: "White City",
                toStop: "Bond Street",
                withNote: "With Sam",
                socialEvent: {
                  title: "Separate from Sam at Bond Street",
                  time: "19:44",
                  instruction: "Catch the earlier 19:46 Jubilee train",
                },
                intermediateStops: ["Shepherd's Bush", "Holland Park", "Notting Hill Gate", "Queensway", "Lancaster Gate", "Marble Arch"],
                transferAfter: { text: "2 min walk to Jubilee line eastbound" },
              },
              {
                id: "fa2",
                line: "jubilee",
                lineLabel: "Jubilee line",
                departTime: "19:46",
                arriveTime: "19:59",
                fromStop: "Bond Street",
                toStop: "Canada Water",
                intermediateStops: ["Green Park", "Westminster", "Waterloo", "Southwark", "London Bridge", "Bermondsey"],
                transferAfter: { text: "4 min walk to Windrush line platform" },
              },
              {
                id: "fa3",
                line: "windrush",
                lineLabel: "Windrush line",
                departTime: "20:03",
                arriveTime: "20:15",
                fromStop: "Canada Water",
                toStop: "Peckham Rye",
                intermediateStops: ["Surrey Quays", "Queens Road Peckham"],
              },
            ],
          },
          {
            id: "B",
            name: "Sam",
            destination: "Deptford",
            totalMinutes: 40,
            arrival: "20:12",
            extraTravelSentence: "Same time as travelling alone",
            fareInput: { farePence: 410, fareVerified: true, soloFarePence: 410, soloFareVerified: true },
            legs: [
              {
                id: "fb1",
                line: "central",
                lineLabel: "Central line",
                departTime: "19:32",
                arriveTime: "19:44",
                fromStop: "White City",
                toStop: "Bond Street",
                withNote: "With Alex",
                intermediateStops: ["Shepherd's Bush", "Holland Park", "Notting Hill Gate", "Queensway", "Lancaster Gate", "Marble Arch"],
                transferAfter: { text: "5 min walk to Jubilee line eastbound" },
              },
              {
                id: "fb2",
                line: "jubilee",
                lineLabel: "Jubilee line",
                departTime: "19:49",
                arriveTime: "19:58",
                fromStop: "Bond Street",
                toStop: "London Bridge",
                intermediateStops: ["Green Park", "Westminster", "Waterloo", "Southwark"],
                transferAfter: { text: "8 min walk to National Rail Platform 3" },
              },
              {
                id: "fb3",
                line: "southeastern",
                lineLabel: "Southeastern",
                departTime: "20:06",
                arriveTime: "20:12",
                fromStop: "London Bridge",
                toStop: "Deptford",
                intermediateStops: ["Direct train — no intermediate stops"],
              },
            ],
          },
        ],
      },
      {
        id: "s1-cheapest",
        category: "Cheapest",
        displayLabel: "Cheapest",
        totalJourneyMin: 60,
        togetherMin: 34,
        extraMinutes: 19,
        extraTravelLine: "19 minutes longer than travelling alone",
        extraTravelShort: "19 min extra travel",
        yourFareInput: { farePence: 175, fareVerified: true, soloFarePence: 340, soloFareVerified: true },
        transportSummary: {
          lines: [
            { id: "bus", label: "Bus 148" },
            { id: "bus", label: "Bus 63" },
          ],
          complexityText: "2 buses · 1 change · 4 min walking",
        },
        visualStops: [
          { stop: "White City", time: "19:34", lineOut: "bus", sharedOut: true, tag: "With Sam" },
          { stop: "Elephant & Castle", time: "20:08", lineOut: "bus", sharedOut: false, tag: "Separate" },
          { stop: "Peckham Rye", time: "20:34" },
        ],
        friendsSummaryLine: "Sam arrives at Deptford at 20:30 — £1.75 (saves £2.35 vs solo rail)",
        itineraries: [
          {
            id: "A",
            name: "Alex",
            isYou: true,
            destination: "Peckham Rye",
            totalMinutes: 60,
            arrival: "20:34",
            extraTravelSentence: "19 minutes longer than travelling alone",
            fareInput: { farePence: 175, fareVerified: true, soloFarePence: 340, soloFareVerified: true },
            legs: [
              {
                id: "ca1",
                line: "bus",
                lineLabel: "Bus 148",
                departTime: "19:34",
                arriveTime: "20:08",
                fromStop: "White City",
                toStop: "Elephant & Castle",
                withNote: "With Sam",
                socialEvent: {
                  title: "Separate from Sam at Elephant & Castle",
                  time: "20:08",
                  instruction: "Cross Newington Butts to Stop R for Bus 63",
                },
                intermediateStops: ["Shepherd's Bush", "Notting Hill Gate", "Marble Arch", "Victoria", "Westminster Bridge"],
                transferAfter: { text: "4 min walk to Stop R (Hopper fare included)" },
              },
              {
                id: "ca2",
                line: "bus",
                lineLabel: "Bus 63",
                departTime: "20:14",
                arriveTime: "20:34",
                fromStop: "Elephant & Castle",
                toStop: "Peckham Rye",
                intermediateStops: ["Old Kent Road", "Peckham High Street"],
              },
            ],
          },
          {
            id: "B",
            name: "Sam",
            destination: "Deptford",
            totalMinutes: 56,
            arrival: "20:30",
            extraTravelSentence: "18 minutes longer than travelling alone",
            fareInput: { farePence: 175, fareVerified: true, soloFarePence: 410, soloFareVerified: true },
            legs: [
              {
                id: "cb1",
                line: "bus",
                lineLabel: "Bus 148",
                departTime: "19:34",
                arriveTime: "20:08",
                fromStop: "White City",
                toStop: "Elephant & Castle",
                withNote: "With Alex",
                intermediateStops: ["Shepherd's Bush", "Notting Hill Gate", "Marble Arch", "Victoria", "Westminster Bridge"],
                transferAfter: { text: "3 min walk to Stop S for Bus 453" },
              },
              {
                id: "cb2",
                line: "bus",
                lineLabel: "Bus 453",
                departTime: "20:13",
                arriveTime: "20:30",
                fromStop: "Elephant & Castle",
                toStop: "Deptford",
                intermediateStops: ["Old Kent Road", "New Cross Gate", "Deptford Bridge"],
              },
            ],
          },
        ],
      },
      {
        id: "s1-max",
        category: "Most time together",
        displayLabel: "Most time together",
        totalJourneyMin: 56,
        togetherMin: 40,
        extraMinutes: 15,
        extraTravelLine: "15 minutes longer than travelling alone",
        extraTravelShort: "15 min extra travel",
        yourFareInput: { farePence: 175, fareVerified: true, soloFarePence: 340, soloFareVerified: true },
        transportSummary: {
          lines: [
            { id: "bus", label: "Bus 148" },
            { id: "bus", label: "Bus 171" },
            { id: "bus", label: "Bus 36" },
          ],
          complexityText: "3 buses · 2 changes · 5 min walking",
        },
        visualStops: [
          { stop: "White City", time: "19:34", lineOut: "bus", sharedOut: true, tag: "With Sam" },
          { stop: "Elephant & Castle", time: "20:12", lineOut: "bus", sharedOut: true },
          { stop: "New Cross Gate", time: "20:20", lineOut: "bus", sharedOut: false, tag: "Separate" },
          { stop: "Peckham Rye", time: "20:30" },
        ],
        friendsSummaryLine: "Sam arrives at Deptford at 20:31 — £1.75 (saves £2.35 vs solo rail)",
        itineraries: [
          {
            id: "A",
            name: "Alex",
            isYou: true,
            destination: "Peckham Rye",
            totalMinutes: 56,
            arrival: "20:30",
            extraTravelSentence: "15 minutes longer than travelling alone",
            fareInput: { farePence: 175, fareVerified: true, soloFarePence: 340, soloFareVerified: true },
            legs: [
              {
                id: "ma1",
                line: "bus",
                lineLabel: "Bus 148",
                departTime: "19:34",
                arriveTime: "20:08",
                fromStop: "White City",
                toStop: "Elephant & Castle",
                withNote: "With Sam",
                intermediateStops: ["Shepherd's Bush", "Notting Hill Gate", "Marble Arch", "Victoria"],
                transferAfter: { text: "3 min walk to Bus 171 (with Sam)" },
              },
              {
                id: "ma2",
                line: "bus",
                lineLabel: "Bus 171",
                departTime: "20:12",
                arriveTime: "20:20",
                fromStop: "Elephant & Castle",
                toStop: "New Cross Gate",
                withNote: "With Sam",
                socialEvent: {
                  title: "Separate from Sam at New Cross Gate",
                  time: "20:20",
                  instruction: "Change to Bus 36 for Peckham Rye",
                },
                intermediateStops: ["Old Kent Road", "Queens Road"],
                transferAfter: { text: "2 min walk to Stop M" },
              },
              {
                id: "ma3",
                line: "bus",
                lineLabel: "Bus 36",
                departTime: "20:23",
                arriveTime: "20:30",
                fromStop: "New Cross Gate",
                toStop: "Peckham Rye",
                intermediateStops: ["Queens Road Peckham"],
              },
            ],
          },
          {
            id: "B",
            name: "Sam",
            destination: "Deptford",
            totalMinutes: 57,
            arrival: "20:31",
            extraTravelSentence: "19 minutes longer than travelling alone",
            fareInput: { farePence: 175, fareVerified: true, soloFarePence: 410, soloFareVerified: true },
            legs: [
              {
                id: "mb1",
                line: "bus",
                lineLabel: "Bus 148",
                departTime: "19:34",
                arriveTime: "20:08",
                fromStop: "White City",
                toStop: "Elephant & Castle",
                withNote: "With Alex",
                intermediateStops: ["Shepherd's Bush", "Notting Hill Gate", "Marble Arch", "Victoria"],
                transferAfter: { text: "3 min walk to Bus 171 (with Alex)" },
              },
              {
                id: "mb2",
                line: "bus",
                lineLabel: "Bus 171",
                departTime: "20:12",
                arriveTime: "20:20",
                fromStop: "Elephant & Castle",
                toStop: "New Cross Gate",
                withNote: "With Alex",
                intermediateStops: ["Old Kent Road", "Queens Road"],
                transferAfter: { text: "2 min walk to Bus 453" },
              },
              {
                id: "mb3",
                line: "bus",
                lineLabel: "Bus 453",
                departTime: "20:24",
                arriveTime: "20:31",
                fromStop: "New Cross Gate",
                toStop: "Deptford",
                intermediateStops: ["New Cross", "Deptford Bridge"],
              },
            ],
          },
        ],
      },
    ],
    activeNav: {
      title: "Your journey home",
      arrivalTime: "20:17",
      remainingText: "24 min left",
      lineId: "jubilee",
      lineDirection: "Jubilee line · Eastbound",
      instruction: "Stay on the train",
      nextStop: "Next stop: Southwark",
      nextStopEta: "1 minute away",
      companionLabel: "With Sam",
      milestoneLabel: "Separate at London Bridge",
      milestoneEta: "3 min",
      afterHeader: "After Sam gets off",
      afterAction: "Continue to Canada Water",
      disruption: {
        headline: "Sam is 4 minutes behind",
        question: "Wait for Sam at London Bridge?",
        waitDelta: "5 min later",
        waitHome: "Home at 20:22",
        waitOutcome: "Rejoin Sam",
        contDelta: "On time",
        contHome: "Home at 20:17",
        contOutcome: "Travel separately",
        reassurance: "Sam still arrives at 20:12 either way.",
      },
    },
  },
  {
    id: "s2-converge",
    label: "4 meeting in Soho",
    routeTitle: "Stratford → Tottenham Court Rd",
    youId: "A",
    options: [
      {
        id: "s2-balanced",
        category: "Balanced",
        displayLabel: "Balanced",
        badgeText: "Recommended · Also cheapest",
        totalJourneyMin: 18,
        togetherMin: 14,
        extraMinutes: 2,
        extraTravelLine: "Only 2 minutes longer than travelling alone",
        extraTravelShort: "2 min extra travel",
        yourFareInput: { farePence: 340, fareVerified: true, soloFarePence: 340, soloFareVerified: true },
        transportSummary: {
          lines: [
            { id: "central", label: "Central" },
            { id: "elizabeth", label: "Elizabeth" },
          ],
          complexityText: "2 trains · 1 change · 3 min walking",
        },
        visualStops: [
          { stop: "Stratford", time: "18:45", lineOut: "central", sharedOut: false },
          { stop: "Mile End", time: "18:49", lineOut: "central", sharedOut: true, tag: "Maya joins" },
          { stop: "Bond Street", time: "19:01", lineOut: "elizabeth", sharedOut: true, tag: "Liam joins" },
          { stop: "Tottenham Ct Rd", time: "19:03" },
        ],
        friendsSummaryLine: "Maya & Liam arrive at 19:03 with you · Priya arrives directly at 19:04",
        itineraries: [
          {
            id: "A",
            name: "Alex",
            isYou: true,
            destination: "Tottenham Court Rd",
            totalMinutes: 18,
            arrival: "19:03",
            extraTravelSentence: "2 minutes longer than travelling alone",
            fareInput: { farePence: 340, fareVerified: true, soloFarePence: 340, soloFareVerified: true },
            legs: [
              {
                id: "s2a1",
                line: "central",
                lineLabel: "Central line",
                departTime: "18:45",
                arriveTime: "18:58",
                fromStop: "Stratford",
                toStop: "Bond Street",
                withNote: "Maya joins at Mile End",
                socialEvent: {
                  title: "Maya gets on at Mile End",
                  time: "18:49",
                  instruction: "Stay on your train · Travel together to Bond Street",
                },
                intermediateStops: ["Mile End", "Bethnal Green", "Liverpool Street", "Bank", "St. Paul's", "Chancery Lane", "Holborn", "Tottenham Court Rd", "Oxford Circus"],
                transferAfter: { text: "3 min walk to Elizabeth line eastbound to meet Liam" },
              },
              {
                id: "s2a2",
                line: "elizabeth",
                lineLabel: "Elizabeth line",
                departTime: "19:01",
                arriveTime: "19:03",
                fromStop: "Bond Street",
                toStop: "Tottenham Court Rd",
                withNote: "With Maya and Liam",
                intermediateStops: ["Direct — 1 stop"],
              },
            ],
          },
          {
            id: "M",
            name: "Maya",
            destination: "Tottenham Court Rd",
            totalMinutes: 14,
            arrival: "19:03",
            extraTravelSentence: "3 minutes longer than travelling alone",
            fareInput: { farePence: 310, fareVerified: true, soloFarePence: 310, soloFareVerified: true },
            legs: [
              {
                id: "s2m1",
                line: "central",
                lineLabel: "Central line",
                departTime: "18:49",
                arriveTime: "18:58",
                fromStop: "Mile End",
                toStop: "Bond Street",
                withNote: "Join Alex on board (leave 2 min later to sync)",
                intermediateStops: ["Bethnal Green", "Liverpool Street", "Bank", "Holborn", "Oxford Circus"],
                transferAfter: { text: "3 min walk to Elizabeth line (with Alex)" },
              },
              {
                id: "s2m2",
                line: "elizabeth",
                lineLabel: "Elizabeth line",
                departTime: "19:01",
                arriveTime: "19:03",
                fromStop: "Bond Street",
                toStop: "Tottenham Court Rd",
                withNote: "With Alex and Liam",
                intermediateStops: ["Direct — 1 stop"],
              },
            ],
          },
          {
            id: "L",
            name: "Liam",
            destination: "Tottenham Court Rd",
            totalMinutes: 11,
            arrival: "19:03",
            extraTravelSentence: "2 minutes longer than travelling alone",
            fareInput: { farePence: 310, fareVerified: true, soloFarePence: 310, soloFareVerified: true },
            legs: [
              {
                id: "s2l1",
                line: "elizabeth",
                lineLabel: "Elizabeth line",
                departTime: "18:55",
                arriveTime: "19:03",
                fromStop: "Paddington",
                toStop: "Tottenham Court Rd",
                socialEvent: {
                  title: "Alex and Maya board at Bond Street",
                  time: "19:01",
                  instruction: "Stay on your train · Finish together",
                },
                intermediateStops: ["Bond Street"],
              },
            ],
          },
          {
            id: "P",
            name: "Priya",
            destination: "Tottenham Court Rd",
            totalMinutes: 18,
            arrival: "19:04",
            extraTravelSentence: "Same time as travelling alone",
            fareInput: { farePence: 300, fareVerified: true, soloFarePence: 300, soloFareVerified: true },
            legs: [
              {
                id: "s2p1",
                line: "victoria",
                lineLabel: "Victoria line",
                departTime: "18:46",
                arriveTime: "18:59",
                fromStop: "Brixton",
                toStop: "Oxford Circus",
                intermediateStops: ["Stockwell", "Vauxhall", "Pimlico", "Victoria", "Green Park"],
                transferAfter: { text: "3 min walk to Central line eastbound" },
              },
              {
                id: "s2p2",
                line: "central",
                lineLabel: "Central line",
                departTime: "19:02",
                arriveTime: "19:04",
                fromStop: "Oxford Circus",
                toStop: "Tottenham Court Rd",
                intermediateStops: ["Direct — 1 stop"],
              },
            ],
          },
        ],
      },
      {
        id: "s2-fastest",
        category: "Fastest",
        displayLabel: "Fastest",
        totalJourneyMin: 15,
        togetherMin: 9,
        extraMinutes: 0,
        extraTravelLine: "Same time as travelling alone",
        extraTravelShort: "No extra travel",
        yourFareInput: { farePence: 340, fareVerified: true, soloFarePence: 340, soloFareVerified: true },
        transportSummary: {
          lines: [{ id: "central", label: "Central" }],
          complexityText: "1 train · direct · 0 min walking",
        },
        visualStops: [
          { stop: "Stratford", time: "18:45", lineOut: "central", sharedOut: false },
          { stop: "Mile End", time: "18:49", lineOut: "central", sharedOut: true, tag: "Maya joins" },
          { stop: "Tottenham Ct Rd", time: "19:00" },
        ],
        friendsSummaryLine: "Maya arrives at 19:00 with you · Liam 19:01 · Priya 19:04",
        itineraries: [],
      },
      {
        id: "s2-max",
        category: "Most time together",
        displayLabel: "Most time together",
        totalJourneyMin: 21,
        togetherMin: 18,
        extraMinutes: 6,
        extraTravelLine: "6 minutes longer than travelling alone",
        extraTravelShort: "6 min extra travel",
        yourFareInput: { farePence: 340, fareVerified: true, soloFarePence: 340, soloFareVerified: true },
        transportSummary: {
          lines: [{ id: "central", label: "Central" }],
          complexityText: "1 train · wait 4 min at Oxford Circus",
        },
        visualStops: [
          { stop: "Stratford", time: "18:45", lineOut: "central", sharedOut: false },
          { stop: "Mile End", time: "18:49", lineOut: "central", sharedOut: true, tag: "Maya joins" },
          { stop: "Oxford Circus", time: "19:01", lineOut: "central", sharedOut: true, tag: "All 4 meet" },
          { stop: "Tottenham Ct Rd", time: "19:06" },
        ],
        friendsSummaryLine: "All 4 friends ride the final stop together into Soho",
        itineraries: [],
      },
    ],
    activeNav: {
      title: "Heading to Soho",
      arrivalTime: "19:03",
      remainingText: "14 min left",
      lineId: "central",
      lineDirection: "Central line · Westbound",
      instruction: "Stay on the train",
      nextStop: "Next stop: Mile End",
      nextStopEta: "2 minutes away",
      companionLabel: "Maya waiting on platform",
      milestoneLabel: "Maya boards at Mile End",
      milestoneEta: "2 min",
      afterHeader: "Next meeting point",
      afterAction: "Change at Bond Street to meet Liam (19:01)",
      disruption: {
        headline: "Liam's train is 3 minutes late",
        question: "Wait for Liam at Bond Street?",
        waitDelta: "3 min later",
        waitHome: "Arrive at 19:06",
        waitOutcome: "Meet Liam",
        contDelta: "On time",
        contHome: "Arrive at 19:03",
        contOutcome: "Meet at Soho",
        reassurance: "Priya arrives directly at 19:04 either way.",
      },
    },
  },
];

for (const sc of NAV_SCENARIOS) {
  const base = sc.options[0].itineraries;
  for (const opt of sc.options) {
    if (opt.itineraries.length === 0) {
      opt.itineraries = base;
    }
  }
}
