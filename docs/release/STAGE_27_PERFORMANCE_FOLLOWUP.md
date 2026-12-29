# Stage 27 scheduling and PNG follow-up

**Keep #179 in draft.** See the [original integration run](STAGE_27_INTEGRATION.md)
for the four revisions. These follow-up measurements use the same workloads
with additional instrumentation. No performance limit changed.

## What was measured

The [probe](../../backend/tests/stacked_performance.py) times each HTTP request
from before the local ASGI client call to receipt of the response body. It uses
one warmup and 20 measured sequential batches per row, nearest-rank percentiles,
CPython 3.12, Linux, two pinned logical CPUs (2 and 4), and the same fresh
34,518-row seed in each process. Each normal batch submits map, 500 history
observations and an uncached PNG in that order. Features are a real station
PDF child process and a year of daily observations with ten reference seasons.
The named first group starts with a nominal 10 ms lead. That gap is outside
the second group's request timers in both versions. Every admission wait,
worker startup and in-request pause counts. The separate reads case omits PNG.
The standalone controls use one request at a time.

HTTP errors count against completion and fail the run. Rate includes
validation and the gap between groups. CPU is process time for the driver
and API, plus separately reaped child CPU. RSS includes setup and is
cumulative within a run, so a later case can retain a previous child's peak.
The memory check conservatively adds these two peaks (512 MiB limit).
Rows include every measured case. Percentiles describe successful requests.
A transport exception or malformed success aborts the probe.

## Evidence and decisions

- In the first pre-Pillow features-first run the largest p95 gate wait
  was 0.293 ms. History worker p95 was 152.7 ms wall and 37.0 ms thread
  CPU. PNG worker p95 was 281.7 ms wall and 81.3 ms thread CPU. Without
  the features the corresponding wall measurements were 72.1 and 195.0 ms.
  The PDF child used 1,084 ms CPU per mixed batch, compared with 220 ms
  for the API process. With only two CPUs this suggests competing runnable
  work. Separate percentiles cannot be subtracted to isolate a cause.
- Give active reads and renders precedence at the existing analysis
  checkpoints (250 ms total), including during scans. Reserve the existing
  single PDF slot and yield one event loop turn to other runnable requests.
  A signalled event lets the report proceed immediately when the higher
  priority handlers have finished creating responses. A 500 ms timeout
  bounds the wait even when foreground traffic continues. This cap leaves
  room for the unchanged 8 s child deadline and 12 s proxy timeout. It is
  a scheduling choice, not an optimal value established by these tests.
  No child or thread is occupied by the PDF wait. Second reports still
  receive 503 and Retry-After. Work already dispatched is not preempted.
- A diagnostic pass on the resumed host with scheduling enabled and the
  original palette used the normal batch. Wall-clock p95 for the history
  scan lock was below 0.01 ms, fetching rows 168.68 ms, origin summary
  38.88 ms, cached binary lookup 0.87 ms, grid resampling 42.03 ms,
  colour interpolation 207.79 ms and PNG encoding 37.77 ms. Input blocks
  were zero and output blocks 1,680 including warmup. AnyIO dispatch
  p95 across individual calls for map, history and render was about
  20, 19 and 8 ms respectively. FastAPI serialization for map and history
  reached 131 and 114 ms. These additional local timers include scheduling
  and instrumentation costs. They are diagnostic, outside the matched
  table. They do not establish SQLite writer contention or a single root
  cause. An earlier exploratory pass before dependency setup completed
  also missed all three normal latency budgets.
- Nearest-neighbour projection copies cells. When the destination is
  larger, apply the unchanged palette to the source grid once, then copy
  RGBA units via the same immutable geometry indices. Transparent pixels
  retain the original RGB bytes. Projected numerical min/max, GRIB decode,
  PNG compression, metadata and cache policy stay unchanged. Smaller
  outputs keep the existing path. This optimization is specific to
  nearest-neighbour sampling. The rendering change could be reviewed
  independently in Stage 25. The scheduler depends on both later stages.

## Reproduction

From each checkout's backend directory use the same absolute path to the
instrumented backend as STACK. Install the locked development environment
for the revision pair first. The earlier 93ca2cb runs used Pillow 13.0.0.
The 26d131f pair uses the upstream Pillow fix pinned at f1d7ae1. The Cloud
session resumed between these groups, so do not pool the groups or assign
differences to Pillow. The same model of CPU and affinity do not guarantee
the same available processing capacity.

```bash
PYTHONPATH=. taskset -c 2,4 "$STACK/.venv/bin/python" "$STACK/tests/stacked_performance.py" --pdf --analysis --controls
```

