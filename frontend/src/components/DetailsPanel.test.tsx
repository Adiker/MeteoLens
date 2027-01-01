import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type {
  ObservationResponse,
  StationResponse,
  WarningHistoryResponse,
  WarningResponse,
} from "../api/client";
import { useAppStore } from "../store/appStore";
import { DetailsPanel } from "./DetailsPanel";

vi.mock("../lib/charts", () => ({
  init: () => ({
    setOption: () => {},
    resize: () => {},
    dispose: () => {},
  }),
}));

function renderWithClient() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <DetailsPanel />
    </QueryClientProvider>,
  );
}

function mockFetchByPath(handlers: Record<string, { status: number; body: unknown }>) {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      const match = Object.entries(handlers).find(([path]) => url.includes(path));
      if (!match) {
        return Promise.reject(new Error(`Unhandled fetch: ${url}`));
      }
      const [, { status, body }] = match;
      return Promise.resolve({
        ok: status >= 200 && status < 300,
        status,
        json: () => Promise.resolve(body),
      } as Response);
    }),
  );
}

const stationResponse: StationResponse = {
  generated_at: "2026-06-30T07:30:00Z",
  raw_available: true,
  latest_observed_at: "2026-06-30T07:00:00+02:00",
  data_delay_seconds: 1800,
  station: {
    kind: "station",
    id: "hydro:151140030",
    source_id: "151140030",
    source_key: "hydro",
    station_type: "hydro",
    name: "Przewoźniki",
    lat: 51.5253,
    lon: 14.8217,
    coordinate_source: "MeteoLens reviewed station fixture",
    region: "lubuskie",
    watercourse: "Skroda",
    observations: [
      {
        metric: "water_level",
        value: 227,
        unit: "cm",
        observed_at: "2026-06-30T07:00:00+02:00",
        raw_field: "stan_wody",
        missing: false,
      },
      {
        metric: "water_temperature",
        value: null,
        unit: "°C",
        observed_at: null,
        raw_field: "temperatura_wody",
        missing: true,
      },
    ],
    missing_fields: ["temperatura_wody"],
    source: {
      provider: "IMGW-PIB",
      source_key: "hydro",
      url: "https://danepubliczne.imgw.pl/api/data/hydro",
      retrieved_at: "2026-06-30T07:30:00Z",
      attribution: "Źródło danych: IMGW-PIB.",
      processed_notice: "Dane IMGW-PIB zostały przetworzone przez MeteoLens.",
    },
    raw: { id_stacji: "151140030" },
  },
};

const observationsResponse: ObservationResponse = {
  generated_at: "2026-06-30T07:30:00Z",
  station_id: "hydro:151140030",
  source: stationResponse.station.source,
  series_kind: "snapshot",
  series_origin: "live_refresh",
  origin_counts: { live_refresh: 2 },
  interval: "raw",
  empty_state: null,
  observations: stationResponse.station.observations,
};

const warningResponse: WarningResponse = {
  generated_at: "2026-06-30T07:30:00Z",
  geometry_status: "missing_area_geometry_dataset",
  raw_available: true,
  alerting_disclaimer: "MeteoLens nie jest urzędowym systemem ostrzegania.",
  warning: {
    kind: "warning",
    id: "warningsmeteo:Sk1",
    source_id: "Sk1",
    source_key: "warningsmeteo",
    warning_type: "meteo",
    event: "Burze",
    level: 2,
    probability: 70,
    valid_from: "2026-06-30T14:00:00+02:00",
    valid_to: "2026-06-30T20:00:00+02:00",
    published_at: "2026-06-30T06:32:00+02:00",
    office: "Centralne Biuro Prognoz",
    content: "Prognozowane są burze.",
    comment: null,
    areas: [{ area_type: "teryt", code: "1205", label: "1205" }],
    area_codes: ["1205"],
    missing_fields: [],
    source: stationResponse.station.source,
    raw: { id: "Sk1" },
    raw_available: true,
  },
};

