import { API_BASE_URL } from "./client";
import type { ExtremesQuery, ExtremesResponse } from "./extremesTypes";

export type * from "./extremesTypes";

export async function fetchExtremes(query: ExtremesQuery, signal?: AbortSignal): Promise<ExtremesResponse> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value != null) params.set(key, String(value));
  }
  const response = await fetch(`${API_BASE_URL}/api/v1/extremes?${params}`, { signal });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail?.error?.message ?? (response.status === 422
      ? "Sprawdź zakres dat, próg i identyfikatory stacji."
      : `Nie udało się pobrać analizy (HTTP ${response.status}).`));
  }
  return response.json();
}

// A download always belongs to the displayed snapshot, even after re-import.
function cell(value: unknown): string {
  if (value == null) return "";
  if (typeof value === "number") return String(value);
  // CSV quoting alone cannot stop a spreadsheet from evaluating a formula.
  const text = String(value).replace(/[\r\n]/g, " ");
  const safe = /^\s*[=+@-]/.test(text) ? "'" + text : text;
  return '"' + safe.replace(/"/g, '""') + '"';
}

export function extremesCsv(report: ExtremesResponse): string {
  const { stations, ...metadata } = report;
  const comments = ["# report," + cell(JSON.stringify(metadata))];
  const rows = [
    "station_id,station_name,period,start,end,metric,unit,day,value,source_value,source_missing,interpretation,missing_reason,quality_status,raw_field,source_index,rank,expected_days,observed_days,missing_days",
  ];
  for (const { station_id, station_name, sources, excluded, ...periods } of stations) {
    comments.push("# station," + cell(JSON.stringify({ station_id, station_name, excluded })));
    sources.forEach((source, source_index) => {
      comments.push("# source," + cell(JSON.stringify({ station_id, source_index, ...source })));
    });
    for (const [period, data] of Object.entries(periods)) {
      if (!data) continue;
      const { days, ...summary } = data;
      comments.push("# period," + cell(JSON.stringify({ station_id, period, ...summary })));
      const ranks = new Map(data.ranking.map(({ day, rank }) => [day, rank]));
      for (const day of days) {
        rows.push([
          station_id, station_name, period, data.start, data.end, report.query.metric, report.unit,
          day.day, day.value, day.source_value, day.source_missing, day.interpretation,
          day.missing_reason, day.quality_status, day.raw_field, day.source_index,
          ranks.get(day.day), data.expected_days, data.observed_days, data.missing_days,
        ].map(cell).join(","));
      }
    }
  }
  return [...comments, ...rows, ""].join("\r\n");
}

export function downloadExtremes(report: ExtremesResponse, format: "csv" | "json") {
  const csv = format === "csv";
  const blob = new Blob([csv ? extremesCsv(report) : JSON.stringify(report)], {
    type: csv ? "text/csv;charset=utf-8" : "application/json",
  });
  const url = URL.createObjectURL(blob);
  try {
    const link = document.createElement("a");
    link.href = url;
    link.download = `meteolens-${report.synthetic ? "synthetic-" : ""}${report.query.metric}-${report.query.start}.${format}`;
    link.click();
  } finally {
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
