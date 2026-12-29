# TASKS.md - MeteoLens Implementation Queue

## Repository Maintenance and Governance

- [x] Document the ongoing contribution policy for allowed branch prefixes,
  Conventional Commit-style subjects, topic-branch cleanup, pull requests, and
  squash/rebase/merge guidance.
- [x] Add a Dependabot-only exact-head squash auto-merge workflow with current
  base-SHA, CI/security, clean-mergeability, and one-merge-per-run guards.
- [x] Validate GitHub Actions workflow changes with pinned, checksum-verified
  `actionlint` in CI.

Acceptance criteria:

- [x] Mandatory guardrails and recommended workflow are clearly distinguished.
- [x] Contributors can choose an integration strategy without rewriting the
  published `main` history.

## Stage 0 - Research

- [x] Verify IMGW-PIB API info page and current endpoint list.
- [x] Verify current `synop`, `hydro`, `meteo`, `warningsmeteo`,
  `warningshydro`, and `product` endpoints.
- [x] Verify archive directories for historical meteo/hydro warnings.
- [x] Verify measurement and observation archive entry points.
- [x] Document source fields, formats, risks, and parser status.
- [x] Document legal attribution requirements.

## Stage 1 - Documentation

- [x] Create `README.md`.
- [x] Create `AGENTS.md`.
- [x] Create `CLAUDE.md`.
- [x] Create `ARCHITECTURE.md`.
- [x] Create `DATA_SOURCES.md`.
- [x] Create `LEGAL_ATTRIBUTION.md`.
- [x] Create `ROADMAP.md`.
- [x] Create `TASKS.md`.
- [x] Create `API_CONTRACT.md`.
- [x] Create `UI_UX.md`.
- [x] Create `DEPLOYMENT.md`.
- [x] Create `TROUBLESHOOTING.md`.
- [x] Create `CHANGELOG.md`.
- [x] Create initial project directories.

## Stage 2 - Skeleton

- [x] Create `frontend/` with React, TypeScript, Vite.
- [x] Add Tailwind CSS and shadcn/ui-style utility setup.
- [x] Add MapLibre GL dependency and initial map shell.
- [x] Create `backend/` with FastAPI, Pydantic, httpx, pytest.
- [x] Add backend healthcheck endpoint.
- [x] Add Docker Compose.
- [x] Add `.env.example`.
- [x] Add lint/format/test commands.
- [x] Add basic CI workflow.

## Stage 3 - IMGW Integration

- [x] Add IMGW HTTP client with timeouts, retries, response metadata, and clear
  error reporting.
- [x] Add raw response cache model.
- [x] Add parser for `api/data/synop`.
- [x] Add parser for `api/data/hydro`.
- [x] Add parser for `api/data/meteo`.
- [x] Add parser for `api/data/warningsmeteo`.
- [x] Add parser for `api/data/warningshydro`.
- [x] Add product manifest parser for `api/data/product`.
- [x] Add normalization layer.
- [x] Add parser fixtures from real IMGW responses for tests.
- [x] Add tests for null handling, numeric conversion, and timestamps.

## Stage 4 - Backend API

- [x] Add `/health`.
- [x] Add `/api/v1/sources`.
- [x] Add `/api/v1/map/layers`.
- [x] Add `/api/v1/stations`.
- [x] Add `/api/v1/stations/{id}`.
- [x] Add `/api/v1/stations/{id}/observations`.
- [x] Add `/api/v1/warnings`.
- [x] Add `/api/v1/warnings/{id}`.
- [x] Add `/api/v1/location/summary`.
- [x] Add CSV/JSON/GeoJSON export endpoints.
- [x] Add backend tests for cache-backed API endpoints and exports.
- [x] Update `API_CONTRACT.md` after implementation.

## Stage 5 - Frontend

- [x] Add map shell centered on Poland.
- [x] Add layer registry and toggles.
- [x] Add legends.
- [x] Add station and warning markers/polygons. Stations render as coloured
  markers; warnings render as a filterable list because the backend exposes no
  area geometry yet (`missing_area_geometry_dataset`). Polygons land when TERYT
  and basin geometry datasets are cached.
- [x] Add details panel and mobile bottom sheet.
- [x] Add search.
- [x] Add "My location".
- [x] Add charts. Snapshot cache exposes one timestamp per station, so the chart
  shows current metric values; multi-frame time series follows archive data.
- [x] Add export controls (station CSV/JSON, map GeoJSON, current-map PNG).
- [x] Add permalink state.
- [x] Add keyboard shortcuts and shortcut help.
- [x] Add light/dark/system mode.
- [x] Add simple/expert mode.
- [x] Add loading, empty, stale, partial, and error states.

Deferred within Stage 5 scope: the bottom timeline/animation control is inert
until time-aware (archive/radar) data exists, and province/time-range quick
filters wait for area geometry and archive series.

## Stage 6 - Quality

- [x] Add backend parser/API test coverage.
- [x] Add frontend component tests.
- [x] Add basic E2E tests.
- [x] Verify attribution in UI and exports.
- [x] Verify missing values are not converted to zero.
- [x] Keep station measurement lists localized and limited to the latest
  snapshot while the chart uses observation history.
- [x] Document known limitations before MVP release.
- [x] Wire live IMGW startup cache refresh for Docker Compose and add refresh
  tests.

## Stage 7 - Public Demo And Production Hardening

- [x] Add production deployment plan.
- [x] Add production Docker setup separate from dev Docker setup.
- [x] Replace the Vite dev server in production with a static frontend build
  served by nginx, Caddy, or an equivalent static server.
- [x] Keep the backend production image free of development-only dependencies.
- [x] Document reverse proxy and TLS setup.
- [x] Add production CORS configuration guidance.
- [x] Add restart policies and persistent volumes for small production
  deployments.
- [x] Add rate-limit, retry, and backoff guidance for IMGW access.
- [x] Add logging and monitoring requirements for source fetches, parser
  failures, stale cache, and API errors.
- [x] Add public deployment checklist.
- [x] Confirm the MIT License is documented in public deployment notes.
- [x] Verify current IMGW-PIB terms before public or commercial use.
- [x] Document populated-cache screenshot capture requirements for `README.md`.

