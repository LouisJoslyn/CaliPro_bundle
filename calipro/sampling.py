"""Latin hypercube sampling, ported from lhs_ode_unif_new.m.

Each parameter is stratified into ``n`` equal-probability bins; one value is
drawn uniformly inside each bin and the bins are randomly permuted, independently
per parameter. Log-uniform parameters are stratified in log10 space.
"""
from __future__ import annotations

import numpy as np


def lhs_column(rng: np.random.Generator, low: float, high: float, n: int, log_scale: bool = False) -> np.ndarray:
    if not high > low:
        raise ValueError(f"invalid range: min {low} must be < max {high}")
    if n == 1:
        return np.array([low], dtype=float)
    prob = (rng.permutation(n) + 1 - rng.random(n)) / n  # (idx - U(0,1)) / n with idx in 1..n
    if log_scale:
        if low <= 0:
            raise ValueError("log-uniform parameters need min > 0")
        a, b = np.log10(low), np.log10(high)
        return 10.0 ** (a + prob * (b - a))
    return low + prob * (high - low)


def lhs(rng: np.random.Generator, ranges: dict[str, tuple[float, float]], scales: dict[str, str], n: int) -> dict[str, np.ndarray]:
    """Return {param_name: array of n samples}."""
    return {
        name: lhs_column(rng, lo, hi, n, scales.get(name, "linear") == "log")
        for name, (lo, hi) in ranges.items()
    }
