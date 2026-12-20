/**
 * Real WGS84 [lng, lat] coordinates for public London stations used in Unison scenarios.
 */
export const LONDON_STATIONS: Record<string, [number, number]> = {
  "White City": [-0.2239, 51.5120],
  "Notting Hill Gate": [-0.1967, 51.5094],
  "Marble Arch": [-0.1586, 51.5136],
  "Bond Street": [-0.1494, 51.5142],
  "Oxford Circus": [-0.1415, 51.5152],
  "Tottenham Court Rd": [-0.1310, 51.5165],
  "Green Park": [-0.1428, 51.5067],
  "Westminster": [-0.1254, 51.5010],
  "Waterloo": [-0.1132, 51.5036],
  "Southwark": [-0.1051, 51.5040],
  "London Bridge": [-0.0865, 51.5055],
  "Bermondsey": [-0.0637, 51.4979],
  "Canada Water": [-0.0497, 51.4982],
  "Surrey Quays": [-0.0478, 51.4933],
  "Peckham Rye": [-0.0695, 51.4699],
  "Deptford": [-0.0264, 51.4787],
  "Elephant & Castle": [-0.1006, 51.4943],
  "Stratford": [-0.0042, 51.5416],
  "Mile End": [-0.0332, 51.5252],
  "Liverpool Street": [-0.0823, 51.5178],
  "Paddington": [-0.1759, 51.5154],
  "Brixton": [-0.1149, 51.4627],
  "Victoria": [-0.1439, 51.4965],
  "Charing Cross": [-0.1248, 51.5080],
  "Lewisham": [-0.0142, 51.4657],
};

export interface GeoSegment {
  id: string;
  coords: [number, number][];
  mode: string;
  color: string;
  shared: boolean;
  travellers: string[];
  label?: string;
}

export interface GeoMarker {
  id: string;
  coord: [number, number];
  kind: "split" | "join" | "together-pill" | "traveller-dest" | "live";
  title: string;
  subtitle?: string;
  travellers: string[];
  color?: string;
}

const pt = (name: string): [number, number] => LONDON_STATIONS[name] ?? [-0.1276, 51.5074];

