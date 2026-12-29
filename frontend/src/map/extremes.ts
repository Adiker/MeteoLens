import type { Map as LibreMap, GeoJSONSource } from "maplibre-gl";
import type { LayerKey } from "../lib/layers";

/** Only station IDs and the active day's labels cross into the existing map.
 * Coordinates always come from the corresponding current map layer.
 */
export interface ExtremesLayer {
  family: "synop" | "hydro";
  onPick?: (id: string) => void;
  labels: Array<{ id: string; caption: string; exceeds: boolean | null }>;
  date?: string;
  synthetic?: boolean;
}

export function archiveLayers(family: ExtremesLayer["family"], fallback: boolean): LayerKey[] {
  return family === "hydro" ? ["hydro_stations"] : fallback ? ["synop_stations"] : [];
}

export function focusExtremesToggle() {
  document.getElementById("toggle-extremes")?.focus();
}

const SOURCE = "archive-regions";

/** Use the reviewed PRG backdrop offline. Leave the normal OSM view untouched. */
export function showBoundaries(map: LibreMap, data: GeoJSON.FeatureCollection | undefined, before: string) {
  if (!data?.features.length) {
    if (map.getLayer(SOURCE)) {
      map.removeLayer(SOURCE);
      map.removeLayer(SOURCE + "-border");
      map.removeSource(SOURCE);
      map.setLayoutProperty("osm", "visibility", "visible");
    }
    return;
  }
  const source = map.getSource(SOURCE) as GeoJSONSource | undefined;
  if (source) {
    source.setData(data);
    return;
  }
  map.setLayoutProperty("osm", "visibility", "none");
  map.addSource(SOURCE, { type: "geojson", data });
  map.addLayer({
    id: SOURCE, source: SOURCE, type: "fill",
    paint: { "fill-color": "#4cabb3", "fill-opacity": 0.2 },
  }, before);
  map.addLayer({
    id: SOURCE + "-border", source: SOURCE, type: "line",
    paint: { "line-color": "#578595", "line-width": 1.6 },
  }, before);
}