Omit `--controls` for the second and third scheduling-only pairs.
The command exits nonzero for budget misses. The first three pairs used
the same calculations with minor probe cleanup during the run (context
reset and handling of empty samples). No endpoint timers were shifted
to exclude work.


## Matched pair on the updated PDF stack

Baseline 26d131f and the same revision with scheduling and the palette change.

Times are p50 / p95 ms. Bold marks failed p95 limits. Rate is successful
requests per second. CPU is mean API / child CPU ms per batch. RSS is
cumulative peak API / largest child MiB. Wait gives p95 ms at the PDF
gate / inside the analysis worker. A dash marks an absent request.

| Run | Case | History 110 | Map 150 | PNG 200 | PDF 3000 | Analysis 1000 | Wait | CPU | RSS | HTTP 200/total | Rate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fresh-before | history | 132.246 / **438.37** | — | — | — | — | — / — | 197.53 / 0.0 | 97.0 / 0.0 | 20/20 | 4.77 |
| fresh-before | normal | 107.87 / **426.01** | 53.744 / **377.8** | 253.562 / **499.89** | — | — | — / — | 292.65 / 0.0 | 133.6 / 0.0 | 60/60 | 10.95 |
| fresh-before | features-first | 90.611 / **310.27** | 92.793 / **289.13** | 213.385 / **444.02** | 2130.53 / **3377.57** | 241.564 / 440.39 | 0.7 / 167.94 | 300.53 / 2114.3 | 133.6 / 133.6 | 100/100 | 2.3 |
| fresh-before | reads-first | 219.167 / **434.91** | 141.979 / **406.21** | 403.402 / **768.88** | 1959.352 / **3167.02** | 353.53 / 635.57 | 3.02 / 250.7 | 521.45 / 2076.76 | 135.3 / 135.3 | 100/100 | 2.18 |
| fresh-before | reads | 142.97 / **403.12** | 147.338 / **279.79** | — | — | — | — / — | 191.04 / 0.0 | 135.3 / 135.3 | 40/40 | 10.57 |
| fresh-before | render | — | — | 106.391 / 198.2 | — | — | — / — | 128.7 / 0.0 | 137.8 / 135.3 | 20/20 | 7.7 |
| fresh-before | pdf | — | — | — | 1968.928 / 2606.16 | — | 0.92 / — | 25.53 / 1885.36 | 137.8 / 137.8 | 20/20 | 0.52 |
| fresh-before | analysis | — | — | — | — | 71.135 / 201.17 | — / 0 | 100.48 / 0.0 | 137.8 / 137.8 | 20/20 | 9.79 |
| fresh-after | history | 31.735 / 66.09 | — | — | — | — | — / — | 48.66 / 0.0 | 96.8 / 0.0 | 20/20 | 20.23 |
| fresh-after | normal | 89.051 / **450.46** | 60.209 / **247.93** | 133.452 / **459.44** | — | — | — / — | 262.28 / 0.0 | 122.3 / 0.0 | 60/60 | 12.46 |
| fresh-after | features-first | 91.023 / **280.12** | 63.145 / 146.32 | 143.985 / **266.25** | 2135.621 / **3579.52** | 280.182 / 709.23 | 503.73 / 254.37 | 435.45 / 1966.99 | 134.0 / 134.0 | 100/100 | 2.13 |
| fresh-after | reads-first | 109.541 / **467.55** | 89.011 / **321.07** | 135.924 / **565.95** | 2212.678 / **3284.87** | 250.112 / 605.8 | 509.65 / 253.0 | 414.25 / 1968.8 | 134.0 / 134.0 | 100/100 | 2.13 |
| fresh-after | reads | 123.799 / **230.51** | 80.848 / **227.53** | — | — | — | — / — | 157.39 / 0.0 | 134.0 / 134.0 | 40/40 | 12.15 |
| fresh-after | render | — | — | 58.853 / 154.91 | — | — | — / — | 73.56 / 0.0 | 134.0 / 134.0 | 20/20 | 13.24 |
| fresh-after | pdf | — | — | — | 1703.759 / 2573.68 | — | 0.46 / — | 33.93 / 1833.09 | 134.0 / 134.0 | 20/20 | 0.53 |
| fresh-after | analysis | — | — | — | — | 162.144 / 314.84 | — / 0 | 179.04 / 0.0 | 134.0 / 134.0 | 20/20 | 5.53 |

### Worker diagnostics

