# Stage 26 PDF performance

**Capacity finding.** All 120 timed reports finished within the worker
deadline. At full concurrency, none of the three runs passed all the Stage 25
latency checks. Four API reads plus a new PNG already put history over budget
on the base. Adding the report increased contention across all five operations.
Keep the single PDF slot and leave the existing thresholds in place.
See also the [functional and print checks](STAGE_26_VALIDATION.md).

## Reproduction

Use Linux with two available logical CPUs and a local checkout. The commands
below use CPU IDs 2 and 4. Dependency installation may need network access.
The probes use offline HTTPX ASGI requests, temporary directories,
synthetic station data, file-backed SQLite and a mock product resolver. The
GRIB download function raises if invoked.

```bash
cd backend
uv sync --frozen --extra dev --python 3.12
taskset -c 2,4 .venv/bin/python -m tests.performance --check
taskset -c 2,4 .venv/bin/python -m tests.report_performance --without-pdf --check
taskset -c 2,4 .venv/bin/python -m tests.report_performance --check
taskset -c 2,4 .venv/bin/python -m tests.report_performance --stress --without-pdf --check
taskset -c 2,4 .venv/bin/python -m tests.report_performance --stress --check
```

A nonzero exit from `--check` lists the exceeded budgets. Run each command
separately. Omitting `--check` still checks HTTP status and output format.

## Design

The comparison uses the [Stage 25 probe](STAGE_25_PERFORMANCE.md) and its
original thresholds on both revisions. The feature branch extracts its query
paths, settings and seed into shared helpers. The Stage 25 baseline came from
`git archive ccc8b3a693ae3c90f1a93db90d9028edbbbde602 backend`. For the
additional mixed controls we copied only `tests/performance.py` and
`tests/report_performance.py` from the feature into a separate export of
that revision. All commands used the same CPython 3.12.14 environment on a
Linux AMD EPYC 9V74 cloud VM. CPU affinity covers the parent and its worker.
The VM has a four-CPU quota and 16 GiB RAM. No Compose limits were applied.

Each mixed round starts a station PDF request, then 50 ms later starts
the concurrent reads and the COSMO render. The probe verifies the PDF is
still in flight. All requests finish before the next round starts.
`--without-pdf` runs the same reads and PNG request on their own.

- The normal burst reads the 500-station hydro map and latest 500 observations
  for `hydro:1`. Its underlying series has 30,000 observations.
- `--stress` adds hourly aggregation over 5,000 input rows and the 500-station
  GeoJSON export, using all four ordinary read slots.
- Both profiles request a fresh 700 px PNG through the render endpoint.
  The local synthetic GRIB and warmed projection index remain in place.
  The PNG is removed before every round. Stage 25 times the renderer alone.
  The mixed timings include ASGI routing, validation and response transfer.
- The PDF request uses a second station, `hydro:2`, with 500 flow readings
  at one-minute intervals on 2026-01-01 UTC, including ten explicit missing
  values. Rendering includes process startup, station lookup, SQLite reads,
  layout, font embedding and transport. The probe uses pypdf on the warmup
  PDF to check pagination and extract attribution outside timed samples.

The probe reuses Stage 25 p95 limits for each existing operation and sets a
3,000 ms regression threshold for the maximum-row PDF fixture. It checks a
conservative 512 MiB RSS budget by adding the API process high-water mark to
the largest reaped child high-water mark. The two peaks can occur at different
times. The PDF gate admits one worker. Per-operation CPU and SQL figures are
taken only from the isolated probe because simultaneous requests share the
API process.

## Stage 25 regression probe

The backend tables give medians of three independent runs. Within a run each
case has one warmup and 20 samples. The nearest ranks for p50 and p95 are
10 and 19. Times are milliseconds. A passing median does not imply three
successful `--check` runs.

| Case | Base p50 | Feature p50 | Base p95 | Feature p95 | p95 limit | CPU ms/op base → feature |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Hydro map | 65.03 | 69.55 | 128.12 | 147.09 | 150 | 23.90 → 25.49 |
| Sources | 2.84 | 2.95 | 3.38 | 4.15 | 15 | 0.90 → 1.02 |
| Latest 500 | 38.94 | 40.95 | 45.64 | 60.41 | 110 | 16.21 → 21.50 |
| Hourly flow | 82.44 | 95.87 | 143.01 | 150.28 | 200 | 35.70 → 38.05 |
| GeoJSON | 80.00 | 73.00 | 145.65 | 143.33 | 180 | 26.49 → 23.29 |
| CODZ replay | 42.54 | 45.21 | 51.35 | 56.44 | 90 | 43.94 → 44.28 |
| Live refresh | 14.81 | 16.09 | 25.71 | 22.88 | 100 | 15.94 → 16.24 |
| GRIB to PNG | 31.48 | 31.32 | 36.86 | 36.98 | 200 | 32.89 → 32.72 |
| PNG cache hit | 0.07 | 0.06 | 0.22 | 0.11 | 5 | 0.12 → 0.10 |

Two of three base runs and one of three feature runs passed every guard.
The base exceeded the map limit once (198.03 ms). The feature exceeded
the map limit once (165.46 ms) and the raw history limit in a separate
run (131.62 ms). CPU, SQL, startup, first map and RSS guards held in all
six runs. Median startup changed from 6.46 to 5.55 ms and first map from
72.76 to 103.90 ms. Maximum RSS was 150.6 MiB on the base and 146.9 MiB
on the feature. All five normalized response fingerprints agreed.

