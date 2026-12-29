import "maplibre-gl/dist/maplibre-gl.css";

import maplibregl from "maplibre-gl";
import { useEffect, useMemo, useRef } from "react";

import { productRenderUrl } from "../api/client";
import { useExtremesContext, type ArchiveSite } from "../api/extremesContext";
import { useGeometryDatasetsQuery, useMapLayersQuery } from "../api/queries";
import { useTimelineFrames } from "../hooks/useTimelineFrames";
import { cacheStatusLabel } from "../lib/format";
import { loadedGeometryAttributions } from "../lib/geometryAttribution";
import {
  CAPTURE_PNG_EVENT,
  FLY_TO_EVENT,
  REPORT_VIEW_EVENT,
  type FlyToDetail,
  type ReportView,
} from "../lib/mapBus";
import { LAYERS, STATION_LAYERS, STATION_TYPE_COLOR, WARNING_LAYERS } from "../lib/layers";
import { decodePermalink } from "../lib/permalink";
import { useAppStore } from "../store/appStore";
import { archiveLayers, showBoundaries } from "./extremes";
import { filterStationFeaturesByDelay, filterStationFeaturesByStaleCache } from "./stationFilters";

const STATIONS_SOURCE = "stations";
const STATIONS_LAYER = "stations-circles";
const SELECTED_LAYER = "stations-selected";
const WARNINGS_SOURCE = "warnings";
const WARNINGS_FILL_LAYER = "warnings-fill";
const WARNINGS_OUTLINE_LAYER = "warnings-outline";
const PRODUCT_SOURCE = "product-render";
const PRODUCT_LAYER = "product-render-raster";

interface ProductOverlay {
  url: string;
  coordinates: [[number, number], [number, number], [number, number], [number, number]];
}

function applyProductOverlay(map: maplibregl.Map, overlay: ProductOverlay | null) {
  const source = map.getSource(PRODUCT_SOURCE) as maplibregl.ImageSource | undefined;
  if (!overlay) {
    if (map.getLayer(PRODUCT_LAYER)) {
      map.setLayoutProperty(PRODUCT_LAYER, "visibility", "none");
    }
    return;
  }
  if (!source) {
    map.addSource(PRODUCT_SOURCE, {
      type: "image",
      url: overlay.url,
      coordinates: overlay.coordinates,
    });
    map.addLayer(
      {
        id: PRODUCT_LAYER,
        type: "raster",
        source: PRODUCT_SOURCE,
        paint: { "raster-opacity": 0.75, "raster-fade-duration": 0 },
      },
      // Rendered product data sits under station markers and warning polygons.
      map.getLayer(STATIONS_LAYER) ? STATIONS_LAYER : undefined,
    );
    return;
  }
  source.updateImage({ url: overlay.url, coordinates: overlay.coordinates });
  if (map.getLayer(PRODUCT_LAYER)) {
    map.setLayoutProperty(PRODUCT_LAYER, "visibility", "visible");
  }
}

function collection(features: ArchiveSite[]): GeoJSON.FeatureCollection {
  // The full response remains available to panels, filters and exports.
  return {
    type: "FeatureCollection",
    features: features.map(({ type, id, geometry, properties }) => ({
      type, id, geometry,
      properties: { id: properties.id, station_type: properties.station_type },
    })),
  };
}

function selectedFilter(id: string): maplibregl.FilterSpecification {
  return ["==", ["get", "id"], id];
}

const PNG_ATTRIBUTION =
  "Źródło danych: IMGW-PIB. Dane przetworzone przez MeteoLens. © OpenStreetMap";

function downloadCanvasPng(map: maplibregl.Map, geometryAttributions: string[]) {
  try {
    const mapCanvas = map.getCanvas();
    // The MapLibre/MeteoLens attribution is DOM outside the WebGL canvas, so draw
    // it onto a composite before export — every export must carry attribution.
    const footerHeight = 22 * (1 + geometryAttributions.length) + 8;
    const out = document.createElement("canvas");
    out.width = mapCanvas.width;
    out.height = mapCanvas.height + footerHeight;
    const ctx = out.getContext("2d");
    if (!ctx) {
      throw new Error("2d context unavailable");
    }
    ctx.drawImage(mapCanvas, 0, 0);
    ctx.fillStyle = "#0b1f2a";
    ctx.fillRect(0, mapCanvas.height, out.width, footerHeight);
    ctx.fillStyle = "#ffffff";
    ctx.font = "13px sans-serif";
    ctx.textBaseline = "middle";
    ctx.fillText(PNG_ATTRIBUTION, 10, mapCanvas.height + 16);
    geometryAttributions.forEach((attribution, index) => {
      ctx.fillText(attribution, 10, mapCanvas.height + 38 + index * 22);
    });

    const link = document.createElement("a");
    link.href = out.toDataURL("image/png");
    link.download = "meteolens-mapa.png";
    link.click();
  } catch {
    window.alert("Eksport PNG nie powiódł się w tej przeglądarce.");
  }
}

