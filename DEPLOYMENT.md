# DEPLOYMENT.md - MeteoLens

Stage 2 includes a local Docker Compose deployment for the skeleton app.

## Local Development Target

Command:

```bash
docker compose up --build
```

Services:

- `backend`: FastAPI app.
- `frontend`: Vite dev server.
- SQLite data is mounted through `./data:/data`; no separate database container
  exists in the skeleton.

## Environment

`.env.example` includes:

- `METEOLENS_ENV`,
- `METEOLENS_API_BASE_URL`,
- `METEOLENS_DATABASE_URL`,
- `METEOLENS_CACHE_DIR`,
- `METEOLENS_IMGW_BASE_URL`,
- `METEOLENS_LOG_LEVEL`,
- scheduler intervals for each source.

No secrets are needed for public IMGW-PIB sources.

## Persistence

MVP:

- SQLite database in a persistent volume.
- Raw payload cache in a persistent volume or under `data/cache`.

Post-MVP:

- PostgreSQL/PostGIS for geometry and relational data.
- TimescaleDB for observation history.
- Object storage or mounted volume for large product files.

## Healthchecks

Backend exposes:

- `GET /health` for service liveness.
- `GET /api/v1/sources` for source/cache status.

Docker healthcheck should call `/health`.

## Production Notes

- Put the app behind a reverse proxy with TLS.
- Configure cache/storage retention before enabling large product downloads.
- Monitor IMGW source failures and parser failures.
- Back up the database and any manually downloaded geometry datasets.
- Keep source attribution visible in public deployments.
- Verify current IMGW-PIB terms before public or commercial use.

Stage 19 endpoint protection, expensive-route limits, workflow restrictions,
and container hardening are implemented. Stage 20 operations and Stage 21
current-main validation are recorded in
`docs/release/STAGE_21_VALIDATION_2026-07-14.md`, with the automated pre-tag
suite in `docs/release/STAGE_21_PRETAG_2026-07-20.md`. Tag `v0.1.0-alpha` is
published as a prerelease. This does not approve a public demo: complete
`deploy/PRODUCTION_CHECKLIST.md` on the target host and re-review source terms
before exposure.

## Stage 7 Production Target

Stage 7 adds a production deployment path separate from the local development
Docker Compose setup.

### Commands

Local development (Vite dev server + backend):

```bash
docker compose up --build
```

Production smoke test (nginx static frontend + runtime backend image):

```bash
cp deploy/.env.production.example .env.production
docker compose --env-file .env.production -f docker-compose.prod.yml up --build
```

Open `http://localhost:8080` (or the configured `PUBLIC_HTTP_PORT`). The nginx
frontend proxies `/api/*` and `/health` to the backend and serves the Vite build
from `/usr/share/nginx/html`.

### Production assets

- `docker-compose.prod.yml` — production services with restart policies and a
  named volume for `/data`. The backend service builds from the repository root
  so the image can include the reviewed `data/geometry/` seed files.
- `backend/Dockerfile.prod` — installs runtime dependencies only (no pytest/ruff)
  and bundles reviewed geometry seeds under `/app/bundled/geometry`.
- `backend/docker-entrypoint.prod.sh` — on first startup, copies the bundled
  reviewed geometry datasets into `/data/geometry`; on later upgrades, merges
  newly bundled dataset entries and files into an existing geometry volume
  without overwriting already registered datasets.
- `frontend/Dockerfile.prod` — multi-stage build + nginx runtime.
- `deploy/nginx/frontend.conf` — static UI, API proxy, SPA fallback.
- `deploy/caddy/Caddyfile.example` — TLS termination example that sends all
  traffic through the hardened frontend nginx entrypoint on port 8080.
- `deploy/.env.production.example` — production environment template.
- `deploy/PRODUCTION_CHECKLIST.md` — public deployment checklist.

### CORS

Set `METEOLENS_FRONTEND_ORIGIN` to the public site origin. Comma-separated values
are supported when the UI and API are served from different hostnames, for example:

```env
METEOLENS_FRONTEND_ORIGIN=https://meteolens.example.com,https://www.meteolens.example.com
```

When nginx serves the UI and proxies `/api` on the same origin, CORS is mainly
relevant for direct backend access during diagnostics.

In production, a missing, wildcard, or `localhost` frontend-origin setting
produces no CORS allow-list. This is intentional fail-closed behavior; set only
the exact HTTPS browser origins that need direct backend access. MeteoLens does
not use browser credentials, so credentialed CORS is disabled.

### Public-internet security (Stage 19)

Production route categories are public (read-only data, exports, and metadata),
expensive (product renders), and administrative (archive backfill). Archive
backfill is disabled by default. To deliberately enable it, store a high-entropy
`METEOLENS_ADMIN_TOKEN` outside git and supply it in the
`X-MeteoLens-Admin-Token` header. Do not put this value in the frontend or
browser configuration.

The bundled nginx configuration rejects bodies over 64 KB, applies finite
client/proxy timeouts, restricts public API and product-render request rates,
and emits CSP, anti-framing, content-type, referrer, and permissions headers.
Its CSP explicitly permits the configured OpenStreetMap tile host used by the
map-first UI. The bundled Caddy example never proxies API routes directly to
the backend, so these controls remain active behind TLS. Nginx trusts forwarded
client addresses only from loopback and Docker's standard `172.16.0.0/12`
private bridge range; deployments using a custom proxy network must replace
that trusted range with their exact proxy subnet before relying on per-IP
limits.

Product renders are additionally limited in the backend to one concurrent
render by default and identical simultaneous render requests share the cached
result. Archive imports permit one active run and rate-limit a recently
completed identical range.

Production Compose exposes only nginx; the backend has no host port. The
long-running backend runs as UID/GID 10001 with a read-only root filesystem,
all Linux capabilities dropped, and `no-new-privileges`. `/data` remains the
intentional writable persistent volume. A short-lived `data-init` service seeds
or upgrades bundled geometry, temporarily takes ownership when an existing
volume belongs to UID 10001, and assigns it back before the backend starts. The
nginx service is also non-root, read-only, capability-free, and uses a temporary
filesystem for its runtime files.

Logs exclude authorization headers and request query strings. Source and error
logging redacts token-like parameters and signed URL material. Do not add exact
caller coordinates to application logs; use aggregate operational metrics when
location diagnostics are necessary.

### Reviewed geometry data

Production Compose stores runtime state in the `meteolens-data` named volume.
Fresh volumes start empty, so the backend production image bundles the reviewed
geometry files from `data/geometry/` and seeds `/data/geometry` before starting
the API when no manifest is present. Existing volumes keep their local geometry,
but the entrypoint also merges newly bundled reviewed datasets that are missing
from the active manifest. This makes Stage 13 voivodeship/county polygons and
Stage 18 synop station coordinates available across fresh deployments and image
upgrades while preserving any later geometry imported into the volume with
`python -m app.geometry.import_cli`.

Check the active geometry state with:

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml exec backend \
  python -m app.geometry.import_cli status --geometry-dir /data/geometry
