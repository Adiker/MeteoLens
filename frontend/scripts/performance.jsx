import { flushSync } from "react-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import maplibregl from "maplibre-gl";
import { createRoot } from "react-dom/client";
import { MapShell } from "../src/map/MapShell";
import { StationChart } from "../src/components/StationChart";
import "../src/styles.css";

const client = new QueryClient({ defaultOptions: { queries: { retry: false, structuralSharing: false } } });
const chart = createRoot(document.querySelector("#chart"));
const observations = Array.from({ length: 5000 }, (_, i) => ({
  observed_at: new Date(1700000000000 + i * 60000).toISOString(),
  value: i % 97 ? Math.sin(i / 100) : null,
  missing: i % 97 === 0,
  metric: "temperature",
}));
const features = Array.from({ length: 2000 }, (_, i) => ({
  type: "Feature",
  id: "hydro:" + i,
  geometry: { type: "Point", coordinates: [15 + (i % 80) / 10, 50 + Math.floor(i / 80) / 6] },
  properties: {
    id: "hydro:" + i, station_type: "hydro", source_key: "hydro",
    source: { attribution: "IMGW-PIB", processed_notice: "synthetic" },
    observations: observations.slice(i, i + 5),
  },
}));

let sequence = 0;
let updates = 0;
const add = maplibregl.Map.prototype.addSource;
maplibregl.Map.prototype.addSource = function (id, ...args) {
  const result = add.call(this, id, ...args);
  if (id === "stations") {
    const source = this.getSource(id);
    const set = source.setData.bind(source);
    let resolveUpdate;
    source.setData = (data) => {
      const updated = set(data);
      if (resolveUpdate && data.features.length === features.length) {
        // Wait for this source's worker, then for a frame with its tiles loaded.
        // Map-wide idle can be delayed by unrelated tiles and transitions.
        const done = resolveUpdate;
        resolveUpdate = null;
        const onData = (event) => {
          if (event.sourceDataType !== "content") return;
          source.off("data", onData);
          const onRender = () => {
            if (!this.isSourceLoaded(id)) return;
            this.off("render", onRender);
            done();
          };
          this.on("render", onRender);
          this.triggerRepaint();
        };
        source.on("data", onData);
        window.bytes ??= JSON.stringify(data).length;
      }
      return updated;
    };
    this.once("idle", () => {
      window.mapSample = () => new Promise((resolve) => {
        resolveUpdate = () => resolve(window.bytes);
        const next = [...features];
        next[0] = { ...features[0], geometry: {
          type: "Point", coordinates: [15 + (++updates % 10) / 10, 50],
        } };
        client.setQueriesData({ queryKey: ["map-layers"] }, {
          layers: [{ key: "hydro_stations", geojson: { features: next } }],
          cache: [],
        });
      });
    });
  }
  return result;
};
createRoot(document.querySelector("#map")).render(
  <QueryClientProvider client={client}><MapShell /></QueryClientProvider>,
);
window.chartSample = () => new Promise((resolve) => {
  flushSync(() => chart.render(<StationChart key={++sequence} observations={observations} seriesKind="history" />));
  requestAnimationFrame(() => requestAnimationFrame(() => {
    if (!document.querySelector("#chart canvas")) throw Error("Chart missing");
    resolve(0);
  }));
});
