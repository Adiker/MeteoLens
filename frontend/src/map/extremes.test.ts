import type { Map as LibreMap } from "maplibre-gl";
import { describe, expect, it, vi } from "vitest";

import { archiveLayers, showBoundaries } from "./extremes";

describe("archive map", () => {
  it("uses reviewed geometry independently of available live layers", () => {
    expect(archiveLayers("synop", false)).toEqual([]);
    expect(archiveLayers("synop", true)).toEqual(["synop_stations"]);
    expect(archiveLayers("hydro", false)).toEqual(["hydro_stations"]);
  });

  it("draws boundaries below the station points and restores OSM on exit", () => {
    const fake = {
      getSource: vi.fn(), getLayer: vi.fn(), addSource: vi.fn(), addLayer: vi.fn(),
      removeSource: vi.fn(), removeLayer: vi.fn(), setLayoutProperty: vi.fn(),
    };
    const map = fake as unknown as LibreMap;
    showBoundaries(map, { type: "FeatureCollection", features: [] }, "points");
    expect(fake.addLayer).not.toHaveBeenCalled();
    const boundaries: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: [{ type: "Feature", geometry: { type: "Polygon", coordinates: [] }, properties: {} }],
    };
    showBoundaries(map, boundaries, "points");
    expect(fake.setLayoutProperty).toHaveBeenLastCalledWith("osm", "visibility", "none");
    expect(fake.addSource).toHaveBeenCalledWith("archive-regions", { type: "geojson", data: boundaries });
    expect(fake.addLayer).toHaveBeenCalledWith(expect.objectContaining({ type: "fill" }), "points");
    expect(fake.addLayer).toHaveBeenCalledWith(expect.objectContaining({ type: "line" }), "points");
    fake.getLayer.mockReturnValue({});
    showBoundaries(map, undefined, "points");
    expect(fake.removeLayer).toHaveBeenCalledTimes(2);
    expect(fake.removeSource).toHaveBeenCalledWith("archive-regions");
    expect(fake.setLayoutProperty).toHaveBeenLastCalledWith("osm", "visibility", "visible");
  });
});
