import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ReportDialog, type Report } from "./ReportDialog";

const station: Report = {
  request: {
    kind: "station", station_id: "hydro:151140030", metric: "water_level",
    from: "2026-06-24", to: "2026-06-30",
  },
  summary: "Przewoźniki",
  metrics: ["water_level", "water_temperature"],
};

describe("ReportDialog", () => {
  beforeEach(() => {
    // jsdom has no dialog methods. Native focus and Escape are exercised in Chromium.
    HTMLDialogElement.prototype.showModal = function () { this.open = true; };
    HTMLDialogElement.prototype.close = function () { this.open = false; };
  });

  afterEach(() => {
    Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
    Reflect.deleteProperty(HTMLDialogElement.prototype, "close");
    vi.unstubAllGlobals();
  });

  it("allows 31 inclusive UTC dates, rejecting a missing date, 32 dates and reversed ranges", () => {
    vi.stubGlobal("fetch", vi.fn());
    render(<ReportDialog report={station} onClose={vi.fn()} />);
    const download = screen.getByRole("button", { name: "Pobierz PDF" });
    const from = screen.getByLabelText("Od (UTC)");
    fireEvent.change(from, { target: { value: "2026-05-31" } });
    expect(download).toBeEnabled();
    for (const value of ["2026-05-30", "2026-07-01", ""]) {
      fireEvent.change(from, { target: { value } });
      expect(download).toBeDisabled();
      expect(screen.getByRole("alert")).toBeVisible();
    }
    expect(fetch).not.toHaveBeenCalled();
  });

  it.each([
    [422, "report_limit", /Skróć zakres/],
    [503, "report_busy", /Serwer jest zajęty/],
    [503, "cache_invalid", /Brakuje danych/],
    [503, "history_unavailable", /Historia pomiarów/],
    [504, "report_timeout", /Minął czas/],
  ] as const)("preserves selections after %s %s and offers manual retry", async (status, code, message) => {
    vi.stubGlobal("fetch", vi.fn(async () =>
      Response.json({ detail: { error: { code, message: "private details" } } }, { status })
    ));
    render(<ReportDialog report={station} onClose={vi.fn()} />);
    const metric = screen.getByLabelText("Metryka raportu");
    fireEvent.change(metric, { target: { value: "water_temperature" } });
    const download = screen.getByRole("button", { name: "Pobierz PDF" });
    fireEvent.click(download);
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.queryByText(/private details/)).not.toBeInTheDocument();
    expect(metric).toHaveValue("water_temperature");
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(download).toBeEnabled();
  });

  it.each(["cancel", "unmount"])("aborts pending work on %s and blocks double submission", (action) => {
    let signal: AbortSignal | undefined;
    vi.stubGlobal("fetch", vi.fn((_url, init) => {
      signal = init.signal;
      return new Promise(() => {});
    }));
    const ui = render(<ReportDialog report={station} onClose={vi.fn()} />);
    const download = screen.getByRole("button", { name: "Pobierz PDF" });
    fireEvent.click(download);
    expect(download).toBeDisabled();
    expect(screen.getByRole("status")).toHaveTextContent(/Tworzenie/);
    fireEvent.click(download);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(signal?.aborted).toBe(false);
    if (action === "cancel") fireEvent.click(screen.getByText("Anuluj"));
    else ui.unmount();
    expect(signal?.aborted).toBe(true);
  });
});