export function buildGeoForScenario(
  scenarioId: string,
  category: string
): { segments: GeoSegment[]; markers: GeoMarker[] } {
  if (scenarioId === "s1-split") {
    if (category === "Cheapest") {
      return {
        segments: [
          {
            id: "g-c1",
            coords: [pt("White City"), pt("Notting Hill Gate"), pt("Marble Arch"), pt("Westminster"), pt("Elephant & Castle")],
            mode: "bus",
            color: "#D12026",
            shared: true,
            travellers: ["A", "B"],
          },
          {
            id: "g-c2",
            coords: [pt("Elephant & Castle"), pt("Peckham Rye")],
            mode: "bus",
            color: "#1A56DB",
            shared: false,
            travellers: ["A"],
          },
          {
            id: "g-c3",
            coords: [pt("Elephant & Castle"), pt("Deptford")],
            mode: "bus",
            color: "#0F766E",
            shared: false,
            travellers: ["B"],
          },
        ],
        markers: [
          { id: "m-c-t", coord: pt("Marble Arch"), kind: "together-pill", title: "34 min together", travellers: ["A", "B"] },
          { id: "m-c-s", coord: pt("Elephant & Castle"), kind: "split", title: "Split · Elephant", subtitle: "20:08", travellers: ["A", "B"] },
          { id: "m-c-a", coord: pt("Peckham Rye"), kind: "traveller-dest", title: "Alex · 20:34", travellers: ["A"] },
          { id: "m-c-b", coord: pt("Deptford"), kind: "traveller-dest", title: "Sam · 20:30", travellers: ["B"] },
        ],
      };
    }

    if (category === "Fastest") {
      return {
        segments: [
          {
            id: "g-f1",
            coords: [pt("White City"), pt("Notting Hill Gate"), pt("Marble Arch"), pt("Bond Street")],
            mode: "central",
            color: "#E32017",
            shared: true,
            travellers: ["A", "B"],
          },
          {
            id: "g-f2",
            coords: [pt("Bond Street"), pt("Green Park"), pt("Waterloo"), pt("London Bridge"), pt("Canada Water"), pt("Peckham Rye")],
            mode: "jubilee",
            color: "#1A56DB",
            shared: false,
            travellers: ["A"],
          },
          {
            id: "g-f3",
            coords: [pt("Bond Street"), pt("Westminster"), pt("London Bridge"), pt("Deptford")],
            mode: "southeastern",
            color: "#0F766E",
            shared: false,
            travellers: ["B"],
          },
        ],
        markers: [
          { id: "m-f-t", coord: pt("Notting Hill Gate"), kind: "together-pill", title: "12 min together", travellers: ["A", "B"] },
          { id: "m-f-s", coord: pt("Bond Street"), kind: "split", title: "Split · Bond St", subtitle: "19:44", travellers: ["A", "B"] },
          { id: "m-f-a", coord: pt("Peckham Rye"), kind: "traveller-dest", title: "Alex · 20:15", travellers: ["A"] },
          { id: "m-f-b", coord: pt("Deptford"), kind: "traveller-dest", title: "Sam · 20:12", travellers: ["B"] },
        ],
      };
    }

    if (category === "Max Together") {
      return {
        segments: [
          {
            id: "g-m1",
            coords: [pt("White City"), pt("Notting Hill Gate"), pt("Marble Arch"), pt("Westminster"), pt("Elephant & Castle"), pt("Surrey Quays")],
            mode: "bus",
            color: "#D12026",
            shared: true,
            travellers: ["A", "B"],
          },
          {
            id: "g-m2",
            coords: [pt("Surrey Quays"), pt("Peckham Rye")],
            mode: "bus",
            color: "#1A56DB",
            shared: false,
            travellers: ["A"],
          },
          {
            id: "g-m3",
            coords: [pt("Surrey Quays"), pt("Deptford")],
            mode: "bus",
            color: "#0F766E",
            shared: false,
            travellers: ["B"],
          },
        ],
        markers: [
          { id: "m-m-t", coord: pt("Elephant & Castle"), kind: "together-pill", title: "40 min together", travellers: ["A", "B"] },
          { id: "m-m-s", coord: pt("Surrey Quays"), kind: "split", title: "Split · New Cross Gate", subtitle: "20:20", travellers: ["A", "B"] },
          { id: "m-m-a", coord: pt("Peckham Rye"), kind: "traveller-dest", title: "Alex · 20:30", travellers: ["A"] },
          { id: "m-m-b", coord: pt("Deptford"), kind: "traveller-dest", title: "Sam · 20:31", travellers: ["B"] },
        ],
      };
    }

    // Balanced S1
    return {
      segments: [
        {
          id: "g-b1",
          coords: [pt("White City"), pt("Notting Hill Gate"), pt("Marble Arch"), pt("Bond Street")],
          mode: "central",
          color: "#E32017",
          shared: true,
          travellers: ["A", "B"],
        },
        {
          id: "g-b2",
          coords: [pt("Bond Street"), pt("Green Park"), pt("Westminster"), pt("Waterloo"), pt("Southwark"), pt("London Bridge")],
          mode: "jubilee",
          color: "#7C8692",
          shared: true,
          travellers: ["A", "B"],
        },
        {
          id: "g-b3",
          coords: [pt("London Bridge"), pt("Deptford")],
          mode: "southeastern",
          color: "#0F766E",
          shared: false,
          travellers: ["B"],
        },
        {
          id: "g-b4",
          coords: [pt("London Bridge"), pt("Bermondsey"), pt("Canada Water"), pt("Surrey Quays"), pt("Peckham Rye")],
          mode: "windrush",
          color: "#1A56DB",
          shared: false,
          travellers: ["A"],
        },
      ],
      markers: [
        { id: "m-b-t", coord: pt("Westminster"), kind: "together-pill", title: "21 min together", travellers: ["A", "B"] },
        { id: "m-b-s", coord: pt("London Bridge"), kind: "split", title: "Split · London Bridge", subtitle: "19:58", travellers: ["A", "B"] },
        { id: "m-b-a", coord: pt("Peckham Rye"), kind: "traveller-dest", title: "Alex · 20:17", travellers: ["A"] },
        { id: "m-b-b", coord: pt("Deptford"), kind: "traveller-dest", title: "Sam · 20:12", travellers: ["B"] },
      ],
    };
  }

  if (scenarioId === "s2-converge") {
    return {
      segments: [
        { id: "g2-1", coords: [pt("Stratford"), pt("Mile End")], mode: "central", color: "#1A56DB", shared: false, travellers: ["A"] },
        { id: "g2-2", coords: [pt("Mile End"), pt("Liverpool Street"), pt("Tottenham Court Rd"), pt("Bond Street")], mode: "central", color: "#E32017", shared: true, travellers: ["A", "M"] },
        { id: "g2-3", coords: [pt("Paddington"), pt("Bond Street")], mode: "elizabeth", color: "#0F766E", shared: false, travellers: ["L"] },
        { id: "g2-4", coords: [pt("Bond Street"), pt("Tottenham Court Rd")], mode: "elizabeth", color: "#6950A1", shared: true, travellers: ["A", "M", "L"] },
        { id: "g2-5", coords: [pt("Brixton"), pt("Victoria"), pt("Oxford Circus"), pt("Tottenham Court Rd")], mode: "victoria", color: "#7C3AED", shared: false, travellers: ["P"] },
      ],
      markers: [
        { id: "m2-j1", coord: pt("Mile End"), kind: "join", title: "Join · Mile End", subtitle: "18:49 · Alex + Maya", travellers: ["A", "M"] },
        { id: "m2-j2", coord: pt("Bond Street"), kind: "join", title: "Join · Bond St", subtitle: "19:01 · + Liam", travellers: ["A", "M", "L"] },
        { id: "m2-d", coord: pt("Tottenham Court Rd"), kind: "together-pill", title: "All 4 meet · 19:04", travellers: ["A", "M", "L", "P"] },
        { id: "m2-p", coord: pt("Brixton"), kind: "traveller-dest", title: "Priya · Direct", travellers: ["P"] },
      ],
    };
  }

  // Scenario 3: Live active trip + missed train
  return {
    segments: [
      { id: "g3-1", coords: [pt("Bond Street"), pt("Green Park"), pt("Westminster"), pt("Waterloo"), pt("Southwark"), pt("London Bridge")], mode: "jubilee", color: "#7C8692", shared: true, travellers: ["A", "B"] },
      { id: "g3-2", coords: [pt("London Bridge"), pt("Canada Water"), pt("Peckham Rye")], mode: "windrush", color: "#1A56DB", shared: false, travellers: ["A"] },
      { id: "g3-3", coords: [pt("London Bridge"), pt("Deptford")], mode: "southeastern", color: "#0F766E", shared: false, travellers: ["B"] },
      { id: "g3-4", coords: [pt("Charing Cross"), pt("Waterloo"), pt("London Bridge"), pt("Lewisham")], mode: "southeastern", color: "#B45309", shared: false, travellers: ["C"] },
    ],
    markers: [
      { id: "m3-a", coord: pt("Waterloo"), kind: "live", title: "Alex · Aboard Jubilee", subtitle: "Next: Southwark (1m)", travellers: ["A"] },
      { id: "m3-b", coord: pt("Bond Street"), kind: "live", title: "Sam · 4m behind", subtitle: "Boarding 19:54", travellers: ["B"] },
      { id: "m3-c", coord: pt("Charing Cross"), kind: "live", title: "Leo · Unaffected", subtitle: "On time", travellers: ["C"] },
      { id: "m3-s", coord: pt("London Bridge"), kind: "split", title: "Meet or split?", subtitle: "19:58", travellers: ["A", "B"] },
    ],
  };
}
