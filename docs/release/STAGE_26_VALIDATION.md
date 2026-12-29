# Stage 26 local validation

## Review scope

The working branch is `stage26/pdf-weather-briefings`, as explicitly requested
for this review. At branch selection, [PR #177](https://github.com/Adiker/MeteoLens/pull/177)
was open, mergeable and outside draft status. Its head on
`feature/stage-25-performance` was
`ccc8b3a693ae3c90f1a93db90d9028edbbbde602`. The main branch pointed at
`8a7a4003523a49b8b62c5e75a666da4d593a725d`. The PR head supplies the Stage 25
admission controls and comparison workload. Compare this branch directly
against that head to isolate Stage 26.

The changes target a single API process and Polish UI. The
[report guide](../power-user/PDF_EXPORT_PLAN.md) covers user actions,
fixture generation and print checks. The [HTTP contract](../../API_CONTRACT.md#pdf-reports)
lists inputs and failures. No push, hosted CI, external weather requests,
production change or release was part of validation.

## Local checks

| Check | Result |
| --- | --- |
| Backend, CPython 3.12.14, `.venv/bin/pytest -o addopts="" -q` | 356 passed in 18.70 s. One deprecation warning about Starlette TestClient with httpx. |
| Report subset, included above | 8 station, 15 other briefing and 28 parameter, admission and cleanup cases passed. |
| Python tooling | Ruff and `uv lock --check` passed. |
| OpenAPI client | Running `backend/.venv/bin/python scripts/api/generate_ts_client.py` produced no diff. TypeScript checked the client with `--noEmit`. |
| Frontend, Node 24.22.3 | ESLint and `npm run build` (TypeScript and Vite) passed. `npm test` passed 114 tests in 19 files. Browserslist reported aging browser data. |
| Local Playwright, Chromium | 10 passed. The four report scenarios downloaded all five attachments and compared the downloaded bytes with actual HTTP responses. |
| Packaging and local services | Backend wheel contained both fonts and license. All five requests returned 200 and complete PDFs from the installed wheel. Production Compose config and nginx syntax checks passed with local example settings. |

The [browser tests](../../frontend/e2e/reports.spec.ts) use a temporary
cache, local SQLite and disabled refresh. They cover UTC range validation,
metric selection, map bounds and filters, keyboard navigation, focus return,
the location privacy message and warning conflict recovery. One 409 response
is simulated before a real retry. Non-local browser requests are blocked
in these scenarios. A separate Chromium check at 320, 360, 390, 400, 428,
768, 1024 and 1366 CSS pixels found no horizontal overflow in the station
dialog in either theme. The lowest sampled dialog text contrast was 5.28:1
in light mode and 5.83:1 in dark mode.

The wheel smoke test used a temporary Python 3.12 slim container, release
dependencies, test records and the repository's reviewed geometry. It ran
Uvicorn and a loopback HTTP client with external networking disabled,
UID 10001, no capabilities, no new privileges, read-only root and temporary
storage in `/tmp`. The five downloads ranged from 48,670 to 111,750 bytes.
This checked installed assets and worker execution. It did not exercise
production traffic or rate limiting through a running reverse proxy.

## PDF inspection

Eight synthetic files generated twice with fixed clocks and the same locked
dependencies matched byte for byte. An additional manual map used the same
test records with local reviewed Polish geometry. All nine documents carried
a test label. Poppler rendered 40 pages and extracted their text. PDF checks
covered A4 dimensions, text inside the margins, page numbers, attribution,
processed-data and warning notices, matching UTC creation times, Polish
language metadata and embedded Unicode subsets of DejaVu Sans regular and
bold. The text palette against the white, pale and notice backgrounds had
a minimum calculated contrast of 6.43:1.

| Example | Pages | Inspection |
| --- | ---: | --- |
| Station snapshot and outside range | 1 each | One in-range reading versus zero, with the outside reading explicitly separated. No inferred week of observations. |
| Mixed station | 2 | Ten live and three daily points, two nulls, one real zero, separate charts, CODZ dates and archive provenance. |
| Long station | 28 | 500 mixed points and 14 nulls. Every page repeated the metric and origin column. Visual checks included pages 1, 14 and 28. |
| Freshness and warning | 1 each | Stale source, warning validity, partial geometry and responsibility notice. |
| Location and map | 2 each | Nearby measurements, warning matches, layer counts, unavailable frame and source credits. |
| Local geometry map | 2 | Reviewed WMO, PRG and II aPGW credits. Checked boundary lines, dashed outlines and markers in color and grayscale. |

## Limits of the result

The [performance report](STAGE_26_PERFORMANCE.md) gives the unchanged
Stage 25 thresholds, controls and failures. All 120 timed station downloads
succeeded. Two of three normal mixed runs and zero of three full-load runs
met all budgets. The worker gate protects capacity but cannot guarantee
interactive latency under that load. The live-only benchmark generates 27
pages. The 28-page print fixture also contains daily records and an appendix.

Map illustrations are schematic, product frames are metadata only and
warnings reflect the selected cache generation. Files contain searchable
text without tagged PDF structure. These checks do not certify PDF/UA or
screen-reader reading order. Physical printing, Firefox, Safari, a live
upstream feed and sustained production load remain unverified.