## Stage 8 - Observation History And Real Time Series

- [x] Persist repeated observations instead of replacing each station with only
  the latest snapshot.
- [x] Design the SQLite observation-history schema with a migration path to
  PostgreSQL/PostGIS/TimescaleDB.
- [x] Add backend API contract for station time series.
- [x] Add time-series query parameters for metric, date/time range,
  aggregation interval, and limit.
- [x] Add time-series charts backed by real multi-point data.
- [x] Add station comparison.
- [x] Add rankings for highest temperature, lowest temperature, strongest wind,
  highest precipitation, and highest/lowest water level where applicable.
- [x] Add export support for selected time ranges.
- [x] Add retention policy for the local historical cache.
- [x] Preserve source timestamp, retrieval timestamp, data delay, attribution,
  missing values, and processed-data notice in historical views and exports.

## Stage 9 - Geometry Datasets And Spatial Warnings

- [x] Research legal/public TERYT administrative boundary datasets.
- [x] Research legal/public hydrological basin or catchment geometry datasets.
- [x] Research official station metadata or station coordinate lists for
  synoptic stations.
- [x] Add a source/legal review checklist for every external geometry dataset.
- [x] Design geometry import and cache pipeline.
- [x] Map meteorological warning TERYT codes to polygons.
- [x] Map hydrological warning basin or area codes to geometries where possible.
- [x] Reconcile synoptic station coordinates from an official or legally cleared
  station metadata source.
- [x] Add warning polygons on the map.
- [x] Add spatial matching for "My location" warnings.
- [x] Add province, county, and basin filters where geometry exists.
- [x] Clearly show missing geometry where mapping cannot be resolved.

## Stage 10 - Radar, Product Files, GRIB, And Timeline Animation

- [x] Research IMGW product API file types and identify high-value products.
- [x] Document product IDs that are stable, unstable, missing, or legally or
  technically risky.
- [x] Research radar-like products such as CAPPI, SRI, and MERGE if available
  from public sources.
- [x] Research GRIB/model files if available from public sources.
- [x] Defer binary parsing until formats, projection, licensing, file size, and
  cache strategy are documented.
- [x] Design raster/product ingestion pipeline.
- [x] Design tile generation or raster rendering strategy for MapLibre.
- [x] Add timeline and animation requirements for radar/product frames.
- [x] Add cache retention policy for large product files.
- [x] Add explicit UI labels for source time, frame time, missing frames, stale
  frames, and processed-data notice.

## Stage 11 - PWA, Local Alerts, Dashboards, And Power-User Features

- [x] Add PWA support planning.
- [x] Add saved locations.
- [x] Add saved map views.
- [x] Add user-defined dashboards.
- [x] Add local alert rules based on active warnings, thresholds, stale data,
  and nearby stations.
- [x] Add source availability dashboard.
- [x] Add data freshness monitor.
- [x] Add advanced expert filters.
- [x] Add warning-vs-measurement comparison.
- [x] Add trend and anomaly detection ideas.
- [x] Add generated public API client task from OpenAPI.
- [x] Keep alerting clearly separated from official warning responsibility;
  MeteoLens must not present itself as an official alerting system.

## Stage 12 - Public Alpha Release Polish

Goal: prepare the repository and app for an honest public alpha release.

Smoke-test record: `docs/release/SMOKE_TEST_2026-07-03.md`. The recorded run
used the supported `BACKEND_PORT`/`PUBLIC_HTTP_PORT` overrides because the
default host ports were taken locally.

- [x] Run and document a full local development smoke test with
  `docker compose up --build`.
- [x] Verify and record local smoke-test results for backend `/health`.
- [x] Verify and record local smoke-test results for backend `/api/v1/sources`.
- [x] Verify and record frontend map load against a populated live cache.
- [x] Verify and record station details behavior.
- [x] Verify and record warning details and warning list behavior.
- [x] Verify and record CSV, JSON, GeoJSON, and PNG exports.
- [x] Verify and record expert panel behavior.
- [x] Verify and record timeline shell behavior. With no cached product frame
  manifests the timeline stays hidden and `/api/v1/map/timeline` returns
  `layers: []`; that documented empty state is what the smoke script asserts.
- [x] Run and document a production smoke test using
  `cp deploy/.env.production.example .env.production` and
  `docker compose --env-file .env.production -f docker-compose.prod.yml up --build`.
  Required a small consistency fix: a root `.dockerignore` so the
  repository-root build context of `frontend/Dockerfile.prod` no longer trips
  over container-owned files in the `./data` bind mount.
- [x] Verify the configured public HTTP port opens during the production smoke
  test.
- [x] Capture populated-cache screenshots from real IMGW-backed data, not
  fixtures.
- [x] Add screenshots to `docs/screenshots/` and reference them from
  `README.md`.
- [x] Add a clear public-alpha status badge or section to `README.md`.
- [x] Add a short `v0.1.0-alpha` release checklist
  (`docs/release/RELEASE_CHECKLIST_v0.1.0-alpha.md`).
- [x] Fix documentation drift where `TASKS.md`, `README.md`, `CHANGELOG.md`, and
  `deploy/PRODUCTION_CHECKLIST.md` disagree.
- [x] Ensure screenshots visibly preserve IMGW-PIB attribution and
  processed-data notices.
- [x] Keep known limitations visible, including missing geometry, stale cache,
  and non-renderable product states.

Acceptance criteria:

- [x] A reviewer can reproduce the local and production smoke-test checks from
  documented commands (`docs/release/SMOKE_TEST_2026-07-03.md` plus
  `frontend/scripts/smoke.mjs`).
- [x] README screenshots show real IMGW-backed data and visible attribution.
- [x] `README.md`, `TASKS.md`, `CHANGELOG.md`, and
  `deploy/PRODUCTION_CHECKLIST.md` describe the same alpha readiness state.
  Tagging/publishing steps stay unchecked in the release checklist until the
  release is actually cut.

## Stage 13 - Reviewed Geometry Dataset MVP

Goal: make spatial warning features useful by adding a reviewed, reproducible
geometry dataset workflow.

