# UI_UX.md - MeteoLens UI/UX

## Product Direction

MeteoLens should feel like a practical weather and hydrology operations panel,
not a marketing site. The first screen is the map dashboard.

## Primary Layout

Desktop:

- Full-screen map.
- Top compact toolbar with search, active location, theme, simple/expert mode,
  and export actions.
- Left or right control panel for layers, filters, and legends.
- Side details panel for selected station or warning.
- Bottom timeline only when a selected layer has time-aware data.

Mobile:

- Full-screen map.
- Compact top controls.
- Layer/filter controls in a sheet.
- Details as bottom sheet.
- Timeline above mobile navigation/sheet handle.

## Map Layers

MVP layers:

- Synoptic stations.
- Hydrological stations.
- Meteorological stations.
- Meteorological warnings.
- Hydrological warnings.

Each layer needs:

- visible legend,
- loading state,
- empty state,
- stale data marker when applicable,
- source timestamp,
- error message when source fails.

## Selection Details

Station panel:

- station name,
- station type,
- source ID,
- coordinates if available,
- reviewed coordinate source when coordinates come from a geometry dataset,
- latest metric snapshot with Polish labels (historical points belong in the
  chart instead of repeating rows in the measurement list),
- measurement timestamp,
- retrieval timestamp,
- data delay,
- missing fields,
- chart tab,
- export buttons,
- expert raw data section.

Warning panel:

- phenomenon/event name,
- warning level,
- probability,
- valid from/to,
- published timestamp,
- office,
- affected area labels/codes,
- content,
- comment,
- geometry status (resolved, partial, or missing) without hiding unresolved
  area codes,
- hydro basin `mapping_precision` honesty when resolved areas use
  `refined` / `coarse` / `coastal` approximations rather than standard
  catchments,
- source/retrieval metadata,
- expert raw data section.

## Simple And Expert Modes

Simple mode:

- prioritizes readable labels,
- shows key values and warnings,
- still shows timestamp, delay, missing data, and source.

Expert mode:

- shows raw JSON,
- shows parser/cache metadata,
- shows source URL,
- shows missing-field list,
- shows raw timestamps and source field names.

## Filters

MVP quick filters:

- data type,
- province or administrative area when geometry is available,
- warning level,
- phenomenon/event type,
- time range for time-aware data.

Filters must be reflected in permalink state.

Stage 8 added metric, date/time range, aggregation interval, and station
comparison filters for time-series views. Stage 9 added province, county, and
basin-code filters where reviewed geometry or source area codes support them.
Stage 11 added advanced expert filters without hiding missing values or
stale-source states.

## Timeline And Animation

Timeline appears only for time-aware data. MVP can support current/latest data
first; archive/radar/model timelines are post-MVP.

Controls:

- play/pause,
- previous/next step,
- speed selector,
- current timestamp label,
- stale/missing frame indication.

Stage 10 extended the same control pattern to product frames using cached
manifest metadata. The timeline appears when
`/api/v1/map/timeline` returns layers.

Stage 14 added the first rendered layer: for renderable products (COSMO `*_00`
2 m temperature) the timeline offers an explicit "Pokaż na mapie" toggle that
draws the rendered frame as a semi-transparent map overlay (image source under
station markers and warning polygons). The overlay is opt-in because the first
render of each frame triggers a large backend download. While a rendered layer
is active the timeline shows the variable name, unit, a colour legend, the
attribution line, and the processed-data notice. Frames outside the render
window/step, constant-field files, and readme entries carry explicit
non-renderable labels; overlay image load failures surface as a visible error
message in the timeline bar. Non-renderable products (including radar
composites with source-blocked downloads) keep metadata-only labels and never
draw anything on the map.

Timeline labels must distinguish:

- source time,
- frame or observation time (plus model run time for forecast products),
- retrieval time,
- stale frames,
- missing frames,
- renderable vs metadata-only frames (with the non-renderable reason),
- processed-data notice.

## Permalinks

Permalink state includes:

- map center,
- zoom,
- active layers,
- selected object,
- filters,
- simple/expert mode,
- theme preference when appropriate.

Permalinks must not encode raw sensitive local browser state.

## Keyboard Shortcuts

Planned MVP shortcuts:

- `/` focuses search.
- `Escape` closes details/sheets or clears selection.
- `Space` toggles timeline play/pause when timeline is visible.
- Arrow keys step timeline frames when timeline is focused.
- Number keys toggle primary map layers when focus is not inside an input.
- `?` opens shortcut help.

Shortcuts must not hijack text inputs and must be documented in the UI only
through an intentional help surface, not scattered instructional text.

## Error And Empty States

Use explicit states:

- loading source,
- source unavailable,
- parser failed,
- no active warnings,
- no station geometry,
- stale cache,
- partial data,
- unsupported product.

