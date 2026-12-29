import { Download, FileText } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import {
  mapGeoJsonUrl,
  mapStateJsonUrl,
  stationCsvUrl,
  stationJsonUrl,
  warningsGeoJsonUrl,
} from "../api/client";
import { useActiveAt } from "../hooks/useActiveAt";
import { LAYER_BY_KEY, WARNING_LAYERS, type WarningType } from "../lib/layers";
import { captureMapPng, readReportView } from "../lib/mapBus";
import { activeLayerKeys, useAppStore } from "../store/appStore";
import { iconButtonClass } from "./primitives";
import { ReportDialog, type Report } from "./ReportDialog";

export function ExportMenu() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement | null>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [report, setReport] = useState<Report>();
  const [mapError, setMapError] = useState<string>();
  const selection = useAppStore((state) => state.selection);
  // Select the stable object, then derive — a selector returning a fresh array
  // each call would break Zustand's snapshot caching.
  const activeLayers = activeLayerKeys(useAppStore((state) => state.activeLayers));
  const mapView = useAppStore((state) => state.mapView);
  const filters = useAppStore((state) => state.filters);
  const mode = useAppStore((state) => state.mode);
  const theme = useAppStore((state) => state.theme);
  const timeline = useAppStore((state) => state.timeline);
  const stationId = selection?.kind === "station" ? selection.id : null;
  const activeAt = useActiveAt();
  const activeWarningTypes = WARNING_LAYERS.filter((layer) =>
    activeLayers.includes(layer.key),
  ).map((layer) => layer.warningType)
    .filter((value): value is WarningType => Boolean(value));
  const warningTypeFilter =
    activeWarningTypes.length === 1 ? activeWarningTypes[0] : undefined;
  const warningExportUrl = warningsGeoJsonUrl({
    type: warningTypeFilter,
    active_at: activeAt,
    level: filters.warningLevel,
    phenomenon: filters.phenomenon,
    province: filters.province,
    county: filters.county,
    basin: filters.basin,
  });
  const stateExportUrl = mapStateJsonUrl({
    layers: activeLayers,
    mapView,
    mode,
    theme,
    selection,
    filters,
    timelineLayer: timeline.activeLayerKey,
    timelineFrameIndex: timeline.frameIndex,
  });

  function openMapReport() {
    const view = readReportView();
    if (!view) {
      setMapError("Nie udało się odczytać zasięgu mapy. Spróbuj ponownie.");
      return;
    }
    const delay = filters.maxDataDelayMinutes;
    if (delay !== null && (!Number.isInteger(delay) || delay < 0 || delay > 525600)) {
      setMapError("Ustaw maksymalne opóźnienie na 0–525600 pełnych minut.");
      return;
    }
    setOpen(false);
    setReport({
      request: {
        kind: "map",
        layers: activeLayers.join(","),
        bbox: view.bbox,
        max_delay_minutes: delay,
        stale_only: filters.onlyStaleCache ? "true" : undefined,
        product_id: view.product_id,
        frame_time: view.frame_time,
      },
      summary: [
        "Bieżący zasięg mapy",
        activeLayers.map((layer) => LAYER_BY_KEY[layer].title).join(", "),
        delay !== null && `maks. opóźnienie ${delay} min`,
        filters.onlyStaleCache && "tylko stacje z nieaktualnych źródeł",
        view.product_id && `produkt ${view.product_id} · ${view.frame_time ?? "brak czasu klatki"}`,
      ].filter(Boolean).join(" · "),
    });
  }

  useEffect(() => {
    if (open) {
      setMapError(undefined);
      ref.current?.querySelector<HTMLElement>('[role="menuitem"]:not(:disabled)')?.focus();
    }
  }, [open]);

  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  const itemClass =
    "block w-full px-3 py-2 text-left text-sm hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50";

  return (
    <div
      className="relative"
      ref={ref}
      onKeyDown={(event) => {
        if (!open) return;
        if (event.key === "Escape") {
          event.stopPropagation();
          setOpen(false);
          trigger.current?.focus();
        }
        if (event.key === "ArrowDown" || event.key === "ArrowUp") {
          event.preventDefault();
          const items = [...event.currentTarget.querySelectorAll<HTMLElement>('[role="menuitem"]:not(:disabled)')];
          const next = items.indexOf(document.activeElement as HTMLElement) + (event.key === "ArrowDown" ? 1 : -1);
          items[(next + items.length) % items.length]?.focus();
        }
      }}
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <button
        type="button"
        className={iconButtonClass}
        ref={trigger}
        aria-label="Eksport danych"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        <Download aria-hidden className="size-4" />
      </button>

      {open && (
        <div
          role="menu"
          aria-label="Formaty eksportu"
          className="fixed inset-x-3 top-14 z-30 mt-1 max-h-[calc(100dvh-4.5rem)] overflow-y-auto rounded-md border border-border bg-card text-card-foreground shadow-lg sm:absolute sm:left-auto sm:right-0 sm:top-full sm:w-64"
        >
          <p className="px-3 py-2 text-xs font-semibold uppercase text-muted-foreground">Raporty PDF</p>
          <button
            type="button"
            role="menuitem"
            aria-haspopup="dialog"
            className={itemClass}
            disabled={activeLayers.length === 0}
            onClick={openMapReport}
          >
            <FileText aria-hidden className="mr-1 inline size-4" /> Raport mapy · PDF
          </button>
          {mapError && <p role="alert" className="px-3 py-2 text-sm">{mapError}</p>}
          <button
            type="button"
            role="menuitem"
            aria-haspopup="dialog"
            className={itemClass}
            onClick={() => {
              setOpen(false);
              setReport({
                request: { kind: "freshness" },
                summary: "Stan źródeł, ostatnie udane pobrania i opóźnienia.",
              });
            }}
          >
            <FileText aria-hidden className="mr-1 inline size-4" /> Świeżość źródeł · PDF
          </button>
          <p className="px-3 py-2 text-xs text-muted-foreground">
            PDF stacji, ostrzeżenia lub lokalizacji pobierzesz w ich szczegółach.
          </p>
          <p className="border-t border-border px-3 py-2 text-xs font-semibold uppercase text-muted-foreground">
            Pozostałe formaty
          </p>
          {stationId ? (
            <>
              <a className={itemClass} role="menuitem" href={stationCsvUrl(stationId)} download>
                Stacja — CSV
              </a>
              <a className={itemClass} role="menuitem" href={stationJsonUrl(stationId)} download>
                Stacja — JSON
              </a>
            </>
          ) : (
            <p className="px-3 py-2 text-xs text-muted-foreground">
              Wybierz stację, aby wyeksportować jej dane.
            </p>
          )}
          <div className="border-t border-border" />
          {activeLayers.length > 0 ? (
            <>
              <a className={itemClass} role="menuitem" href={mapGeoJsonUrl(activeLayers)} download>
                Widoczna mapa — GeoJSON
              </a>
              <a className={itemClass} role="menuitem" href={stateExportUrl} download>
                Stan mapy — JSON
              </a>
            </>
          ) : (
            <>
              {/* An empty `layers` param means "all layers" to the backend, so
                  we disable these exports rather than silently exporting hidden data. */}
              <button type="button" role="menuitem" className={itemClass} disabled>
                Widoczna mapa — GeoJSON
              </button>
              <button type="button" role="menuitem" className={itemClass} disabled>
                Stan mapy — JSON
              </button>
            </>
          )}
          {activeWarningTypes.length > 0 ? (
            <a className={itemClass} role="menuitem" href={warningExportUrl} download>
              Ostrzeżenia — GeoJSON
            </a>
          ) : (
            <button type="button" role="menuitem" className={itemClass} disabled>
              Ostrzeżenia — GeoJSON
            </button>
          )}
          <button
            type="button"
            role="menuitem"
            className={itemClass}
            onClick={() => {
              captureMapPng();
              setOpen(false);
            }}
          >
            Bieżąca mapa — PNG
          </button>
          <p className="border-t border-border px-3 py-2 text-[11px] text-muted-foreground">
            Każdy eksport zawiera atrybucję IMGW-PIB i notę o przetworzeniu danych.
          </p>
        </div>
      )}
      {report && (
        <ReportDialog
          report={report}
          onClose={() => {
            setReport(undefined);
            trigger.current?.focus();
          }}
        />
      )}
    </div>
  );
}
