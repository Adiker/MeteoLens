"""Hand-calculated synthetic daily series. No external data or wall clock."""

from datetime import date

import pytest

from app.services.extreme_statistics import Direction, Summary, season_bounds, summarize


def _summary(
    values: dict[date, float],
    *,
    start: date = date(2021, 6, 1),
    end: date = date(2021, 6, 10),
    reference_start: int = 2016,
    reference_end: int = 2020,
    threshold: float = 4,
    direction: Direction = "gte",
    percentile: float = 50,
    limit: int = 10,
    additive: bool = True,
) -> Summary:
    return summarize(
        values,
        start=start,
        end=end,
        reference_start=reference_start,
        reference_end=reference_end,
        threshold=threshold,
        direction=direction,
        percentile=percentile,
        limit=limit,
        additive=additive,
    )


def test_dry_zero_missing_days_competition_ties_and_limit() -> None:
    # Reverse insertion order deliberately. June 3 has no observation.
    values = {date(2021, 6, day): value for day, value in [(6, 2), (5, 4), (4, 4), (2, 4), (1, 0)]}
    result = _summary(values)
    assert (result.expected_days, result.observed_days, result.missing_days) == (10, 5, 5)
    assert (result.mean, result.total, result.percentile_value) == (2.8, 14, 4)
    assert [(r.rank, r.day.day, r.value) for r in result.ranking] == [
        (1, 2, 4),
        (1, 4, 4),
        (1, 5, 4),
        (4, 6, 2),
        (5, 1, 0),
    ]
    assert [(s.start.day, s.end.day, s.days, s.peak) for s in result.spells] == [
        (4, 5, 2, 4),
        (2, 2, 1, 4),
    ]
    limited = _summary(values, limit=1)
    assert (limited.exceedance_days, limited.spell_count) == (3, 2)
    assert limited.ranking == result.ranking[:1]
    assert limited.spells == result.spells[:1]


def test_no_observations_and_a_measured_dry_day_are_distinct() -> None:
    empty = _summary({date(2021, 6, 11): 99})
    assert empty.observed_days == 0
    assert empty.missing_days == 10
    assert empty.mean is empty.total is empty.percentile_value is None
    assert empty.ranking == empty.spells == []
    assert empty.exceedance_days == empty.spell_count == 0
    dry = _summary({date(2021, 6, 5): 0}, threshold=0, direction="lte")
    assert dry.mean == dry.total == dry.percentile_value == 0
    assert dry.observed_days == dry.exceedance_days == dry.spell_count == 1


def test_cold_episodes_include_leap_day_but_never_bridge_a_gap() -> None:
    values = {
        date(2020, 2, 27): -99,
        date(2020, 2, 28): -1,
        date(2020, 2, 29): -5,
        date(2020, 3, 1): -1,
        date(2020, 3, 2): -88,
    }
    period = dict(
        start=date(2020, 2, 28), end=date(2020, 3, 1), threshold=-1, direction="lte", additive=False
    )
    result = _summary(values, **period)
    assert result.expected_days == result.observed_days == result.exceedance_days == 3
    assert result.total is None
    assert result.ranking[0].day == date(2020, 2, 29)
    assert [(s.days, s.peak) for s in result.spells] == [(3, -5)]
    del values[date(2020, 2, 29)]
    incomplete = _summary(values, **period)
    assert [(s.days, s.start) for s in incomplete.spells] == [
        (1, date(2020, 2, 28)),
        (1, date(2020, 3, 1)),
    ]


def test_non_hit_breaks_spell_inside_an_otherwise_complete_period() -> None:
    result = _summary({date(2021, 6, day): 1 if day == 5 else 4 for day in range(1, 11)})
    assert result.observed_days == 10
    assert result.exceedance_days == 9
    assert [(s.start.day, s.end.day, s.days) for s in result.spells] == [(6, 10, 5), (1, 4, 4)]


@pytest.mark.parametrize(("p", "expected"), [(0, -2), (25, 0.25), (50, 4), (95, 9.55), (100, 10)])
def test_type_7_interpolates_between_ordered_values_only(p: float, expected: float) -> None:
    values = {date(2021, 6, day): v for day, v in enumerate([1, 10, -2, 7], 1)}
    result = _summary(values, percentile=p, additive=False)
    assert result.percentile_value == expected
    assert result.missing_days == 6
    assert result.observed_days == len(result.ranking) == 4