Do not hide source failures behind an empty map.

Implemented and future stages must keep explicit states for:

- unresolved TERYT or basin geometry,
- unresolved synoptic station coordinates,
- no observations in selected time range,
- product file unavailable,
- product frame missing,
- stale product frame,
- local alert rule disabled because data is stale or incomplete.

## Visual Style

- Clear, dense, readable operational UI.
- Use restrained color with strong contrast for warnings and hydrological
  statuses.
- Avoid decorative hero sections and marketing copy.
- Use icons for layer toggles, exports, theme, play/pause, search, and location.
- Keep cards for repeated objects or panels; do not nest cards.
- Ensure text does not overlap on mobile.

## Attribution Placement

- Always visible map attribution.
- Reviewed geometry attribution when administrative polygons or reviewed
  coordinate datasets are displayed or exported.
- Source line in every detail panel.
- Source metadata in export dialogs.
- Processed-data notice near derived or normalized data.

Stage 11 local alerts must include a clear responsibility boundary: MeteoLens
may notify about local rules and nearby data, but it must not present itself as
an official warning system.

## Stage 5 Implementation Status

The map-first dashboard is implemented. Notable, intentional deviations from the
target spec above, driven by current backend data:

- Meteorological warnings render reviewed PRG county/voivodeship polygons where
  TERYT codes resolve; hydrological warnings render reviewed II aPGW-derived
  basin polygons where `kod_zlewni` resolves. Unresolved areas stay visible in
  counts, list records, and the details panel (`geometry_not_found` when the
  dataset is loaded but the code is unmatched; `missing_area_geometry_dataset`
  only when the required dataset is absent). When a resolved hydro basin carries
  non-`standard` `mapping_precision`, the details panel flags it as an
  approximation of the IMGW forecasting area.
- The IMGW cache exposes a single observation timestamp per station, so the
  station chart shows current metric values (missing values excluded) when no
  history exists. Stage 8 live refresh history and Stage 15 SYNOP archive
  backfill can render real multi-point line series; imported and mixed series
  are labelled near the chart.
- Quick filters implemented for MVP include warning level, phenomenon, province,
  county, and basin-code filtering where reviewed geometry or source area codes
  support them. Time-range filters wait on archive series.
- Layer legends are rendered as coloured swatches with on-map counts in the
  layer toggles; warning legend entries note the missing geometry.
- The PNG export captures the current MapLibre canvas; CSV/JSON/GeoJSON exports
  are backend downloads. Stage 16 added explicit menu entries for visible-map
  GeoJSON, warning GeoJSON, and map-state JSON. Warning GeoJSON is enabled only
  when a warning layer is visible; map-data exports are disabled when all layers
  are hidden so the UI never silently exports hidden data.
- Stage 15 labels station history as live-refresh, archive-import, or mixed
  data. Expert mode also shows archive import markers in observation raw-field
  metadata; exported history includes the import run and archive source URL.
- Stage 23 gives hydrological stations a Polish metric selector: `Stan wody`,
  `Przepływ`, and `Temperatura wody`. Only the selected metric is requested
  from the history API. The chart keeps `live_refresh` and `archive_import` as
  separate series (with `mixed` still visible as aggregate provenance), never
  averages them together, and uses null points as visible gaps.
- A history tooltip shows origin, `1d` resolution, missing reason, and source
  quality status. In expert mode CODZ observations also show archive kind,
  source URL, SHA-256, Last-Modified, and import time. Midnight UTC on a daily
  point is described as the day marker, not a measurement hour.
- Archive-only station IDs remain usable in history/comparison/export APIs but
  do not acquire synthetic map markers. On mobile, the existing station
  bottom-sheet layout retains the selector, chart legend, provenance, and
  export controls.
- Stage 24 divides the warnings control into `Aktywne` and `Historia` tabs.
  The history view provides filters for warning kind, level, phenomenon,
  office, exact area code, change category, and detected date range, plus
  matching CSV/JSON export links and bounded incremental loading. Date-only
  boundaries represent complete `Europe/Warsaw` calendar days. Active-only
  province, county, and basin controls are hidden in history mode instead of
  appearing to filter a query that does not accept them. The two views use
  accessible tab semantics and expose their selected state.
- Selecting an active warning loads its retained timeline through `history_id`.
  Selecting a historical event opens the latest retained version without
  requiring a current-cache record. The detail panel uses a vertical timeline,
  separate from the map-product time control, with before/after values,
  classification basis, confidence, and ambiguity labels. Expert mode adds
  normalized/raw version and snapshot metadata. If conflicting records leave no
  representative current version, the detail view shows an explicit conflict
  state and never chooses an arbitrary retained version.