Worker wall / thread CPU / FastAPI serialization p95 ms per request.
The timings cover AnyIO worker calls, including wait inside the worker.
Serialization covers FastAPI response conversion only. The PNG response
uses file streaming. These percentiles overlap and cannot be summed.

| Run | Order | Map | History | PNG | Analysis |
| --- | --- | ---: | ---: | ---: | ---: |
| fresh-before | normal | 272.88 / 141.17 / 28.95 | 408.25 / 115.73 / 9.57 | 479.14 / 236.51 / 0 | — |
| fresh-before | features-first | 261.08 / 107.51 / 21.17 | 177.9 / 57.45 / 16.85 | 407.35 / 164.62 / 0 | 393.6 / 118.64 / 0 |
| fresh-before | reads-first | 210.64 / 137.06 / 50.87 | 268.16 / 108.14 / 47.82 | 745.52 / 278.17 / 0 | 528.61 / 223.09 / 0 |
| fresh-after | normal | 183.43 / 61.32 / 23.97 | 401.54 / 313.77 / 12.85 | 409.79 / 156.98 / 0 | — |
| fresh-after | features-first | 115.2 / 79.82 / 30.69 | 227.88 / 122.77 / 8.47 | 254.21 / 144.12 / 0 | 529.98 / 309.41 / 0 |
| fresh-after | reads-first | 220.11 / 199.73 / 40.9 | 430.16 / 100.82 / 14.09 | 534.6 / 230.72 / 0 | 421.57 / 224.48 / 0 |

## Decision on the updated stack

In the single updated pair, mixed PNG p95 fell from 444.02 to 266.25 ms
with features first and from 768.88 to 565.95 ms with reads first.
Only the features-first map met its interactive budget. History got slower
with reads first and in normal traffic. Mixed PDF p95 rose in both orders
and missed 3 s both before and after. Mixed throughput fell from 2.30 and
2.18 to 2.13 successful requests/s in both cases. The scheduler trades PDF
latency for a bounded opportunity to finish interactive work. It cannot
reserve CPU for a read arriving after dispatch.

Even isolated history varied from 438.37 to 66.09 ms without any competing
feature. The normal case failed all three budgets in both versions. Treat
the updated pair as a failed release check, not a reliable effect size.
The earlier three pairs give more evidence about scheduling alone.
Recheck on reserved hardware with interleaved runs before merging. Profile
history row conversion, origin aggregation and response serialization
separately under normal load before changing the database or concurrency
limits. No public data service, reverse proxy or deployed server was tested.

All measured requests succeeded (380/380 per updated version and 940/940
per earlier version). There were zero busy responses, timeouts or other
errors in the measured batches. Peak combined RSS was 275.6 → 268.0 MiB
in the updated pair. Scheduling delays reached 509.65 ms at PDF admission
and 254.37 ms in analysis. The timer caps limit requested waits, not when
a busy event loop or thread actually resumes.

### Isolated palette check

On CPUs 2 and 4, alternate old and new call order on the same projected
T2M test gradient with every twentieth row's every fifth cell missing.
Use one warmup and 20 samples per width. Compare the complete RGBA byte
strings after each pair. All matched, including transparent pixels.
Times exclude numerical projection and PNG encoding.

| Width | Wall p50 / p95 ms before | Wall after | Thread CPU p50 / p95 ms before | Thread CPU after |
| --- | ---: | ---: | ---: | ---: |
| 120 | 0.30 / 0.52 | 0.29 / 0.39 | 0.30 / 0.53 | 0.29 / 0.39 |
| 700 | 46.19 / 194.26 | 6.45 / 13.53 | 46.23 / 194.29 | 6.45 / 13.48 |
| 1100 | 106.72 / 319.20 | 20.97 / 251.91 | 106.75 / 319.22 | 20.98 / 243.74 |

### Offline regression checks

Ruff passed. The 98 selected backend tests covered performance safeguards,
report limits and child cleanup, station PDF, analysis context, extremes API
and product rendering. The first run had one failing new cancellation test
because its simulated render URL matched a real product route. Giving that
test a unique route fixed the fixture. The rerun included the ZIP to SQLite
regression for 12 mm, explicit zero and blank statuses 9 and 8, including
preservation of raw history.

All six Chromium tests in reports.spec.ts and extremes.spec.ts passed
against Vite, local FastAPI and seeded SQLite. The Playwright test timeout
was 90 s. Application limits were unchanged. Checks included offline map
pixels on desktop and mobile, keyboard PDF downloads and synthetic station
comparisons. Independent parsing matched all 180 CSV rows and six period
summaries to JSON including source references. No full-suite rerun.

## Three matched pairs for scheduling alone