export function MapShell() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const loadedRef = useRef(false);

  const activeLayers = useAppStore((state) => state.activeLayers);
  const extremes = useAppStore((state) => state.extremes);
  const selection = useAppStore((state) => state.extremes ? null : state.selection);
  const maxDataDelayMinutes = useAppStore((state) => state.extremes ? null : state.filters.maxDataDelayMinutes);
  const onlyStaleCache = useAppStore((state) => !state.extremes && state.filters.onlyStaleCache);
  const overlayEnabled = useAppStore((state) => !state.extremes && state.timeline.overlayEnabled);

  const exploring = Boolean(extremes);
  const context = useExtremesContext(exploring);
  const boundaries = exploring ? context.data?.boundaries : undefined;
  const archiveSites = extremes?.family === "synop" ? context.data?.stations : undefined;
  const activeMapLayerKeys = extremes
    ? archiveLayers(extremes.family, context.isError)
    : LAYERS.filter((layer) => activeLayers[layer.key]).map((layer) => layer.key);
  const mapQuery = useMapLayersQuery(activeMapLayerKeys, true);
  const issues = (mapQuery.data?.cache ?? []).filter(({ status }) => status.status !== "fresh");
  const notices = issues.map(({ source_key, status }) =>
    `${source_key} – ${status.status === "stale" ? "dane nieaktualne" : cacheStatusLabel(status.status)}`,
  );
  if (mapQuery.isError || mapQuery.isPaused) {
    notices.push("Nie udało się odświeżyć mapy. Dane mogą być nieaktualne.");
  }
  if (exploring && context.isError) notices.push("Geometria archiwum niedostępna.");
  if (exploring && context.data?.missing_fields.length) notices.push("Niepełna geometria archiwum.");
  const geometryQuery = useGeometryDatasetsQuery();
  const geometryAttributions = useMemo(
    () => loadedGeometryAttributions(geometryQuery.data?.datasets),
    [geometryQuery.data],
  );

  const stationFeatures = useMemo(() => {
    if (archiveSites) return archiveSites;
    const byDelay = filterStationFeaturesByDelay(
      (mapQuery.data?.layers ?? [])
        .filter((layer) => STATION_LAYERS.some((stationLayer) => stationLayer.key === layer.key))
        .flatMap((layer) => layer.geojson.features),
      maxDataDelayMinutes,
    );
    return filterStationFeaturesByStaleCache(
      byDelay,
      onlyStaleCache,
      (mapQuery.data?.cache ?? [])
        .filter(({ status }) => status.status !== "fresh")
        .map(({ source_key }) => source_key),
    );
  }, [mapQuery.data, maxDataDelayMinutes, onlyStaleCache, archiveSites]);
  const warningFeatures = useMemo(
    () =>
      (mapQuery.data?.layers ?? [])
        .filter((layer) => WARNING_LAYERS.some((warningLayer) => warningLayer.key === layer.key))
        .flatMap((layer) => layer.geojson.features),
    [mapQuery.data],
  );
  const { activeLayer: timelineLayer, currentFrame, framesStale } = useTimelineFrames();
  if (overlayEnabled && framesStale) notices.push("Nieaktualne dane warstwy produktu");
  const productOverlay = useMemo<ProductOverlay | null>(() => {
    if (!overlayEnabled) {
      return null;
    }
    const descriptor = timelineLayer?.renderable;
    if (!descriptor || !currentFrame?.renderable || !currentFrame.render_url) {
      return null;
    }
    return {
      url: productRenderUrl(currentFrame.render_url),
      coordinates: descriptor.image_coordinates,
    };
  }, [overlayEnabled, timelineLayer, currentFrame]);

  const featuresRef = useRef(stationFeatures);
  const warningFeaturesRef = useRef(warningFeatures);
  const geometryAttributionsRef = useRef(geometryAttributions);
  const boundariesRef = useRef(boundaries);
  const selectionRef = useRef(selection);
  const productOverlayRef = useRef(productOverlay);

  // --- Map lifecycle (mount once) -----------------------------------------
  useEffect(() => {
    if (!containerRef.current) {
      return undefined;
    }
    const { mapView, select, setMapView } = useAppStore.getState();
    // Child effects run before the parent's usePermalink hydration, so read the
    // permalink directly here to honour a shared center/zoom on first load.
    const initialView = decodePermalink(window.location.search).mapView ?? mapView;
    const map = new maplibregl.Map({
      container: containerRef.current,
      center: [initialView.lng, initialView.lat],
      zoom: initialView.zoom,
      minZoom: 4,
      maxZoom: 14,
      attributionControl: false,
      fadeDuration: 0, // No symbol layers need cross-fading.
      preserveDrawingBuffer: true, // required for PNG canvas export
      style: {
        version: 8,
        sources: {
          osm: {
            type: "raster",
            tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            tileSize: 256,
            attribution: "© OpenStreetMap contributors",
          },
        },
        layers: [{ id: "osm", type: "raster", source: "osm" }],
      },
    });
    mapRef.current = map;

    map.addControl(new maplibregl.NavigationControl({ visualizePitch: false }), "bottom-left");
    map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");

    // The local station layer and PRG backdrop must not wait for raster
    // tiles. The style is ready before the first map "load" event.
    map.on("style.load", () => {
      map.addSource(STATIONS_SOURCE, { type: "geojson", data: collection(featuresRef.current) });
      map.addLayer({
        id: STATIONS_LAYER,
        type: "circle",
        source: STATIONS_SOURCE,
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 2.5, 2, 4, 3, 5, 5],
          "circle-stroke-width": 1,
          "circle-stroke-color": "#ffffff",
          "circle-color": [
            "match",
            ["get", "station_type"],
            "synop",
            STATION_TYPE_COLOR.synop,
            "hydro",
            STATION_TYPE_COLOR.hydro,
            "meteo",
            STATION_TYPE_COLOR.meteo,
            "#6b7280",
          ],
        },
      });
      map.addLayer({
        id: SELECTED_LAYER,
        type: "circle",
        source: STATIONS_SOURCE,
        filter: selectedFilter(
          selectionRef.current?.kind === "station" ? selectionRef.current.id : "__none__",
        ),
        paint: {
          "circle-radius": 9,
          "circle-color": "rgba(0,0,0,0)",
          "circle-stroke-width": 3,
          "circle-stroke-color": "#0e7490",
        },
      });

      if (boundariesRef.current) showBoundaries(map, boundariesRef.current, STATIONS_LAYER);

      map.on("click", STATIONS_LAYER, (event) => {
        const id = event.features?.[0]?.properties?.id;
        if (typeof id === "string") {
          const layer = useAppStore.getState().extremes;
          if (layer) layer.onPick?.(id);
          else select({ kind: "station", id });
        }
      });
      map.on("mouseenter", STATIONS_LAYER, () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", STATIONS_LAYER, () => {
        map.getCanvas().style.cursor = "";
      });

      map.addSource(WARNINGS_SOURCE, {
        type: "geojson",
        data: { type: "FeatureCollection", features: warningFeaturesRef.current },
      });
      map.addLayer({
        id: WARNINGS_FILL_LAYER,
        type: "fill",
        source: WARNINGS_SOURCE,
        paint: {
          "fill-color": [
            "match",
            ["get", "level"],
            1,
            "rgba(250, 204, 21, 0.25)",
            2,
            "rgba(249, 115, 22, 0.28)",
            3,
            "rgba(220, 38, 38, 0.32)",
            "rgba(124, 58, 237, 0.25)",
          ],
        },
      });
      map.addLayer({
        id: WARNINGS_OUTLINE_LAYER,
        type: "line",
        source: WARNINGS_SOURCE,
        paint: {
          "line-color": "#7c3aed",
          "line-width": 1.5,
        },
      });

      map.on("click", WARNINGS_FILL_LAYER, (event) => {
        const warningId = event.features?.[0]?.properties?.warning_id;
        if (typeof warningId === "string") {
          select({ kind: "warning", id: warningId });
        }
      });
      map.on("mouseenter", WARNINGS_FILL_LAYER, () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", WARNINGS_FILL_LAYER, () => {
        map.getCanvas().style.cursor = "";
      });

      applyProductOverlay(map, productOverlayRef.current);
      map.on("error", (event) => {
        // Surface rendered-frame load failures instead of hiding them.
        if ((event as { sourceId?: string }).sourceId === PRODUCT_SOURCE) {
          useAppStore
            .getState()
            .setTimelineOverlayError(
              "Nie udało się wczytać wyrenderowanej ramki produktu.",
            );
        }
      });

      loadedRef.current = true;
    });

    map.on("moveend", () => {
      if (useAppStore.getState().extremes) return;
      const center = map.getCenter();
      setMapView({ lng: center.lng, lat: center.lat, zoom: map.getZoom() });
    });

    const onFlyTo = (event: Event) => {
      const detail = (event as CustomEvent<FlyToDetail>).detail;
      map.flyTo({ center: [detail.lng, detail.lat], zoom: detail.zoom ?? map.getZoom() });
    };
    const onCapture = () => downloadCanvasPng(map, geometryAttributionsRef.current);
    window.addEventListener(FLY_TO_EVENT, onFlyTo);
    window.addEventListener(CAPTURE_PNG_EVENT, onCapture);

    return () => {
      window.removeEventListener(FLY_TO_EVENT, onFlyTo);
      window.removeEventListener(CAPTURE_PNG_EVENT, onCapture);
      loadedRef.current = false;
      mapRef.current = null;
      map.remove();
    };
  }, []);

  useEffect(() => {
    const onReport = (event: Event) => {
      const bounds = mapRef.current?.getBounds();
      if (!bounds) return;
      const { detail } = event as CustomEvent<{ view?: ReportView }>;
      detail.view = {
        bbox: [bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()]
          .map((value) => value.toFixed(6)).join(","),
        product_id: overlayEnabled ? timelineLayer?.product_id : undefined,
        frame_time: overlayEnabled && timelineLayer ? currentFrame?.frame_time ?? undefined : undefined,
      };
    };
    window.addEventListener(REPORT_VIEW_EVENT, onReport);
    return () => window.removeEventListener(REPORT_VIEW_EVENT, onReport);
  }, [overlayEnabled, timelineLayer, currentFrame]);

  useEffect(() => {
    geometryAttributionsRef.current = [...geometryAttributions, ...notices];
  }, [geometryAttributions, notices]);

  // --- Push station features into the map source --------------------------
  useEffect(() => {
    featuresRef.current = stationFeatures;
    const map = mapRef.current;
    if (!map || !loadedRef.current) {
      return;
    }
    const source = map.getSource(STATIONS_SOURCE) as maplibregl.GeoJSONSource | undefined;
    source?.setData(collection(stationFeatures));
  }, [stationFeatures]);

  useEffect(() => {
    warningFeaturesRef.current = warningFeatures;
    const map = mapRef.current;
    if (!map || !loadedRef.current) {
      return;
    }
    const source = map.getSource(WARNINGS_SOURCE) as maplibregl.GeoJSONSource | undefined;
    source?.setData({ type: "FeatureCollection", features: warningFeatures });
    const visibility = warningFeatures.length > 0 ? "visible" : "none";
    if (map.getLayer(WARNINGS_FILL_LAYER)) {
      map.setLayoutProperty(WARNINGS_FILL_LAYER, "visibility", visibility);
      map.setLayoutProperty(WARNINGS_OUTLINE_LAYER, "visibility", visibility);
    }
  }, [warningFeatures]);

  // --- Rendered product overlay (Stage 14) ---------------------------------
  useEffect(() => {
    productOverlayRef.current = productOverlay;
    const map = mapRef.current;
    if (!map || !loadedRef.current) {
      return;
    }
    applyProductOverlay(map, productOverlay);
  }, [productOverlay]);

  // --- Reflect selection as a highlight ring ------------------------------
  useEffect(() => {
    selectionRef.current = selection;
    const map = mapRef.current;
    if (!map || !loadedRef.current || !map.getLayer(SELECTED_LAYER)) {
      return;
    }
    const id = selection?.kind === "station" ? selection.id : "__none__";
    map.setFilter(SELECTED_LAYER, selectedFilter(id));
  }, [selection]);

  useEffect(() => {
    if (!boundariesRef.current && !boundaries) return;
    boundariesRef.current = boundaries;
    const map = mapRef.current;
    if (map && loadedRef.current) showBoundaries(map, boundaries, STATIONS_LAYER);
  }, [boundaries]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !exploring) return;
    const old = { center: map.getCenter(), zoom: map.getZoom() };
    map.setMinZoom(2.5);
    const fitCountry = () => {
      const height = map.getContainer().clientHeight;
      map.fitBounds([[14.05, 48.92], [24.24, 54.96]], {
        padding: { left: 18, right: 18, top: Math.min(60, height * 0.28), bottom: 10 },
        animate: false,
      });
    };
    map.resize();
    fitCountry();
    map.on("resize", fitCountry);
    return () => {
      if (!mapRef.current) return;
      map.off("resize", fitCountry);
      map.setMinZoom(4);
      map.jumpTo(old);
    };
  }, [exploring]);

  // Labels annotate the visible map features. Never move an archive-only
  // code to a similarly named site or infer a historical position.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !extremes) return;
    const markers: maplibregl.Marker[] = [];
    for (const [i, { id, caption, exceeds }] of extremes.labels.entries()) {
      const match = stationFeatures.find((s) => s.properties.id === id);
      if (!match) continue;
      const element = document.createElement("span");
      element.className = "pointer-events-none max-w-28 truncate rounded px-2 py-1 text-xs font-bold text-white shadow md:max-w-44 " +
        (exceeds == null ? "bg-slate-700" : exceeds ? "bg-violet-800" : "bg-teal-800");
      element.textContent = extremes.date ? caption : match.properties.name;
      const above = i % 2 === 0;
      const width = map.getContainer().clientWidth;
      const x = map.project(match.geometry.coordinates).x;
      // Keep the value visible for stations near an edge. Split a small
      // cluster between the left and right sides of its station markers.
      const half = Math.min(96, width / 4);
      const side = x < half ? 1 : x > width - half ? -1 : i < 2 ? 0.7 : -0.7;
      const dx = Math.max(half - x, Math.min(width - half - x, side * half));
      markers.push(new maplibregl.Marker({ element, anchor: above ? "bottom" : "top", offset: [dx, above ? -8 : 8] })
        .setLngLat(match.geometry.coordinates).addTo(map));
    }
    return () => { markers.forEach((marker) => marker.remove()); };
  }, [extremes, stationFeatures]);

  return (
    <div className="relative h-full min-h-0 min-w-0 w-full overflow-hidden bg-muted">
      {extremes && (
        <div className="pointer-events-none absolute inset-x-2 top-1 z-10 flex flex-wrap items-center gap-x-3 gap-y-1 rounded bg-card/95 px-2 py-1 text-xs shadow md:inset-x-3 md:top-3 md:py-2">
          <span>
            <span className="mr-1 inline-block size-2 rounded-full" style={{ backgroundColor: STATION_TYPE_COLOR[extremes.family] }} />
            {extremes.family === "synop" ? "SYNOP" : "Hydro"} · {stationFeatures.length} na mapie
          </span>
          {extremes.date && (
            <>
              <strong>{extremes.date}{extremes.synthetic && " · symulacja"}</strong>
              <span><span className="mr-1 inline-block size-2 bg-violet-800" />spełnia próg</span>
              <span><span className="mr-1 inline-block size-2 bg-teal-800" />poza progiem</span>
              <span><span className="mr-1 inline-block size-2 bg-slate-700" />brak</span>
            </>
          )}
          {notices.length > 0 && (
            <span role="status" className="bg-amber-100 px-1 text-amber-950">
              Mapa · {notices.join(" · ")}
            </span>
          )}
        </div>
      )}
      {!extremes && notices.length > 0 && (
        <div role="status" className="pointer-events-none absolute inset-x-3 top-3 z-10 rounded bg-amber-100 px-3 py-2 text-xs font-medium text-amber-950 shadow lg:left-[390px] lg:right-16">
          {notices.join(" · ")}
        </div>
      )}
      <div ref={containerRef} className="h-full w-full" aria-label="Mapa MeteoLens" />
    </div>
  );
}