Implemented: PRG © GUGiK voivodeship and county polygons are reviewed,
converted (`scripts/geometry/convert_prg_shapefiles.py`), validated, and
bundled under `data/geometry/`. Hydro basins (MPHP candidate) stay `planned`
until their own terms and mapping review is complete. The synop coordinate
mechanism was implemented and tested with fixtures in Stage 13, then the
reviewed WMO OSCAR/Surface dataset was bundled in Stage 18. Full review notes:
`docs/geometry/GEOMETRY_SOURCES.md`.

- [x] Select candidate public geometry sources for Polish province boundaries.
  Selected and implemented: PRG (GUGiK) via the GIS Support SHP mirror.
- [x] Select candidate public geometry sources for Polish county boundaries.
  Selected and implemented: PRG (GUGiK) via the GIS Support SHP mirror.
- [x] Select candidate public geometry sources for warning TERYT code matching.
  PRG `JPT_KOD_JE` attributes carry TERYT codes directly; live `warningsmeteo`
  codes resolved fully at import time.
- [x] Select candidate public hydrological basin or catchment geometries if
  legally usable. Candidate documented (MPHP, PGW Wody Polskie); **not**
  implemented — licensing and `kod_zlewni` mapping unverified.
- [x] Select a source for synoptic station coordinates from an official or
  legally cleared source. Candidate documented (WMO OSCAR/Surface; IMGW
  `wykaz_stacji.csv` has no coordinates); imported after Stage 18 terms review.
- [x] For every candidate dataset, document provider, canonical URL,
  license/terms URL, attribution text, public-use status, commercial-use status,
  caching/redistribution/screenshot/export implications, update cadence, and
  known limitations.
- [x] Add a reviewed dataset manifest format under `data/geometry/manifest.json`
  (format_version 2 with review metadata enforced by the loader).
- [x] Add an import/validation script or CLI for reviewed GeoJSON datasets
  (`python -m app.geometry.import_cli` plus reference metadata under
  `docs/geometry/metadata/`).
- [x] Validate GeoJSON syntax and expected geometry type before use.
- [x] Validate required dataset properties before use.
- [x] Validate TERYT, basin, or station identifier coverage before use.
- [x] Validate reasonable coordinate bounds for Poland before use.
- [x] Add backend tests for geometry manifest loading.
- [x] Add backend tests for invalid dataset rejection.
- [x] Add backend tests for TERYT-to-polygon mapping.
- [x] Add backend tests for unresolved geometry metadata.
- [x] Add backend tests for location-to-warning spatial matching.
- [x] Add frontend tests for warning polygon rendering when geometry exists.
- [x] Add frontend tests for fallback list-only state when geometry is missing.
- [x] Add frontend tests for province, county, and basin filters.
- [x] Update `docs/geometry/GEOMETRY_SOURCES.md`.
- [x] Update `DATA_SOURCES.md`.
- [x] Update `LEGAL_ATTRIBUTION.md`.
- [x] Update `README.md`.
- [x] Update `TASKS.md`.

Acceptance criteria:

- [x] The app can render at least one reviewed administrative geometry dataset
  on the warning layer (bundled PRG county/voivodeship polygons).
- [x] Missing or partial geometry remains explicit in API responses and UI
  (hydro basins and unresolved codes keep `geometry_not_found` /
  `missing_area_geometry_dataset`).
- [x] No unofficial or legally unclear geometry source is marked as implemented
  (MPHP stays planned until Stage 22; WMO OSCAR/Surface was promoted to
  implemented only after Stage 18 source/legal review).
- [x] Synoptic stations only appear as map markers after coordinates come from a
  reviewed source (`coordinate_source` metadata; Stage 18 now bundles the
  reviewed WMO OSCAR/Surface dataset).

## Stage 14 - Radar/Product Rendering MVP

Goal: turn the current product metadata/timeline shell into the first real
rendered product layer on the map.

- [x] Pick one technically realistic high-value product path first, such as a
  legally usable radar composite preview or a simple raster/tile pipeline for
  one stable product. (Chosen: COSMO `*_00` GRIB1 2 m temperature — format and
  grid documented by the product readme and verified live on 2026-07-05. Radar
  composites are blocked at the source: every public file URL 307-redirects to
  an HTML page; documented in `docs/products/PRODUCT_RESEARCH.md`.)
- [x] Avoid full GRIB or radar binary decoding in one large step unless the
  format is fully documented. (Narrow GRIB1 reader: simple packing plus
  rotated lat/lon GDS only; a single variable is decoded per render.)
- [x] Add product-detail refresh support so selected product frame manifests can
  be refreshed automatically with retention limits
  (`METEOLENS_PRODUCT_REFRESH_ENABLED`, `METEOLENS_PRODUCT_REFRESH_IDS`,
  startup sync + scheduler loop).
- [x] Add cache limits for product detail manifests and downloaded renderable
  files (`METEOLENS_PRODUCT_MAX_DETAIL_MANIFESTS`,
  `METEOLENS_PRODUCT_BINARY_MAX_FILES`, `METEOLENS_PRODUCT_MAX_CACHED_FILES`,
  age-based eviction via `METEOLENS_PRODUCT_FILE_RETENTION_HOURS`).
- [x] Add explicit source time, frame time, retrieval time, stale status,
  missing frame status, rendering status, attribution, and processed-data notice
  metadata (frames API, render metadata sidecars, PNG iTXt chunks, response
  headers).
- [x] Add backend API support for a renderable map layer descriptor only when
  frames are actually renderable (`renderable` block on timeline layers and
  the frames endpoint; metadata-only products keep `renderable: null`).
- [x] Add frontend support for selecting a renderable product layer (timeline
  layer picker plus an explicit "Pokaż na mapie" overlay opt-in).
- [x] Add frontend support for displaying frame time (frame time plus model
  run time).
- [x] Add frontend support for play, pause, and step controls across frames.
- [x] Add frontend labels for metadata-only or not-renderable frames when map
  rendering is unavailable (per-frame render window/step reasons, blocked
  radar downloads, overlay load errors).