These runs used 93ca2cb before the Pillow update and the same application
with only the admission change. The table is in execution order. Runs 2
and 3 omit the four additional controls. All cases used fresh processes
per version and the same measured batches per case.

Median of the three p95 measurements, in ms, with unchanged limits:

| Order | History before → after | Map before → after | PNG before → after | PDF before → after | Analysis before → after | Successful req/s before → after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Normal | 102.45 → 100.33 | 74.44 → 95.32 | 171.54 → 178.64 | — | — | 23.53 → 23.81 |
| Features first | 180.25 → 151.76 | 166.88 → 118.52 | 273.96 → 211.64 | 1113.45 → 1290.80 | 302.24 → 275.83 | 5.13 → 4.27 |
| Reads first | 190.44 → 147.32 | 164.71 → 133.00 | 358.28 → 207.25 | 1375.03 → 1242.37 | 311.08 → 217.55 | 4.44 → 4.35 |

The trade-off was slower PDF admission and lower mixed throughput,
especially with features first. History and PNG still missed both mixed
limits at the median. Some individual readings got worse. The table
below includes every repetition, including the slow third features-first
run with scheduling. This evidence is for the scheduler alone. It does
not measure the palette change or the newer dependency.


Times are p50 / p95 ms. Bold marks failed p95 limits. Rate is successful
requests per second. CPU is mean API / child CPU ms per batch. RSS is
cumulative peak API / largest child MiB. Wait gives p95 ms at the PDF
gate / inside the analysis worker. A dash marks an absent request.

