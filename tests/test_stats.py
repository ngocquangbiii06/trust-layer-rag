"""The statistics helpers against numbers worked out by hand."""

import pytest

from eval.stats import fmt_ci, mcnemar_exact, wilson


def test_wilson_matches_the_textbook_value_for_8_of_10():
    # centre (0.8 + 3.8416/20) / (1 + 3.8416/10) = 0.7167, half-width 0.2266
    low, high = wilson(8, 10)
    assert low == pytest.approx(0.4902, abs=1e-3) and high == pytest.approx(0.9433, abs=1e-3)


def test_wilson_edges_stay_inside_zero_one_and_are_not_degenerate():
    low, high = wilson(0, 10)
    assert low == pytest.approx(0.0, abs=1e-12) and high == pytest.approx(3.8416 / 13.8416, abs=1e-3)  # z^2 / (n + z^2)
    low, high = wilson(10, 10)
    assert high == pytest.approx(1.0) and low == pytest.approx(10 / 13.8416, abs=1e-3)
    assert wilson(0, 0) == (0.0, 1.0)


def test_wilson_gets_narrower_with_more_data_at_the_same_rate():
    small, large = wilson(8, 10), wilson(80, 100)
    assert (large[1] - large[0]) < (small[1] - small[0])


def test_mcnemar_exact_small_cases_by_hand():
    assert mcnemar_exact(0, 5) == pytest.approx(2 * 0.5**5)  # 0.0625
    assert mcnemar_exact(1, 5) == pytest.approx(2 * 7 / 64)  # 0.21875
    assert mcnemar_exact(5, 1) == mcnemar_exact(1, 5)
    assert mcnemar_exact(3, 3) == 1.0  # a tie never gives evidence of a difference
    assert mcnemar_exact(0, 0) == 1.0


def test_mcnemar_exact_a_clear_difference():
    # 0 of 10 disagreements go to A: p = 2 / 2**10
    assert mcnemar_exact(0, 10) == pytest.approx(2 / 1024)


def test_fmt_ci():
    assert fmt_ci(8, 10) == "8/10 (80% [49-94])"
    assert fmt_ci(0, 0) == "0/0"


def test_cohen_kappa_by_hand():
    from eval.stats import cohen_kappa

    # 10 items: both yes 4, both no 3, A yes B no 2, A no B yes 1 -> observed 0.7;
    # P(A yes) = 0.6, P(B yes) = 0.5, expected = 0.3 + 0.2 = 0.5; kappa = 0.2 / 0.5 = 0.4
    a = [True] * 4 + [False] * 3 + [True] * 2 + [False]
    b = [True] * 4 + [False] * 3 + [False] * 2 + [True]
    assert cohen_kappa(a, b) == pytest.approx(0.4)
    assert cohen_kappa([True, False], [True, False]) == pytest.approx(1.0)
    assert cohen_kappa([True, True], [True, True]) == 1.0
    assert cohen_kappa([True, False, True, False], [False, True, False, True]) == pytest.approx(-1.0)
