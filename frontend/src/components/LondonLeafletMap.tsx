import React, { useEffect, useRef } from "react";
import { LocateFixed } from "lucide-react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { demoMap } from "../data/demoMap";
import type { PlanOption } from "../data/navigationData";
import { LINES, LineId } from "../data/humanScenarios";

export type AppExperience = "plan" | "navigate" | "details";

interface LondonLeafletMapProps {
  scenarioId: string;
  option: PlanOption;
  experience: AppExperience;
  selectedPersonId: string;
  disruptionActive?: boolean;
  accentColor: string;
}

export const ARCGIS_TOPO_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}";

export const ATTRIBUTION = 'Tiles © Esri · Routes © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>';

function lineColorForMode(mode: string, fallback: string): string {
  const key = mode as LineId;
  return LINES[key]?.color ?? fallback;
}

export const LondonLeafletMap: React.FC<LondonLeafletMapProps> = ({
  scenarioId,
  option,
  experience,
  selectedPersonId,
  disruptionActive = false,
  accentColor,
}) => {
  const category = option.category;
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const routeLayerRef = useRef<L.LayerGroup | null>(null);

  const [frame, setFrame] = React.useState(0);
  const refit = () => setFrame((n) => n + 1);

  useEffect(() => {
    if (!containerRef.current) return;

    const map = L.map(containerRef.current, {
      center: [51.505, -0.105],
      zoom: 13,
      zoomControl: false,
      zoomSnap: 0.1,
      minZoom: 9,
    });

    L.tileLayer(ARCGIS_TOPO_URL, {
      maxZoom: 18,
      attribution: ATTRIBUTION,
    }).addTo(map);

    map.attributionControl.setPrefix(false);
    L.control.zoom({ position: "bottomright" }).addTo(map);
    const observer = new ResizeObserver(refit);
    observer.observe(containerRef.current);
    const routeGroup = L.layerGroup().addTo(map);
    mapRef.current = map;
    routeLayerRef.current = routeGroup;

    return () => {
      observer.disconnect();
      map.remove();
      mapRef.current = null;
      routeLayerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const group = routeLayerRef.current;
    if (!map || !group) return;

    map.invalidateSize({ animate: false });
    group.clearLayers();

    const { segments, stations } = demoMap(option.id);
    const bus = option.transportSummary.lines[0].id === "bus";
    const maxTogether = category === "Most time together";
    const focusBounds = L.latLngBounds([]);

    // 1. Friends' individual routes (quiet dashed TfL colours)
    segments
      .filter((s) => !s.shared && !s.travellers.includes(selectedPersonId))
      .forEach((seg) => {
        const latlngs = seg.coords.map(([lng, lat]) => L.latLng(lat, lng));
        latlngs.forEach((ll) => focusBounds.extend(ll));
        const col = lineColorForMode(seg.mode, "#64748B");

        L.polyline(latlngs, {
          smoothFactor: 0.35,
          color: "#FFFFFF",
          weight: 5,
          opacity: 0.72,
          lineCap: "round",
        }).addTo(group);

        L.polyline(latlngs, {
          smoothFactor: 0.35,
          color: col,
          weight: 3,
          dashArray: "5 6",
          opacity: 0.68,
          lineCap: "round",
        }).addTo(group);
      });

    // 2. Selected person's (Your) individual route (crisp solid TfL colour)
    segments
      .filter((s) => !s.shared && s.travellers.includes(selectedPersonId))
      .forEach((seg) => {
        const latlngs = seg.coords.map(([lng, lat]) => L.latLng(lat, lng));
        latlngs.forEach((ll) => focusBounds.extend(ll));
        const col = lineColorForMode(seg.mode, accentColor);

        L.polyline(latlngs, {
          color: "#FFFFFF",
          smoothFactor: 0.35,
          weight: 7.5,
          opacity: 0.96,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(group);

        L.polyline(latlngs, {
          smoothFactor: 0.35,
          color: col,
          weight: 4.5,
          opacity: 0.98,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(group);
      });

    // 3. Shared corridor (boldest solid TfL-coloured trunk)
    segments
      .filter((s) => s.shared)
      .forEach((seg) => {
        const latlngs = seg.coords.map(([lng, lat]) => L.latLng(lat, lng));
        latlngs.forEach((ll) => focusBounds.extend(ll));
        const col = lineColorForMode(seg.mode, accentColor);

        L.polyline(latlngs, {
          color: "#FFFFFF",
          smoothFactor: 0.35,
          weight: 11,
          opacity: 0.98,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(group);

        L.polyline(latlngs, {
          smoothFactor: 0.35,
          color: col,
          weight: 6.5,
          opacity: 1,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(group);
      });

    // Helper for crisp non-overlapping named pins that never clip screen edges
    const addLabelPin = (
      coord: [number, number],
      html: string,
      anchorY = 26,
      align: "center" | "left" | "right" = "center",
    ) => {
      const alignedHtml = `<div class="lf-align-${align}">${html}</div>`;
      const icon = L.divIcon({
        className: "lf-marker-wrap",
        html: alignedHtml,
        iconSize: [0, 0],
        iconAnchor: [0, anchorY],
      });
      L.marker([coord[1], coord[0]], { icon, interactive: false }).addTo(group);
    };

    // 4. Experience-specific markers & closer geographic framing
    if (experience === "navigate") {
      if (scenarioId === "s2-converge") {
        const mayaPos = stations["Mile End"];
        const liamPos = stations["Bond Street"];
        const destPos = stations["Tottenham Court Rd"];

        L.marker([mayaPos[1], mayaPos[0]], {
          icon: L.divIcon({
            className: "lf-marker-wrap",
            html: `<div class="lf-you-pulse is-maya"><span class="lf-you-core"></span></div>`,
            iconSize: [24, 24],
            iconAnchor: [12, 12],
          }),
          interactive: false,
        }).addTo(group);

        addLabelPin(
          mayaPos,
          `<div class="lf-friend-tag is-you"><span>Maya waiting · Mile End</span></div>`,
          45,
          "right",
        );

        addLabelPin(
          liamPos,
          `<div class="lf-friend-tag"><span class="lf-dot-sm" style="background:#6950A1"></span><span>${
            disruptionActive ? "Liam · 3 min late" : "Liam · Bond St 19:01"
          }</span></div>`,
          45,
          "left",
        );

        const navBounds = L.latLngBounds([
          [mayaPos[1], mayaPos[0]],
          [liamPos[1], liamPos[0]],
          [destPos[1], destPos[0]],
        ]);
        map.fitBounds(navBounds, {
          paddingTopLeft: [48, 66],
          paddingBottomRight: [48, 32],
          maxZoom: 13.6,
          animate: false,
        });
        return;
      }

      // Active navigation for S1 (Waterloo → Southwark → London Bridge)
      const youPos = stations["Waterloo"];
      const splitPos = stations["London Bridge"];
      const samBehindPos = stations["Westminster"];

      L.marker([youPos[1], youPos[0]], {
        icon: L.divIcon({
          className: "lf-marker-wrap",
          html: `<div class="lf-you-pulse"><span class="lf-you-core"></span></div>`,
          iconSize: [24, 24],
          iconAnchor: [12, 12],
        }),
        interactive: false,
      }).addTo(group);

      addLabelPin(
        youPos,
        `<div class="lf-friend-tag is-you"><span>${
          disruptionActive ? "You · Jubilee" : "You & Sam · Jubilee"
        }</span></div>`,
        -12,
        "left",
      );

      if (disruptionActive) {
        L.circleMarker([samBehindPos[1], samBehindPos[0]], {
          radius: 6,
          color: "#FFFFFF",
          weight: 2.5,
          fillColor: "#0F766E",
          fillOpacity: 1,
        }).addTo(group);
        addLabelPin(
          samBehindPos,
          `<div class="lf-friend-tag"><span class="lf-dot-sm" style="background:#0F766E"></span><span>Sam · 4 min behind</span></div>`,
          -46,
          "left",
        );
      }

      L.circleMarker([splitPos[1], splitPos[0]], {
        radius: 6,
        color: "#0F172A",
        weight: 2.5,
        fillColor: "#FFFFFF",
        fillOpacity: 1,
      }).addTo(group);
      addLabelPin(
        splitPos,
        `<div class="lf-station-tag"><span class="lf-station-dot" style="background:${accentColor}"></span><span>Separate · London Bridge</span></div>`,
        43,
        "right",
      );

      const navBounds = L.latLngBounds([
        [youPos[1], youPos[0]],
        [splitPos[1], splitPos[0]],
        ...(disruptionActive ? [[samBehindPos[1], samBehindPos[0]] as [number, number]] : []),
      ]);
      map.fitBounds(navBounds, {
        paddingTopLeft: [52, 66],
        paddingBottomRight: [52, 36],
        maxZoom: 14.2,
        animate: false,
      });
      return;
    }

    const compact = map.getSize().x < 680 || map.getSize().y < 350;
    const tight = map.getSize().y < 285;
    const pin = (
      station: string,
      label: string,
      side: "left" | "right" | "center",
      below = false,
      dark = false,
    ) => {
      const [lng, lat] = stations[station];
      L.circleMarker([lat, lng], {
        radius: dark ? 7 : 5,
        color: "#22221e",
        weight: 3,
        fillColor: "#fff",
        fillOpacity: 1,
        interactive: false,
      }).addTo(group);
      if (!label) return;
      addLabelPin(
        [lng, lat],
        `<div class="lf-station-tag ${dark ? "highlight" : ""}">${label}</div>`,
        below ? -12 : 42,
        side,
      );
    };

    if (scenarioId === "s1-split") {
      pin(
        bus ? "White City Bus Station" : "White City",
        tight && bus ? "" : bus && !compact ? "White City Bus Station" : "White City",
        "left",
        compact && (category === "Fastest" || (tight && category === "Balanced")),
      );
      const split = option.visualStops.find((stop) => stop.tag === "Separate");
      if (split) {
        const station = split.stop;
        pin(
          station,
          tight && category === "Cheapest"
            ? "Elephant"
            : compact
              ? station
              : `Split at ${station} · ${split.time}`,
          maxTogether ? "right" : "center",
          false,
          true,
        );
      }
      pin(
        bus ? "Deptford Bridge" : "Deptford",
        compact ? "Sam" : bus ? "Sam · Deptford Bridge" : "Sam · Deptford",
        compact ? "left" : "center",
        compact,
      );
      pin("Peckham Rye", compact ? "You" : "You · Peckham Rye", "right", true);
    } else {
      pin("Stratford", tight && category === "Balanced" ? "" : "Stratford", "right");
      pin("Mile End", "Maya joins", "right", true, true);
      if (category === "Balanced") {
        pin("Paddington", "Liam", "right");
        pin("Brixton", "Priya", "center", true);
        if (!compact) pin("Bond Street", "Liam joins", "left", true, true);
      } else if (maxTogether) {
        pin("Oxford Circus", "All 4 meet", "left", true, true);
      }
      pin("Tottenham Court Rd", tight && category === "Balanced" ? "" : "Soho", "left");
    }

    if (focusBounds.isValid()) {
      map.fitBounds(focusBounds, {
        paddingTopLeft: [
          scenarioId === "s2-converge" && category === "Balanced" ? 55 : compact ? 26 : 70,
          experience === "details" ? 88 : 60,
        ],
        paddingBottomRight: [compact ? 50 : 105, compact ? 72 : 110],
        maxZoom: 14,
        animate: false,
      });
    }
  }, [
    scenarioId,
    option,
    category,
    experience,
    selectedPersonId,
    disruptionActive,
    accentColor,
    frame,
  ]);

  return (
    <>
      <div ref={containerRef} className="lf-map-root" aria-label="Illustrative journey map" />
      <button
        className={
          scenarioId === "s1-split" && experience !== "navigate" ? "refit on-left" : "refit"
        }
        aria-label="Fit route to map"
        onClick={refit}
      >
        <LocateFixed size={19} />
      </button>
      {experience !== "navigate" && (
        <div className="map-key">
          <span>Together</span>
          <span>{experience === "details" ? "Selected traveller" : "You"}</span>
          {(scenarioId === "s1-split" || category === "Balanced") && <span>Others</span>}
        </div>
      )}
    </>
  );
};