def _reference_series() -> dict[date, float]:
    # Five valid seasons, one invalid. The first valid season has one gap.
    return {
        date(year, 6, day): value
        for year, count, value in [
            (2015, 8, 999),
            (2016, 9, 0),
            (2017, 10, 10),
            (2018, 10, 20),
            (2019, 10, 30),
            (2020, 10, 40),
            (2021, 9, 25),
        ]
        for day in range(1, count + 1)
    }


def test_reference_weights_valid_seasons_equally_but_pools_days_for_percentile() -> None:
    result = _summary(_reference_series(), reference_start=2015, percentile=17.5)
    assert result.total == 225
    assert result.mean == 25
    ref = result.reference
    assert ref.reason is None
    assert ref.valid_years == 5
    assert [(s.year, s.expected_days, s.observed_days, s.valid) for s in ref.seasons[:2]] == [
        (2015, 10, 8, False),
        (2016, 10, 9, True),
    ]
    assert [s.mean for s in ref.seasons] == [999, 0, 10, 20, 30, 40]
    assert ref.mean == 20
    # h = 48 * 0.175 = 8.4, between the ninth zero and the first ten.
    assert ref.percentile_value == 4
    assert ref.anomaly == 5


def test_short_and_sparse_bases_suppress_comparison_without_hiding_coverage() -> None:
    values = _reference_series()
    short = _summary(values, reference_start=2017).reference
    assert short.valid_years == 4
    assert short.mean is short.percentile_value is short.anomaly is None
    assert short.reason and "5 sezonów" in short.reason
    sparse = _summary(values, reference_start=2014).reference
    assert sparse.valid_years == 5
    assert sparse.mean is sparse.percentile_value is sparse.anomaly is None
    assert sparse.reason and "całej bazy" in sparse.reason
    assert sparse.seasons[0].mean is None
    assert sparse.seasons[0].observed_days == 0


def test_incomplete_target_keeps_reference_but_suppresses_anomaly() -> None:
    values = _reference_series()
    del values[date(2021, 6, 9)]
    result = _summary(values)
    assert result.total == 200
    assert result.reference.mean == 20
    assert result.reference.anomaly is None
    assert result.reference.reason and "badanego okresu" in result.reference.reason


def test_two_equal_periods_are_computed_independently_on_the_same_reference() -> None:
    values = _reference_series() | {date(2022, 6, day): 0.1 for day in range(1, 11)}
    first = _summary(values)
    second = _summary(values, start=date(2022, 6, 1), end=date(2022, 6, 10))
    assert first.expected_days == second.expected_days == 10
    assert first.reference.seasons == second.reference.seasons
    assert (first.total, second.total) == (225, 1)
    assert (first.reference.anomaly, second.reference.anomaly) == (5, -19.9)
    assert first.exceedance_days == 9 and second.exceedance_days == 0


def test_season_bounds_anchor_new_year_and_clip_missing_leap_dates_inward() -> None:
    leap = date(2020, 2, 29)
    assert season_bounds(leap, leap, 2019) is None
    assert season_bounds(leap, date(2020, 3, 2), 2019) == (date(2019, 3, 1), date(2019, 3, 2))
    assert season_bounds(date(2019, 12, 1), leap, 2020) == (date(2020, 12, 1), date(2021, 2, 28))
    assert season_bounds(date(2021, 12, 31), date(2022, 1, 1), 2019) == (
        date(2019, 12, 31),
        date(2020, 1, 1),
    )


def test_single_leap_day_never_substitutes_february_28() -> None:
    values = {date(y, 2, 28): 9 for y in range(2000, 2021)}
    values.update({date(y, 2, 29): 3 for y in range(2000, 2021, 4)})
    ref = _summary(
        values,
        start=date(2020, 2, 29),
        end=date(2020, 2, 29),
        reference_start=2000,
        reference_end=2019,
    ).reference
    assert ref.valid_years == sum(s.expected_days for s in ref.seasons) == 5
    assert ref.mean == 3
    assert ref.anomaly == 0
    assert ref.seasons[1].observed_days == ref.seasons[1].expected_days == 0
    assert not ref.seasons[1].valid


def test_common_year_target_can_have_a_leap_day_in_a_reference_season() -> None:
    result = _summary(
        {date(2020, 2, 29): 3, date(2021, 12, 31): 7, date(2022, 1, 1): 6},
        start=date(2021, 12, 31),
        end=date(2022, 3, 1),
        reference_start=2019,
        reference_end=2020,
    )
    assert result.expected_days == 61
    assert result.spells[0].days == 2
    assert [(s.year, s.expected_days, s.observed_days) for s in result.reference.seasons] == [
        (2019, 62, 1),
        (2020, 61, 0),
    ]
