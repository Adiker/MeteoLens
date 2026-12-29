"""Descriptive statistics over one vetted, daily station/metric series."""

from calendar import isleap
from datetime import date
from math import ceil, fsum
from operator import ge, le
from statistics import fmean
from typing import Literal

from pydantic import BaseModel

MIN_SEASONS = 5
MIN_COVERAGE_PERCENT = 90
Direction = Literal["gte", "lte"]


class RankedDay(BaseModel):
    rank: int
    day: date
    value: float


class Spell(BaseModel):
    start: date
    end: date
    days: int
    peak: float


class Season(BaseModel):
    year: int
    expected_days: int
    observed_days: int
    mean: float | None
    valid: bool


class Reference(BaseModel):
    seasons: list[Season]
    valid_years: int
    mean: float | None
    percentile_value: float | None
    anomaly: float | None
    reason: str | None


class Summary(BaseModel):
    expected_days: int
    observed_days: int
    missing_days: int
    mean: float | None
    total: float | None
    percentile_value: float | None
    exceedance_days: int
    spell_count: int
    ranking: list[RankedDay]
    spells: list[Spell]
    reference: Reference


def season_bounds(start: date, end: date, year: int) -> tuple[date, date] | None:
    """Anchor a season to its first year, clipping nonexistent endpoints inward."""
    end_year = year + end.year - start.year
    first = (
        date(year, 3, 1)
        if (start.month, start.day) == (2, 29) and not isleap(year)
        else start.replace(year=year)
    )
    last = (
        date(end_year, 2, 28)
        if (end.month, end.day) == (2, 29) and not isleap(end_year)
        else end.replace(year=end_year)
    )
    return (first, last) if first <= last else None


def _covered(observed: int, expected: int) -> bool:
    return expected > 0 and observed * 100 >= expected * MIN_COVERAGE_PERCENT


def _percentile(samples: list[float], percentile: float) -> float | None:
    """Type 7 interpolation between order statistics, with a zero-based index."""
    if not samples:
        return None
    ordered = sorted(samples)
    h = (len(ordered) - 1) * percentile / 100
    low, high = int(h), ceil(h)
    return round(ordered[low] + (ordered[high] - ordered[low]) * (h - low), 9)


def _reference(
    values: dict[date, float],
    start: date,
    end: date,
    years: range,
    percentile: float,
    target_mean: float | None,
    target_covered: bool,
) -> Reference:
    seasons: list[Season] = []
    means: list[float] = []
    pooled: list[float] = []
    for year in years:
        bounds = season_bounds(start, end, year)
        expected = 0
        samples: list[float] = []
        if bounds:
            first, last = bounds
            expected = (last - first).days + 1
            samples = [
                value
                for n in range(first.toordinal(), last.toordinal() + 1)
                if (value := values.get(date.fromordinal(n))) is not None
            ]
        valid = _covered(len(samples), expected)
        mean = fmean(samples) if samples else None
        if valid and mean is not None:
            means.append(mean)
            pooled.extend(samples)
        seasons.append(
            Season(
                year=year,
                expected_days=expected,
                observed_days=len(samples),
                mean=round(mean, 9) if mean is not None else None,
                valid=valid,
            )
        )

    reference_mean = reference_percentile = anomaly = reason = None
    if len(means) < MIN_SEASONS:
        reason = (
            f"Baza wymaga co najmniej {MIN_SEASONS} sezonów z pokryciem "
            f"co najmniej {MIN_COVERAGE_PERCENT}% każdy. Dostępnych sezonów: {len(means)}."
        )
    elif not _covered(sum(s.observed_days for s in seasons), sum(s.expected_days for s in seasons)):
        reason = f"Pokrycie całej bazy jest mniejsze niż {MIN_COVERAGE_PERCENT}%."
    else:
        reference_mean = fmean(means)
        reference_percentile = _percentile(pooled, percentile)
        if target_covered and target_mean is not None:
            anomaly = round(target_mean - reference_mean, 9)
        else:
            reason = f"Pokrycie badanego okresu jest mniejsze niż {MIN_COVERAGE_PERCENT}%."
    return Reference(
        seasons=seasons,
        valid_years=len(means),
        mean=round(reference_mean, 9) if reference_mean is not None else None,
        percentile_value=reference_percentile,
        anomaly=anomaly,
        reason=reason,
    )


def _spells(hits: list[tuple[date, float]], direction: Direction) -> list[Spell]:
    spells: list[Spell] = []
    extreme = max if direction == "gte" else min
    for day, value in hits:
        if spells and (day - spells[-1].end).days == 1:
            run = spells[-1]
            run.end = day
            run.days += 1
            run.peak = extreme(run.peak, value)
        else:
            spells.append(Spell(start=day, end=day, days=1, peak=value))
    return sorted(spells, key=lambda s: (-s.days, s.start))


def summarize(
    values: dict[date, float],
    *,
    start: date,
    end: date,
    reference_start: int,
    reference_end: int,
    threshold: float,
    direction: Direction,
    percentile: float,
    limit: int,
    additive: bool,
) -> Summary:
    """Accept only validated periods and finite, deduplicated values. Missing days are absent."""
    expected = (end - start).days + 1
    observed: list[tuple[date, float]] = []
    for ordinal in range(start.toordinal(), end.toordinal() + 1):
        day = date.fromordinal(ordinal)
        if (value := values.get(day)) is not None:
            observed.append((day, value))
    samples = [value for _, value in observed]
    mean = fmean(samples) if samples else None
    qualifies = ge if direction == "gte" else le
    hits = [(day, value) for day, value in observed if qualifies(value, threshold)]
    spells = _spells(hits, direction)
    # Stable sort keeps the earliest date first for ties, even for descending values.
    ordered = sorted(observed, key=lambda row: row[1], reverse=direction == "gte")
    ranking: list[RankedDay] = []
    for day, value in ordered[:limit]:
        rank = ranking[-1].rank if ranking and value == ranking[-1].value else len(ranking) + 1
        ranking.append(RankedDay(rank=rank, day=day, value=value))

    return Summary(
        expected_days=expected,
        observed_days=len(samples),
        missing_days=expected - len(samples),
        mean=round(mean, 9) if mean is not None else None,
        total=round(fsum(samples), 9) if additive and samples else None,
        percentile_value=_percentile(samples, percentile),
        exceedance_days=len(hits),
        spell_count=len(spells),
        ranking=ranking,
        spells=spells[:limit],
        reference=_reference(
            values,
            start,
            end,
            range(reference_start, reference_end + 1),
            percentile,
            mean,
            _covered(len(samples), expected),
        ),
    )
