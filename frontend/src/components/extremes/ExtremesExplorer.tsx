import { ChartNoAxesCombined, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { fetchExtremes, type ExtremesResponse } from "../../api/extremes";
import { useExtremesContext } from "../../api/extremesContext";
import { useMapLayersQuery } from "../../api/queries";
import { archiveLayers, focusExtremesToggle } from "../../map/extremes";
import { useAppStore } from "../../store/appStore";
import { iconButtonClass } from "../primitives";
import Controls from "./Controls";
import Results from "./Results";
import { asQuery, initialDraft, mapOverlay, metrics, validate, type Draft } from "./model";
import "./extremes.css";

export default function ExtremesExplorer() {
  const [draft, setDraft] = useState(() => initialDraft(useAppStore.getState().selection));
  const [data, setData] = useState<ExtremesResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(true);
  const [period, setPeriod] = useState<"target" | "comparison">("target");
  const [index, setIndex] = useState(0);
  const panel = useRef<HTMLElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const active = useRef<AbortController | null>(null);
  const setExtremes = useAppStore((s) => s.setExtremes);
  const family = metrics[draft.metric].family;
  const context = useExtremesContext(true);
  const layer = useMapLayersQuery(archiveLayers(family, context.isError));
  const sites = family === "synop" && context.data
    ? context.data.stations
    : layer.data?.layers[0]?.geojson.features ?? [];

  useEffect(() => {
    heading.current?.focus();
    return () => active.current?.abort();
  }, []);

  const update = useCallback((patch: Partial<Draft>) => {
    active.current?.abort();
    setBusy(false);
    setError(null);
    setData(null);
    setEditing(true);
    setDraft((prev) => ({ ...prev, ...patch }));
  }, []);

  const add = useCallback((id: string) => {
    const ids = draft.station_ids;
    const valid = family === "synop" ? /^(synop:\d{5}|synop-archive:\d{9})$/ : /^hydro:\d{9}$/;
    if (!valid.test(id)) setError("Wybierz stację z listy albo wpisz poprawne ID dla tej metryki.");
    else if (ids.includes(id)) setError("Ta stacja jest już wybrana.");
    else if (ids.length >= 4) setError("Możesz porównać do czterech stacji. Najpierw usuń jedną.");
    else {
      update({ station_ids: [...ids, id] });
      return true;
    }
    return false;
  }, [draft.station_ids, family, update]);

  useEffect(() => {
    setExtremes({
      ...mapOverlay(draft, data, period, index),
      onPick: (id) => {
        if (panel.current) panel.current.scrollTop = 0;
        setEditing(true);
        add(id);
      },
    });
  }, [add, data, draft, index, period, setExtremes]);

  async function run(params: Draft, focusDay = "2021-06-22") {
    update(params);
    const query = asQuery(params);
    const issue = validate(query);
    if (issue) { setError(issue); return; }
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    const timeout = window.setTimeout(() => {
      controller.abort();
      setBusy(false);
      setError("Upłynął limit 15 sekund. Skróć zakres lub spróbuj ponownie.");
    }, 15_000);
    controller.signal.addEventListener("abort", () => window.clearTimeout(timeout));
    try {
      const result = await fetchExtremes(query, controller.signal);
      if (controller.signal.aborted) return;
      const days = result.stations[0].target.days;
      setIndex(Math.max(0, days.findIndex((d) => d.day === focusDay)));
      setPeriod("target");
      setData(result);
      setEditing(false);
      if (panel.current) panel.current.scrollTop = 0;
      heading.current?.focus();
    } catch (reason) {
      if (!controller.signal.aborted) {
        setError(reason instanceof Error && !(reason instanceof TypeError)
          ? reason.message : "Nie udało się połączyć z archiwum. Spróbuj ponownie.");
      }
    } finally {
      window.clearTimeout(timeout);
      if (active.current === controller) {
        active.current = null;
        setBusy(false);
      }
    }
  }

  return (
    <aside ref={panel} aria-labelledby="extremes-title"
      className="extremes min-h-0 min-w-0 overflow-auto overscroll-contain rounded-t-xl border-border bg-card text-sm shadow-lg md:rounded-none md:border-l">
      <div className="sticky top-0 z-10 flex items-center gap-2 border-b border-border bg-card px-3 py-2 sm:px-4">
        <ChartNoAxesCombined className="hidden size-5 text-primary sm:block" aria-hidden />
        <h2 ref={heading} id="extremes-title" tabIndex={-1} className="grow text-base font-semibold">
          Ekstrema i klimat
        </h2>
        {data && (
          <button type="button" className="ex-link" onClick={() => {
            if (panel.current) panel.current.scrollTop = 0;
            setEditing(!editing);
            setError(null);
          }}>
            {editing ? "Wróć do wyników" : "Zmień parametry"}
          </button>
        )}
        <button type="button" className={iconButtonClass} aria-label="Zamknij eksplorator"
          onClick={() => { setExtremes(null); focusExtremesToggle(); }}>
          <X className="size-4" aria-hidden />
        </button>
      </div>
      <div className="space-y-3 px-3 py-3 sm:px-4">
        <p className="text-xs text-muted-foreground">
          Archiwum IMGW-PIB · dane dobowe przetworzone przez MeteoLens.
          Aplikacja nie jest oficjalnym źródłem ostrzeżeń.
        </p>
        {editing && (
          <>
            {layer.isLoading || context.isLoading ? <p role="status">Ładowanie stacji mapy…</p> : !sites.length && (
              <p role="status" className="text-xs">Brak punktów na mapie. Możesz użyć ID z lokalnego archiwum.</p>
            )}
            <Controls draft={draft} update={update} sites={sites} add={add} error={error} busy={busy}
              onSubmit={() => run(draft)}
              cancel={() => {
                active.current?.abort();
                setBusy(false);
                setError("Anulowano analizę.");
              }} />
          </>
        )}
        {!editing && data && (
          <Results data={data} sites={sites} period={period} setPeriod={setPeriod} index={index} setIndex={setIndex}
            moveWindow={(range, day) => run({ ...draft, ...range, compare_start: null }, day)} />
        )}
      </div>
    </aside>
  );
}
