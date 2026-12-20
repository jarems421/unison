import React, { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { buildGeoForScenario, LONDON_STATIONS } from "../data/londonCoords";
import { LINES, LineId } from "../data/humanScenarios";

export type AppExperience = "plan" | "navigate" | "details";

interface LondonLeafletMapProps {
  scenarioId: string;
  category: string;
  experience: AppExperience;
  selectedPersonId: string;
  disruptionActive?: boolean;
  accentColor: string;
}

const ARCGIS_TOPO_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}";

function lineColorForMode(mode: string, fallback: string): string {
  const key = mode as LineId;
  return LINES[key]?.color ?? fallback;
}

export const LondonLeafletMap: React.FC<LondonLeafletMapProps> = ({
  scenarioId,
  category,
  experience,
  selectedPersonId,
  disruptionActive = false,
  accentColor,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const routeLayerRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;

    const map = L.map(containerRef.current, {
      center: [51.505, -0.105],
      zoom: 13,
      zoomControl: false,
      attributionControl: false,
    });

    L.tileLayer(ARCGIS_TOPO_URL, {
      maxZoom: 18,
    }).addTo(map);

    const routeGroup = L.layerGroup().addTo(map);
    mapRef.current = map;
    routeLayerRef.current = routeGroup;

    return () => {
      map.remove();
      mapRef.current = null;
      routeLayerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const t = window.setTimeout(() => {
      map.invalidateSize({ animate: false });
    }, 240);
    return () => window.clearTimeout(t);
  }, [experience]);

  useEffect(() => {
    const map = mapRef.current;
    const group = routeLayerRef.current;
    if (!map || !group) return;

    group.clearLayers();

    const geoCat =
      category === "Most time together" || category === "Most together"
        ? "Max Together"
        : category;
    const activeScenario =
      experience === "navigate" && scenarioId === "s1-split" && disruptionActive
        ? "s3-live"
        : scenarioId;

    const { segments, markers } = buildGeoForScenario(activeScenario, geoCat);
    const focusBounds = L.latLngBounds([]);

    // 1. Friends' individual routes (quiet dashed TfL colours)
    segments
      .filter((s) => !s.shared && !s.travellers.includes(selectedPersonId))
      .forEach((seg) => {
        const latlngs = seg.coords.map(([lng, lat]) => L.latLng(lat, lng));
        const col = lineColorForMode(seg.mode, "#64748B");

        L.polyline(latlngs, {
          color: "#FFFFFF",
          weight: 5,
          opacity: 0.72,
          lineCap: "round",
        }).addTo(group);

        L.polyline(latlngs, {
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
          weight: 7.5,
          opacity: 0.96,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(group);

        L.polyline(latlngs, {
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
          weight: 11,
          opacity: 0.98,
          lineCap: "round",
          lineJoin: "round",
        }).addTo(group);

        L.polyline(latlngs, {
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
      align: "center" | "left" | "right" = "center"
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
        const youPos = LONDON_STATIONS["Mile End"];
        const liamPos = LONDON_STATIONS["Bond Street"];
        const destPos = LONDON_STATIONS["Tottenham Court Rd"];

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
          `<div class="lf-friend-tag is-you"><span>Maya waiting · Mile End</span></div>`,
          28,
          "right"
        );

        addLabelPin(
          liamPos,
          `<div class="lf-friend-tag"><span class="lf-dot-sm" style="background:#6950A1"></span><span>${
            disruptionActive ? "Liam · 3 min late" : "Liam · Bond St 19:01"
          }</span></div>`,
          28,
          "left"
        );

        const navBounds = L.latLngBounds([
          [youPos[1], youPos[0]],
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
      const youPos = LONDON_STATIONS["Waterloo"];
      const splitPos = LONDON_STATIONS["London Bridge"];
      const samBehindPos = LONDON_STATIONS["Westminster"];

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
        26,
        "left"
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
          -8,
          "left"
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
        28,
        "right"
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

    // PLANNING & DETAILS: Clear station & friend identity tags + useful closer zoom
    const startPos =
      scenarioId === "s2-converge"
        ? LONDON_STATIONS["Stratford"]
        : LONDON_STATIONS["White City"];
    L.marker([startPos[1], startPos[0]], {
      icon: L.divIcon({
        className: "lf-marker-wrap",
        html: `<div class="lf-you-pulse"><span class="lf-you-core"></span></div>`,
        iconSize: [22, 22],
        iconAnchor: [11, 11],
      }),
      interactive: false,
    }).addTo(group);

    const primaryEvent = markers.find((m) => m.kind === "split" || m.kind === "join");
    if (primaryEvent) {
      const [lng, lat] = primaryEvent.coord;
      const cleanName = primaryEvent.title.replace(/^(Split|Join)\s*·\s*/, "");
      const verb = primaryEvent.kind === "split" ? "Separate" : "Meet";
      L.circleMarker([lat, lng], {
        radius: 6,
        color: "#0F172A",
        weight: 2.5,
        fillColor: "#FFFFFF",
        fillOpacity: 1,
      }).addTo(group);
      addLabelPin(
        [lng, lat],
        `<div class="lf-station-tag"><span class="lf-station-dot" style="background:${accentColor}"></span><span>${verb} · ${cleanName}</span></div>`,
        26
      );
    }

    // Named companion endpoint/origin tags aligned inward so they NEVER clip off edges!
    if (scenarioId === "s1-split") {
      const samDest = LONDON_STATIONS["Deptford"];
      const alexDest = LONDON_STATIONS["Peckham Rye"];
      addLabelPin(
        samDest,
        `<div class="lf-friend-tag"><span class="lf-dot-sm" style="background:#1B3B6F"></span><span>Sam · Deptford</span></div>`,
        22,
        "right"
      );
      addLabelPin(
        alexDest,
        `<div class="lf-friend-tag is-you"><span>You · Peckham</span></div>`,
        -6,
        "center"
      );
    } else if (scenarioId === "s2-converge") {
      addLabelPin(
        LONDON_STATIONS["Paddington"],
        `<div class="lf-friend-tag"><span class="lf-dot-sm" style="background:#6950A1"></span><span>Liam · Paddington</span></div>`,
        22,
        "left"
      );
      addLabelPin(
        LONDON_STATIONS["Brixton"],
        `<div class="lf-friend-tag"><span class="lf-dot-sm" style="background:#0098D4"></span><span>Priya · Direct</span></div>`,
        -6,
        "center"
      );
    }

    if (focusBounds.isValid()) {
      map.fitBounds(focusBounds, {
        paddingTopLeft: [48, 60],
        paddingBottomRight: [52, 34],
        maxZoom: 13.5,
        animate: false,
      });
    }
  }, [scenarioId, category, experience, selectedPersonId, disruptionActive, accentColor]);

  return <div ref={containerRef} className="lf-map-root" />;
};
