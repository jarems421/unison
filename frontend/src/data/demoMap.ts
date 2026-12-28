import { paths as p } from "./demoShapes";
import type { LineId } from "./humanScenarios";

type Point = [number, number];
const end = (line: Point[]) => line[line.length - 1];
const leg = (coords: Point[], mode: LineId, ...travellers: string[]) => ({
  coords,
  mode,
  travellers,
  shared: travellers.length > 1,
});

const rail = [
  leg(p.whiteCity, "central", "A", "B"),
  leg(p.canada, "jubilee", "A"),
  leg(p.windrush, "windrush", "A"),
  leg(p.deptford, "southeastern", "B"),
];
const bus = [leg(p.bus148, "bus", "A", "B"), leg(p.rye, "bus", "A")];
const soho = [leg(p.stratford, "central", "A"), leg(p.mileEnd, "central", "A", "M")];

export function demoMap(id: string) {
  const segments: Record<string, ReturnType<typeof leg>[]> = {
    "s1-balanced": [...rail, leg(p.jubilee, "jubilee", "A", "B")],
    // Different departures follow the same track.
    "s1-fastest": [...rail, leg(p.jubilee, "jubilee", "A"), leg(p.jubilee, "jubilee", "B")],
    "s1-cheapest": [...bus, leg(p.bus63, "bus", "A"), leg(p.bus453, "bus", "B")],
    "s1-max": [...bus, leg(p.bus63, "bus", "A", "B"), leg(p.bus177, "bus", "B")],
    "s2-balanced": [
      ...soho,
      leg(p.oxford, "central", "A", "M"),
      leg(p.bond, "central", "A", "M"),
      leg(p.paddington, "elizabeth", "L"),
      leg(p.elizabeth, "elizabeth", "A", "M", "L"),
      leg(p.victoria, "victoria", "P"),
      leg(p.east, "central", "P"),
    ],
    "s2-fastest": soho,
    "s2-max": [
      ...soho,
      leg(p.oxford, "central", "A", "M"),
      leg(p.east, "central", "A", "M", "L", "P"),
    ],
  };
  const stations: Record<string, Point> = {
    "White City": p.whiteCity[0],
    "Bond Street": id === "s2-balanced" ? p.elizabeth[0] : end(p.whiteCity),
    "London Bridge": end(p.jubilee),
    "Peckham Rye": end(p.windrush),
    Deptford: end(p.deptford),
    "White City Bus Station": p.bus148[0],
    "Elephant & Castle": end(p.bus148),
    "Peckham Post Office": end(p.bus63),
    "Deptford Bridge": end(id === "s1-max" ? p.bus177 : p.bus453),
    Waterloo: p.waterloo[0],
    Westminster: p.westminster[0],
    Stratford: p.stratford[0],
    "Mile End": p.mileEnd[0],
    "Oxford Circus": end(p.oxford),
    Paddington: p.paddington[0],
    Brixton: p.victoria[0],
    "Tottenham Court Rd": end(
      id === "s2-balanced" ? p.elizabeth : id === "s2-max" ? p.east : p.mileEnd,
    ),
  };
  if (id === "s1-cheapest" || id === "s1-max") stations["Peckham Rye"] = end(p.rye);
  return { segments: segments[id], stations };
}