const warningHistoryResponse: WarningHistoryResponse = {
  generated_at: "2026-07-27T10:10:00Z",
  attribution: "Źródło danych: IMGW-PIB.",
  processed_notice: "Dane IMGW-PIB zostały przetworzone przez MeteoLens.",
  alerting_disclaimer: "MeteoLens nie jest oficjalnym systemem ostrzegania.",
  history_is_prospective: true,
  history: {
    history_id: "wh:1",
    source_key: "warningsmeteo",
    source_id: "Sk1",
    warning_type: "meteo",
    office: "Centralne Biuro Prognoz",
    identity_status: "exact",
    status: "active",
    first_observed_at: "2026-07-27T10:00:00Z",
    last_observed_at: "2026-07-27T10:10:00Z",
    history_started_at: "2026-07-27T10:00:00Z",
    current_version_id: "wv:2",
    snapshots: [],
    versions: [
      {
        version_id: "wv:1",
        content_hash: "one",
        first_seen_at: "2026-07-27T10:00:00Z",
        last_seen_at: "2026-07-27T10:00:00Z",
        warning: { ...warningResponse.warning, level: 1 },
        raw: { id: "Sk1", stopien: "1" },
        source: warningResponse.warning.source,
      },
      {
        version_id: "wv:2",
        content_hash: "two",
        first_seen_at: "2026-07-27T10:10:00Z",
        last_seen_at: "2026-07-27T10:10:00Z",
        warning: { ...warningResponse.warning, level: 2 },
        raw: { id: "Sk1", stopien: "2" },
        source: warningResponse.warning.source,
      },
    ],
    events: [
      {
        event_id: "we:1",
        history_id: "wh:1",
        source_key: "warningsmeteo",
        source_id: "Sk1",
        warning_type: "meteo",
        detected_at: "2026-07-27T10:00:00Z",
        effective_at: "2026-07-27T10:00:00Z",
        change_kinds: ["first_observed"],
        changed_fields: [],
        classification_basis: "local_baseline",
        confidence: "confirmed",
        from_version_id: null,
        to_version_id: "wv:1",
        identity_status: "exact",
        history_status: "active",
        history_started_at: "2026-07-27T10:00:00Z",
        warning: { ...warningResponse.warning, level: 1 },
        source: warningResponse.warning.source,
        snapshot: null,
      },
      {
        event_id: "we:2",
        history_id: "wh:1",
        source_key: "warningsmeteo",
        source_id: "Sk1",
        warning_type: "meteo",
        detected_at: "2026-07-27T10:10:00Z",
        effective_at: "2026-07-27T10:10:00Z",
        change_kinds: ["updated", "escalated"],
        changed_fields: ["level"],
        classification_basis: "field_diff",
        confidence: "derived",
        from_version_id: "wv:1",
        to_version_id: "wv:2",
        identity_status: "exact",
        history_status: "active",
        history_started_at: "2026-07-27T10:00:00Z",
        warning: { ...warningResponse.warning, level: 2 },
        source: warningResponse.warning.source,
        snapshot: null,
      },
    ],
  },
};

