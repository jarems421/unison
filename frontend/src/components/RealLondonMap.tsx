import React, { useEffect, useRef } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Traveller } from "../data/mockScenarios";
import { buildGeoForScenario } from "../data/londonCoords";

export type MapThemeVariant = "voyager" | "dark" | "positron";

interface RealLondonMapProps {
  scenarioId: string;
  category: string;
  travellers: Traveller[];
  focusedTravellerId: string | null;
  variant: MapThemeVariant;
  accentColor: string;
}

const TILE_URLS: Record<MapThemeVariant, string[]> = {
  voyager: [
    "https://a.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}@2x.png",
    "https://b.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}@2x.png",
    "https://c.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}@2x.png",
  ],
  dark: [
    "https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png",
    "https://b.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png",
    "https://c.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}@2x.png",
  ],
  positron: [
    "https://a.basemaps.cartocdn.com/light_all/{z}/{x}/{y}@2x.png",
    "https://b.basemaps.cartocdn.com/light_all/{z}/{x}/{y}@2x.png",
    "https://c.basemaps.cartocdn.com/light_all/{z}/{x}/{y}@2x.png",
  ],
};

function createRasterStyle(variant: MapThemeVariant): maplibregl.StyleSpecification {
  return {
    version: 8,
    sources: {
      basemap: {
        type: "raster",
        tiles: TILE_URLS[variant],
        tileSize: 256,
        attribution: "© OpenStreetMap · CARTO",
      },
    },
    layers: [
      {
        id: "basemap-layer",
        type: "raster",
        source: "basemap",
        minzoom: 0,
        maxzoom: 19,
      },
    ],
  };
}

