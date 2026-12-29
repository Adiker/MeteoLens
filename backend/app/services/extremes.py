"""Construct an auditable, same-snapshot comparison of daily archive periods."""

from datetime import UTC, date, datetime
from threading import Event

from app.services.extreme_models import (
    METRICS,
    ExtremeDay,
    ExtremeEmpty,
    ExtremePeriod,
    ExtremeQuery,
    ExtremesResponse,
    ExtremeStation,
)
from app.services.extreme_series import AnalysisLimit, Series, read_series, season_windows
from app.services.extreme_statistics import summarize


def _period(query: ExtremeQuery, series: Series, start: date, end: date) -> ExtremePeriod:
    stats = summarize(
        series.values,
        start=start,
        end=end,
        reference_start=query.reference_start,
        reference_end=query.reference_end,
        threshold=query.threshold,
        direction=query.direction,
        percentile=query.percentile,
        limit=query.limit,
        additive=query.metric == "precipitation_sum",
    )
    days = []
    for n in range(start.toordinal(), end.toordinal() + 1):
        day = date.fromordinal(n)
        days.append(series.details.get(day) or ExtremeDay(day=day, missing_reason="no_daily_row"))
    rain = query.metric == "precipitation_sum"
    dry_days = sum(day.value == 0 for day in days) if rain else None
    return ExtremePeriod(
        **dict(stats),
        start=start,
        end=end,
        days=days,
        dry_days=dry_days,
        wet_days=stats.observed_days - dry_days if dry_days is not None else None,
        overlaps_reference=any(
            a <= end and start <= b for a, b in season_windows(query, start, end)
        ),
    )


def analyze(query: ExtremeQuery, idle: Event) -> ExtremesResponse:
    definition = METRICS[query.metric]
    results = []
    synthetic = set()
    any_data = False
    for series in read_series(query, idle):
        synthetic.update(s.import_run_id.startswith("synthetic-") for s in series.sources)
        if len(synthetic) > 1:
            raise AnalysisLimit
        periods = [_period(query, series, *window) for window in query.windows()]
        any_data |= any(period.observed_days for period in periods)
        results.append(
            ExtremeStation(
                station_id=series.station_id,
                station_name=series.sources[-1].station_name if series.sources else None,
                target=periods[0],
                comparison=periods[1] if len(periods) > 1 else None,
                sources=series.sources,
                excluded=dict(series.excluded),
            )
        )
    response = ExtremesResponse(
        query=query,
        generated_at=datetime.now(UTC),
        unit=definition.unit,
        source_field=definition.field,
        archive_kind=definition.kind,
        stations=results,
        synthetic=True in synthetic,
        empty_state=None
        if any_data
        else ExtremeEmpty(source_keys=[definition.kind.removesuffix("_daily")]),
    )
    if response.synthetic:
        response.attribution = "Dane syntetyczne. Źródło identyfikatorów i formatu: IMGW-PIB."
        response.processed_notice = "MeteoLens przetworzył wymyślone wartości testowe."
    return response