| Run | Case | History 110 | Map 150 | PNG 200 | PDF 3000 | Analysis 1000 | Wait | CPU | RSS | HTTP 200/total | Rate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| before1 | history | 23.484 / 45.59 | — | — | — | — | — / — | 35.5 / 0.0 | 98.2 / 0.0 | 20/20 | 27.98 |
| before1 | normal | 64.199 / 83.37 | 41.965 / 74.44 | 105.358 / 198.92 | — | — | — / — | 141.05 / 0.0 | 134.4 / 0.0 | 60/60 | 23.53 |
| before1 | features-first | 80.43 / **180.25** | 76.581 / **166.88** | 174.126 / **296.35** | 1020.882 / 1656.98 | 190.261 / 302.24 | 0.17 / 143.43 | 220.44 / 1084.07 | 134.4 / 134.4 | 100/100 | 4.49 |
| before1 | reads-first | 82.009 / **118.91** | 66.824 / 102.92 | 170.258 / 195.87 | 1018.641 / 1132.88 | 154.295 / 183.06 | 0.36 / 66.87 | 212.52 / 956.38 | 135.4 / 135.4 | 100/100 | 4.77 |
| before1 | reads | 55.501 / 102.15 | 39.138 / 54.97 | — | — | — | — / — | 66.2 / 0.0 | 135.4 / 135.4 | 40/40 | 30.62 |
| before1 | render | — | — | 63.329 / 80.75 | — | — | — / — | 66.56 / 0.0 | 137.8 / 135.4 | 20/20 | 14.71 |
| before1 | pdf | — | — | — | 1002.433 / 1276.56 | — | 0.45 / — | 6.95 / 1028.2 | 137.8 / 137.8 | 20/20 | 0.96 |
| before1 | analysis | — | — | — | — | 54.251 / 117.82 | — / 0 | 64.13 / 0.0 | 137.8 / 137.8 | 20/20 | 15.32 |
| after1 | history | 23.557 / 43.22 | — | — | — | — | — / — | 38.97 / 0.0 | 97.9 / 0.0 | 20/20 | 25.23 |
| after1 | normal | 61.263 / 100.33 | 33.714 / 85.89 | 106.037 / 178.64 | — | — | — / — | 137.13 / 0.0 | 134.3 / 0.0 | 60/60 | 23.81 |
| after1 | features-first | 64.002 / **144.09** | 44.346 / 118.52 | 111.311 / 181.53 | 1098.478 / 1271.79 | 174.045 / 252.56 | 252.17 / 104.17 | 217.43 / 929.28 | 134.3 / 134.3 | 100/100 | 4.41 |
| after1 | reads-first | 70.572 / **153.34** | 59.068 / 137.36 | 124.662 / **207.25** | 1104.183 / 1220.01 | 161.62 / 268.94 | 263.14 / 120.64 | 227.1 / 944.11 | 134.3 / 134.3 | 100/100 | 4.32 |
| after1 | reads | 51.989 / 109.49 | 40.447 / 86.93 | — | — | — | — / — | 66.79 / 0.0 | 134.3 / 134.3 | 40/40 | 30.23 |
| after1 | render | — | — | 58.755 / 62.58 | — | — | — / — | 57.79 / 0.0 | 136.2 / 134.3 | 20/20 | 16.64 |
| after1 | pdf | — | — | — | 939.291 / 1073.64 | — | 0.13 / — | 6.73 / 937.88 | 136.2 / 136.2 | 20/20 | 1.06 |
| after1 | analysis | — | — | — | — | 60.082 / 90.69 | — / 0 | 67.05 / 0.0 | 136.2 / 136.2 | 20/20 | 14.45 |
| after2 | history | 25.958 / 36.83 | — | — | — | — | — / — | 34.77 / 0.0 | 97.9 / 0.0 | 20/20 | 28.21 |
| after2 | normal | 76.472 / 94.39 | 45.562 / 101.21 | 124.024 / 198.98 | — | — | — / — | 157.69 / 0.0 | 133.5 / 0.0 | 60/60 | 20.7 |
| after2 | features-first | 69.146 / **151.76** | 52.745 / 102.69 | 116.981 / **211.64** | 1119.82 / 1290.8 | 176.642 / 275.83 | 271.92 / 201.34 | 224.58 / 961.5 | 133.5 / 133.5 | 100/100 | 4.27 |
| after2 | reads-first | 67.183 / **127.47** | 47.227 / 124.45 | 115.79 / 190.27 | 1094.981 / 1283.4 | 146.546 / 217.55 | 211.7 / 110.14 | 212.7 / 945.28 | 134.1 / 134.1 | 100/100 | 4.36 |
| before2 | history | 25.478 / 84.71 | — | — | — | — | — / — | 36.84 / 0.0 | 97.9 / 0.0 | 20/20 | 26.91 |
| before2 | normal | 64.355 / **125.95** | 42.636 / 107.76 | 109.057 / 171.54 | — | — | — / — | 150.9 / 0.0 | 134.0 / 0.0 | 60/60 | 22.46 |
| before2 | features-first | 92.742 / **226.89** | 92.523 / **209.51** | 185.616 / **273.96** | 929.628 / 1113.45 | 210.792 / 317.2 | 1.38 / 221.75 | 239.03 / 954.06 | 134.0 / 134.0 | 100/100 | 5.13 |
| before2 | reads-first | 101.478 / **213.9** | 76.231 / **207.31** | 181.149 / **358.28** | 1101.653 / 1556.68 | 178.466 / 311.08 | 0.24 / 76.34 | 256.2 / 1109.2 | 134.3 / 134.3 | 100/100 | 4.17 |
| before3 | history | 24.861 / 30.81 | — | — | — | — | — / — | 36.66 / 0.0 | 97.8 / 0.0 | 20/20 | 26.6 |
| before3 | normal | 59.387 / 102.45 | 34.775 / 58.11 | 101.527 / 145.84 | — | — | — / — | 127.3 / 0.0 | 134.2 / 0.0 | 60/60 | 26.11 |
| before3 | features-first | 75.552 / **159.41** | 76.958 / **160.11** | 161.16 / **253.91** | 924.775 / 984.9 | 178.373 / 269.35 | 0.44 / 146.7 | 204.32 / 921.33 | 134.2 / 134.2 | 100/100 | 5.33 |
| before3 | reads-first | 87.242 / **190.44** | 76.023 / **164.71** | 190.401 / **497.95** | 1043.532 / 1375.03 | 185.601 / 468.05 | 0.17 / 95.83 | 274.06 / 1032.34 | 136.6 / 136.6 | 100/100 | 4.44 |
| after3 | history | 23.206 / 38.7 | — | — | — | — | — / — | 32.09 / 0.0 | 98.0 / 0.0 | 20/20 | 31.07 |
| after3 | normal | 62.871 / 104.09 | 35.428 / 95.32 | 101.61 / 151.85 | — | — | — / — | 130.57 / 0.0 | 134.1 / 0.0 | 60/60 | 25.5 |
| after3 | features-first | 78.286 / **188.09** | 50.946 / **154.08** | 136.699 / **347.49** | 1244.229 / 1552.63 | 199.645 / 347.62 | 358.87 / 250.16 | 268.84 / 1091.63 | 135.2 / 135.2 | 100/100 | 3.71 |
| after3 | reads-first | 66.44 / **147.32** | 43.579 / 133.0 | 114.032 / **224.16** | 1090.483 / 1242.37 | 147.084 / 187.57 | 185.27 / 116.3 | 212.87 / 950.61 | 135.3 / 135.3 | 100/100 | 4.35 |