- [x] Add tests for frame metadata parsing.
- [x] Add tests for retention policy.
- [x] Add tests for missing frame handling.
- [x] Add tests for stale frame handling.
- [x] Add tests for frontend timeline state.
- [x] Update `docs/products/PRODUCT_RESEARCH.md`.
- [x] Update `docs/products/RASTER_PIPELINE.md`.
- [x] Update `API_CONTRACT.md`.
- [x] Update `DATA_SOURCES.md`.
- [x] Update `README.md`.
- [x] Update `TASKS.md`.

Acceptance criteria:

- [x] At least one product path can be represented as a real map-renderable
  layer, or the docs clearly explain why the stage remains blocked by format or
  legal constraints. (COSMO 2 m temperature renders as a MapLibre image
  overlay; the radar path is documented as blocked at the source.)
- [x] The UI never presents metadata-only frames as rendered radar or model data.
- [x] All rendered or exported product views include IMGW-PIB attribution and a
  processed-data notice (timeline bar, layer descriptor, PNG iTXt metadata).

## Stage 15 - Historical Archive Backfill

Goal: add optional historical backfill so station charts and rankings do not
depend only on data collected after this deployment starts.

- [x] Research current IMGW public archive formats for synop observations.
- [x] Research current IMGW public archive formats for hydro observations.
- [x] Research current IMGW public archive formats for meteo observations.
- [x] Document archive endpoints or directories, file formats, update cadence,
  and legal notes.
- [x] Design an opt-in, bounded-time-range backfill process.
- [x] Ensure the backfill process is rate-limited and resumable.
- [x] Add clear progress and error reporting for backfill runs.
- [x] Keep archive fetching server-side; do not add direct browser-to-IMGW
  archive calls.
- [x] Add backend import logic for at least one archive source if legally and
  technically clear.
- [x] Normalize archive records into the existing observation-history schema.
- [x] Preserve source timestamp, retrieval/import timestamp, source attribution,
  processed-data notice, and missing/null values.
- [x] Add API metadata distinguishing live refresh history, imported archive
  history, and mixed series.
- [x] Add frontend labels for imported historical data.
- [x] Add tests for parser correctness.
- [x] Add tests for duplicate handling.
- [x] Add tests for null handling.
- [x] Add tests for time-range queries.
- [x] Add tests for retention interaction.
- [x] Add tests for mixed live/archive series.
- [x] Update `DATA_SOURCES.md`.
- [x] Update `API_CONTRACT.md`.
- [x] Update `README.md`.
- [x] Update `TASKS.md`.
- [x] Update `TROUBLESHOOTING.md`.

Acceptance criteria:

- [x] A fresh deployment can optionally import a bounded historical time range
  for at least one supported source.
- [x] Charts can show multi-point historical data immediately after a successful
  backfill.
- [x] Imported data is clearly labelled as processed IMGW-PIB data.

Stage 15 implementation note: daily SYNOP archives are implemented first through
`POST /api/v1/archive/backfill/synop-daily`. Hydrological archives and broader
meteorological archive families are researched and documented, but remain
planned parser/importer work.

## Stage 16 - Public API, SDK, And Power-User Exports

Goal: make MeteoLens easier to integrate, automate, and use as a data
exploration tool.

- [x] Stabilize and document the public API surface.
- [x] Generate or prepare a TypeScript API client from OpenAPI.
- [x] Add example scripts for listing stations.
- [x] Add example scripts for fetching station observations.
- [x] Add example scripts for exporting station time ranges.
- [x] Add example scripts for checking source freshness.
- [x] Add example scripts for getting active warnings for a location.
- [x] Add stronger station time-range CSV export support.
- [x] Add stronger station time-range JSON export support.
- [x] Add warning GeoJSON export support.
- [x] Add map state JSON export support.
- [x] Plan optional report-like PDF export without presenting it as implemented.
- [x] Add API versioning notes and a backwards-compatibility policy.
- [x] Add rate-limit and responsible-use notes for deployed instances.
- [x] Add tests for generated or exported API examples where practical.
- [x] Update `API_CONTRACT.md`.
- [x] Update `README.md`.
- [x] Update `ROADMAP.md`.
- [x] Update `TASKS.md`.
- [x] Update `CHANGELOG.md`.

Acceptance criteria:

- [x] A developer can understand the supported API without reading backend code.
- [x] Exported files include attribution and processed-data notices.
- [x] The frontend and generated client do not drift from the backend API
  contract.

Stage 16 implementation note: `API_CONTRACT.md` now documents the supported
`/api/v1` surface, compatibility policy, and responsible-use/rate-limit
guidance. `packages/meteolens-api-client/` contains a lightweight TypeScript
client with OpenAPI-generated metadata from
`scripts/api/generate_ts_client.py`. Runnable Node examples live under
`examples/api/`. New exports include `GET /api/v1/export/warnings.geojson` and
`GET /api/v1/export/map-state.json`; station observation range CSV/JSON exports
remain supported. Stage 26 adds a separate PDF briefing path.

## Stage 17 - Post-Stage-16 Stabilization

Goal: align documentation and release/status notes after Stage 16 without
changing runtime behavior, public API shape, schemas, source integrations, or
tests.

- [x] Confirm repository status and current branch before documentation edits.
- [x] Verify Stage 14-16 are consistently treated as implemented where code,
  tests, and docs exist.
- [x] Update `CLAUDE.md` so it no longer carries the old Stage 14-16 status.
- [x] Correct stale future-tense implementation notes in `ARCHITECTURE.md`.
- [x] Correct stale Stage 8/10 future-tense notes in `API_CONTRACT.md`.
- [x] Correct stale future-tense UX notes in `UI_UX.md` and keep future UX
  candidates separate from implemented behavior.
- [x] Update `ROADMAP.md` with Stage 17 and the then-planned next-stage
  candidates.
- [x] Update `CHANGELOG.md` with Stage 17 documentation/status cleanup.
- [x] Keep `README.md`, `DATA_SOURCES.md`, and `LEGAL_ATTRIBUTION.md` unchanged
  because they already describe the Stage 16 state and source/legal constraints
  consistently.
- [x] Do not add sources, change API/runtime behavior, or mark `hydro_basins`,
  `synop_stations`, PDF reports, or radar rendering as implemented.
- [x] Run backend lint/tests and frontend lint/tests/build.

