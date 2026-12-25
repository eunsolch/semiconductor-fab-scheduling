import pytest

from benchmarks.stats import compare, t_quantile


@pytest.mark.parametrize("probability, freedom, value", [
    (0.975, 1, 12.7062), (0.975, 9, 2.2622), (0.975, 19, 2.0930), (0.995, 19, 2.8609), (0.9995, 19, 3.8834), (0.95, 5, 2.0150), (0.975, 1000, 1.9623), (0.75, 2, 0.8165),
])
def test_quantiles_agree_with_printed_tables(probability, freedom, value):
    assert t_quantile(probability, freedom) == pytest.approx(value, abs=6e-5)


def test_a_paired_interval_by_hand():
    c = compare([10, 12, 9, 11, 13], [8, 11, 9, 8, 11])  # differences -2, -1, 0, -3, -2: mean -1.6, standard deviation 1.1402
    assert (c.old, c.new, c.difference, c.lower, c.higher) == (11, 9.4, pytest.approx(-1.6), 4, 0)
    assert (c.low, c.high) == (pytest.approx(-1.6 - 2.7764 * 1.140175 / 5**0.5, abs=1e-3), pytest.approx(-1.6 + 2.7764 * 1.140175 / 5**0.5, abs=1e-3))
    assert c.verdict == "better" and compare([10, 12, 9, 11, 13], [8, 11, 9, 8, 11], 1 - 0.05 / 12).verdict == "not decided"


def test_words_need_an_interval_beside_zero_and_more_than_five_percent():
    old = [100.0 + i for i in range(10)]
    assert compare(old, [v * 0.96 for v in old]).verdict == "equal within 5%"  # certainly lower, but only by 4%
    assert compare(old, [v * 0.9 for v in old]).verdict == "better" and compare(old, [v * 1.1 for v in old]).verdict == "worse"
    assert compare([0.0] * 5, [1, 2, 1, 2, 1]).verdict == "worse" and compare([0.0] * 5, [0.0] * 5).verdict == "equal within 5%"
    with pytest.raises(ValueError):
        compare([1], [1])