```

### IMGW retry and backoff

Configure public-instance fetch discipline through:

- `METEOLENS_REFRESH_ENABLED` — enables the in-process periodic refresh
  scheduler (enabled by default in the provided Compose files),
- `METEOLENS_REFRESH_*_SECONDS` — scheduler/refresh intervals per source family,
- `METEOLENS_IMGW_TIMEOUT_SECONDS` — HTTP timeout per request,
- `METEOLENS_IMGW_MAX_RETRIES` — retry count for transient 5xx/transport errors,
- `METEOLENS_IMGW_RETRY_DELAY_SECONDS` — delay between retries.

Keep refresh intervals conservative. MeteoLens must not hammer IMGW-PIB public
endpoints.

### Single-deployment performance budget

Use one backend process with the Compose defaults of 2 CPU and 2 GiB and
one frontend with 0.5 CPU and 256 MiB. The [Stage 25 report](docs/release/STAGE_25_PERFORMANCE.md)
covers four simultaneous local reads, 500 stations, a 30,000-row station
history, single-file imports and one 700 px render at a time. Rerun the
probes on the target hardware before increasing concurrency. The synthetic
backend suite has a 512 MiB peak RSS guard. Leave space for real geometry,
concurrent responses, memory-mapped product pages and archive expansion.
Allow disk room for one additional partial download per active renderer.
Building the new history index on first start can take longer on large databases.

The synchronous HTTP contract lets existing clients receive completed exports,
renders and import summaries. Keep the existing single admin import gate and
default single renderer. A separate Compose worker would require durable job
IDs, cancellation, ownership and recovery semantics. Revisit it if queue
timeouts persist under normal load. Adding API processes would duplicate the
scheduler, caches and gates.

### Observability

Production logging writes structured single-line records for:

- app startup (`meteolens` logger),
- IMGW source fetch outcomes (`meteolens.source`: source key, URL, status,
  retrieval timestamp, record count, parser warning count),
- API errors (`meteolens.api`: path, status code, error code).

Monitor `/health/live` for liveness and `/health/ready` for SQLite and `/data`
readiness. A `degraded` readiness response means IMGW cache is stale or failed
but the cached application remains usable; only `503 not_ready` is a core
service failure. `/api/v1/sources` remains the operator-facing cache detail.

Start the optional private Prometheus profile when the host has local operator
access:

```bash
docker compose --profile observability --env-file .env.production -f docker-compose.prod.yml up -d
```

Prometheus binds to `127.0.0.1:${PROMETHEUS_HTTP_PORT:-9090}` and scrapes the
backend-only `/metrics` endpoint. Its supplied rules flag unavailable backend,
degraded source states, refresh/render failures, `/data` pressure, and backup
age. Do not proxy `/metrics` publicly. Production logs are JSON on stdout and
Compose retains five 10 MiB log files by default; `X-Request-ID` correlates
nginx and backend records without logging query strings.

### Backup and restore

Use the `ops` profile with a host directory outside the data volume. The manual
networkless service runs as restricted root so it can initialize fresh
Docker-managed volumes; protect the host backup directory with normal host ACLs.

```bash
docker compose --profile ops --env-file .env.production -f docker-compose.prod.yml run --rm data-ops create --scope essential --output-dir /backups
docker compose --profile ops --env-file .env.production -f docker-compose.prod.yml run --rm data-ops verify /backups/<archive>.tar.gz
```

Essential backups are online-safe: they contain a SQLite Backup API snapshot,
source/product-manifest cache, reviewed and local geometry, and operational
metadata. They deliberately exclude product binaries and rendered PNGs, which
can be recreated from public IMGW paths. Use `--scope full --offline-confirmed`
only after stopping the backend when those binary/render caches are required.
Copy resulting archives off-host; a backup stored only on the same host is not
a recovery plan.

Restore is deliberately limited to an empty fresh volume. Stop the production
stack, create or select an empty test volume/project, then run:

```bash
docker compose --profile ops --env-file .env.production -f docker-compose.prod.yml run --rm data-ops restore /backups/<archive>.tar.gz --target-dir /data
```

The tool rejects unsafe archives, path traversal, checksum failures, corrupt
SQLite, and nonempty targets. A root-run restore hands the completed data tree
back to the backend runtime user (`10001:10001`). After restore, start the stack and verify
`/health/ready`, `/api/v1/sources`, `python -m app.geometry.import_cli status
--geometry-dir /data/geometry`, and a cached station-history request. Before an
upgrade, create an essential backup and retain the prior image/environment; on
rollback, restore data only if the failed upgrade corrupted persistent state.

### License and terms

Public deployments must document the MIT License (see repository `LICENSE`) and
verify current IMGW-PIB terms before commercial or high-traffic public use. See
`LEGAL_ATTRIBUTION.md`.

### Demo media

Capture README screenshots from a populated real cache following
`docs/screenshots/README.md`.

Stage 7 public deployment checklist: see `deploy/PRODUCTION_CHECKLIST.md`.

## Stage 10 Product-File Deployment Notes

Large product, radar-like, and GRIB files are not production-ready. Before any
product layer is deployed, Stage 10 must document:

- expected file sizes and retention policy,
- storage location for raw products and generated tiles/rasters,
- cache eviction behavior,
- source retry/backoff behavior for large downloads,
- projection and rendering requirements,
- missing-frame and stale-frame behavior,
- legal/source review outcome for each product family.

## Performance monitoring

Minimum logs:

- app startup config summary without secrets,
- source fetch success/failure,
- parser success/failure,
- cache freshness,
- API error responses,
- export generation.

Inspect private Prometheus metrics for snapshot hits, misses and size bypasses
(`meteolens_snapshot_reads_total`), active handlers (`meteolens_active_queries`)
and wait times (`meteolens_query_wait_seconds`). The rules alert on three or
more admission timeouts in five minutes and sustained five-minute p95 above
500 ms for map, map export or station history over ten minutes. Check CPU,
RSS, source age, render waiting and import activity before raising limits.
The HTTP histogram measures response creation and excludes download time.

### PDF worker capacity

Rebuild the backend with the updated Python dependencies and packaged
fonts. The build stage compiles the [pinned Pillow fix](SECURITY.md#temporary-pillow-source-pin)
and needs access to the upstream GitHub archive and Python package index.
The runtime stage copies the virtual environment and uses JPEG and zlib
without the compiler toolchain. The server needs a file-backed SQLite database initialized by app
startup and permission to spawn a short-lived Python child. It does not
require a display, system fonts, a writable report spool or network access
for generation. Keep a single API process. Each process would add another
PDF slot and scheduler.

The nginx report location limits clients to six requests/minute/IP with
burst one, returns 429 on excess, disables disk buffering of responses and
has a 12-second read timeout. The API reserves one PDF slot. The admitted
request may yield for up to 500 ms before dispatch under concurrent API
load. This time is included in the query wait metric and in user latency. A
busy response is 503 with Retry-After. Linux bounds the worker address space
at 512 MiB and CPU at 6/7 seconds. The parent stops a stalled exchange after
8 seconds. Monitor HTTP status and latency for the five report routes and
inspect worker exits. Do not log the coordinates or query strings.

The [mixed workload](docs/release/STAGE_26_PERFORMANCE.md) exceeded some
Stage 25 budgets at full concurrent read and render load. Keep headroom for
the child, geometry and product rendering. Recheck on target hardware before
raising throughput. The [QA guide](docs/power-user/PDF_EXPORT_PLAN.md)
includes offline checks that need no production credentials.

## Stage 27 archive analysis

On startup the existing transactional migration creates a partial index
over archive history. Allow disk space and time for the initial build.
Restart workers after replacing reviewed station mappings. The explorer
only reads data imported through the existing operator workflow. Keep
admin credentials outside the browser. Never seed a real database with
the synthetic E2E dataset.

The production nginx configuration limits the exact analysis route to
10 requests per minute per IP with a burst of two. Direct API access skips
that proxy control. Each backend process accepts one analysis at a time
and returns HTTP 503 with a one-second retry hint when busy. The query
limit is 2,048 bytes. The analysis gate does not coordinate multiple
processes. Monitor history and import latency alongside analysis latency,
busy responses and memory. A read snapshot may briefly delay writers.

The [offline measurements](docs/release/STAGE_27_PERFORMANCE.md) exceeded
several Stage 25 limits including simultaneous history latency. Verify
the combined workload, index creation and proxy controls on the intended
deployment before deciding capacity. These tests confer no production
approval.