Acceptance criteria:

- [x] Documentation no longer contains contradictory Stage 14-16 status notes.
- [x] `TASKS.md`, `README.md`, `ROADMAP.md`, `CHANGELOG.md`, and `CLAUDE.md`
  describe the same Stage 0-17 project state.
- [x] Stage 17 is clearly documentation/status stabilization only.
- [x] Future-stage items were listed as candidates, not implemented features.

## Stage 18 - Reviewed Synop Station Coordinates

Goal: render synoptic stations on the map only after importing reviewed station
coordinates from a legally documented source.

- [x] Review WMO OSCAR/Surface as the station-coordinate source for current
  IMGW SYNOP station IDs.
- [x] Verify public OSCAR/Surface station metadata can be fetched by WIGOS ID
  (`0-20000-0-<id_stacji>`).
- [x] Add a reproducible generator
  (`scripts/geometry/fetch_oscar_synop_stations.py`) that discovers current
  IMGW SYNOP IDs and resolves them through OSCAR/Surface.
- [x] Add reviewed metadata under `docs/geometry/metadata/synop_stations.json`.
- [x] Generate and import `data/geometry/synop_stations.geojson` through
  `python -m app.geometry.import_cli`.
- [x] Preserve WMO OSCAR/Surface attribution and IMGW-PIB measurement-source
  attribution in dataset metadata.
- [x] Keep commercial-use clearance conservative; public use is reviewed, but
  commercial deployments must re-review WMO/OSCAR terms.
- [x] Verify all current IMGW SYNOP station IDs resolve to reviewed coordinates
  during the Stage 18 import.
- [x] Add or update tests for the bundled production `synop_stations` dataset.
- [x] Update `README.md`.
- [x] Update `ARCHITECTURE.md`.
- [x] Update `API_CONTRACT.md`.
- [x] Update `DATA_SOURCES.md`.
- [x] Update `LEGAL_ATTRIBUTION.md`.
- [x] Update `docs/geometry/GEOMETRY_SOURCES.md`.
- [x] Update `UI_UX.md`.
- [x] Update `ROADMAP.md`.
- [x] Update `TASKS.md`.
- [x] Update `CHANGELOG.md`.

Acceptance criteria:

- [x] A fresh checkout includes a reviewed `synop_stations` dataset under
  `data/geometry/` and loads it through the existing geometry manifest.
- [x] Synop stations render as map markers when current IMGW cache data is
  present, with visible `coordinate_source` metadata.
- [x] Future unresolved station IDs remain explicit as `missing_lat_lon`.
- [x] No source/legal ambiguity is hidden; commercial deployments are told to
  re-review WMO/OSCAR terms.

## Stage 19 - Public Internet Security And Abuse Protection

Goal: safely expose Stage 0-18 functionality to public internet traffic.

- [x] Classify public, expensive, and administrative routes.
- [x] Disable archive backfill by default and protect enabled backfill with a
  deployment-local admin token.
- [x] Add authentication and public-deployment fail-closed tests.
- [x] Bound public requests, rendering/downloads, imports, concurrency, and
  duplicate expensive work.
- [x] Harden nginx and production containers with tested limits and restrictions.
- [x] Restrict credential-backed AI workflows to trusted actors and pin actions
  where practical.
- [x] Add dependency review, secret scanning, container scanning, and
  `SECURITY.md`.
- [x] Redact sensitive log values and avoid location query logging.
- [x] Update API, deployment, production checklist, security, task, and changelog
  documentation.

Acceptance criteria:

- [x] Unauthenticated users cannot run archive imports.
- [x] Expensive render/import operations are bounded and duplicate render work
  is coalesced.
- [x] Production containers and nginx safeguards are active and testable.
- [x] Untrusted commenters cannot trigger credential-backed AI workflows.
- [x] Logs do not emit tokens, signed URL signatures, or location query strings.

## Stage 20 - Production Observability, Backup And Recovery

Goal: make a public deployment diagnosable and recoverable.

Implementation tasks:

- [x] Separate liveness and readiness semantics.
- [x] Monitor IMGW source freshness and parser failures.
- [x] Monitor refresh durations and failures.
- [x] Monitor product downloads, render duration, queue state, and cache hits.
- [x] Monitor archive imports and failures.
- [x] Monitor SQLite size, cache size, product-cache size, disk usage, memory,
  and CPU.
- [x] Add structured and rotation-safe logs.
- [x] Add correlation or request identifiers where useful.
- [x] Add container resource limits suitable for a small self-hosted deployment.
- [x] Define operational thresholds and alert recommendations.
- [x] Improve graceful degradation when IMGW sources are unavailable.
- [x] Define `/data` backup scope for database, cache metadata, reviewed
  geometry, product manifests, rendered products, and local history.
- [x] Define restore commands and validation checks.
- [x] Verify restore from backup on a fresh volume.
- [x] Document persistent-volume upgrade and rollback guidance.
- [x] Write an incident-response and troubleshooting runbook.
- [x] Document what can be recreated from IMGW and what must be backed up.

Documentation tasks:

- [x] Update `DEPLOYMENT.md` with monitoring, thresholds, resource budgets, and
  backup/restore procedures.
- [x] Update `deploy/PRODUCTION_CHECKLIST.md` with observability, backup,
  restore-test, and incident-response gates.
- [x] Update `TROUBLESHOOTING.md` with public-deployment failure modes.
- [x] Record a restore-test result in `docs/release/` or another release note.

Test tasks:

- [x] Add health/readiness tests.
- [x] Add tests for degraded source and stale-cache reporting.
- [x] Add tests or smoke checks for backup and restore commands.
- [x] Add resource-exhaustion or cache-size smoke checks where practical.
- [x] Add log-shape tests for source failures, render failures, and archive
  import failures.

Non-goals and blocked items:

- [ ] Do not require managed cloud services for the reference deployment.
- [ ] Do not add alert delivery that could be confused with official IMGW-PIB
  warnings.

Acceptance criteria:

- [x] An operator can identify stale or failed sources without reading raw
  container output.
- [x] Disk and resource exhaustion risks are visible.
- [x] `/data` can be backed up and restored through documented commands.
- [x] A restore test is recorded.
- [x] Public deployment failure modes and recovery actions are documented.

