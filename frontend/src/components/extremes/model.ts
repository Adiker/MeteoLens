import type {
  ExtremeDay, ExtremeMetric, ExtremePeriod, ExtremesQuery, ExtremesResponse,
} from "../../api/extremes";
import type { ExtremesLayer } from "../../map/extremes";
import type { Selection } from "../../store/appStore";

interface Metric {
  label: string;
  unit: string;
  family: ExtremesLayer["family"];
  threshold: number;
  lower?: boolean;
}

// These are editable examples, never warning thresholds.
export const metrics: Record<ExtremeMetric, Metric> = {
  precipitation_sum: { label: "Dobowa suma opadu", unit: "mm", family: "synop", threshold: 10 },
  max_temperature: { label: "Temperatura maksymalna", unit: "°C", family: "synop", threshold: 30 },
  min_temperature: { label: "Temperatura minimalna", unit: "°C", family: "synop", threshold: 0, lower: true },
  temperature: { label: "Średnia temperatura dobowa", unit: "°C", family: "synop", threshold: 20 },
  ground_min_temperature: { label: "Minimum przy gruncie", unit: "°C", family: "synop", threshold: 0, lower: true },
  water_level: { label: "Stan wody", unit: "cm", family: "hydro", threshold: 200 },
  flow: { label: "Przepływ", unit: "m³/s", family: "hydro", threshold: 100 },
  water_temperature: { label: "Temperatura wody", unit: "°C", family: "hydro", threshold: 20 },
};

export function metricDefaults(metric: ExtremeMetric) {
  const { threshold, lower } = metrics[metric];
  return { metric, threshold: String(threshold), direction: lower ? "lte" as const : "gte" as const };
}

type Numeric = "threshold" | "reference_start" | "reference_end" | "percentile" | "limit";
export type Draft = Omit<ExtremesQuery, Numeric> & Record<Numeric, string>;

export function initialDraft(selection: Selection | null): Draft {
  const id = selection?.kind === "station" && /^(synop|hydro|synop-archive):/.test(selection.id)
    ? selection.id : "synop:12330";
  return {
    ...metricDefaults(id.startsWith("hydro:") ? "water_level" : "precipitation_sum"),
    station_ids: [id], start: "2021-06-01", end: "2021-06-30",
    reference_start: "2011", reference_end: "2020", percentile: "95", limit: "10",
  };
}

export function asQuery(draft: Draft): ExtremesQuery {
  return {
    ...draft, threshold: Number(draft.threshold),
    reference_start: Number(draft.reference_start), reference_end: Number(draft.reference_end),
    percentile: Number(draft.percentile), limit: Number(draft.limit),
  };
}

// Day labels belong to the archive. Use UTC for calendar arithmetic only.
export const dayMs = 86_400_000;
export const dateAt = (start: string, index: number) =>
  new Date(Date.parse(start) + index * dayMs).toISOString().slice(0, 10);

export function windowFor(day: string, kind: "day" | "month" | "year") {
  const [year, month] = day.split("-").map(Number);
  switch (kind) {
    case "day": return { start: day, end: day };
    case "month": return {
      start: day.slice(0, 8) + "01",
      end: new Date(Date.UTC(year, month, 0)).toISOString().slice(0, 10),
    };
    case "year": return { start: year + "-01-01", end: year + "-12-31" };
  }
}

const decimal = new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 3 });
export const format = (value: number | null) => value === null ? "—" : decimal.format(value);
export const plDay = (day: string) => day.split("-").reverse().join(".");
export const spanLabel = ({ start, end }: Pick<ExtremePeriod, "start" | "end">) =>
  start === end ? plDay(start) : plDay(start) + " – " + plDay(end);
export const meets = (value: number, query: ExtremesQuery) =>
  query.direction === "gte" ? value >= query.threshold : value <= query.threshold;

export function mapOverlay(
  draft: Draft, data: ExtremesResponse | null, period: "target" | "comparison", index: number,
): ExtremesLayer {
  const family = metrics[draft.metric].family;
  if (!data) return {
    family, labels: draft.station_ids.map((id) => ({ id, caption: id, exceeds: null })),
  };
  return {
    family,
    date: plDay(data.stations[0][period]!.days[index].day),
    synthetic: data.synthetic,
    labels: data.stations.map((station) => {
      const value = station[period]!.days[index].value;
      const title = station.station_name || station.station_id;
      const unitValue = value === null ? "brak danych" : format(value) + " " + data.unit;
      return {
        id: station.station_id, caption: unitValue + " · " + title,
        exceeds: value === null ? null : meets(value, data.query),
      };
    }),
  };
}

const missingReasons: Record<string, string> = {
  source_missing: "brak pomiaru u źródła",
  source_null: "puste pole źródłowe",
  no_daily_row: "brak wpisu dobowego",
  source_sentinel: "kod braku pomiaru",
  invalid_provenance: "niespójne źródło",
  no_phenomenon: "brak zjawiska",
  incompatible_unit: "niezgodna jednostka",
  incompatible_resolution_or_family: "inna rozdzielczość lub rodzina danych",
};

export function quality(day: ExtremeDay) {
  if (day.interpretation === "no_precipitation") {
    return "Status 9 · brak opadu. Pole źródłowe puste, bez oznaczenia braku pomiaru. W analizie 0 mm";
  }
  if (day.value === null) {
    const reason = day.missing_reason;
    return "Brak danych" + (reason ? " · " + (missingReasons[reason] ?? reason) : "");
  }
  if (day.value === 0 && day.raw_field?.startsWith("SMDB/")) return "Zmierzono 0 mm";
  if (!day.quality_status || day.quality_status === "not_provided_by_source") return "Brak oceny jakości";
  return day.quality_status;
}

export function validate(query: ExtremesQuery) {
  if (!query.station_ids.length) return "Dodaj co najmniej jedną stację.";
  if (query.reference_end < query.reference_start || query.reference_end - query.reference_start >= 30) {
    return "Wybierz od 1 do 30 kolejnych lat bazy.";
  }
  const span = (Date.parse(query.end) - Date.parse(query.start)) / dayMs;
  if (!Number.isInteger(span) || span < 0 || span > 365) return "Wybierz od 1 do 366 kolejnych dni.";
  for (const start of [query.start, query.compare_start]) {
    if (!start) continue;
    const end = dateAt(start, span);
    const wraps = end.slice(0, 4) !== start.slice(0, 4);
    if (end > "2100-12-31" || (wraps && end.slice(5) >= start.slice(5))) {
      return "Oba okresy muszą kończyć się przed pierwszą rocznicą początku i najpóźniej w 2100 r.";
    }
    if (wraps && query.reference_end === 2100) return "Dla przełomu lat zakończ bazę najpóźniej w 2099 r.";
  }
  return null;
}
