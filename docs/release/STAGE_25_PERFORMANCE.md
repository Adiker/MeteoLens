# Stage 25 local performance report

The reference workload is one process, four simultaneous API reads and one
import or one renderer measured separately. The backend fixture has 500
synthetic hydro stations and 30,000 observations across three metrics at one
station. The independent browser probe draws 2,000 markers and a 5,000-point
series with gaps. These measurements support this workload on the reference
machine. They do not predict Internet latency, sustained users, large polygon
sets, simultaneous import plus render, or full production database capacity.

## Reproduction

Use the repository lockfiles and Playwright's matching Chromium headless
shell. After installing dependencies the probes use local resources only.

```bash
cd backend
uv sync --frozen --extra dev --python 3.12
taskset -c 2,4 .venv/bin/python -m tests.performance --check
cd ../frontend
npm ci
npx playwright install chromium --only-shell
node scripts/performance.mjs --check
```

Select two available logical CPUs on other hosts. Drop `--check` to collect a
baseline. For this comparison we copied the same probes into an export of
`8a7a400` and ran them with the same dependencies as the Stage 25 worktree.
The backend used Linux, Ryzen 7 5700X, CPython 3.12.16 and CPU affinity 2,4.
Affinity approximates two available CPUs. There was no Docker quota or RSS
limit during the test. The browser used Node 26.15.1, Chromium 149 headless
and SwiftShader on the same host without CPU pinning.

## Backend

The ASGI probe includes routing, FastAPI validation, SQLite and serialization.
It uses HTTPX in process with a temporary file-backed SQLite database.
Each row has one warmup, then 20 samples. The HTTP cases use five batches
of four. The remaining cases run serially. Percentiles use nearest ranks
10 and 19. CPU is process CPU time per operation, including the driver.
SQL counts include PRAGMAs, transaction control and schema checks. A new
worker connection accounts for fractional averages. Memory is the cumulative
process high-water RSS through each case, so rows are not additive.

| Workload | p50 ms before → after | p95 ms before → after | CPU ms/op | Peak MiB | SQL/op |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hydro map | 168.17 → 45.33 | 190.30 → 67.57 | 43.84 → 13.44 | 121.7 → 109.3 | 0 → 0 |
| Sources | 32.48 → 2.45 | 42.35 → 3.14 | 9.17 → 0.85 | 122.4 → 109.3 | 0 → 0 |
| Raw history, latest 500 | 167.93 → 27.50 | 203.52 → 34.22 | 47.51 → 11.73 | 133.7 → 121.6 | 96.15 → 2.15 |
| Hourly flow, 5,000 input rows | 332.63 → 62.10 | 387.12 → 108.90 | 86.90 → 28.19 | 138.7 → 121.6 | 96 → 2 |
| GeoJSON export | 345.21 → 57.11 | 380.31 → 97.38 | 93.93 → 17.74 | 146.2 → 132.1 | 0 → 0 |
| CODZ ZIP replay, 1,500 observations | 40.65 → 33.42 | 43.90 → 35.22 | 41.10 → 33.56 | 146.2 → 132.1 | 3,050 → 1,511 |
| 100-station refresh | 67.10 → 11.57 | 69.88 → 11.81 | 67.44 → 11.50 | 146.2 → 133.4 | 5,047 → 102 |
| GRIB to PNG, 700 px | 65.12 → 18.65 | 67.15 → 20.30 | 130.28 → 18.72 | 183.1 → 154.1 | 0 → 0 |
| PNG cache hit | 0.09 → 0.09 | 0.11 → 0.12 | 0.22 → 0.13 | 183.1 → 154.2 | 0 → 0 |

A second Stage 25 run after additional GRIB input checks passed all budgets.
It measured 155.4 MiB peak RSS and archive p50/p95 of 34.58/44.73 ms.
Archive SQL count stayed at 1,511 and CPU fell relative to baseline in both
runs. The short runs do not establish a consistent archive p95 improvement.

App construction and lifespan startup with an empty database took 2.25 → 1.76
ms. The first map read after seeding took 92.34 → 67.57 ms. Each is a single
observation, excluding interpreter startup, external synchronization and
production geometry. The map JSON remained 792,229 bytes. GeoJSON stayed
792,021 bytes, or about 29.3 kB using local gzip level 1. The proxy now
includes GeoJSON in its compression policy. ASGI timings exclude proxy work.

