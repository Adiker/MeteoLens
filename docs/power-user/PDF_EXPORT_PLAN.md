# PDF reports and shareable weather briefings

Stage 26 implements five Polish A4 reports. The server reads the local
deployment at download time. A report can differ from a browser tab left
open during a refresh. Generation performs no source refresh, import, tile
request or product download. Sharing means sending a downloaded file yourself.
There are no hosted report URLs, scheduled emails or saved server-side jobs.

## Choose a report

| Where to start | What the PDF includes |
| --- | --- |
| Station details → **Raport stacji · PDF** | Up to 31 inclusive UTC dates, one optional metric, coverage and up to 500 raw points. Choose fewer dates for dense stations. |
| Current warning → **Raport ostrzeżenia · PDF** | The selected IMGW-PIB record, validity, issue time, retrieval, area table, missing geometry and an outline where available. History events remain a separate export. |
| **Moja lokalizacja** → **Raport lokalizacji · PDF** | Coordinates, search radius, up to ten nearest stations with individual observations and current warning context. Review the coordinates before forwarding. |
| **Eksport danych** → **Świeżość źródeł · PDF** | Last success, age, TTL, record count, parser/fetch problems, latest measurement or publication and delay. |
| **Eksport danych** → **Raport mapy · PDF** | Current bounds, enabled layers, expert station filters, summary counts, warning context, vector sketch and related API paths. The selected product frame is metadata only. |

Choose **Pobierz PDF** to download or **Anuluj** to cancel. A busy worker
asks you to retry. Report data comes from the same cache and SQLite history
as the [public API](../../API_CONTRACT.md#pdf-reports). All times in the
document use UTC. Dates in native browser inputs follow the device locale.

## Read the coverage before using the numbers

The requested dates describe the filter. The first and last returned records
describe the observed span. They do not establish continuous coverage or
successful readings for every day. Missing readings remain `null`, including
the CODZ sentinel. The report counts stored points and missing values
separately. Measurements and retrievals have distinct columns.

- `history` uses raw persisted records selected by station, metric and time.
  It never substitutes a recent observation for a missing day.
- `snapshot` is one cache generation, possibly with different measurement
  times for different metrics. It has no trend. Out-of-range and undated
  readings appear separately and do not extend coverage.
- `live_refresh` and `archive_import` identify individual points. Only a series
  containing both has origin `mixed`. Counts use the selected rows. A current
  source's age and status describe the live cache, independently of archive
  availability.
- Both daily archive families use a calendar date. Midnight UTC stores a day
  marker. The measurement hour and measurement-to-import delay are unknown.
  The appendix links rows to their source file, original station code, hash,
  available modification date and applicable mapping status/version.
- For timestamped live points the delay is retrieval minus measurement in
  seconds. Unavailable or reversed times give an unknown delay. Zero remains
  a valid measurement and a valid delay.

A location match uses reviewed geometry where available. A fallback warning
without a point match is labelled separately. Map counts use bounding boxes
and can include an area crossing only a corner of the view. Missing geometry
and incomplete source coverage cannot establish the absence of danger.
Check the original IMGW-PIB communication. MeteoLens does not issue official
warnings. Private alert rules and notification history stay in the browser.

## Print layout and limits

A running header identifies the report and UTC generation time. Each page
carries IMGW-PIB attribution, the processed-data notice, the warning disclaimer
and a page number. Additional providers appear in the document and its
metadata. The writer embeds local DejaVu Sans, including bold. Tables wrap
long words, keep ordinary rows together and repeat their headers. Long
station tables repeat the metric and unit. Up to three point charts have
separate origins and units. They require at least two non-null readings and
never interpolate. The tables retain every accepted point.

The sketch projects longitude/latitude locally at the midpoint latitude
and clips to the requested bounds. Lines, dashed lines, circles and a cross
distinguish administrative boundaries, approximate warning areas, stations
and the selected location. No basemap, remote icon or raster is embedded.
A product listing alone cannot confirm that a frame is renderable. The PDF
explicitly distinguishes unsupported products, missing or stale listings and
missing frame times. Use the existing PNG capture for the browser view.

| Limit | Behavior |
| --- | --- |
| 2,048 query bytes, one value per key | Unknown, duplicate or invalid parameters fail before starting a worker. |
| 31 UTC dates, 500 raw station points | One sentinel row detects overflow. Reduce the range or select one metric. |
| 5 layers, 5,000 cached records per source, 32 readings per cached station, 1,000 warning area references per source | Larger inputs fail with `report_limit`. |
| 400 areas per detailed warning, 500 product files in a listing | Larger selections fail. |
| 10 nearest stations, 25 warning summaries, 1,000 map markers, 25,000 map vertices | Summary totals or notices identify omitted details. Only whole rings are drawn. |
| 16,000 characters per text field, 40 A4 pages, 2 MiB | No partial file on overflow. A row too tall for a page also fails. |
| One PDF slot per backend process | Concurrent downloads get 503. The admitted request may wait up to 500 ms before dispatch. The parent waits up to 8 seconds for the child exchange. Linux applies 512 MiB address space and 6/7 seconds soft/hard CPU time. |

Searchable text, language metadata and text equivalents improve readability.
The output has no tagged structure tree or PDF/UA certification. Chart and
map geometry is schematic. A browser without the backend cannot generate
new reports. See [measured limits and contention](../release/STAGE_26_PERFORMANCE.md)
before deploying.

## Reproduce the offline QA

The [validation record](../release/STAGE_26_VALIDATION.md) lists measured
results and the scope of the visual review.

Use Python 3.12, the backend lockfile and the frontend lockfile. Install
dependencies while online if necessary. All sample inputs come from
`backend/tests`, including generated station readings, a synthetic CODZ ZIP
and small test polygons. The sample clock is fixed. Each output is labelled
as a test example. The normal pytest suite generates and checks documents
in memory on the existing CI path. There is no live sample generation step.

```bash
cd backend
uv sync --frozen --extra dev --python 3.12
.venv/bin/pytest tests/test_station_report.py tests/test_briefings.py tests/test_report_limits.py
.venv/bin/python -m tests.report_samples ../out/reports
cd ../out/reports
pdfinfo station-mixed.pdf
pdffonts station-mixed.pdf
pdftotext -layout station-mixed.pdf -
pdftoppm -scale-to 1200 -png station-long.pdf long
cd ../../frontend
npm ci
npx playwright install chromium --only-shell
npm run test:e2e
```

1. Compare two sample runs in separate directories with the same dependencies.
   Check PDF title, author, creation date, language, embedded Unicode fonts,
   Polish letters, contrast, margins and the footer on every page.
2. Compare `station-snapshot.pdf` and `station-outside.pdf`. Confirm one point
   versus no in-range points. In `station-mixed.pdf` check independent charts,
   the null CODZ row, source file references and the absence of an archive
   measurement hour. In `station-long.pdf` inspect first, middle and last pages.
3. Check `warning.pdf`, `location.pdf`, `map.pdf` and `freshness.pdf`. Synthetic
   boundaries are rectangles. Check the legend, area codes, partial matches,
   absent product, delayed source and provider notices. Inspect a grayscale
   preview to confirm the different symbols remain distinguishable.
4. In Chromium exercise both themes, the narrow bottom sheet, keyboard menu,
   Escape and return focus. Check failures, cancellation and retry. Confirm the
   final download matches the attachment and no remote asset is requested by
   PDF generation. Use the [performance probe](../release/STAGE_26_PERFORMANCE.md)
   separately from the UI tests.
