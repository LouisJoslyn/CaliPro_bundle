"""Kernel density estimation and parameter-range refinement (HDR / ADS).

These functions are Python ports of the MATLAB routines that accompany
Joslyn, Kirschner & Linderman (2021), Cell Mol Bioeng 14(1):31-47:

* ``ks_density_twice``  <- ks_density_twice.m  (MATLAB ksdensity, run twice,
  second time with half of the default bandwidth)
* ``hdr_interval``      <- find_hdr.m          (densest single interval holding
  >= ``coverage`` of the pass-set density mass; this is what produced the
  published predator-prey results and is CaliPro's default)
* ``hdr_threshold``     <- find_hdrcde.m       (Hyndman 1996 density-quantile
  HDR; disjoint regions are merged by taking their overall min and max)
* ``ads_interval``      <- find_ads.m          (alternative density subtraction:
  keep the region where the pass density exceeds the fail density)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

N_GRID = 100  # MATLAB ksdensity default number of evaluation points


def _matlab_default_bandwidth(x: np.ndarray) -> float:
    """Normal-reference bandwidth used by MATLAB's ksdensity for 1-D data.

    sig = MAD(x, median) / 0.6745 ; u = sig * (4 / (3 n))^(1/5)
    """
    x = np.asarray(x, dtype=float)
    n = x.size
    sig = np.median(np.abs(x - np.median(x))) / 0.6745
    if sig <= 0:
        sig = float(np.max(x) - np.min(x))
    if sig > 0:
        return float(sig * (4.0 / (3.0 * n)) ** 0.2)
    return 1.0


def kde(x: np.ndarray, bandwidth: float, grid: np.ndarray) -> np.ndarray:
    """Gaussian kernel density of samples ``x`` evaluated on ``grid``."""
    x = np.asarray(x, dtype=float)
    z = (grid[:, None] - x[None, :]) / bandwidth
    return np.exp(-0.5 * z * z).sum(axis=1) / (x.size * bandwidth * np.sqrt(2 * np.pi))


def ksdensity(x: np.ndarray, bandwidth: float | None = None, n_grid: int = N_GRID):
    """Mimic MATLAB ``[f, xi, u] = ksdensity(x)`` (unbounded support, normal kernel).

    The evaluation grid spans ``[min(x) - 3u, max(x) + 3u]`` with ``n_grid`` points.
    """
    x = np.asarray(x, dtype=float)
    u = _matlab_default_bandwidth(x) if bandwidth is None else float(bandwidth)
    grid = np.linspace(x.min() - 3 * u, x.max() + 3 * u, n_grid)
    return kde(x, u, grid), grid, u


def ks_density_twice(x: np.ndarray, n_grid: int = N_GRID):
    """Port of ks_density_twice.m: re-estimate with half the default bandwidth.

    Empirically (Joslyn & Renardy) MATLAB's default bandwidth over-smooths the
    pass/fail parameter distributions, so the bandwidth is halved.
    Returns ``(density, grid, bandwidth)``.
    """
    _, _, u = ksdensity(x, n_grid=n_grid)
    return ksdensity(x, bandwidth=u / 2.0, n_grid=n_grid)


@dataclass
class RangeResult:
    """Outcome of refining one parameter's range."""

    low: float
    high: float
    method: str
    note: str = ""
    # Arrays kept for plotting ("Pusheen plots"); in the (possibly log10) working space.
    grid_pass: list = field(default_factory=list)
    density_pass: list = field(default_factory=list)
    grid_fail: list = field(default_factory=list)
    density_fail: list = field(default_factory=list)
    density_sub: list = field(default_factory=list)


def hdr_interval(grid: np.ndarray, dens: np.ndarray, coverage: float):
    """Port of find_hdr.m.

    Search every grid interval [a, b]; among those whose (right-Riemann) mass is
    >= ``coverage`` choose the one with the largest mass / width.
    Returns (low, high) or None if no interval reaches ``coverage``.
    """
    dx = np.diff(grid)
    c = np.concatenate([[0.0], np.cumsum(dx * dens[1:])])  # c[k] = mass from grid[0] to grid[k]
    mass = c[None, :] - c[:, None]                          # mass[a, b]
    width = grid[None, :] - grid[:, None]
    valid = np.triu(np.ones_like(mass, dtype=bool), k=1) & (mass >= coverage)
    if not valid.any():
        return None
    score = np.where(valid, mass / np.where(width > 0, width, np.inf), -np.inf)
    a, b = np.unravel_index(np.argmax(score), score.shape)
    return float(grid[a]), float(grid[b])


def hdr_threshold(grid: np.ndarray, dens: np.ndarray, samples: np.ndarray, coverage: float):
    """Port of find_hdrcde.m (Hyndman 1996), merged to one interval.

    f_alpha is the (1 - coverage) quantile of the density evaluated at the
    samples; the HDR is {x : f(x) >= f_alpha}. Disjoint pieces are merged by
    taking the overall min and max, as described in the CaliPro paper.
    """
    fx = np.interp(samples, grid, dens)
    falpha = float(np.quantile(fx, 1.0 - coverage))
    above = dens >= falpha
    if not above.any():
        return None
    idx = np.flatnonzero(above)
    lo_i, hi_i = idx[0], idx[-1]

    def crossing(i, j):
        # linear interpolation of the point where dens == falpha between grid i and j
        d0, d1 = dens[i] - falpha, dens[j] - falpha
        if d1 == d0:
            return grid[j]
        return grid[i] + (grid[j] - grid[i]) * (-d0) / (d1 - d0)

    low = crossing(lo_i - 1, lo_i) if lo_i > 0 else grid[0]
    high = crossing(hi_i, hi_i + 1) if hi_i < grid.size - 1 else grid[-1]
    return float(low), float(high)


