"""Small statistics for comparing retrieval or answer runs. Standard library only.

wilson   95% confidence interval for a proportion k/n (Wilson score interval)
mcnemar  exact two-sided p-value for paired yes/no results: how likely is a split at least this
         uneven between "only A right" and "only B right" if A and B were equally good?
"""

from math import comb, sqrt

Z95 = 1.959964  # standard normal quantile for a 95% two-sided interval


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for k successes out of n trials; (0, 1) when n == 0."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    margin = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return max(0.0, centre - margin), min(1.0, centre + margin)


def mcnemar_exact(only_a: int, only_b: int) -> float:
    """Exact McNemar test. Only the questions where the two runs disagree carry information:
    under the null each of them goes to A or to B with probability 1/2, so the smaller count follows
    Binomial(n, 1/2) with n = only_a + only_b. The p-value is twice the lower tail, capped at 1."""
    n = only_a + only_b
    if n == 0:
        return 1.0
    tail = sum(comb(n, i) for i in range(min(only_a, only_b) + 1)) / 2**n
    return min(1.0, 2 * tail)


def fmt_ci(k: int, n: int) -> str:
    """"8/10 (80% [49-94])" for tables."""
    low, high = wilson(k, n)
    return f"{k}/{n} ({100 * k / n:.0f}% [{100 * low:.0f}-{100 * high:.0f}])" if n else "0/0"


def cohen_kappa(a: list[bool], b: list[bool]) -> float:
    """Agreement of two yes/no raters beyond chance: (observed - expected) / (1 - expected).

    Returns 1.0 when both raters give one identical constant answer (nothing to disagree about)."""
    if len(a) != len(b) or not a:
        raise ValueError("need two non-empty lists of the same length")
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    p_a, p_b = sum(a) / n, sum(b) / n
    expected = p_a * p_b + (1 - p_a) * (1 - p_b)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)
