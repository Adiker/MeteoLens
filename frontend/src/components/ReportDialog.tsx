import { Download, FileText } from "lucide-react";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";

import { ApiError, fetchPdf, type PdfRequest } from "../api/client";
import { isDateOnly, metricLabel } from "../lib/format";
import { ALERTING_DISCLAIMER } from "../lib/userData";
import { Spinner } from "./primitives";

const TITLES = {
  station: "Raport stacji",
  warning: "Raport ostrzeżenia",
  freshness: "Świeżość źródeł",
  location: "Raport lokalizacji",
  map: "Raport mapy",
};

export interface Report {
  request: PdfRequest;
  summary: string;
  metrics?: string[];
}

const DAY_MS = 86_400_000;

function rangeError(request: PdfRequest) {
  if (request.kind !== "station") return;
  if (!isDateOnly(request.from) || !isDateOnly(request.to)) return "Podaj obie daty.";
  if (request.from > request.to) return "Data końcowa nie może być wcześniejsza niż początkowa.";
  if (Date.parse(request.to) - Date.parse(request.from) >= 31 * DAY_MS) {
    return "Wybierz zakres do 31 dni, wliczając obie daty.";
  }
}

function reportError(error: unknown, kind: PdfRequest["kind"]) {
  if (error instanceof ApiError) {
    if (error.code === "report_limit") {
      return kind === "station"
        ? "Za dużo danych do wydruku. Skróć zakres lub wybierz jedną metrykę."
        : "Za dużo danych do wydruku. Zawęź wybór.";
    }
    if (error.code === "cache_empty" || error.code === "cache_invalid" || error.status === 404) {
      return "Brakuje danych do tego raportu. Sprawdź świeżość źródeł.";
    }
    if (error.code === "history_unavailable") return "Historia pomiarów jest niedostępna.";
    if (error.code === "ambiguous_warning") {
      return "Źródło podaje sprzeczne wersje ostrzeżenia. Sprawdź historię zmian.";
    }
    if (error.code === "report_failed") return "Nie udało się utworzyć raportu. Spróbuj ponownie.";
    if (error.status === 503 || error.status === 429) {
      return "Serwer jest zajęty. Spróbuj ponownie za chwilę.";
    }
    if (error.status === 422) return "Sprawdź zakres i filtry raportu.";
  }
  if ((error instanceof ApiError && error.status === 504) ||
      (error instanceof Error && error.name === "TimeoutError")) {
    return "Minął czas oczekiwania na PDF. Spróbuj ponownie z mniejszym zakresem.";
  }
  return "Nie udało się pobrać pliku PDF. Sprawdź połączenie i spróbuj ponownie.";
}

function savePdf(blob: Blob, request: PdfRequest) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  const range = request.kind === "station" ? `-${request.from}-${request.to}` : "";
  link.download = `meteolens-${request.kind}${range}.pdf`;
  try {
    document.body.append(link);
    link.click();
  } finally {
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 1_000);
  }
}

const fieldClass = "block w-full min-w-0 rounded-md border border-border bg-background px-2 py-2 text-sm text-foreground";

