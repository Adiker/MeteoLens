import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { downloadExtremes, fetchExtremes, type ExtremesResponse } from "../../api/extremes";
import { useKeyboardShortcuts } from "../../hooks/useKeyboardShortcuts";
import { useAppStore } from "../../store/appStore";
import ExtremesExplorer from "./ExtremesExplorer";
import { asQuery, initialDraft, validate, windowFor } from "./model";

vi.mock("../../api/extremes", () => ({ fetchExtremes: vi.fn(), downloadExtremes: vi.fn() }));
vi.mock("../../api/extremesContext", () => ({ useExtremesContext: () => ({ data: { stations: [] } }) }));
vi.mock("../../api/queries", () => ({ useMapLayersQuery: () => ({ data: { layers: [] } }) }));

// Synthetic, intentionally incomplete series. No upstream or map calls.
function fixture(): ExtremesResponse {
  const query = { ...asQuery(initialDraft(null)), start: "2021-06-21", end: "2021-06-23" };
  return {
    query, generated_at: "2022-01-01T10:00:00Z", origin: "archive_import",
    temporal_resolution: "1d", synthetic: true, source_field: "SMDB", archive_kind: "synop_daily",
    algorithm: "typ 7", processed_notice: "Przetworzone", disclaimer: "Test", unit: "mm",
    attribution: "IMGW-PIB", empty_state: null,
    stations: [{
      station_id: "synop:12330", station_name: "Test-1", sources: [], excluded: {}, comparison: null,
      target: {
        start: query.start, end: query.end, observed_days: 2, expected_days: 3, missing_days: 1, dry_days: 1, wet_days: 1,
        mean: 9, total: 18, percentile_value: 17.1, exceedance_days: 1, spell_count: 1,
        spells: [{ start: "2021-06-22", end: "2021-06-22", peak: 18, days: 1 }],
        ranking: [{ rank: 1, day: "2021-06-22", value: 18 }, { rank: 2, day: "2021-06-21", value: 0 }],
        reference: { seasons: [], valid_years: 0, mean: null, percentile_value: null, anomaly: null, reason: "Za mało danych." },
        overlaps_reference: false,
        days: [0, 18, null].map((value, i) => ({
          day: "2021-06-" + (21 + i), value, missing_reason: value === null ? "source_missing" : null,
          raw_field: i === 0 ? "SMDB/WSMDB:9" : "SMDB/WSMDB:blank", source_index: null, quality_status: null,
          source_value: i === 0 ? null : value, source_missing: i === 2, interpretation: i === 0 ? "no_precipitation" : null,
        })),
      },
    }],
  };
}

function WithShortcuts() {
  useKeyboardShortcuts();
  return <ExtremesExplorer />;
}

const original = useAppStore.getState();
afterEach(() => {
  useAppStore.setState(original, true);
  vi.resetAllMocks();
});

describe("Ekstrema i klimat", () => {
  it("uses UTC day arithmetic for leap seasons, including the comparison limit", () => {
    expect(windowFor("2024-02-13", "month")).toEqual({ start: "2024-02-01", end: "2024-02-29" });
    const q = { ...asQuery(initialDraft(null)), ...windowFor("2024-02-29", "year") };
    expect(validate(q)).toBeNull();
    expect(validate({ ...q, compare_start: "2021-01-01" })).toContain("rocznicą");
    expect(validate({ ...q, reference_start: 1990 })).toContain("30");
  });

  it("links keyboard, map labels, rankings and exports to one result, preserving zero and missing", async () => {
    const data = fixture();
    vi.mocked(fetchExtremes).mockResolvedValue(data);
    const user = userEvent.setup();
    render(<WithShortcuts />);
    expect(screen.getByRole("heading", { name: "Ekstrema i klimat" })).toHaveFocus();
    fireEvent.change(screen.getByLabelText("Od"), { target: { value: data.query.start } });
    fireEvent.change(screen.getByLabelText("Do"), { target: { value: data.query.end } });
    await user.click(screen.getByRole("button", { name: "Analizuj" }));
    expect(fetchExtremes).toHaveBeenCalledWith(data.query, expect.any(AbortSignal));
    expect(await screen.findByText(/Dane syntetyczne/)).toBeVisible();
    expect(screen.getByText(/Brak anomalii/)).toBeVisible();
    expect(useAppStore.getState().extremes?.labels[0].exceeds).toBe(true);
    await user.click(screen.getByLabelText("Następny dzień"));
    expect(useAppStore.getState().extremes?.labels[0].exceeds).toBeNull();
    expect(screen.getByText(/brak pomiaru u źródła/)).toBeVisible();
    const ranking = screen.getByRole("heading", { name: /Ranking dni/ }).parentElement!;
    await user.click(within(ranking).getByRole("button", { name: "21.06.2021" }));
    expect(screen.getByLabelText("Dzień na mapie")).toHaveValue("2021-06-21");
    expect(useAppStore.getState().extremes?.labels[0]).toMatchObject({ exceeds: false, caption: "0 mm · Test-1" });
    expect(screen.getByText(/Status 9 · brak opadu/)).toBeVisible();
    expect(screen.getByText(/Dni suche/)).toHaveTextContent("0 mm) · 1");
    await user.click(screen.getByLabelText("Pobierz CSV"));
    expect(downloadExtremes).toHaveBeenCalledWith(data, "csv");
    await user.keyboard("{Escape}");
    expect(useAppStore.getState().extremes).toBeNull();
  });

  it("accepts map picks, prevents duplicates and clears incompatible stations", async () => {
    render(<ExtremesExplorer />);
    const clickMap = () => act(() => useAppStore.getState().extremes?.onPick?.("synop:12310"));
    clickMap();
    expect(screen.getByLabelText("Usuń synop:12310")).toBeVisible();
    clickMap();
    expect(screen.getByRole("alert")).toHaveTextContent("już wybrana");
    fireEvent.change(screen.getByLabelText("Metryka"), { target: { value: "flow" } });
    expect(screen.queryByLabelText("Usuń synop:12330")).toBeNull();
    expect(useAppStore.getState().extremes?.family).toBe("hydro");
    const typeId = (value: string) => {
      fireEvent.change(screen.getByLabelText("Dodaj stację"), { target: { value } });
      fireEvent.click(screen.getByRole("button", { name: "Dodaj" }));
    };
    typeId("synop:12330");
    expect(screen.getByRole("alert")).toHaveTextContent("poprawne ID");
    typeId("hydro:150200160");
    fireEvent.click(screen.getByLabelText("Porównaj okresy"));
    vi.mocked(fetchExtremes).mockRejectedValue(new Error("Archiwum niedostępne"));
    fireEvent.click(screen.getByRole("button", { name: "Analizuj" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Archiwum niedostępne"));
    expect(fetchExtremes).toHaveBeenCalledWith(expect.objectContaining({
      metric: "flow", station_ids: ["hydro:150200160"], compare_start: "2020-06-01",
    }), expect.any(AbortSignal));
  });

  it("aborts pending requests on user cancellation and unmount", () => {
    vi.mocked(fetchExtremes).mockImplementation(() => new Promise(() => {}));
    const { unmount } = render(<ExtremesExplorer />);
    const run = () => fireEvent.click(screen.getByRole("button", { name: "Analizuj" }));
    run();
    fireEvent.click(screen.getByRole("button", { name: "Anuluj" }));
    expect(vi.mocked(fetchExtremes).mock.calls[0][1]?.aborted).toBe(true);
    run();
    unmount();
    expect(vi.mocked(fetchExtremes).mock.calls[1][1]?.aborted).toBe(true);
  });
});