- Snapshot reuse cuts repeated JSON parsing and model validation. The export
  skips recursive re-encoding of already JSON-safe features.
- The previous history plan sorted into a temporary B-tree and repeatedly
  acquired a writer lock for migrations. Removing schema checks alone exposed
  contention during parallel SQLite row conversion. A dedicated index,
  serialized row fetch and deferred metadata conversion addressed both costs.
- The ZIP probe parses and synchronizes 500 daily rows after an initial
  insert. It measures unchanged replay. Refresh includes one mocked upstream
  request per operation, parsing, atomic file replacement and live upserts.
  The archive key probe and live transaction batching reduce statement counts.
- Rendering starts from a synthetic 380 × 405 grid packed at 16 bits. The PNG
  is removed between samples. The projection index is warm and decoding
  runs every time. The separate hit case reads the result and metadata.
  The 0.01 ms p95 increase on hits is below the resolution needed for a
  confident speed comparison. No 160 MB network download was timed.

## Browser

The startup pass builds the application and counts requests with synthetic
API responses, service workers blocked and external tile requests aborted.
It measured 6 → 5 API calls including 2 → 1 layer calls. Initial JavaScript
fell from 693,837 to 309,625 gzip bytes. MapLibre remains in the initial
view (219.38 kB gzip). The old 381.66 kB ECharts bundle gave way to a lazy
185.75 kB chart chunk. Expert tools use a separate 4.15 kB chunk.

A separate production build mounts the actual components. The map timer runs
from a query update through worker content delivery to a rendered frame with
station tiles loaded. The chart timer covers a fresh mount through two
animation frames and verifies a canvas. Each case uses one warmup and 20
updates. Task time is Chromium DevTools main-thread TaskDuration per sample.
Heap is the largest sampled JS heap after an update. These measures exclude
GPU memory, other browser processes and background worker CPU.

| Case | p50 ms | p95 ms | Task ms/op | JS heap MiB | API calls during updates |
| --- | ---: | ---: | ---: | ---: | ---: |
| Map | 46.4 → 29.9 | 47.0 → 30.3 | 14.66 → 9.26 | 13.1 → 12.3 | 0 → 0 |
| Chart | 112.8 → 31.7 | 129.6 → 32.1 | 121.38 → 14.51 | 169.5 → 41.1 | 0 → 0 |

The ASCII station collection sent to MapLibre fell from 1,612,973 to
308,543 bytes. Chart grouping previously copied a growing array per point.
In-place grouping, fewer marker objects and disabled dense-series animation
retain all readings, explicit nulls, origin series and quality tooltips.

## Executable regression limits

| Backend case | p95 ms | CPU ms/op | SQL/op |
| --- | ---: | ---: | ---: |
| Map | 150 | 40 | 0 |
| Sources | 15 | 5 | 0 |
| Raw history | 110 | 30 | 3 |
| Hourly aggregation | 200 | 80 | 3 |
| Export | 180 | 50 | 0 |
| Archive | 90 | 75 | 1,520 |
| Live refresh | 100 | 60 | 110 |
| Render | 200 | 200 | 0 |
| PNG hit | 5 | 5 | 0 |

The backend also enforces 512 MiB peak RSS, 150 ms startup and 300 ms first
map read. Browser limits are 350,000 initial gzip JS bytes, seven API calls
including exactly one layer call, zero extra update calls, 400,000 marker
bytes, 125 ms p95, 60 ms mean task time and 128 MiB sampled heap per case.
These are local regression guards with scheduling headroom. Investigate
repeated breaches on comparable hardware and inspect the private
[operational metrics](../../DEPLOYMENT.md#performance-monitoring).

The sorted OpenAPI document matched the baseline. The five HTTP payload
fingerprints matched after excluding dynamic top-level generation, cache and
retrieval metadata and source ages. Tests cover TTL transitions, stale and
invalid sources, overload recovery, archive duplicates, zero versus null,
bitmap and packed decoding, and projection reuse across changing values.
The projected float64 grids and bounds matched the baseline at widths
100, 700 and 2,000, including missing pixels.
