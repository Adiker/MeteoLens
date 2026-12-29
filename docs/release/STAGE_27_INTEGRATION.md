# Stacked Stage 27 on the PDF branch

See the [performance follow-up](STAGE_27_PERFORMANCE_FOLLOWUP.md) for the latest results after the Pillow update.

**Merge blocked by performance budgets.** This separate run compares
four revisions on one Cloud host. The earlier Stage 26 and Stage 27
reports used different workloads. Their numbers are excluded here.

| Stage | Application revision | Additional traffic |
| --- | --- | --- |
| 25 | `ccc8b3a` (#177) | none |
| 26 | `b903fa4` (#178) | PDF |
| 27 | `b8172ab` (standalone) | analysis |
| 26 + 27 | `ac195ec` (stacked) | PDF and analysis |

## Local ASGI measurements

Each row gives nearest-rank p95 in milliseconds. Bold values exceeded
the existing limits. RSS is the cumulative process high-water mark in
MiB for the API including test setup and driver, then the largest reaped
child. Zero means no child for that run. Their sum is a conservative
check against 512 MiB, not a simultaneous sample.

| Stage | Order | History ≤110 | Map ≤150 | PNG ≤200 | PDF ≤3000 | Analysis ≤1000 | RSS API / child |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 25 | history | 105.56 | — | — | — | — | 96.3 / 0.0 |
| 25 | normal | **144.54** | 119.53 | 195.56 | — | — | 132.4 / 0.0 |
| 26 | history | 31.59 | — | — | — | — | 96.8 / 0.0 |
| 26 | normal | **133.42** | 64.45 | 185.78 | — | — | 133.1 / 0.0 |
| 26 | features-first | **185.23** | **168.12** | **282.85** | 1285.33 | — | 133.1 / 133.1 |
| 26 | reads-first | **187.08** | **166.40** | **263.26** | 1355.80 | — | 133.1 / 133.1 |
| 27 | history | 35.89 | — | — | — | — | 97.0 / 0.0 |
| 27 | normal | **121.94** | 54.13 | 147.46 | — | — | 132.5 / 0.0 |
| 27 | features-first | **136.11** | 112.15 | **206.28** | — | 218.68 | 139.2 / 0.0 |
| 27 | reads-first | 100.72 | 99.85 | 158.93 | — | 162.49 | 139.2 / 0.0 |
| 26 + 27 | history | 79.46 | — | — | — | — | 97.4 / 0.0 |
| 26 + 27 | normal | 92.42 | 67.19 | 186.86 | — | — | 133.0 / 0.0 |
| 26 + 27 | features-first | **184.31** | **185.45** | **278.57** | 1136.45 | 311.84 | 133.7 / 133.5 |
| 26 + 27 | reads-first | **161.52** | 134.84 | **283.47** | 1369.25 | 275.64 | 135.6 / 135.6 |

One process per version, CPython 3.12, pinned to CPUs 2 and 4. Each
case has one discarded warmup and 20 sequential batches. Every version
uses the same seed in its own temporary SQLite database with the schema
of that revision. There are 500 cached stations, 30,000 history rows,
500 station report rows and 4,018 daily CODZ rows. The history response
contains 500 observations. The normal burst submits the map, history
and an uncached PNG in that order. The other two cases submit that
burst and the additional traffic in opposite orders with a nominal
10 ms gap. The combined feature group submits the PDF and then the
analysis in the same event loop turn. Timers start at each request.
Scheduling can affect actual overlap. PDF uses a real subprocess.
Analysis covers one year and ten reference seasons at one gauge.

This is a short single-host comparison. The runs were sequential
(26, 27, combined, 25). An initial Stage 25 invocation failed before
sampling because it lacked the extracted seed helpers. The probe uses
the stacked fixture code for older revisions. The host can vary between
runs. Differences alone do not establish a cause. No production database,
public IMGW service, proxy load or sustained traffic was involved.

## Reproduction

Use the combined backend environment and the same script across checkouts.
Set `STACK` to its absolute backend directory and run from each revision's
backend directory. Append the indicated flags. Exit 1 reports a missed
budget when all expected rows have been emitted.

```bash
PYTHONPATH=. taskset -c 2,4 "$STACK/.venv/bin/python" "$STACK/tests/stacked_performance.py"
# Stage 25 has no flags
# Stage 26 adds --pdf
# Stage 27 alone adds --analysis
# Combined adds --pdf --analysis
```

## Integration checks

- 62 backend tests passed across `test_extremes_api`, `test_extremes_context`,
  `test_stage16_api_client`, `test_report_limits` and `test_station_report`.
  This includes the synthetic ZIP through the importer, SQLite and API.
  With 12 mm, zero, blank 9 and blank 8, three days qualify and two are
  dry. The raw blank 9 remains null with missing=false.
- 22 Vitest tests passed with filters `ReportDialog extremes MapShell`.
  Ruff, ESLint, SDK TypeScript checks and the production build passed.
  The generated API metadata includes both explorer paths and five PDF paths.
- Six Chromium cases passed via `npm run test:e2e -- reports.spec.ts extremes.spec.ts`.
  They exercised the local application, PDF downloads, keyboard navigation,
  dark mobile layout and offline map pixels. The synthetic Ławica, Leszno
  and Piła comparison kept 29/30, 26/30 and 0/30 days respectively. The
  downloaded CSV matched the JSON for 180 days and six period summaries.
- This targeted check excludes the complete independent suites, other
  browser engines, physical phones, deployment and hosted CI validation.
