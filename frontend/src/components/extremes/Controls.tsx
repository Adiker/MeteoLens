import { MapPin, X } from "lucide-react";
import { useState } from "react";

import type { ArchiveSite } from "../../api/extremesContext";
import type { ExtremeMetric } from "../../api/extremes";
import { isDateOnly } from "../../lib/format";
import { flyTo } from "../../lib/mapBus";
import { initialDraft, metricDefaults, metrics, windowFor, type Draft } from "./model";

interface Props {
  draft: Draft;
  update: (patch: Partial<Draft>) => void;
  sites: ArchiveSite[];
  add: (id: string) => boolean;
  onSubmit: () => void;
  error: string | null;
  busy: boolean;
  cancel: () => void;
}

const bounds = { min: "1900-01-01", max: "2100-12-31", required: true };
const years = { type: "number", min: 1900, max: 2100, required: true };

export default function Controls({ draft, update, sites, add, onSubmit, error, busy, cancel }: Props) {
  const [id, setId] = useState("");
  const info = metrics[draft.metric];
  const synop = info.family === "synop";
  const previous = draft.start.replace(/^\d{4}/, (y) => String(+y === 1900 ? 1901 : +y - 1));
  const compareStart = isDateOnly(previous) ? previous : previous.replace(/02-29$/, "02-28");
  const anchor = draft.start === "2021-06-01" && draft.end === "2021-06-30" ? "2021-06-22" : draft.start;
  const preset = () => {
    setId("");
    update({ ...initialDraft(null), compare_start: null });
  };
  function addTyped() {
    if (add(id.trim())) setId("");
  }

  return (
    <form className="space-y-3" onSubmit={(event) => {
      event.preventDefault();
      if (id.trim()) addTyped();
      else onSubmit();
    }}>
      <div className="flex flex-wrap items-center justify-between gap-1">
        <h3 className="font-semibold">Zakres analizy</h3>
        <button type="button" className="ex-link" onClick={preset}>Poznań-Ławica · 22.06.2021</button>
      </div>
      <label className="ex-label">Metryka
        <select value={draft.metric} onChange={(event) => {
          const metric = event.target.value as ExtremeMetric;
          const switched = metrics[metric].family !== info.family;
          if (switched) setId("");
          update({ ...metricDefaults(metric), station_ids: switched ? [] : draft.station_ids });
        }}>
          {(["synop", "hydro"] as const).map((family) => (
            <optgroup key={family} label={family === "synop" ? "SYNOP" : "Hydrologia · CODZ"}>
              {Object.entries(metrics).filter(([, m]) => m.family === family).map(([key, m]) => (
                <option key={key} value={key}>{m.label} ({m.unit})</option>
              ))}
            </optgroup>
          ))}
        </select>
      </label>
      <p className="text-xs text-muted-foreground">
        {draft.metric === "precipitation_sum"
          ? "Suma z jednej stacji w dobie IMGW. Nie określa natężenia opadu ani rekordu miasta."
          : !synop
            ? "CODZ · północ UTC oznacza dzień, nie godzinę pomiaru. Stany wody odnoszą się do lokalnych zer wodowskazów."
            : "Dobowa wartość źródłowa SYNOP. Migawki i pomiary godzinowe są pomijane."}
      </p>
      <fieldset className="min-w-0 space-y-2">
        <legend className="text-sm font-semibold">Stacje · {draft.station_ids.length}/4</legend>
        <ul className="flex flex-wrap gap-1" aria-label="Wybrane stacje">
          {draft.station_ids.map((code) => {
            const site = sites.find((item) => item.properties.id === code);
            const title = code === "synop:12330" ? "Poznań-Ławica" : site?.properties.name;
            return (
              <li key={code} className="flex min-w-0 items-center rounded-md bg-muted pl-2">
                {site && (
                  <button type="button" className="p-1.5" aria-label={"Pokaż na mapie " + code}
                    onClick={() => {
                      const [lng, lat] = site.geometry.coordinates;
                      flyTo({ lng, lat, zoom: 8 });
                    }}>
                    <MapPin aria-hidden className="size-4" />
                  </button>
                )}
                <span className="min-w-0 break-words py-1 text-xs">{title} {code}{!site && " · poza mapą"}</span>
                <button type="button" className="p-2" aria-label={"Usuń " + code}
                  onClick={() => update({ station_ids: draft.station_ids.filter((s) => s !== code) })}>
                  <X aria-hidden className="size-4" />
                </button>
              </li>
            );
          })}
        </ul>
        <div className="flex gap-2">
          <input className="flex-1" list="extreme-stations" aria-label="Dodaj stację" value={id}
            maxLength={32} placeholder={synop ? "Nazwa lub ID, np. synop:12418" : "Nazwa lub ID, np. hydro:150200160"}
            onChange={(e) => setId(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && id.trim()) { e.preventDefault(); addTyped(); }
            }} />
          <datalist id="extreme-stations">
            {sites.map(({ properties }) => (
              <option key={properties.id} value={properties.id}>{properties.name}</option>
            ))}
          </datalist>
          <button type="button" className="ex-button" disabled={!id.trim()} onClick={addTyped}>Dodaj</button>
        </div>
        <p className="text-xs text-muted-foreground">
          Kliknij punkt lub wybierz nazwę z listy. Bez współrzędnych wpisz pełny identyfikator
          {synop ? ", także synop-archive:NNNNNNNNN." : " hydro:NNNNNNNNN."}
        </p>
      </fieldset>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">Okres · maks. rok</h3>
        <div className="flex gap-3">
          {(["day", "month", "year"] as const).map((key, index) => (
            <button type="button" key={key} className="ex-link" disabled={!isDateOnly(draft.start)}
              onClick={() => update(windowFor(anchor, key))}>{["Dzień", "Miesiąc", "Rok"][index]}</button>
          ))}
        </div>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <label className="ex-label">Od
          <input type="date" {...bounds} value={draft.start} onChange={(e) => update({ start: e.target.value })} />
        </label>
        <label className="ex-label">Do
          <input type="date" {...bounds} value={draft.end} onChange={(e) => update({ end: e.target.value })} />
        </label>
      </div>
      <label className="flex items-center gap-2">
        <input type="checkbox" className="size-4" checked={draft.compare_start != null}
          onChange={(e) => update({ compare_start: e.target.checked ? compareStart : null })} />
        Porównaj okresy
      </label>
      {draft.compare_start != null && (
        <label className="ex-label">Początek porównania (tyle samo dni)
          <input type="date" {...bounds} value={draft.compare_start}
            onChange={(e) => update({ compare_start: e.target.value })} />
        </label>
      )}
      <div className="grid grid-cols-2 gap-2">
        <label className="ex-label">Baza od roku
          <input {...years} value={draft.reference_start} onChange={(e) => update({ reference_start: e.target.value })} />
        </label>
        <label className="ex-label">Baza do roku
          <input {...years} value={draft.reference_end} onChange={(e) => update({ reference_end: e.target.value })} />
        </label>
      </div>
      <p className="text-xs text-muted-foreground">Te same daty kalendarzowe w każdym roku bazy (1–30 lat). Anomalia wymaga 5 pełnych lub prawie pełnych sezonów i pokrycia ≥90%.</p>
      <div className="grid grid-cols-2 gap-2">
        <label className="ex-label">Kierunek rankingu
          <select value={draft.direction} onChange={(e) => update({ direction: e.target.value as Draft["direction"] })}>
            <option value="gte">Najwyższe (≥)</option>
            <option value="lte">Najniższe (≤)</option>
          </select>
        </label>
        <label className="ex-label">Próg ({info.unit})
          <input aria-label="Próg" type="number" step="any" min={draft.metric === "precipitation_sum" ? 0 : -1e6}
            max={1e6} required value={draft.threshold} onChange={(e) => update({ threshold: e.target.value })} />
        </label>
        <label className="ex-label">Percentyl (0–100)
          <input type="number" min={0} max={100} step="any" required value={draft.percentile}
            onChange={(e) => update({ percentile: e.target.value })} />
        </label>
        <label className="ex-label">Limit list (1–30)
          <input type="number" min={1} max={30} required value={draft.limit}
            onChange={(e) => update({ limit: e.target.value })} />
        </label>
      </div>
      <p className="text-xs text-muted-foreground">Próg jest przykładowy i możesz go zmienić. Epizody oznaczają kolejne dni spełniające ten warunek, bez przerw w danych.</p>
      {error && <p role="alert" className="rounded bg-warning/10 p-2">{error}</p>}
      <div className="flex flex-wrap items-center gap-2">
        <button type="submit" className="ex-button ex-primary" disabled={busy || Boolean(id.trim())}>Analizuj</button>
        {busy && <>
          <span role="status">Obliczanie…</span>
          <button type="button" className="ex-button" onClick={cancel}>Anuluj</button>
        </>}
      </div>
    </form>
  );
}