describe("DetailsPanel", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    useAppStore.setState({ selection: null, mode: "simple" });
  });

  it("renders nothing when there is no selection", () => {
    useAppStore.setState({ selection: null });
    const { container } = renderWithClient();
    expect(container).toBeEmptyDOMElement();
  });

  it("shows station details, honoring missing values and delay", async () => {
    mockFetchByPath({
      "/stations/hydro%3A151140030/observations": { status: 200, body: observationsResponse },
      "/stations/hydro%3A151140030": { status: 200, body: stationResponse },
    });
    useAppStore.setState({ selection: { kind: "station", id: "hydro:151140030" }, mode: "simple" });

    renderWithClient();

    expect(await screen.findByText("Przewoźniki")).toBeInTheDocument();
    expect(screen.getByText("MeteoLens reviewed station fixture")).toBeInTheDocument();
    expect(screen.getByText("Braki danych:", { exact: false })).toBeInTheDocument();
    // Missing value must render as an explicit "no data" label, never as 0.
    expect(screen.getByText("brak danych")).toBeInTheDocument();
    // The source footer must carry attribution and the processed-data notice.
    expect(screen.getByText("Źródło danych: IMGW-PIB.")).toBeInTheDocument();
    expect(
      screen.getByText("Dane IMGW-PIB zostały przetworzone przez MeteoLens."),
    ).toBeInTheDocument();
  });

  it("shows a localized current snapshot without flattening history into duplicate rows", async () => {
    const meteoStation: StationResponse = {
      ...stationResponse,
      station: {
        ...stationResponse.station,
        id: "meteo:252170210",
        source_id: "252170210",
        source_key: "meteo",
        station_type: "meteo",
        name: "Kórnik",
        observations: [
          {
            metric: "ground_temperature",
            value: 24.5,
            unit: "°C",
            observed_at: "2026-07-13T11:10:00+02:00",
            raw_field: "temperatura_gruntu",
            missing: false,
          },
          {
            metric: "air_temperature",
            value: 21.7,
            unit: "°C",
            observed_at: "2026-07-13T11:10:00+02:00",
            raw_field: "temperatura_powietrza",
            missing: false,
          },
        ],
      },
    };
    const meteoHistory: ObservationResponse = {
      ...observationsResponse,
      station_id: meteoStation.station.id,
      series_kind: "history",
      observations: [
        ...meteoStation.station.observations,
        {
          metric: "ground_temperature",
          value: 30.3,
          unit: "°C",
          observed_at: "2026-07-13T10:10:00+02:00",
          raw_field: "temperatura_gruntu",
          missing: false,
        },
        {
          metric: "air_temperature",
          value: 25.5,
          unit: "°C",
          observed_at: "2026-07-13T10:10:00+02:00",
          raw_field: "temperatura_powietrza",
          missing: false,
        },
      ],
    };

    mockFetchByPath({
      "/stations/meteo%3A252170210/observations": { status: 200, body: meteoHistory },
      "/stations/meteo%3A252170210": { status: 200, body: meteoStation },
    });
    useAppStore.setState({
      selection: { kind: "station", id: "meteo:252170210" },
      mode: "simple",
    });

    renderWithClient();

    expect(await screen.findByText("Kórnik")).toBeInTheDocument();
    expect(await screen.findByText("Seria z odświeżeń live IMGW-PIB")).toBeInTheDocument();
    expect(screen.getAllByText("Temperatura przy gruncie")).toHaveLength(1);
    expect(screen.getAllByText("Temperatura powietrza")).toHaveLength(1);
    expect(screen.getByText("24,5 °C")).toBeInTheDocument();
    expect(screen.getByText("21,7 °C")).toBeInTheDocument();
    expect(screen.queryByText("30,3 °C")).not.toBeInTheDocument();
    expect(screen.queryByText("25,5 °C")).not.toBeInTheDocument();
  });

  it("selects one hydro metric and exposes archive provenance in expert mode", async () => {
    const archiveHistory: ObservationResponse = {
      ...observationsResponse,
      series_kind: "history",
      series_origin: "archive_import",
      origin_counts: { archive_import: 2 },
      observations: [
        {
          metric: "water_level",
          value: 120,
          unit: "cm",
          observed_at: "2024-01-01T00:00:00Z",
          raw_field: "COSTAN:120",
          missing: false,
          origin: "archive_import",
          archive_kind: "hydro_daily",
          quality_status: "not_provided_by_source",
          temporal_resolution: "1d",
          import_source_url: "https://danepubliczne.imgw.pl/codz_2024.zip",
          source_file_sha256: "a".repeat(64),
          source_file_last_modified: "Thu, 28 Aug 2025 12:27:00 GMT",
        },
        {
          metric: "water_level",
          value: 121,
          unit: "cm",
          observed_at: "2024-01-02T00:00:00Z",
          raw_field: "COSTAN:121",
          missing: false,
          origin: "archive_import",
        },
      ],
    };
    mockFetchByPath({
      "/stations/hydro%3A151140030/observations": {
        status: 200,
        body: archiveHistory,
      },
      "/stations/hydro%3A151140030": { status: 200, body: stationResponse },
    });
    useAppStore.setState({
      selection: { kind: "station", id: "hydro:151140030" },
      mode: "expert",
    });

    renderWithClient();
    expect(await screen.findByText("Przewoźniki")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Wykres" }));

    const metric = screen.getByLabelText("Metryka wykresu");
    expect(metric).toHaveValue("water_level");
    expect(await screen.findByText("hydro_daily")).toBeInTheDocument();
    expect(screen.getByText("a".repeat(64))).toBeInTheDocument();
    expect(vi.mocked(fetch).mock.calls.some(([url]) =>
      String(url).includes("metric=water_level"),
    )).toBe(true);
    fireEvent.change(metric, { target: { value: "flow" } });
    await waitFor(() =>
      expect(vi.mocked(fetch).mock.calls.some(([url]) =>
        String(url).includes("metric=flow"),
      )).toBe(true),
    );
  });

  it("shows warning details with the missing-geometry notice and attribution", async () => {
    mockFetchByPath({
      "/warnings/warningsmeteo%3ASk1": { status: 200, body: warningResponse },
    });
    useAppStore.setState({ selection: { kind: "warning", id: "warningsmeteo:Sk1" }, mode: "simple" });

    renderWithClient();

    expect(await screen.findByText("Burze")).toBeInTheDocument();
    expect(screen.getByText("Brak geometrii obszaru")).toBeInTheDocument();
    expect(screen.getByText("Źródło danych: IMGW-PIB.")).toBeInTheDocument();
    expect(
      screen.getByText("Dane IMGW-PIB zostały przetworzone przez MeteoLens."),
    ).toBeInTheDocument();
  });

  it("renders the retained timeline inline for an active warning", async () => {
    mockFetchByPath({
      "/warning-histories/wh%3A1": { status: 200, body: warningHistoryResponse },
      "/warnings/warningsmeteo%3ASk1": {
        status: 200,
        body: {
          ...warningResponse,
          warning: {
            ...warningResponse.warning,
            history_id: "wh:1",
            history_available: true,
            history_started_at: "2026-07-27T10:00:00Z",
            history_identity_status: "exact",
          },
        },
      },
    });
    useAppStore.setState({
      selection: { kind: "warning", id: "warningsmeteo:Sk1" },
      mode: "simple",
    });

    renderWithClient();

    expect(await screen.findByText("Oś zmian")).toBeInTheDocument();
    expect(screen.getByText("Zaktualizowano · Podniesiono stopień")).toBeInTheDocument();
    expect(screen.getByText(/1 — żółty → 2 — pomarańczowy/)).toBeInTheDocument();
  });

  it("shows geometry_not_found when the dataset is loaded but codes are unmatched", async () => {
    mockFetchByPath({
      "/warnings/warningshydro%3Aw1": {
        status: 200,
        body: {
          ...warningResponse,
          geometry_status: "geometry_not_found",
          warning: {
            ...warningResponse.warning,
            id: "warningshydro:w1",
            source_key: "warningshydro",
            warning_type: "hydro",
            event: "Susza hydrologiczna",
            areas: [{ area_type: "basin", code: "W_G_PM_0_A", label: "morze" }],
            area_codes: ["W_G_PM_0_A"],
            geometry_status: "geometry_not_found",
          },
        },
      },
    });
    useAppStore.setState({ selection: { kind: "warning", id: "warningshydro:w1" }, mode: "simple" });

    renderWithClient();

    expect(await screen.findByText("Susza hydrologiczna")).toBeInTheDocument();
    expect(screen.getByText("Brak dopasowania geometrii")).toBeInTheDocument();
    expect(screen.queryByText("Brak geometrii obszaru")).not.toBeInTheDocument();
  });

  it("shows resolved warning geometry without the missing-geometry notice", async () => {
    mockFetchByPath({
      "/warnings/warningsmeteo%3ASk1": {
        status: 200,
        body: {
          ...warningResponse,
          geometry_status: "resolved",
          warning: {
            ...warningResponse.warning,
            geometry_status: "resolved",
            resolved_areas: [
              {
                area_type: "teryt",
                code: "1205",
                label: "powiat myślenicki",
                dataset_key: "teryt_counties",
              },
            ],
            unresolved_areas: [],
          },
        },
      },
    });
    useAppStore.setState({ selection: { kind: "warning", id: "warningsmeteo:Sk1" }, mode: "simple" });

    renderWithClient();

    expect(await screen.findByText("Burze")).toBeInTheDocument();
    expect(screen.queryByText("Brak geometrii obszaru")).not.toBeInTheDocument();
    expect(screen.getByText("Geometria obszaru dostępna")).toBeInTheDocument();
    expect(screen.queryByText(/przybliżenie obszaru prognostycznego/)).not.toBeInTheDocument();
  });

  it("flags non-standard hydro basin mapping_precision as an approximation", async () => {
    mockFetchByPath({
      "/warnings/warningshydro%3Aw1": {
        status: 200,
        body: {
          ...warningResponse,
          geometry_status: "resolved",
          warning: {
            ...warningResponse.warning,
            id: "warningshydro:w1",
            source_key: "warningshydro",
            warning_type: "hydro",
            event: "Wezbranie z przekroczeniem stanów ostrzegawczych",
            areas: [{ area_type: "basin", code: "Z_P_WP_1856", label: "Test basin" }],
            area_codes: ["Z_P_WP_1856"],
            geometry_status: "resolved",
            resolved_areas: [
              {
                area_type: "basin",
                code: "Z_P_WP_1856",
                label: "Test basin",
                dataset_key: "hydro_basins",
                mapping_precision: "refined",
                mapping_method: "children+name_refine",
              },
            ],
            unresolved_areas: [],
          },
        },
      },
    });
    useAppStore.setState({ selection: { kind: "warning", id: "warningshydro:w1" }, mode: "simple" });

    renderWithClient();

    expect(
      await screen.findByText("Wezbranie z przekroczeniem stanów ostrzegawczych"),
    ).toBeInTheDocument();
    expect(screen.getByText("Geometria obszaru dostępna")).toBeInTheDocument();
    expect(screen.getByText(/precyzję mapowania refined/)).toBeInTheDocument();
    expect(screen.getByText(/przybliżenie obszaru prognostycznego IMGW/)).toBeInTheDocument();
  });

  it("opens a retained historical warning with a vertical, sourced change timeline", async () => {
    mockFetchByPath({
      "/warning-histories/wh%3A1": { status: 200, body: warningHistoryResponse },
    });
    useAppStore.setState({
      selection: { kind: "warning-history", id: "wh:1" },
      mode: "simple",
    });

    renderWithClient();

    expect(await screen.findByText("Historia ostrzeżenia meteo")).toBeInTheDocument();
    expect(screen.getByText("Oś zmian")).toBeInTheDocument();
    expect(screen.getByText("Zaktualizowano · Podniesiono stopień")).toBeInTheDocument();
    expect(screen.getByText(/1 — żółty → 2 — pomarańczowy/)).toBeInTheDocument();
    expect(
      screen.getByText(/MeteoLens nie jest oficjalnym systemem ostrzegania/),
    ).toBeInTheDocument();
  });

  it("does not choose an arbitrary version for a conflicting history", async () => {
    mockFetchByPath({
      "/warning-histories/wh%3A1": {
        status: 200,
        body: {
          ...warningHistoryResponse,
          history: {
            ...warningHistoryResponse.history,
            status: "ambiguous",
            current_version_id: null,
          },
        },
      },
    });
    useAppStore.setState({
      selection: { kind: "warning-history", id: "wh:1" },
      mode: "simple",
    });

    renderWithClient();

    expect(await screen.findByText("Konflikt danych źródłowych")).toBeInTheDocument();
    expect(screen.getByText("Historia nie ma reprezentatywnej wersji")).toBeInTheDocument();
    expect(screen.getByText(/nie wybiera arbitralnie żadnego z nich/)).toBeInTheDocument();
    expect(screen.getByText("Oś zmian")).toBeInTheDocument();
  });

  it("surfaces a dangling current-version reference as inconsistent data", async () => {
    mockFetchByPath({
      "/warning-histories/wh%3A1": {
        status: 200,
        body: {
          ...warningHistoryResponse,
          history: {
            ...warningHistoryResponse.history,
            current_version_id: "wv:missing",
          },
        },
      },
    });
    useAppStore.setState({
      selection: { kind: "warning-history", id: "wh:1" },
      mode: "simple",
    });

    renderWithClient();

    expect(await screen.findByText("Historia ma niespójne dane")).toBeInTheDocument();
    expect(screen.getByText(/bieżąca wersja nie występuje/)).toBeInTheDocument();
  });

  it("shows a cache-empty notice instead of masking the error as no-data", async () => {
    mockFetchByPath({
      "/stations/hydro%3Amissing": {
        status: 503,
        body: { detail: { error: { code: "cache_empty", message: "Brak cache" } } },
      },
    });
    useAppStore.setState({ selection: { kind: "station", id: "hydro:missing" }, mode: "simple" });

    renderWithClient();

    expect(await screen.findByText("Brak danych w cache")).toBeInTheDocument();
  });

  it("closes the panel when the close button is clicked", async () => {
    mockFetchByPath({
      "/stations/hydro%3A151140030/observations": { status: 200, body: observationsResponse },
      "/stations/hydro%3A151140030": { status: 200, body: stationResponse },
    });
    useAppStore.setState({ selection: { kind: "station", id: "hydro:151140030" }, mode: "simple" });

    renderWithClient();
    await screen.findByText("Przewoźniki");

    screen.getByLabelText("Zamknij panel szczegółów").click();

    await waitFor(() => expect(useAppStore.getState().selection).toBeNull());
  });
});