export const RealLondonMap: React.FC<RealLondonMapProps> = ({
  scenarioId,
  category,
  travellers,
  focusedTravellerId,
  variant,
  accentColor,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);

  // Initialize MapLibre once per variant
  useEffect(() => {
    if (!containerRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: createRasterStyle(variant),
      center: [-0.11, 51.503],
      zoom: 11.4,
      attributionControl: false,
      pitchWithRotate: false,
    });

    map.dragRotate.disable();
    map.touchZoomRotate.disableRotation();

    mapRef.current = map;

    return () => {
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
    };
  }, [variant]);

  // Update GeoJSON route layers & custom HTML avatar/event markers
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const renderData = () => {
      const { segments, markers } = buildGeoForScenario(scenarioId, category);

      const sharedFeatures = segments
        .filter((s) => s.shared)
        .map((s) => ({
          type: "Feature" as const,
          properties: {
            color: s.color,
            dim: focusedTravellerId && !s.travellers.includes(focusedTravellerId) ? 1 : 0,
          },
          geometry: { type: "LineString" as const, coordinates: s.coords },
        }));

      const soloFeatures = segments
        .filter((s) => !s.shared)
        .map((s) => ({
          type: "Feature" as const,
          properties: {
            color: s.color,
            dim: focusedTravellerId && !s.travellers.includes(focusedTravellerId) ? 1 : 0,
          },
          geometry: { type: "LineString" as const, coordinates: s.coords },
        }));

      const sharedGeo: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: sharedFeatures };
      const soloGeo: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: soloFeatures };

      if (map.getSource("solo-routes")) {
        (map.getSource("solo-routes") as maplibregl.GeoJSONSource).setData(soloGeo);
        (map.getSource("shared-routes") as maplibregl.GeoJSONSource).setData(sharedGeo);
      } else {
        map.addSource("solo-routes", { type: "geojson", data: soloGeo });
        map.addSource("shared-routes", { type: "geojson", data: sharedGeo });

        // Quiet dashed individual branches
        map.addLayer({
          id: "solo-line",
          type: "line",
          source: "solo-routes",
          layout: { "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": ["get", "color"],
            "line-width": 3,
            "line-dasharray": [2, 2],
            "line-opacity": ["case", ["==", ["get", "dim"], 1], 0.16, 0.72],
          },
        });

        // Bold outer halo for the shared corridor
        map.addLayer({
          id: "shared-halo",
          type: "line",
          source: "shared-routes",
          layout: { "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": accentColor,
            "line-width": 13,
            "line-opacity": ["case", ["==", ["get", "dim"], 1], 0.08, 0.24],
          },
        });

        // Crisp casing
        map.addLayer({
          id: "shared-casing",
          type: "line",
          source: "shared-routes",
          layout: { "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": variant === "dark" ? "#0F141C" : "#FFFFFF",
            "line-width": 7.5,
            "line-opacity": ["case", ["==", ["get", "dim"], 1], 0.25, 0.96],
          },
        });

        // Primary shared line
        map.addLayer({
          id: "shared-core",
          type: "line",
          source: "shared-routes",
          layout: { "line-cap": "round", "line-join": "round" },
          paint: {
            "line-color": accentColor,
            "line-width": 4.5,
            "line-opacity": ["case", ["==", ["get", "dim"], 1], 0.25, 1],
          },
        });
      }

      // Clear and rebuild HTML markers
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];

      markers.forEach((mk) => {
        const el = document.createElement("div");
        const isDim = focusedTravellerId && !mk.travellers.includes(focusedTravellerId);
        el.style.opacity = isDim ? "0.28" : "1";
        el.style.pointerEvents = "none";

        const members = mk.travellers
          .map((id) => travellers.find((t) => t.id === id))
          .filter(Boolean);

        if (mk.kind === "together-pill") {
          el.className = "ml-pill ml-pill--together";
          el.style.setProperty("--mk-accent", accentColor);
          const dots = members
            .map(
              (m) =>
                `<span class="ml-mini-av" style="background:${m!.color}">${m!.initials}</span>`
            )
            .join("");
          el.innerHTML = `<span class="ml-av-stack">${dots}</span><span>${mk.title}</span>`;
        } else if (mk.kind === "split" || mk.kind === "join") {
          el.className = `ml-pill ml-pill--event ${variant === "dark" ? "is-dark" : ""}`;
          el.style.setProperty("--mk-accent", accentColor);
          el.innerHTML = `<span class="ml-event-dot"></span><span>${mk.title}</span>`;
        } else if (mk.kind === "live") {
          const person = members[0];
          el.className = `ml-live-pin ${variant === "dark" ? "is-dark" : ""}`;
          el.innerHTML = `
            <span class="ml-live-ring" style="border-color:${person?.color ?? accentColor}"></span>
            <span class="ml-live-av" style="background:${person?.color ?? accentColor}">${person?.initials ?? "?"}</span>
            <span class="ml-live-label">${mk.title}</span>
          `;
        } else {
          const person = members[0];
          el.className = `ml-dest-pin ${variant === "dark" ? "is-dark" : ""}`;
          el.innerHTML = `<span class="ml-dest-av" style="background:${person?.color ?? accentColor}">${person?.initials ?? "?"}</span>`;
        }

        const marker = new maplibregl.Marker({ element: el, anchor: "center" })
          .setLngLat(mk.coord)
          .addTo(map);
        markersRef.current.push(marker);
      });

      // Fit bounds cleanly with comfortable padding
      const bounds = new maplibregl.LngLatBounds();
      segments.forEach((s) => {
        if (!focusedTravellerId || s.travellers.includes(focusedTravellerId)) {
          s.coords.forEach((c) => bounds.extend(c));
        }
      });
      if (!bounds.isEmpty()) {
        map.fitBounds(bounds, {
          padding: { top: 68, bottom: 36, left: 36, right: 36 },
          maxZoom: 13.4,
          duration: 450,
        });
      }
    };

    if (map.isStyleLoaded()) {
      renderData();
    } else {
      map.once("load", renderData);
    }
  }, [scenarioId, category, focusedTravellerId, travellers, accentColor, variant]);

  return <div ref={containerRef} className="real-map-container" />;
};