- History mode, filters, and `history_id` are permalinked. Loading, empty,
  error, partial, and ambiguous states stay explicit. The mobile presentation
  remains the existing bottom sheet, and attribution plus the notice that
  MeteoLens is not an official warning service remain visible.

## Future UX Candidates

- Richer product timelines and multi-variable COSMO rendering once additional
  GRIB paths are reviewed.
- Optional archive-file warning backfill after format, correction, and legal
  review; prospective Stage 24 history does not imply older coverage.
- Hydro basin `refined` / `coarse` / `coastal` polygons remain labelled
  approximations; future work may tighten mapping without hiding precision.
- Archive import remains an API/CLI operator action. The public station panel
  does not expose administrative import controls.
- Observability/performance hardening may add lighter chunk loading and clearer
  operational status panels without turning the map dashboard into a marketing
  landing page.

## Stage 25 freshness and rendering

The map and layer controls share a single request. A persistent amber notice
names affected layers and reports stale, unavailable or invalid data even with
the mobile controls closed. Map PNG captures include the notice alongside
attribution. Source status belongs to the displayed snapshot. A failed map
refetch warns that the retained data may be stale. Detail panels label stale
or unconfirmed data next to the retrieval time. Warning lists and location
results show degraded source badges. Active views recheck data on a roughly
one-minute cadence. A background tab can lag until it resumes.

Station charts and expert tools load when opened. Dense lines above 500
readings omit point markers unless a reading would become invisible between
gaps. No samples are removed. Live and archive series remain separate and
nulls break the line. Chart data failures are shown explicitly. API JSON
requests have a 15-second deadline. Switching map layers, station search or
observation queries can cancel the obsolete request.

## Stage 26 printable briefings

Keep PDF downloads in context. Station and current-warning details and the
location panel have individual buttons. The toolbar export menu offers the
map and freshness reports above the existing formats. It supports arrow
navigation and Escape. Disable the map action when no layers are selected.
Keep controls reachable on the mobile bottom sheet in both themes.

A native confirmation dialog captures the selection at opening and returns
focus on close. Station dates are inclusive UTC dates, defaulting to seven
days ending at the latest measurement or today when unknown. The selected
hydro metric is the default. The user can change the metric and dates before
submitting. Validate the range inline. The location dialog calls attention
to coordinates. The map dialog describes the active layers, station filters
and optional product metadata. Local alert rules stay private.

Show a progress status during download. Cancel and Escape abort the request.
Report unavailable sources, invalid selections, ambiguous warnings, size
limits and temporary capacity failures. Do not save an error page as a PDF.
The client deadline is 15 seconds. The [print template](docs/power-user/PDF_EXPORT_PLAN.md)
uses high-contrast text, fixed A4 margins, repeated table headings, local
fonts, labelled values and per-page responsibility notices. The application
and documents use Polish. The browser controls native date presentation.

## Stage 27 — Ekstrema i klimat

Open **Ekstrema** from the main toolbar. A keyboard user lands on the
panel heading. Escape closes the panel and restores focus to the toggle.
The existing MapLibre map stays visible next to the panel or above the
mobile bottom sheet. Both themes use text, numerical labels and a legend
to distinguish qualifying values, other values and unavailable data.

- Select compatible stations by map, list or exact ID. The orange points
  show the location catalogue. They cannot confirm a historical observation
  or an unchanged station site. Unmapped archive IDs remain in the table.
  Labels on the map show only the active source day and period.
- **Poznań-Ławica · 22.06.2021** sets the query and selected date. The
  result depends on local imports. The offline fixture displays a synthetic
  banner, map label and named downloads. Real imports never fall back to it.
- **Zmień parametry** allows adding stations, changing the metric, threshold
  or reference and setting the start of period B. The server aligns the
  two periods by ordinal day. The table always shows the actual dates and
  independent denominators. Selecting its station button updates the chart,
  episodes, coverage, reference and ranking. The day/month/year shortcuts
  start a fresh analysis around the selected day and clear period B.
- The date control, chart slider, ranked dates, episode starts and calendar
  share the active day. Calendar arrows step a day or a week. Gaps stay
  visible. The day details retain source status, station code and retrieval
  time where available. Expert mode adds the selected day and source JSON.
- Show partial coverage beside totals, missing reference reasons, overlaps
  and limitations on precipitation intensity and gauge comparisons.
  **Metoda i źródła** explains the calculation. CSV and JSON preserve the
  complete displayed analysis including all selected stations and periods.
- During analysis the user can cancel. Editing parameters, closing the
  panel or reaching the 15-second deadline discards obsolete responses.
  Validation, connection failures, busy service and no usable observations
  have explicit states. An unavailable day never becomes a plotted zero.

See the [walkthrough](README.md#ekstrema-i-klimat-stage-27) and
[methodology](docs/products/EXTREMES.md).
