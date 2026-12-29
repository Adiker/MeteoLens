# Stage 27 offline performance report

**The full Stage 25 performance gate failed on both revisions.** The
baseline is `ccc8b3a693ae3c90f1a93db90d9028edbbbde602`. Stage 27 adds
a separate analysis request to the four interactive reads in a second
probe. The baseline has no analysis endpoint. The measurements use
synthetic fixtures in separate temporary databases.

## Mixed traffic

The [new probe](../../backend/tests/performance_extremes.py) seeds 500
hydro stations, 30,000 live rows at one station and 4,018 CODZ flow
rows at a second station. Each batch sends four requests for 500 raw
observations each. The two mixed cases also ask for the 2021 daily
series and a 2011–2020 reference. They check all 365 target values
are present and all ten reference years qualify. The analysis has
no result cache. The delayed case requests reads 10 ms after submitting
the analysis. The clock for each read starts when the delay ends.

| Workload | History p50 / p95 ms | Analysis p50 / p95 ms | Peak RSS MiB |
| --- | ---: | ---: | ---: |
| Baseline, reads alone | 57.34 / 79.25 | — | 119.7 |
| Stage 27, reads alone | 54.95 / 81.23 | — | 115.4 |
| Stage 27, simultaneous submission | 64.02 / **113.83** | 129.62 / 177.63 | 131.6 |
| Stage 27, delayed reads | 61.22 / 87.77 | 131.02 / 148.72 | 127.8 |

**Simultaneous submission exceeded the 110 ms history budget by 3.83 ms.**
The new 1,000 ms analysis p95 check and the existing 512 MiB RSS limit
passed. Final response sizes were 332,115 bytes for history and 78,147
bytes for analysis.

The final worker gives interactive reads priority before the SQLite scan
and checks for new arrivals at intervals of 128 rows. It can wait up to
250 ms in total. During a scan it holds the SQLite snapshot while waiting,
which may delay writes. An earlier version that checked only at admission
recorded history p95 of 83.55 ms with simultaneous submission and
**145.19 ms** with delayed reads. That version returned 54,568 bytes of analysis
metadata and results. The change in payload and host variability make
it difficult to attribute latency differences to scheduling alone.

Each row uses a fresh process, one warmup batch and 20 measured batches
(80 reads, 20 analyses where applicable). Percentiles use nearest ranks.
Peak RSS is Linux process high-water memory including fixture setup and
the in-process driver. These results cover one ten-year reference at one
station. They do not establish capacity for the four-station maximum,
sustained traffic, real archive imports or proxy traffic.

## Existing Stage 25 backend probe