Two additional feature trials overlapped the frontend unit suite. We
excluded and repeated both. The overlapping isolated trial exceeded map
and hourly p95 at 296.24 and 301.58 ms. The overlapping mixed control
without PDF met its limits. The remaining variation on this shared VM
limits what can be inferred from small differences.

## Mixed API timings

The two control columns show p95 latencies without PDF generation.
A lower p95 on a short run can reflect scheduling variation. The pass counts
show how often all limits held together.

| Burst | Operation | Base | Feature | Feature + PDF p50 | Feature + PDF p95 | Limit |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Normal | Hydro map | 77.80 | 110.25 | 60.92 | 90.76 | 150 |
| Normal | Latest 500 | 82.84 | 113.04 | 61.22 | 95.97 | 110 |
| Normal | GRIB to PNG | 123.57 | 137.60 | 86.24 | 115.19 | 200 |
| Normal | Station PDF | — | — | 537.50 | 686.10 | 3,000 |
| Stress | Hydro map | 92.86 | 95.55 | 103.74 | 172.41 | 150 |
| Stress | Latest 500 | 117.54 | 137.41 | 132.36 | 204.95 | 110 |
| Stress | Hourly flow | 157.39 | 164.26 | 155.08 | 224.44 | 200 |
| Stress | GeoJSON | 87.52 | 86.52 | 80.34 | 182.53 | 180 |
| Stress | GRIB to PNG | 158.86 | 177.29 | 161.26 | 225.99 | 200 |
| Stress | Station PDF | — | — | 561.33 | 689.65 | 3,000 |

Without PDF the normal burst met all thresholds in two of three runs on the
base and one of three on the feature. All six stress controls exceeded the
110 ms history limit. No other mixed control threshold failed.

With PDF, two normal runs passed every check. One exceeded the
map (175.64 ms) and raw history (132.62 ms) thresholds. All three stress
runs exceeded the map, raw history, hourly and PNG thresholds. Two also
exceeded the GeoJSON limit. One stress trial coincided with part of the
station unit suite and is included. The remaining two stress runs also
exceeded all five non-PDF limits.

The six warmup PDFs each had 27 pages and occupied 160,844 to 160,847 bytes.
All 120 timed PDF requests completed successfully. The largest run p95
was 782.14 ms. The maximum combined RSS estimate was 268.6 MiB in normal
bursts and 319.0 MiB under stress. Four earlier trials used a shorter,
26-page layout before recurring table captions were added. Those trials
are excluded from the table. Both normal trials passed and both stress
trials exceeded the map, raw history and hourly thresholds. One also
exceeded the PNG limit.

Keep one PDF slot on this hardware. Avoid starting large exports, hourly
history and a fresh COSMO render together while a report is running.
These measurements exclude network latency, nginx throttling, sustained
traffic, background imports and production geometry. Repeat them on target
hardware before increasing concurrency.

### Worker priority experiment

Two additional pairs of stress runs compared the default worker priority
with `os.nice(10)` in temporary copies of `ea8f8c3`. The run order was
default, lowered, lowered, default. Each run used 20 rounds on CPUs 2 and 4.
Both configurations missed five limits in the first pair and the history
limit in the second pair. History p95 moved from 243.42 to 196.70 ms in the
first pair and from 142.03 to 174.28 ms in the second. Lowering priority
did not improve the pass count. The shipped worker retains its default
priority. The experiment is separate from the 120 timed requests above.

## Disconnect and retry

A separate Uvicorn smoke check bound to an ephemeral IPv4 loopback port
used the same temporary fixture. With a station report in flight, a second
request received `503 report_busy` and `Retry-After: 1`. Both
`/health/live` and `/api/v1/sources` returned 200. Closing the first TCP
socket before response headers caused the worker to exit with SIGKILL.
The test observed reaping in 0.90 ms on this run. After a 20 ms pause the
same endpoint returned a complete PDF and its worker exited with status 0.
The fixture file list and SHA-256 digests, including SQLite, were unchanged.
This checks cancellation through the ASGI server. A proxy may delay
disconnect propagation. See also the automated
[admission and cleanup tests](../../backend/tests/test_report_limits.py).

## Browser

Run `node scripts/performance.mjs --check` in `frontend` after installing
the locked dependencies and Playwright's matching Chromium. The browser
probe follows the [Stage 25 procedure](STAGE_25_PERFORMANCE.md#browser).
These results use Node 24.22.3, Chromium headless shell 149.0.7827.55 and
SwiftShader on the same VM, without CPU affinity.

Startup used five API requests, including one layer request, on both builds.
Initial JavaScript grew by 3,312 gzip bytes from 307,121 to 310,433 of the
350,000-byte budget. Marker data remained at 308,543 bytes. Neither the map
nor chart updates triggered extra API requests.

| Run | Base p50 → feature | Base p95 → feature | Task ms/op base → feature | Heap MiB base → feature |
| --- | ---: | ---: | ---: | ---: |
| Map 1 | 42.30 → 54.10 | 59.90 → 124.10 | 32.36 → 41.52 | 13.50 → 13.36 |
| Chart 1 | 30.20 → 31.80 | 32.40 → 43.20 | 22.92 → 34.88 | 48.21 → 52.99 |
| Map 2 | 43.50 → 52.50 | 91.20 → 97.90 | 35.29 → 40.35 | 13.88 → 11.95 |
| Chart 2 | 30.40 → 31.60 | 40.20 → 55.10 | 33.27 → 38.48 | 51.28 → 53.37 |

All four browser runs passed the checks. The feature's first map p95 was
only 0.90 ms below the 125 ms threshold. We repeated both probes because
of this narrow margin. The second pair also showed higher map and chart
latencies on the feature, with more headroom on the map.