def ads_interval(pass_vals: np.ndarray, fail_vals: np.ndarray, n_grid: int = N_GRID):
    """Alternative Density Subtraction (port of find_ads.m).

    Pass and fail densities are each normalised KDEs (half default bandwidth),
    each set to zero outside the observed min/max of its own samples, and
    compared on the pass-set grid. The new range spans every grid point where
    pass density > fail density.

    Note: the original MATLAB subtracted the two densities element-wise even
    though they were evaluated on different grids; here the fail KDE is
    evaluated on the pass grid so the subtraction is point-wise in x.
    Returns (low, high, grid, dpass, dfail, dsub).
    """
    dpass, grid, _ = ks_density_twice(pass_vals, n_grid)
    dpass = np.where((grid < pass_vals.min()) | (grid > pass_vals.max()), 0.0, dpass)
    if fail_vals.size >= 2:
        _, _, uf = ksdensity(fail_vals)
        dfail = kde(fail_vals, uf / 2.0, grid)
        dfail = np.where((grid < fail_vals.min()) | (grid > fail_vals.max()), 0.0, dfail)
    else:
        dfail = np.zeros_like(grid)
    dsub = dpass - dfail
    keep = grid[dsub > 0]
    if keep.size == 0:
        return None, None, grid, dpass, dfail, dsub
    return float(keep.min()), float(keep.max()), grid, dpass, dfail, dsub


def refine_range(
    pass_vals: np.ndarray,
    fail_vals: np.ndarray,
    current: tuple[float, float],
    method: str = "hdr",
    coverage: float = 0.85,
    log_scale: bool = False,
    clip_to_bounds: bool = True,
    min_pass_for_density: int = 5,
    min_width_fraction: float = 0.25,
) -> RangeResult:
    """Compute the next sampling range for one parameter.

    Densities are estimated in log10 space when ``log_scale`` is True.

    Safeguards (not in the 2020 MATLAB code; see method.md):
    * with fewer than ``min_pass_for_density`` passing runs, the new range is the passing
      values' span doubled, and at least half the current width, centred on the passes;
    * a range never shrinks below ``min_width_fraction`` of its current width in one
      iteration, so a single noisy iteration cannot throw away most of the space.
    """
    tf = np.log10 if log_scale else (lambda v: np.asarray(v, dtype=float))
    inv = (lambda v: 10.0 ** v) if log_scale else (lambda v: v)
    p = tf(np.asarray(pass_vals, dtype=float))
    f = tf(np.asarray(fail_vals, dtype=float))
    cur_lo, cur_hi = tf(np.array(current, dtype=float))

    note = ""
    res = RangeResult(low=current[0], high=current[1], method=method)

    if p.size == 0:
        res.note = "no passing runs; range unchanged"
        return res

    degenerate = p.size < min_pass_for_density or np.ptp(p) == 0
    if degenerate:
        mid = 0.5 * (float(p.min()) + float(p.max()))
        half = 0.5 * max(2.0 * float(np.ptp(p)), 0.5 * (cur_hi - cur_lo))
        lo, hi = mid - half, mid + half
        note = (f"only {p.size} passing run(s) (< min_pass_for_density={min_pass_for_density}) "
                "or zero spread; used a padded span of the passing values instead of a density "
                "(consider more samples or a more lenient pass set)")
    elif method == "ads":
        lo, hi, grid, dpass, dfail, dsub = ads_interval(p, f)
        res.grid_pass, res.density_pass = grid.tolist(), dpass.tolist()
        res.grid_fail, res.density_fail, res.density_sub = grid.tolist(), dfail.tolist(), dsub.tolist()
        if lo is None:
            lo, hi = float(p.min()), float(p.max())
            note = "pass density never exceeded fail density; used min/max of passing values"
    else:
        dpass, grid, _ = ks_density_twice(p)
        res.grid_pass, res.density_pass = grid.tolist(), dpass.tolist()
        if f.size >= 2 and np.ptp(f) > 0:
            dfail, gfail, _ = ks_density_twice(f)
            res.grid_fail, res.density_fail = gfail.tolist(), dfail.tolist()
        out = hdr_interval(grid, dpass, coverage) if method == "hdr" else hdr_threshold(grid, dpass, p, coverage)
        if out is None:
            lo, hi = float(grid[0]), float(grid[-1])
            note = "no interval reached the requested coverage; used full density grid"
        else:
            lo, hi = out

    if clip_to_bounds:
        clipped_lo, clipped_hi = max(lo, cur_lo), min(hi, cur_hi)
        if (clipped_lo, clipped_hi) != (lo, hi):
            note = (note + "; " if note else "") + "clipped to current bounds"
        lo, hi = clipped_lo, clipped_hi
    min_w = max(min_width_fraction, 0.0) * (cur_hi - cur_lo)
    if hi - lo < min_w or not hi > lo:  # cap how much one iteration may shrink a range
        mid = 0.5 * (lo + hi)
        lo, hi = mid - 0.5 * min_w, mid + 0.5 * min_w
        if clip_to_bounds:  # shift (not shrink) back inside the current bounds
            if lo < cur_lo:
                lo, hi = cur_lo, cur_lo + min_w
            if hi > cur_hi:
                lo, hi = cur_hi - min_w, cur_hi
        if not hi > lo:
            lo, hi = cur_lo, cur_hi
        note = (note + "; " if note else "") + f"shrink capped at min_width_fraction={min_width_fraction}"

    res.low, res.high, res.note = float(inv(lo)), float(inv(hi)), note
    return res