The [unchanged probe](../../backend/tests/performance.py) checks 20
samples per case, with four simultaneous requests per HTTP batch.
It runs independently of the mixed traffic probe. The Stage 25 baseline
column gives the median p95 over three runs. The Stage 27 column shows
the **single final run** after the worker scheduling change. Bold values
exceed the [Stage 25 limits](STAGE_25_PERFORMANCE.md#executable-regression-limits).

| Case | p95 limit ms | Baseline p95 ms | Final p95 ms | Final CPU ms/op | CPU limit ms/op |
| --- | ---: | ---: | ---: | ---: | ---: |
| Map | 150 | **269.11** | **260.23** | 39.42 | 40 |
| Sources | 15 | 10.35 | 8.21 | 1.85 | 5 |
| Raw history | 110 | 103.59 | **142.25** | 28.13 | 30 |
| Hourly aggregation | 200 | **280.09** | **233.52** | 65.18 | 80 |
| Export | 180 | **226.22** | **259.71** | 42.89 | 50 |
| CODZ replay | 90 | 70.25 | **132.37** | **87.55** | 75 |
| Refresh | 100 | 41.35 | 43.25 | 25.43 | 60 |
| Render | 200 | 84.22 | 58.96 | 54.06 | 200 |
| PNG hit | 5 | 0.84 | 0.17 | 0.11 | 5 |

The final run measured 6.78 ms startup, 153.51 ms cold map and 150.8 MiB
peak RSS. All three checks passed (limits 150 ms, 300 ms and 512 MiB).
The maximum baseline values were 15.26 ms, 377.42 ms and 152.3 MiB.

- All three baseline runs failed map, hourly aggregation and export
  latency. One run each exceeded the p95 limit on sources, history, CODZ
  replay and rendering. One exceeded the cold map limit. CPU limits were
  exceeded twice for map and once each for history, export and CODZ replay.
- Three **provisional** Stage 27 runs before the scheduling change failed
  map, hourly aggregation and export p95 in all runs, and CODZ replay p95
  in two. Export and replay each exceeded their CPU budget once. Raw
  history p95 ranged from 73.39 to 100.48 ms in those earlier runs.
- The five HTTP fingerprints matched across all seven runs. All SQL counts
  stayed within budget. CODZ replay uses unchanged rows and cannot isolate
  how the partial index affects first-time imports. Repeat the probes on
  deployment hardware before sizing a rollout.

## Browser

All three runs of the [Stage 25 browser check](../../frontend/scripts/performance.mjs)
failed. The script measures the initial application load and then exercises
the existing map and station chart in a separate production build. The
chart here is the 5,000-point Stage 25 station series. The script does
not time opening the explorer or rendering its daily chart.

| Workload | p50 ms | p95 ms | Mean main-thread task ms | Peak sampled heap MiB |
| --- | ---: | ---: | ---: | ---: |
| Baseline map | 169.9 | **237.1** | **145.94** | 12.94 |
| Stage 27 map, first run | 143.7 | **354.4** | **156.96** | 14.47 |
| Stage 27 map, final | 130.4 | **185.0** | **108.45** | 13.39 |
| Baseline chart | 64.1 | 118.6 | **80.66** | 41.89 |
| Stage 27 chart, first run | 90.8 | **191.0** | **119.96** | 48.95 |
| Stage 27 chart, final | 59.9 | 101.9 | **71.69** | 56.35 |

Bold values exceed 125 ms p95 or 60 ms mean task time. Each case
uses one warmup and 20 measured updates. The 128 MiB sampled heap
limit passed throughout. The 2,000-marker payload stayed at 308,543
bytes (limit 400,000), with zero API calls during updates.

Each startup made five API requests, including one layer request.
Initial gzipped JavaScript increased by 1,927 bytes, from 307,121 to
309,048 bytes (limit 350,000). The separate explorer JavaScript chunk
measured 11.16 kB gzipped. The second Stage 27 run followed a change
to attach local sources when the style is ready, independent of raster
tile loading. Map p95 and both main-thread limits still failed. The
large spread across the two runs precludes attributing a speedup to
that change. Repeat on target hardware before sizing a rollout.

## Reproduction

Linux x86-64 on a virtual Xeon Platinum 8573C, CPython 3.12.14, Node
24.22.3 and Playwright's Chromium 149 headless shell. Backend probes
used logical CPUs 2 and 4. Browser probes ran unpinned with the same
reported CPU model, five available logical CPUs and a four-CPU cgroup
quota. The Stage 27 browser runs followed a Cloud session resumption.
The backend measurements preceded an additional guard for malformed
SYNOP precipitation status 9. Neither backend probe uses that input.
All probes run locally with synchronization disabled or mock responses.
Install dependencies from the lockfiles in each checkout and use the same
Python and browser versions. Set `STAGE27` to the absolute path of the new
checkout. Run each check separately so a failure remains visible.

```bash
# From the baseline checkout
cd backend
taskset -c 2,4 .venv/bin/python -m tests.performance --check
PYTHONPATH=. taskset -c 2,4 .venv/bin/python "$STAGE27/backend/tests/performance_extremes.py" --reads-only --check
cd ../frontend
node scripts/performance.mjs --check

# From the feature checkout
cd "$STAGE27/backend"
taskset -c 2,4 .venv/bin/python -m tests.performance --check
taskset -c 2,4 .venv/bin/python -m tests.performance_extremes --reads-only --check
taskset -c 2,4 .venv/bin/python -m tests.performance_extremes --check
taskset -c 2,4 .venv/bin/python -m tests.performance_extremes --stagger --check
cd ../frontend
node scripts/performance.mjs --check
```

## Stacked branch

The [integration measurements](STAGE_27_INTEGRATION.md) compare all four
revisions with the same seed and include a PDF plus analysis workload.