export function ReportDialog({ report, onClose }: { report: Report; onClose: () => void }) {
  // Freeze scope at open, even if a background refetch or a playing timeline advances.
  const [request, setRequest] = useState(report.request);
  const dialog = useRef<HTMLDialogElement>(null);
  const controller = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const titleId = useId();
  const invalid = rangeError(request);

  useEffect(() => {
    dialog.current?.showModal();
    return () => controller.current?.abort();
  }, []);

  function close() {
    controller.current?.abort();
    dialog.current?.close();
    onClose();
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (invalid || controller.current) return;
    controller.current = new AbortController();
    const { signal } = controller.current;
    setBusy(true);
    setError(undefined);
    try {
      const pdf = await fetchPdf(request, signal);
      if (signal.aborted) return;
      savePdf(pdf, request);
      close();
    } catch (reason) {
      if (!signal.aborted) {
        setError(reportError(reason, request.kind));
        setBusy(false);
        controller.current = null;
      }
    }
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby={titleId}
      onCancel={close}
      className="m-auto max-h-[90dvh] w-[calc(100%-1.5rem)] max-w-md overflow-y-auto rounded-lg border border-border bg-card p-5 text-card-foreground shadow-xl backdrop:bg-black/50"
    >
      <form className="space-y-4" onSubmit={submit} onChange={() => setError(undefined)}>
        <header className="space-y-1">
          <h2 id={titleId} className="flex items-center gap-2 text-base font-semibold">
            <FileText aria-hidden className="size-5 text-primary" /> {TITLES[request.kind]} · PDF
          </h2>
          <p className="break-words text-sm">{report.summary}</p>
        </header>
        {request.kind === "station" && (
          <fieldset className="min-w-0 space-y-3 text-xs font-medium" disabled={busy}>
            <label className="block space-y-1">
              <span>Metryka raportu</span>
              <select
                className={fieldClass}
                value={request.metric ?? ""}
                onChange={(e) => setRequest({ ...request, metric: e.target.value || undefined })}
              >
                <option value="">Wszystkie metryki</option>
                {report.metrics?.map((metric) => (
                  <option key={metric} value={metric}>{metricLabel(metric)}</option>
                ))}
              </select>
            </label>
            <div className="grid gap-3 min-[400px]:grid-cols-2">
              {(["from", "to"] as const).map((field) => (
                <label key={field} className="min-w-0 space-y-1">
                  <span>{field === "from" ? "Od (UTC)" : "Do (UTC)"}</span>
                  <input
                    type="date"
                    required
                    className={fieldClass}
                    value={request[field]}
                    onChange={(e) => setRequest({ ...request, [field]: e.target.value })}
                  />
                </label>
              ))}
            </div>
            <p className="font-normal text-muted-foreground">
              Do 31 pełnych dni UTC i 500 pomiarów. Zakres określa, jakich danych szukamy.
              Stacja może mieć tylko pojedynczy zapis.
            </p>
          </fieldset>
        )}
        {request.kind === "map" && (
          <p className="text-sm">Raport pokazuje zapisane dane bez podkładu mapy i rastrów produktów.</p>
        )}
        {request.kind === "location" && (
          <p className="text-sm">Raport zawiera współrzędne. Sprawdź je przed udostępnieniem.</p>
        )}
        <div className="space-y-1 border-t border-border pt-3 text-xs text-muted-foreground">
          <p>Źródło danych: IMGW-PIB. Dane IMGW-PIB zostały przetworzone przez MeteoLens.</p>
          {["warning", "map", "location"].includes(request.kind) && <p>{ALERTING_DISCLAIMER}</p>}
        </div>
        {(invalid || error) && (
          <p role="alert" className="text-sm font-medium text-red-800 dark:text-red-300">
            {invalid || error}
          </p>
        )}
        {busy && <div role="status"><Spinner label="Tworzenie raportu PDF…" /></div>}
        <div className="flex flex-wrap justify-end gap-2 text-sm">
          <button type="button" className="rounded-md border border-border px-3 py-2 hover:bg-muted" onClick={close}>
            Anuluj
          </button>
          <button
            type="submit"
            disabled={busy || Boolean(invalid)}
            className="inline-flex items-center gap-1.5 rounded-md bg-primary px-3 py-2 font-semibold text-primary-foreground hover:brightness-110 dark:text-background"
          >
            <Download aria-hidden className="size-4" /> Pobierz PDF
          </button>
        </div>
      </form>
    </dialog>
  );
}

export function ReportButton({ report }: { report: Report }) {
  const [active, setActive] = useState<Report>();
  return (
    <>
      <button
        type="button"
        aria-haspopup="dialog"
        className="inline-flex items-center gap-1.5 rounded-md border border-border bg-background px-3 py-1.5 text-sm hover:border-primary"
        onClick={() => setActive(report)}
      >
        <FileText aria-hidden className="size-3.5" /> {TITLES[report.request.kind]} · PDF
      </button>
      {active && <ReportDialog report={active} onClose={() => setActive(undefined)} />}
    </>
  );
}
