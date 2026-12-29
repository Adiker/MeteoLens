# MeteoLens

**Status: public alpha (`v0.1.0-alpha`).** MeteoLens works end to end against
live IMGW-PIB data, but it is an alpha: expect the gaps listed in
[Known Limitations](#known-limitations) (radar downloads are blocked at the
source and history starts empty unless refreshed or backfilled). Validation evidence:
[docs/release/STAGE_21_VALIDATION_2026-07-14.md](docs/release/STAGE_21_VALIDATION_2026-07-14.md)
and
[docs/release/STAGE_21_PRETAG_2026-07-20.md](docs/release/STAGE_21_PRETAG_2026-07-20.md).
Release notes:
[docs/release/RELEASE_NOTES_v0.1.0-alpha.md](docs/release/RELEASE_NOTES_v0.1.0-alpha.md).
Stage 23 evidence:
[docs/release/STAGE_23_VALIDATION_2026-07-24.md](docs/release/STAGE_23_VALIDATION_2026-07-24.md).
Stage 24 evidence:
[docs/release/STAGE_24_VALIDATION_2026-07-27.md](docs/release/STAGE_24_VALIDATION_2026-07-27.md).

MeteoLens is a web application for visualising public IMGW-PIB weather and
hydrological data for Poland. Stages 0-21 (research, documentation, backend
API, IMGW integration, the frontend map UI, quality/test hardening, production
deployment, observation history, geometry datasets, product timeline,
PWA/power-user features, public-alpha release polish, the reviewed geometry
dataset MVP with bundled PRG voivodeship/county polygons, the product
rendering MVP with the COSMO 2 m temperature map overlay, bounded SYNOP daily
archive backfill, the public API/SDK/export stabilization pass, documentation
status stabilization, reviewed WMO OSCAR/Surface synop station coordinates,
Stage 19 public-internet security hardening, Stage 20 production
observability/backup/recovery, Stage 21 validation plus this alpha tag,
reviewed Stage 22 hydro basin geometry, and bounded Stage 23 daily CODZ
hydrological archive backfill, plus Stage 24 prospective warning history and
change timeline) are implemented. Stage 25 adds measured performance limits,
source isolation and visible stale-data notices. Stage 26 adds five
[printable reports](#pdf-weather-briefings) from local data. Stage 27 adds an
independent explorer of daily archives. See
[TASKS.md](TASKS.md) for the full staged backlog.

The working package name is `meteolens`. Possible future product names:
PogodoScope, HydroMeteo Atlas, MeteoMapa PL.

## Ekstrema i klimat (Stage 27)

W pasku mapy wybierz **Ekstrema**, a potem **Poznań-Ławica · 22.06.2021**
i **Analizuj**. Wynik pokazuje 22 czerwca na tle miesiąca. **Dzień**,
**Miesiąc** i **Rok** przy wykresie zmieniają zakres wokół zaznaczonej daty.
Kliknięcie słupka, dnia w kalendarzu, miejsca w rankingu lub początku epizodu
aktualizuje datę na mapie. Na klawiaturze użyj strzałek suwaka lub kalendarza.
Escape zamyka widok.

1. Wybierz **Zmień parametry** i dodaj Leszno (`synop:12418`) i Piłę
   (`synop:12230`) z mapy albo po identyfikatorze. Zachowaj dobową sumę
   opadu i czerwiec 2021. Włącz **Porównaj okresy**, wybierz 1 czerwca 2020
   jako drugi początek i ponownie uruchom analizę.
2. Wybierz wiersz stacji i okresu. Sprawdź wskazaną dobę, jednostkę,
   liczbę dni z danymi, zakres, braki i źródło. Znacznik oznacza położenie
   znanej stacji. Nie gwarantuje dostępności serii. Suma dotyczy wyłącznie
   obserwowanych dni. Nie porównuj bezpośrednio sum o różnym pokryciu.
3. Próg jest edytowalny. Dla temperatury wybierz maksimum lub minimum
   dobowe i kierunek. Epizody to kolejne dni spełniające warunek użytkownika.
   Dla hydrologii wybierz stację `hydro:<PSKDSZS>`. Stan wody odnosi się
   do lokalnego zera wodowskazu.
4. **Pokrycie sezonów** pokazuje, z jakich lat pochodzi odniesienie.
   Anomalia średniej wymaga pięciu sezonów z pokryciem ≥90% każdy oraz
   pokrycia ≥90% całej bazy i badanego okresu. To porównanie opisowe.
   **CSV** i **JSON** pobierają tę samą analizę wszystkich stacji, łącznie
   z brakami, źródłami, progami i opisem obliczeń.

**Rzeczywiste dane.** Eksplorator czyta tylko lokalne importy. Administrator
może użyć istniejącego [importu dziennego](API_CONTRACT.md) na własnym
serwerze. Dla Ławicy obowiązuje zweryfikowane połączenie NSP `352160330`
z `synop:12330`. Po autoryzacji administrator zleca
`POST /api/v1/archive/backfill/synop-daily?from=2021-06-01&to=2021-06-30`
z nagłówkiem `X-MeteoLens-Admin-Token` poza przeglądarką i sprawdza wynik
oraz ostrzeżenia importera. Trzeba osobno zapewnić pozostałe zakresy, np.
czerwce lat 2011–2020 dla bazy. Uwzględnij limity plików i dni, w tym
liczbę rocznych ZIP-ów stacyjnych. Jeśli brakuje plików, stacja pozostanie
bez wyniku. Przy braku pomiarów sprawdź identyfikator, zakres i rodzinę
archiwum, a także status importu. Samo odświeżenie bieżących pomiarów
nie wypełnia historii dobowej.

[Opis zdarzenia IMGW-PIB](https://obserwator.imgw.pl/2021/12/07/miejskie-powodzie-winny-klimat-czy-czlowiek/)
podaje 79,4 mm dla Ławicy i 136,9 mm dla stacji opadowej w Gruszczynie.
To kontekst, bez weryfikacji wiersza SMDB. Aplikacja nie podstawia tych liczb,
nie przypisuje Gruszczynowi serii SYNOP i nie ustala rekordu miasta.
Znacznik północy UTC identyfikuje dobę źródłową. Z sumy dobowej nie wynikają
godziny akumulacji ani natężenie deszczu.

**Próba offline.** Po instalacji zależności i Chromium wykonaj w `frontend`
polecenie `npm run test:e2e -- extremes.spec.ts`. Test używa działających
FastAPI i Vite oraz wymyślonych, oznaczonych wartości z syntetycznych
ZIP-ów w nowej bazie testowej. Scenariusz obejmuje też stację bez danych.
[Metody i macierz pól](docs/products/EXTREMES.md) ·
[Wydajność i przekroczone budżety](docs/release/STAGE_27_PERFORMANCE.md).

Źródło danych rzeczywistych: IMGW-PIB. Dane IMGW-PIB zostały przetworzone
przez MeteoLens. Aplikacja nie jest oficjalnym źródłem ostrzeżeń.

## Data freshness and response time

An amber map notice lists stale or unavailable layers. A stale layer can still
show the last successful retrieval after a timeout. Check the retrieval and
measurement times in the details panel. An unconfirmed status means the client
cannot establish freshness. Incomplete warning coverage cannot establish that
there are no warnings. Consult IMGW-PIB for official warnings.

The chart and expert tools load on demand. A busy API may ask the client to
retry after one second. Narrow large requests by station, metric, time range,
layer or bounding box. The [local performance report](docs/release/STAGE_25_PERFORMANCE.md)
includes the offline load tests and supported workload.

## What It Does

- Show Poland as the main interactive map view.
- Display layers for synoptic stations, hydrological stations, meteorological
  stations, meteorological warnings, and hydrological warnings.
- Show measurement timestamp, retrieval timestamp, data delay, source, missing
  values, and processed-data notices.
- Provide simple and expert modes.
- Support search, "My location", station details, warning details, charts,
  exports, keyboard shortcuts, permalinked map state, and light/dark/system
  themes.

## Current Status

Implemented now:

- IMGW-PIB source research.
- Architecture decision record in documentation.
- Public backend API contract.
- UI/UX specification.
- Legal attribution rules.
- Implementation backlog and staged task list.
- FastAPI backend with `/health`, `/api/v1/sources`, map layers, stations,
  warnings, location summary, and CSV/JSON/GeoJSON exports backed by the cache.
- React/Vite map-first frontend: layer toggles, station markers, station and
  warning details (with mobile bottom sheet), station search, "My location",
  ECharts station chart, CSV/JSON/GeoJSON/PNG exports, URL permalinks, keyboard
  shortcuts, light/dark/system theme, simple/expert mode, and explicit
  loading/empty/stale/partial/error states. Station metric lists use Polish
  labels and show the latest snapshot, while historical points remain in the
  chart.
- Docker Compose, `.env.example`, CI (backend, frontend, and E2E jobs), lint,
  and tests.
- IMGW-PIB HTTP client, parser layer, normalized models, file cache, and parser
  tests for current synop/hydro/meteo/warning endpoints plus product manifests.
- Live IMGW startup cache refresh (`METEOLENS_SYNC_ON_STARTUP`) and a periodic
  in-process refresh scheduler (`METEOLENS_REFRESH_ENABLED` with
  `METEOLENS_REFRESH_*_SECONDS` intervals), both enabled by default in Docker
  Compose, with their own refresh tests.
- Stage 6 quality work: expanded backend/frontend test coverage, a Playwright
  E2E suite, and verified attribution/missing-value handling (see
  [Known Limitations](#known-limitations)).
- Stage 7 production deployment: nginx + runtime images, production Compose
  file, and hardening checklist — see [DEPLOYMENT.md](DEPLOYMENT.md).
- Stage 8 observation history: SQLite history persisted on each successful
  IMGW refresh with configurable retention
  (`METEOLENS_OBSERVATION_RETENTION_DAYS`), a time-series API with metric,
  time-range, `interval`, and `limit` parameters plus `series_kind`
  snapshot-fallback metadata, station comparison and rankings endpoints,
  time-range exports, and a station chart that renders real multi-point line
  series when history exists.
- Stage 9 geometry and spatial warnings: a manifest-driven local geometry
  cache (`data/geometry/`, `METEOLENS_GEOMETRY_DIR`,
  `/api/v1/geometry/datasets`), TERYT/basin code-to-polygon mapping for
  warning map layers and warning details, polygon-based "My location" warning
  matching, and province/county/basin warning filters with explicit
  unresolved-geometry metadata (see `docs/geometry/GEOMETRY_SOURCES.md`).
- Stage 10 product timeline: IMGW product ID research
  (`docs/products/PRODUCT_RESEARCH.md`), product catalog and frame metadata
  APIs (`/api/v1/products`, `/api/v1/products/{id}/frames`,
  `/api/v1/map/timeline`), and a frontend timeline bar with play/step
  controls and explicit metadata-only / not-renderable labels.
- Stage 11 PWA and power-user features: cache freshness and
  warning-vs-station comparison endpoints, an expert-mode power-user panel
  (saved locations, saved map views, dashboard widgets, local alert rules,
  freshness monitor, advanced filters — all browser-local storage), and a
  minimal installable PWA shell.

- Stage 12 public alpha release polish: recorded local and production smoke
  tests against live IMGW data
  ([docs/release/SMOKE_TEST_2026-07-03.md](docs/release/SMOKE_TEST_2026-07-03.md)),
  a repeatable browser smoke script (`frontend/scripts/smoke.mjs`),
  populated-cache screenshots under `docs/screenshots/`, this alpha status
  section, and a
  [v0.1.0-alpha release checklist](docs/release/RELEASE_CHECKLIST_v0.1.0-alpha.md).

- Stage 13 reviewed geometry dataset MVP: a reviewed-manifest format with
  full source/legal metadata, a validating geometry import CLI
  (`python -m app.geometry.import_cli`), bundled PRG © GUGiK voivodeship and
  county polygons (so meteo warning polygons and province/county filters work
  out of the box), a reproducible conversion script
  (`scripts/geometry/convert_prg_shapefiles.py`), and reviewed-source geometry
  enrichment hooks. Stage 18 now bundles reviewed WMO OSCAR/Surface synop
  station coordinates, so synop markers can render with `coordinate_source`
  metadata — see
  `docs/geometry/GEOMETRY_SOURCES.md`.

- Stage 14 product rendering MVP: the first real rendered product layer —
  COSMO 2 m temperature decoded from public IMGW GRIB1 files server-side,
  reprojected from the model's rotated grid, and drawn on the map as a
  semi-transparent overlay with frame/run times, a legend, attribution, and a
  processed-data notice (`/api/v1/products/{id}/render/{filename}`). Rendering is
  an explicit opt-in ("Pokaż na mapie" in the timeline bar) because each new
  frame downloads a ~160 MB source file on the backend; rendered PNGs are
  cached with retention limits. Radar composites stay metadata-only — IMGW
  currently blocks public downloads of those files (documented in
  `docs/products/PRODUCT_RESEARCH.md`).

- Stage 15 historical archive backfill: an opt-in server-side importer for
  bounded daily SYNOP archive ranges
  (`POST /api/v1/archive/backfill/synop-daily?from=YYYY-MM-DD&to=YYYY-MM-DD`).
  Imported observations are written into the existing SQLite observation
  history with `origin: "archive_import"`, import-run metadata, IMGW-PIB
  attribution, processed-data notices, missing/null preservation, duplicate
  upserts, and retention interaction. The station observations API labels
  `live_refresh`, `archive_import`, and `mixed` series. A versioned map generated
  from the official IMGW station catalogue and current SYNOP endpoint now
  reconciles archive `NSP` values to current `id_stacji` values by station code,
  never by station name. Each imported point exposes the source `NSP`, mapping
  status/version/source/retrieval time; unmapped records remain explicit under
  `synop-archive:<NSP>`. The next controlled backfill also upgrades legacy
  pre-map archive rows through the same reviewed artifact.

- Stage 16 public API, SDK, and power-user exports: the `/api/v1` contract now
  documents versioning, compatibility, and responsible-use guidance; station
  observation range CSV/JSON exports, warning GeoJSON exports, and map-state
  JSON exports are available; the frontend export menu links them where
  relevant; `packages/meteolens-api-client/` contains a lightweight TypeScript
  client with OpenAPI-generated metadata; and runnable integration examples
  live in `examples/api/`.

- Stage 23 daily hydrological archive backfill: an admin-only, bounded,
  synchronous importer for IMGW `CODZ` annual and monthly ZIPs
  (`POST /api/v1/archive/backfill/hydro-daily`). It imports only daily water
  level, flow, and water temperature, preserves source sentinels/nulls and file
  provenance, exposes run/file progress, and applies authoritative corrections
  atomically per source file. The station panel requests one selected hydro
  metric and draws live and archive points as separate series with gaps for
  missing values.

- Stage 24 warning history: each successfully parsed warning refresh is
  persisted as an atomic prospective snapshot with exact or explicitly
  ambiguous identity, deduplicated versions, change classification, conflict
  reporting, and a two-complete-snapshot rule for unconfirmed disappearance.
  The warning panel now has `Aktywne` and `Historia` tabs, filters, CSV/JSON
  exports, retained historical detail, vertical timelines, and permalinked
  `history_id`. A fetch/parser failure or source `404` never creates a false
  removal, and the UI always shows the local completeness boundary,
  attribution, ambiguity, and official-warning disclaimer. History date filters
  cover complete Polish calendar days, conflict-only histories do not select an
  arbitrary record, and manual pruning never reuses a public history permalink.

- Stage 20 production operations: separate liveness/readiness health checks,
  private Prometheus metrics, request-correlated JSON logs, conservative Docker
  CPU/memory/log limits, and verified essential backup/restore tooling for
  SQLite, cache metadata, and geometry. See [DEPLOYMENT.md](DEPLOYMENT.md) and
  [the incident runbook](docs/operations/INCIDENT_RUNBOOK.md).

Remaining gaps: see [Known Limitations](#known-limitations) below.

## Data Sources

Primary source: IMGW-PIB public data service at
[danepubliczne.imgw.pl](https://danepubliczne.imgw.pl/).

The initial source set is documented in [DATA_SOURCES.md](DATA_SOURCES.md):

- current synoptic data,
- current hydrological data,
- current meteorological data,
- current meteorological warnings,
- current hydrological warnings,
- product/file API,
- archived warnings,
- measurement and observation archives.

## Quick Start

The backend currently builds [Pillow from a pinned upstream security
fix](SECURITY.md#temporary-pillow-source-pin). Install the Python development
headers, a C/C++ toolchain, JPEG and zlib headers before installing backend
dependencies. On Debian or Ubuntu with system Python use
`sudo apt-get install build-essential python3-dev libjpeg-dev zlib1g-dev`.
The Dockerfiles install their build prerequisites.

Run the backend locally:

```bash
cd backend
python -m venv .venv
.venv/bin/pip install ".[dev]"
.venv/bin/uvicorn app.main:app --reload
```

Run the frontend locally:

```bash
cd frontend
npm install
npm run dev
```

The frontend reads the backend base URL from `VITE_API_BASE_URL` (default
`http://localhost:8000`). If port 8000 is taken by another app, run the backend
elsewhere and point the frontend at it: copy `frontend/.env.example` to
`frontend/.env.local`, set `VITE_API_BASE_URL=http://localhost:<port>`, and
restart `npm run dev`. To populate the backend cache with live IMGW data during
manual backend startup, set `METEOLENS_SYNC_ON_STARTUP=true` before running
Uvicorn. With an empty cache the UI shows explicit empty/stale states instead of
mock data.

Run both with Docker Compose:

```bash
docker compose up --build
```

Docker Compose enables `METEOLENS_SYNC_ON_STARTUP=true`, so the backend fetches
the configured live IMGW sources and writes the normalized file cache before the
frontend is marked ready. It also enables `METEOLENS_REFRESH_ENABLED=true`, so
the backend keeps re-fetching each source on its configured
`METEOLENS_REFRESH_*_SECONDS` interval while it runs.

Daily SYNOP and CODZ hydrological archive backfills are manual, admin-only,
server-side, and bounded:

```bash
curl -X POST \
  -H "X-MeteoLens-Admin-Token: $METEOLENS_ADMIN_TOKEN" \
  "http://localhost:8000/api/v1/archive/backfill/hydro-daily?from=2024-01-01&to=2024-01-07"

curl -H "X-MeteoLens-Admin-Token: $METEOLENS_ADMIN_TOKEN" \
  "http://localhost:8000/api/v1/archive/backfill/runs?source_key=hydro&archive_kind=hydro_daily&limit=10"
```

Limits are controlled with `METEOLENS_ARCHIVE_BACKFILL_MAX_DAYS`,
`METEOLENS_ARCHIVE_BACKFILL_MAX_FILES`, and
`METEOLENS_ARCHIVE_BACKFILL_RATE_LIMIT_SECONDS`, plus hard download, ZIP and
row limits documented in `.env.example`. Archive fetching always runs
server-side; the browser never calls IMGW archive files directly.

Archive rows are not removed by
`METEOLENS_OBSERVATION_RETENTION_DAYS`; that setting prunes only
`live_refresh`. Manual archive cleanup is dry-run by default:

```bash
cd backend
python -m app.operations.archive_history prune \
  --archive-kind hydro_daily --from 2024-01-01 --to 2024-01-31
# Verify a current backup, repeat the command, then add --confirm.
```

Warning history has no automatic retention. Manual cleanup removes only whole,
closed histories older than the boundary and is also dry-run first:

```bash
cd backend
python -m app.operations.warning_history prune --before 2026-01-01
# Review exact history/version/snapshot/event counts, then repeat with --confirm.
```

Public API examples:

```bash
node examples/api/list-stations.mjs --type hydro --limit 5
node examples/api/check-source-freshness.mjs
node examples/api/active-warnings-for-location.mjs 52.23 21.01 --radius-km 75
```

The examples use `METEOLENS_API_BASE_URL` when the backend is not at
`http://localhost:8000`. See [examples/api/README.md](examples/api/README.md)
and [docs/power-user/OPENAPI_CLIENT.md](docs/power-user/OPENAPI_CLIENT.md).

Local URLs:

- Frontend: `http://localhost:5173`
- Backend healthcheck: `http://localhost:8000/health`
- Backend source status: `http://localhost:8000/api/v1/sources`

Production smoke test (nginx + runtime backend image):

```bash
cp deploy/.env.production.example .env.production
docker compose --env-file .env.production -f docker-compose.prod.yml up --build
```

Then open `http://localhost:8080`. See [DEPLOYMENT.md](DEPLOYMENT.md) and
[deploy/PRODUCTION_CHECKLIST.md](deploy/PRODUCTION_CHECKLIST.md).

## Stack

- Frontend: React, TypeScript, Vite, Tailwind CSS, shadcn/ui, MapLibre GL,
  Apache ECharts, TanStack Query, Zustand.
- Backend: Python, FastAPI, Pydantic, httpx, scheduler, SQLite for MVP, Alembic
  with a migration path to PostgreSQL/PostGIS/TimescaleDB.
- Deployment: Docker Compose for local and small production deployments.

## Screenshots

Captured on 2026-07-14 from a populated live IMGW-PIB cache (not fixtures);
every view keeps the IMGW-PIB attribution and processed-data notice visible.
The map now shows 62 reviewed-coordinate SYNOP markers and resolved PRG meteo
warning polygons. Hydro warnings render reviewed basin polygons when
`kod_zlewni` resolves against `hydro_basins` (see
[Known Limitations](#known-limitations)).

Map view with live station layers and the active warning list:

![Map view with live IMGW station layers](docs/screenshots/map-stations-light.png)

Station details in expert mode, with retrieval timestamp, data delay, explicit
missing fields, and raw source JSON:

![Station details panel in expert mode](docs/screenshots/station-details-expert.png)

Meteorological warning details with resolved reviewed administrative geometry:

![Warning details with missing geometry notice](docs/screenshots/warning-details-list.png)

Expert power-user panel with source freshness, saved locations/views, and
local alert rules (clearly labelled as not an official alerting system):

![Power-user panel with freshness monitor](docs/screenshots/power-user-panel.png)

To re-capture against a fresh live cache, follow
[docs/screenshots/README.md](docs/screenshots/README.md) or run the smoke
script with a screenshot directory (see
[docs/release/STAGE_21_VALIDATION_2026-07-14.md](docs/release/STAGE_21_VALIDATION_2026-07-14.md)).
The target layout is specified in [UI_UX.md](UI_UX.md).

## Exports

- CSV for selected station data, including selected time ranges.
- JSON for selected station details, station observation ranges, and current
  map state.
- GeoJSON for visible map objects.
- GeoJSON for warning polygons/non-spatial warning records with unresolved
  geometry metadata.
- CSV and JSON for the filtered warning-change feed, including uncertain
  events, classification basis, completeness boundary, attribution, processed
  notice, and official-warning disclaimer.
- PNG for the current map view.
- PDF for a station range, location, current warning, source freshness or
  selected map view.

Every export must include IMGW-PIB attribution and, when applicable, a processed
data notice.

### PDF weather briefings

Open a station, current warning or location and choose its **Raport … · PDF**
button. The toolbar's **Eksport danych** menu offers map and source reports.
Review the selection, then choose **Pobierz PDF**. Check location coordinates
before sharing the file. The report contains a copy of the data available at
generation time. Consult IMGW-PIB for official warnings.

Station reports default to seven UTC dates ending on the last known measurement.
A single snapshot cannot establish a week of measurements. Check the actual
coverage, per-point origin and missing values. If the download is too large,
select one metric or a shorter range (31 days and 500 points maximum).
Wait before retrying a busy renderer. Maps use local outlines and markers.
Product frames appear as availability information only.

Reinstall backend dependencies after updating. The package includes the fonts.
Generate eight offline examples without starting a server or refreshing data.

```bash
cd backend
uv sync --frozen --extra dev --python 3.12
.venv/bin/python -m tests.report_samples ../out/reports
```

See the [PDF guide and QA steps](docs/power-user/PDF_EXPORT_PLAN.md),
[HTTP parameters](API_CONTRACT.md#pdf-reports) and
[load test results](docs/release/STAGE_26_PERFORMANCE.md).

## Attribution

MeteoLens uses data from Instytut Meteorologii i Gospodarki Wodnej - Państwowy
Instytut Badawczy (IMGW-PIB). UI, exports, and documentation must identify
IMGW-PIB as the source. If MeteoLens normalizes, aggregates, interpolates, or
otherwise transforms data, the output must also say that IMGW-PIB data has been
processed.

See [LEGAL_ATTRIBUTION.md](LEGAL_ATTRIBUTION.md).

## License

MeteoLens code and documentation are released under the
[MIT License](LICENSE). Source weather and hydrological data remains governed
by the applicable IMGW-PIB terms and any other source-specific terms.

## Known Limitations

These are known, accepted gaps ahead of an MVP release — not bugs to silently
work around. Each one is either a documented backend constraint or an
intentional scope deferral; do not paper over them with mock/interpolated
data (see `AGENTS.md`).

- **Hydro warning polygons cover mapped basins only.** Stage 13 ships reviewed
  PRG voivodeship and county polygons for meteo TERYT codes. Stage 22 adds a
  reviewed `hydro_basins` dataset derived from II aPGW JCWP catchments
  (CC BY 4.0, PGW Wody Polskie) mapped to IMGW `kod_zlewni`. The committed
  import resolves **297 of 297** snapshot codes into 170 dissolved geometries
  (~992 KiB) via MPHP-core matching, name/voivodeship refinement, and curated
  coastal CW/TW rules (`mapping_precision`: standard/refined/coarse/coastal).
  Refined/coarse polygons approximate IMGW forecasting areas — see
  `docs/geometry/GEOMETRY_SOURCES.md` and
  `docs/geometry/hydro_basins.coverage.json`.
- **Synoptic station coordinates come from reviewed WMO metadata.**
  `api/data/synop` does not return `lat/lon`; Stage 18 bundles a reviewed
  `synop_stations` dataset resolved from WMO OSCAR/Surface by WIGOS ID, so
  current synop stations render as map markers with visible
  `coordinate_source` metadata. Future station IDs that are not present in the
  reviewed dataset remain explicit as `missing_lat_lon`.
- **Observation history is local-only.** Time series are persisted to SQLite
  from this deployment's own IMGW refreshes, and Stage 15 can optionally
  backfill bounded daily SYNOP ranges while Stage 23 imports daily CODZ
  hydrological observations. `ZJAW`, hydrological monthly summaries, and
  semi-annual/annual summary families remain unsupported. Fresh deployments
  without a live cache can still serve imported station observations by exact
  `hydro:<PSKDSZS>` or SYNOP station ID, but archive-only stations are not
  invented as map points. Automatic retention applies only to live refresh
  rows; archive cleanup is an explicit dry-run/`--confirm` operator action.
- **SYNOP reconciliation is source-map bounded.** The reviewed 2026-07-14 map
  resolves 61 of the 62 current SYNOP identifiers through the official IMGW
  `NSP` + station-code catalogue; the current `Platforma` station has no archive
  catalogue entry. Historical/non-current catalogue entries and future unknown
  `NSP` values are not guessed: they remain under `synop-archive:<NSP>` with an
  explicit mapping status. Refresh the versioned map with
  `python scripts/data/fetch_synop_station_mapping.py --dataset-version DATE
  --reviewed-at DATE` and review the diff before deployment.
- **Timeline/animation for products.** When cached product frame manifests exist,
  the bottom timeline shows frame metadata with play/step controls and explicit
  “metadata only / not renderable on map” labels. COSMO 2 m temperature frames
  additionally render as a map overlay after the explicit "Pokaż na mapie"
  opt-in; the first render of each frame downloads a ~160 MB GRIB file on the
  backend and can take tens of seconds before the cached PNG makes playback
  instant. Only leads up to `METEOLENS_PRODUCT_RENDER_MAX_LEAD_HOURS` every
  `METEOLENS_PRODUCT_RENDER_LEAD_STEP_HOURS` hours are renderable.
- **Basin filters match literal `kod_zlewni` values.** Province and county
  filters work against the bundled PRG datasets; the basin filter matches
  IMGW basin codes from warning metadata (including codes whose polygons
  remain unresolved).
- **No public cache-refresh endpoint.** Docker Compose populates the cache at
  backend startup via `METEOLENS_SYNC_ON_STARTUP=true` and keeps it fresh with
  the periodic scheduler (`METEOLENS_REFRESH_ENABLED=true`); there is still no
  user-facing "refresh data" API call.
- **Radar files are not downloadable from IMGW.** Verified 2026-07-05: every
  radar composite file URL (binaries and PNG previews) 307-redirects to an
  HTML page, so radar frames stay metadata-only
  (`rendering_status: download_blocked`) until IMGW restores public file
  delivery. Only the COSMO `*_00` 2 m temperature path renders on the map;
  other GRIB variables remain undecoded (see
  `docs/products/PRODUCT_RESEARCH.md` and `docs/products/RASTER_PIPELINE.md`).
- **Some `product` IDs are listed but not retrievable.** Research on 2026-07-01
  found 32/42 manifest IDs returning 404 at the detail endpoint; see
  `docs/products/PRODUCT_RESEARCH.md` for the full classification.
- **E2E tests run against seeded fixtures, not live IMGW-PIB.** `npm run
  test:e2e` seeds the backend cache from `backend/tests/fixtures` so CI does
  not depend on the real endpoint's availability or rate limits — it verifies
  the app's own request/response handling, not IMGW-PIB's live behavior.
- **Expert mode tools.** Saved locations, saved map views, local alert rules,
  freshness monitor, and warning-vs-station comparison live in the advanced panel
  (browser-local storage). MeteoLens is not an official alerting system.
- **Minimal PWA shell.** Manifest and service worker cache static assets only; IMGW
  data still requires a live backend connection.
- **Source-terms verification stays with the deployer.** Attribution and
  processed-data notices are implemented and tested, but deployers must still
  verify current IMGW-PIB terms before public or commercial use (see
  `LEGAL_ATTRIBUTION.md` → "Commercial And Public Use" and
  [deploy/PRODUCTION_CHECKLIST.md](deploy/PRODUCTION_CHECKLIST.md)).
- **This is a tagged public alpha, not a public-demo approval.** Validation,
  abuse protection, observability, and backup/restore checks are recorded, but
  a deployer must still review source terms and complete the per-host
  [production checklist](deploy/PRODUCTION_CHECKLIST.md) before exposing an
  instance.

## Troubleshooting

For scoped gaps in the current release, see [Known Limitations](#known-limitations)
above. For runtime problems (port conflicts, CORS, source errors), see
[TROUBLESHOOTING.md](TROUBLESHOOTING.md).

## Development Checks

For branch naming, commit messages, pull requests, and the squash/rebase/merge
policy, see [CONTRIBUTING.md](CONTRIBUTING.md).

Backend:

```bash
cd backend
.venv/bin/ruff check .
.venv/bin/pytest
```

Frontend:

```bash
cd frontend
npm run lint
npm test
npm run build
```

End-to-end (Playwright, drives a real backend + frontend against seeded
fixture data instead of live IMGW-PIB):

```bash
cd frontend
npx playwright install chromium  # first run only
npm run test:e2e
```

Live smoke test (drives a running stack — dev or production — through the
map, station details, warnings, exports, and expert tools; optionally captures
the README screenshots):

```bash
cd frontend
node scripts/smoke.mjs http://localhost:5173 http://localhost:8000 [screenshotDir]
```