## Stage 21 - Current-Main Production Validation And v0.1.0-alpha Release

Goal: validate the current Stage 0-20 application and publish the first honest
prerelease.

Implementation tasks:

- [x] Rerun development smoke tests against the current `main` validation commit.
- [x] Rerun production smoke tests against the current `main` validation commit.
- [x] Record exact commit SHA, date, Docker version, Compose version, and test
  environment.
- [x] Test a fresh named volume.
- [x] Test an upgrade from an existing pre-Stage-18 volume.
- [x] Verify bundled PRG geometry.
- [x] Verify bundled SYNOP station coordinates.
- [x] Verify SYNOP markers and `coordinate_source`.
- [x] Verify meteorological warning polygons.
- [x] Verify explicit missing hydro basin geometry.
- [x] Verify one real COSMO temperature frame render.
- [x] Verify cached replay of the rendered frame.
- [x] Verify render failure and source-unavailable states.
- [x] Verify a bounded archive backfill.
- [x] Verify live/archive/mixed observation series with reconciled real IMGW
  station identifiers. The reviewed 2026-07-14 IMGW catalogue/current mapping
  resolved archive `NSP=349190600` to current `id_stacji=12600`; a bounded live
  import returned `series_origin=mixed` with one point from each origin.
- [x] Verify exports and attribution.
- [x] Verify source outage behavior.
- [x] Test backup and restore.
- [x] Run a small abuse/load smoke test for expensive routes.
- [x] Update screenshots to match the current implementation.
- [x] Prepare release notes.
- [x] Move relevant `CHANGELOG.md` entries from `Unreleased` to a dated
  `0.1.0-alpha` section.
- [x] Align backend and frontend version metadata; keep README as an alpha
  candidate until the release is cut.
- [x] Define rollback steps.
- [x] Tag `v0.1.0-alpha`.
- [x] Create a GitHub prerelease.
- [x] Verify rendered release notes, screenshots, links, license, attribution,
  and known limitations.

Documentation tasks:

- [x] Update `docs/release/RELEASE_CHECKLIST_v0.1.0-alpha.md` as checks pass.
- [x] Record the current-main smoke-test run in `docs/release/`.
- [x] Update `README.md` screenshots and alpha status if the release is cut.
- [x] Update `CHANGELOG.md` only when the release is actually performed.
- [x] Keep known limitations prominently visible.

Test tasks:

- [x] Run backend tests and lint.
- [x] Run frontend tests, lint, and build.
- [x] Run E2E tests.
- [x] Run production smoke tests against nginx and runtime images.
- [x] Run fresh-volume and upgrade-path smoke tests.
- [x] Run backup/restore verification.
- [x] Run a small abuse/load smoke test for archive and product-render routes.

Non-goals and blocked items:

- [x] Do not tag or publish the release until Stages 19-20 acceptance criteria
  are met.
- [x] Do not promote the release beyond alpha.
- [x] Do not claim legal certainty for deployers who must re-review source
  terms.

Acceptance criteria:

- [x] A production smoke-test record exists for the current validation commit.
- [x] Both fresh install and persistent-volume upgrade paths pass.
- [x] Stage 13-20 behavior is covered, including the follow-up real SYNOP
  live/archive identifier reconciliation check.
- [x] The release checklist has no unresolved release-blocking items.
- [x] The release remains clearly labelled as alpha.
- [x] Known limitations are prominently visible.

## Stage 22 - Hydro Basin Geometry MVP

Goal: add hydrological warning polygons only after a reviewed and reproducible
basin-geometry source is available.

Implementation tasks:

- [x] Perform legal and source review of MPHP or an alternative official
  hydrological basin dataset.
- [x] Analyze public-use, commercial-use, redistribution, caching, screenshot,
  and export implications.
- [x] Build a reproducible import pipeline for the selected basin dataset.
- [x] Validate geometry type, coordinate bounds, simplification, and required
  properties.
- [x] Map IMGW `kod_zlewni` values to geometry identifiers.
- [x] Analyze coverage using real warning payloads.
- [x] Render hydrological warning polygons when codes resolve.
- [x] Add location matching against hydrological warning polygons.
- [x] Add basin filters backed by reviewed geometry.
- [x] Add dataset versioning and an update procedure.
- [x] Preserve attribution and processed-data notices.
- [x] Expose unresolved-code metadata for unmapped or ambiguous basin codes.

Documentation tasks:

- [x] Update `docs/geometry/GEOMETRY_SOURCES.md`.
- [x] Update `DATA_SOURCES.md`.
- [x] Update `LEGAL_ATTRIBUTION.md`.
- [x] Update `API_CONTRACT.md`.
- [x] Update `UI_UX.md`.
- [x] Update `README.md` known limitations after implementation.
- [x] Update `TASKS.md` only as work is completed.

Test tasks:

- [x] Add backend import and validation tests.
- [x] Add backend warning-code coverage tests with realistic fixtures.
- [x] Add API tests for hydro polygons and unresolved metadata.
- [x] Add frontend tests for hydro polygon rendering, basin filters, and
  list-only fallback.
- [x] Add export tests for basin geometry attribution and missing geometry.
- [x] Add upgrade tests for bundled or imported basin datasets.

Non-goals and blocked items:

- [x] Do not describe hydro basin polygons as implemented until the dataset
  review, import, API, UI, docs, and tests land.
- [x] Do not add legally unclear basin geometry.
- [x] Do not hide warnings whose basin codes remain unresolved.

Acceptance criteria:

- [x] Hydrological warning polygons render only from reviewed geometry.
- [x] `kod_zlewni` coverage and unresolved codes are documented and exposed.
- [x] Location matching includes hydro polygons where available.
- [x] Exports include correct basin attribution and processed-data notices.
- [x] Hydro warning gaps remain visible.

## Stage 23 - Hydrological Archive Backfill

Goal: extend bounded historical imports beyond daily SYNOP.

Implementation tasks:

- [x] Research hydro archive files, directory layout, formats, encodings, and
  update cadence.
