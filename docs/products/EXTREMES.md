# Historical Extremes & Climatology Explorer

Stage 27 describes the local archive of a station. A top-ranked value is
the extreme among the **observed days of the requested period at that
station**. A city, its administrative area and a weather station have
different spatial coverage. The analysis cannot establish a city record,
rain intensity within a day, a return period, a climate trend or its cause.
The thresholds, episodes and reference rules below are MeteoLens conventions.
They have no official warning or climate-normal status.

See the [user guide](../../README.md) for setup, the
[API contract](../../API_CONTRACT.md) for request limits and the
[archive documentation](../../DATA_SOURCES.md) for ingestion and corrections.

## What goes into a daily series

Each calculation uses one station ID, one archive family, one field and
one unit. Only stored `archive_import` observations at `1d` resolution
qualify. Live readings, cached snapshots and aggregates of hourly history
are excluded, including when a live and archive timestamp coincide.
Dates are the source's calendar labels. Midnight UTC in CODZ is a day
marker. Do not shift it to a viewer's time zone or infer an observation hour.

| Archive | Field | Metric | Unit | Interpretation |
| --- | --- | --- | --- | --- |
| SYNOP | TMAX | `max_temperature` | °C | Daily maximum air temperature |
| SYNOP | TMIN | `min_temperature` | °C | Daily minimum air temperature |
| SYNOP | STD | `temperature` | °C | Daily mean air temperature |
| SYNOP | TMNG | `ground_min_temperature` | °C | Near-ground minimum, separate from TMIN |
| SYNOP | SMDB | `precipitation_sum` | mm | Daily precipitation total |
| CODZ | COSTAN | `water_level` | cm | Water level at the station's gauge |
| CODZ | COPRZP | `flow` | m³/s | Reported flow, with no conversion to volume |
| CODZ | COPTMP | `water_temperature` | °C | Reported water temperature |

Use the reviewed mapping for SYNOP and exact station codes for CODZ.
Station names alone cannot join series. Gauge levels depend on the local
datum. Interpret each gauge against its own history. Station relocation,
instrument changes and uneven record coverage can affect comparisons.

## Coverage, extremes and threshold episodes

- Both date endpoints count. `expected_days` is the calendar length,
  `observed_days` counts usable dates once, and `missing_days` is their
  difference. No imputation or interpolation fills gaps. A measured zero
  participates in every calculation. For **SMDB only**, a blank value,
  status 9 (no phenomenon), `missing=false` and no missing reason
  represents an observed dry day. The analysis uses 0 mm in both target
  and reference, with `interpretation=no_precipitation`, `source_value=null`
  and the original `raw_field`. All other nulls remain missing. Status 8
  means missing, and contradictory numeric status 9 rows are excluded.
  Dry means exactly 0 mm and wet means >0 mm regardless of the user
  threshold. Counts only cover observed days. No timestamp here specifies
  the start or end hour of a civil-day accumulation.
- `mean` averages observed daily values. `total` sums observed SMDB values
  only. A partial precipitation total covers just the observed subset.
  With no observations, mean, total and percentile are null, both lists
  are empty and both event counts are zero observed events. Always read
  the counts with their denominator. The observed threshold frequency is
  `exceedance_days / observed_days`, undefined for zero observations.
- `gte` selects values greater than or equal to the threshold. `lte`
  selects values less than or equal to it. The threshold is in the
  metric's own unit. The percentile setting is a separate descriptor.
- The ranking includes all usable days, highest first for `gte` and
  lowest first for `lte`. Equal values share a rank, earliest date first.
  The next rank counts all preceding days, so two leaders yield 1, 1, 3.
- An episode is a maximal run of consecutive qualifying dates inside the
  window. A single day counts. A missing day or failed threshold ends
  the run. `peak` is the maximum for `gte` and minimum for `lte`.
  Episodes sort by length descending and then earliest start.
  The analysis cannot tell if a run continues past the window.
- `limit` caps each list independently, including ties. Counts, means
  and percentiles use the entire period. The optional second period
  starts at `compare_start` and spans the same number of calendar days.
  Each station and period gets its own coverage, ranking and reference.
  Check both endpoints around leap years and both denominators before
  comparing totals or counts.

## Reference seasons and anomaly

1. For each requested year, repeat the period's start and end month/day.
   The year identifies the start, so December–January ends the next
   year. A leap day inside the window counts. In a common year a
   February 29 start moves inward to March 1 and a February 29 end to
   February 28. For February 29 alone, a common year has zero expected
   days and cannot qualify. Any overlap with the target stays in the
   selected sample and is flagged. Use disjoint windows to avoid
   comparing an observation with itself.
2. A season qualifies if it has at least one expected day and at least
   90% coverage. Every season reports its expected and observed counts,
   observed mean and eligibility. The reference needs at least five
   qualifying seasons **and** at least 90% coverage across all requested
   seasons combined, including rejected seasons. Test the latter using
   total observed days divided by total expected days. With insufficient
   data, the reference mean, percentile and anomaly are null and
   `reason` explains the failed check in Polish.
3. Average the qualifying seasonal means with equal weight per season.
   The anomaly is the target daily mean minus this reference mean,
   expressed in the same unit. For precipitation this compares the
   means of daily amounts. A target below 90% coverage retains any
   eligible reference statistics but suppresses its anomaly. Even a
   qualifying reference may be biased by gaps or a short record.
4. Compute the reference percentile over **all observed daily values
   from qualifying seasons**, giving each day equal weight. The target
   percentile uses its observed days only. Both use type 7 interpolation.
   For sorted values `x[0..n-1]` and percentile `p` on a 0–100 scale,
   set `h = (n-1) × p / 100`, `i = floor(h)` and `j = ceil(h)`.
   The result is `x[i] + (x[j] - x[i]) × (h - i)`. One observation
   yields that value. Interpolation occurs only between ordered sample
   values. Derived averages, totals, percentiles and differences round
   to nine decimal places at output to reduce floating-point noise.
   Source precision remains unchanged.

## Worked example with invented values

Take June 1–10. Five qualifying seasons have daily means of 0, 10, 20,
30 and 40 mm. The first has nine observations, the other four have ten
each. A sixth season has only eight observations. Combined coverage
is 57/60, and the five qualifying means average to 20 mm. Suppose the
target has nine observed days at 25 mm each. Its observed total is
225 mm and its anomaly is +5 mm. Removing one target day drops coverage
to 80% and suppresses that anomaly.

For an example of a gap, take daily amounts of 0, 4, missing, 4, 4 and
2 mm. With `gte` and a user threshold of 4 mm, three of five observed
days qualify. The two episodes span days 4–5 and day 2. The observed
total is 14 mm. These synthetic checks run offline in
[`test_extreme_statistics.py`](../../backend/tests/test_extreme_statistics.py)
against [the calculation code](../../backend/app/services/extreme_statistics.py).

## Attribution for imported observations

Źródłem danych jest Instytut Meteorologii i Gospodarki Wodnej - Państwowy
Instytut Badawczy (IMGW-PIB). Dane Instytutu Meteorologii i Gospodarki
Wodnej - Państwowego Instytutu Badawczego zostały przetworzone przez MeteoLens.
MeteoLens nie jest oficjalnym źródłem ostrzeżeń.