- [x] Document parsing status and quality/status fields.
- [x] Handle nulls, sentinel values, measurement status, corrections,
  duplicates, and station-ID changes.
- [x] Add bounded and resumable hydro archive imports.
- [x] Add progress reporting for hydro import runs.
- [x] Apply admin protection and rate limits from Stage 19.
- [x] Define database retention interaction for hydro history.
- [x] Preserve live/archive/mixed-series behavior.
- [x] Add hydro charts, rankings, comparisons, and exports where data quality
  supports them.
- [x] Preserve attribution, source URLs, import timestamps, and processed-data
  notices.

Documentation tasks:

- [x] Update `DATA_SOURCES.md` with verified hydro archive formats only.
- [x] Update `API_CONTRACT.md` with supported import kinds and series metadata.
- [x] Update `LEGAL_ATTRIBUTION.md` if source terms or attribution differ.
- [x] Update `README.md` and `TROUBLESHOOTING.md`.
- [x] Update `TASKS.md` only as work is completed.

Test tasks:

- [x] Add parser tests using realistic hydro archive fixtures.
- [x] Add duplicate, null, sentinel, correction, and station-ID-change tests.
- [x] Add importer resume and bound tests.
- [x] Add retention interaction tests.
- [x] Add live/archive/mixed-series API tests.
- [x] Add frontend tests for hydro chart and export labels.

Non-goals and blocked items:

- [x] Do not claim support for archive families that remain unverified.
- [x] Do not add unbounded public import triggers.
- [x] Do not replace missing or invalid measurements with zero.

Acceptance criteria:

- [x] At least one verified hydro archive family imports through a bounded
  server-side path.
- [x] Imported hydro observations preserve source quality and missing-value
  metadata.
- [x] Live/archive/mixed labels remain visible in APIs, charts, and exports.
- [x] Unsupported archive families remain documented as unsupported.

## Stage 24 - Warning History And Change Timeline

Goal: preserve and explain how warnings change over time.

Implementation tasks:

- [x] Persist warning snapshots.
- [x] Define stable warning identity rules.
- [x] Detect creation, update, extension, escalation, downgrade, cancellation,
  and expiry events.
- [x] Support meteorological and hydrological warning history.
- [x] Add a warning-change API.
- [x] Add timeline UI for warning changes.
- [x] Add filters by warning type, level, phenomenon, office, and area.
- [x] Evaluate station correlation and keep it out of Stage 24; warning
  timelines remain independent from station observations.
- [x] Explicitly handle structured source corrections and duplicated warning
  records; never infer correction/cancellation from free text.
- [x] Define retention policy: no automatic retention, only dry-run-first
  removal of whole closed histories.
- [x] Add exports for warning history and change timelines.
- [x] Preserve attribution and the official-warning disclaimer.

Documentation tasks:

- [x] Update `ARCHITECTURE.md` with warning identity, snapshot, and retention
  design.
- [x] Update `API_CONTRACT.md` for warning-history endpoints.
- [x] Update `UI_UX.md` for the timeline interaction.
- [x] Update `DATA_SOURCES.md` for prospective live history and the deferred
  archive families.
- [x] Update `LEGAL_ATTRIBUTION.md` for exported warning history.
- [x] Update `README.md`, `CHANGELOG.md`, `TROUBLESHOOTING.md`, and `TASKS.md`
  after implementation.

Test tasks:

- [x] Add backend snapshot and identity tests.
- [x] Add change-detection tests for creation, update, extension, escalation,
  downgrade, cancellation, expiry, corrections, and duplicates.
- [x] Add API tests for warning-history filters and stable cursor pagination.
- [x] Add frontend timeline tests.
- [x] Add migration, backup/restore, atomic rollback, and retention tests.
- [x] Verify prune cannot reuse public history IDs and snapshot deduplication
  preserves parser-warning and duplicate-count changes.
- [x] Add E2E tests for a warning-change workflow.

Non-goals and blocked items:

- [x] Do not present MeteoLens as an official warning service.
- [x] Do not infer official warning changes when the source data is ambiguous;
  expose ambiguity instead.

Acceptance criteria:

- [x] Warning changes can be reviewed from persisted snapshots.
- [x] Change categories are deterministic and tested.
- [x] Timeline UI and exports preserve attribution and disclaimers.
- [x] Source corrections and duplicated records are explicit.

## Stage 25 - Performance And Scalability Hardening

Goal: document and verify the supported scale of a single MeteoLens deployment.

[Offline measurements, workload and regression limits](docs/release/STAGE_25_PERFORMANCE.md)

Implementation tasks:

- [x] Run frontend bundle analysis.
- [x] Lazy-load or code-split MapLibre, ECharts, expert tools, and heavy panels
  where measurements justify it.
- [x] Optimize GeoJSON payload size and rendering behavior.
- [x] Review API pagination and bounded query behavior.
- [x] Add or tune cache headers and compression.
- [x] Review SQLite queries and indexes.
- [x] Ensure memory-safe GRIB download and decode behavior.
- [x] Avoid unnecessary full-file copies in memory where practical.
- [x] Offload refresh persistence, isolate render admission and keep bounded
  render/import handlers in the FastAPI worker pool with synchronous HTTP
  results for compatibility.
- [x] Evaluate worker or job-queue options that fit the Docker Compose
  deployment.
- [x] Measure startup time and cache-warmup behavior.
- [x] Define resource budgets.
- [x] Document supported deployment size and regression thresholds.

Documentation tasks:

- [x] Update `ARCHITECTURE.md` with selected performance boundaries.
- [x] Update `DEPLOYMENT.md` with resource budgets and supported scale.
- [x] Update `API_CONTRACT.md` with pagination and bounded-query guidance.
- [x] Update `docs/products/RASTER_PIPELINE.md` if render behavior changes.
- [x] Update `TASKS.md` only as work is completed.

Test tasks:

- [x] Add load tests for map layers.
- [x] Add load tests for exports.
- [x] Add load tests for history queries.
- [x] Add load tests for archive imports.
- [x] Add load tests for product renders.
- [x] Add regression thresholds with measurable limits, not vague
  "performance improved" statements.

Non-goals and blocked items:

- Do not introduce Kubernetes-only dependencies for the reference scale.
- Do not optimize by hiding data-quality metadata or attribution.

Acceptance criteria:

- [x] Supported single-deployment scale is documented with measured limits.
- [x] Expensive routes have measurable budgets and regression thresholds.
- [x] Bundle, GeoJSON, database, render, and import bottlenecks are measured.
- [x] Performance changes preserve attribution, missing-value metadata, and
  known-limitations visibility.

## Stage 26 - PDF Reports And Shareable Weather Briefings

Goal: generate shareable reports without losing data-quality context or
attribution.

Implementation tasks:

- [x] Add station reports.
- [x] Add location reports.
- [x] Add current warning reports.
- [x] Add source freshness and selected map summaries.
- [x] Add selected time-range reports.
- [x] Include maps and charts.
- [x] Include source timestamps.
- [x] Include retrieval timestamps.
- [x] Include data delay.
- [x] Include missing-value metadata.
- [x] Include imported/live-series labels.
- [x] Include IMGW-PIB, PRG/GUGiK, and WMO OSCAR/Surface attribution where
  applicable.
- [x] Include processed-data notices.
- [x] Include the official-warning disclaimer.
- [x] Design an accessible print layout.
- [x] Choose a server-side generation model.
- [x] Apply resource and abuse limits from Stages 19 and 25.
- [x] Generate sample reports only from fixtures in CI.

Documentation tasks:

- [x] Update `docs/power-user/PDF_EXPORT_PLAN.md`.
- [x] Update `API_CONTRACT.md` for report endpoints.
- [x] Update `UI_UX.md` for report controls and print layout.
- [x] Update `LEGAL_ATTRIBUTION.md` for report attribution and metadata.
- [x] Update `README.md` and `TASKS.md` after implementation.

Test tasks:

- [x] Add deterministic report-generation tests.
- [x] Add fixture-only CI sample report tests.
- [x] Add accessibility and print-layout checks where practical.
- [x] Add tests for timestamps, missing metadata, imported/live labels,
  attribution, processed-data notices, and disclaimers.
- [x] Add abuse/resource-limit tests.

Non-goals and blocked items:

- Do not describe PDF reports as implemented until server-side generation,
  docs, and tests land.
- Do not generate CI samples from live IMGW data.
- Do not omit known limitations or data-quality metadata from reports.

Acceptance criteria:

- [x] Reports are generated server-side within documented resource limits.
- [x] Reports preserve source timestamps, retrieval timestamps, delay,
  missing-value metadata, attribution, processed-data notices, and disclaimers.
- [x] CI sample reports are deterministic and fixture-based.
- [x] PDF reports remain shareable alpha outputs, not official warnings.

The [Stage 26 guide](docs/power-user/PDF_EXPORT_PLAN.md) covers the five
templates and QA. Automated fixture tests are part of the existing pytest
and Playwright commands. [Local validation](docs/release/STAGE_26_VALIDATION.md)
used fixtures without running hosted CI. The
[load report](docs/release/STAGE_26_PERFORMANCE.md) records the full-load
budget breaches. Remaining limits include metadata-only raster frames,
current warnings only and untagged PDF output.

## Stage 27 - Historical Extremes & Climatology Explorer

The standalone implementation started on
Stage 25 at `ccc8b3a693ae3c90f1a93db90d9028edbbbde602`.

- [x] Support eight daily SYNOP and CODZ fields with strict station,
  resolution, unit and field checks on local imports.
- [x] Compare up to four stations and two equal-length periods. Document
  counts, ties, absolute user thresholds, episodes, type 7 percentiles,
  reference seasons, leap days, missing dates and anomaly eligibility.
- [x] Preserve raw blank SMDB status 9 and recognize it as dry only
  in daily precipitation analysis. Verify the full SYNOP backfill through
  SQLite and the API with 12 mm, zero, blank status 9 and blank status 8.
- [x] Add the map-first **Ekstrema** entry, period/station table, chart,
  calendar, ranking, episodes, seasonal coverage and source details.
  Include a June 22, 2021 Ławica shortcut without embedding observations.
- [x] Export the same snapshot to JSON and CSV with source and quality
  metadata, method, attribution, coverage and limitations.
- [x] Bound request and response sizes, SQL ranges and concurrent analyses.
  Test migration, query plans, admission, invalid input and recovery.
- [x] Exercise desktop, keyboard and dark mobile layouts with local FastAPI,
  Vite, SQLite and synthetic ZIPs. Include Leszno with partial coverage,
  Piła without observations, a temperature episode and CODZ flow.
- [x] Document [methods](docs/products/EXTREMES.md), [usage](README.md#ekstrema-i-klimat-stage-27),
  API, sources, attribution, UI, deployment and architecture.
- [x] Measure before and after with the unchanged Stage 25 checks and
  a concurrent analysis/read probe. See the [full report](docs/release/STAGE_27_PERFORMANCE.md).
- [ ] Meet the Stage 25 performance budgets. They failed on both revisions
  here. On Stage 27 simultaneous history p95 reached 113.83 ms against
  110 ms. Recheck under representative deployment load before rollout.

Standalone verification passed 344 backend tests, 111 frontend tests and
eight Chromium E2E tests. Ruff, ESLint, the app and SDK TypeScript checks,
OpenAPI metadata regeneration and the production frontend build passed.
The E2E tests require actual rendered map features in addition to marker
text. They use the browser to download the CSV and JSON archive analysis.

The offline scope excludes live data acquisition, official climate normals,
subdaily rainfall intensity, inferred daily extrema from snapshots and
historical position reconstruction. No production validation was performed.

### Integration on Stage 26

The stacked branch preserves the five PDF routes and adds the two explorer
routes. [Targeted validation and matched workloads](docs/release/STAGE_27_INTEGRATION.md)
show that concurrent PDF and analysis traffic still exceeds history and
PNG budgets in both submission orders. This blocks merge.

The [performance follow-up](docs/release/STAGE_27_PERFORMANCE_FOLLOWUP.md)
measures bounded PDF dispatch and source-grid palette reuse. Both mixed
arrival orders still miss history, PNG and PDF limits on the updated stack.
Keep the draft blocked pending validation on reserved hardware.
