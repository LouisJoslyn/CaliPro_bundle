import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from calipro import density, sampling
from calipro.config import ConfigError, parse
from calipro.passset import check_range, check_threshold, rule_at_iteration
from calipro.runner import build_command

ROOT = Path(__file__).resolve().parents[1]


def test_lhs_is_stratified():
    rng = np.random.default_rng(1)
    x = sampling.lhs_column(rng, 0.0, 1.0, 100)
    counts = np.histogram(x, bins=100, range=(0, 1))[0]
    assert (counts == 1).all()


def test_lhs_log_scale_stratified_in_log_space():
    rng = np.random.default_rng(2)
    x = sampling.lhs_column(rng, 1e-3, 1e1, 40, log_scale=True)
    counts = np.histogram(np.log10(x), bins=40, range=(-3, 1))[0]
    assert (counts == 1).all()


def test_matlab_bandwidth_matches_formula():
    x = np.array([1.0, 2.0, 3.0, 4.0, 10.0])
    sig = np.median(np.abs(x - np.median(x))) / 0.6745
    assert density._matlab_default_bandwidth(x) == pytest.approx(sig * (4 / 15) ** 0.2)


def test_kde_integrates_to_one():
    x = np.random.default_rng(3).normal(size=500)
    f, grid, _ = density.ks_density_twice(x)
    assert np.trapezoid(f, grid) == pytest.approx(1.0, abs=0.01)


def test_hdr_interval_on_normal_samples():
    x = np.random.default_rng(4).normal(0, 1, 5000)
    f, grid, _ = density.ks_density_twice(x)
    lo, hi = density.hdr_interval(grid, f, 0.95)
    assert lo == pytest.approx(-1.96, abs=0.15) and hi == pytest.approx(1.96, abs=0.15)


def test_hdr_threshold_on_normal_samples():
    x = np.random.default_rng(5).normal(0, 1, 5000)
    f, grid, _ = density.ks_density_twice(x)
    lo, hi = density.hdr_threshold(grid, f, x, 0.90)
    assert lo == pytest.approx(-1.645, abs=0.15) and hi == pytest.approx(1.645, abs=0.15)


def test_ads_keeps_region_where_pass_beats_fail():
    rng = np.random.default_rng(6)
    passed = rng.uniform(0.4, 0.6, 300)
    failed = np.concatenate([rng.uniform(0.0, 0.4, 300), rng.uniform(0.6, 1.0, 300)])
    lo, hi, *_ = density.ads_interval(passed, failed)
    assert 0.35 < lo < 0.45 and 0.55 < hi < 0.65


def test_refine_range_clips_and_handles_few_passes():
    r = density.refine_range(np.array([0.5, 0.52]), np.linspace(0, 1, 50), (0.0, 1.0), min_pass_for_density=5)
    # few passes: padded span (>= half the current width) centred on the passes, not their min/max
    assert r.low == pytest.approx(0.26) and r.high == pytest.approx(0.76) and "padded" in r.note
    r = density.refine_range(np.random.default_rng(0).uniform(0.9, 1.0, 100), np.array([]), (0.0, 1.0))
    assert r.high <= 1.0


def test_refine_range_log_scale_returns_linear_units():
    vals = 10 ** np.random.default_rng(7).uniform(-2, -1, 400)
    r = density.refine_range(vals, np.array([]), (1e-4, 1.0), log_scale=True, coverage=0.9)
    assert 1e-3 < r.low < 0.02 and 0.05 < r.high < 0.2


def _df():
    t = np.arange(0, 5.0)
    return pd.DataFrame({"time": t, "y": 10 * np.ones_like(t)})


def test_range_rule_factors_and_schedule():
    rule = {"name": "r", "type": "range", "output": "y",
            "points": [{"time": t, "min": 12, "max": 15} for t in range(5)],
            "lower_factor": 0.5, "upper_factor": 2,
            "schedule": [{"from_iteration": 3, "lower_factor": 0.9}]}
    assert check_range(_df(), rule_at_iteration(rule, 1))[0]
    assert not check_range(_df(), rule_at_iteration(rule, 3))[0]


def test_range_rule_min_fraction_timepoints():
    pts = [{"time": t, "min": 12 if t < 2 else 5, "max": 15} for t in range(5)]
    rule = {"name": "r", "type": "range", "output": "y", "points": pts, "min_fraction_timepoints": 0.6}
    assert check_range(_df(), rule)[0]


def test_threshold_rule_aggregates():
    df = _df()
    df.loc[4, "y"] = 100
    base = {"name": "t", "type": "threshold", "output": "y", "time_range": [0, 4]}
    assert not check_threshold(df, {**base, "op": "<", "value": 50, "aggregate": "all"})[0]
    assert check_threshold(df, {**base, "op": "<", "value": 50, "aggregate": "any"})[0]
    assert check_threshold(df, {**base, "op": ">", "value": 50, "aggregate": "final"})[0]


def test_build_command_tokens_and_unknown_placeholders():
    cmd = build_command("run.sh --a {alpha} --x {unknown} {params_json}", {"alpha": 0.1, "params_json": "/p q/x.json"}, shell=False)
    assert cmd == ["run.sh", "--a", "0.10000000000000001", "--x", "{unknown}", "/p q/x.json"]


def test_config_errors_are_actionable(tmp_path):
    good = {"parameters": [{"name": "a", "min": 0, "max": 1}], "model": {"command": "x"},
            "pass_set": {"rules": [{"type": "threshold", "output": "y", "op": "<", "value": 1, "time": 1}]}}
    parse(good, tmp_path)
    bad = json.loads(json.dumps(good))
    bad["parameters"][0]["max"] = -1
    with pytest.raises(ConfigError, match="greater than min"):
        parse(bad, tmp_path)
    bad = json.loads(json.dumps(good))
    bad["parameters"][0]["scale"] = "log"
    with pytest.raises(ConfigError, match="min > 0"):
        parse(bad, tmp_path)


def test_shrink_cap_limits_one_iteration():
    vals = np.random.default_rng(8).normal(0.5, 0.001, 300)
    r = density.refine_range(vals, np.array([]), (0.0, 1.0), min_width_fraction=0.25)
    assert r.high - r.low == pytest.approx(0.25) and r.low < 0.5 < r.high
    r = density.refine_range(np.random.default_rng(9).normal(0.99, 0.001, 300), np.array([]), (0.0, 1.0))
    assert r.high <= 1.0 and r.high - r.low == pytest.approx(0.25)  # shifted inside bounds, not shrunk


def test_blank_bounds_are_unbounded(tmp_path):
    f = tmp_path / "d.csv"
    f.write_text("time,min,max\n0,,1\n1,5,\n")
    rule = {"name": "r", "type": "range", "output": "y", "data": str(f)}
    df = pd.DataFrame({"time": [0.0, 1.0], "y": [-100.0, 1e9]})
    assert check_range(df, rule)[0]
    df["y"] = [2.0, 1e9]
    assert not check_range(df, rule)[0]


def test_tab_separated_data(tmp_path):
    f = tmp_path / "d.tsv"
    f.write_text("time\tmin\tmax\n0\t1\t2\n")
    rule = {"name": "r", "type": "range", "output": "y", "data": str(f)}
    assert check_range(pd.DataFrame({"time": [0.0, 1.0], "y": [1.5, 1.5]}), rule)[0]


def test_check_inputs_reports_missing_data():
    from calipro.passset import check_inputs
    probs = check_inputs([{"name": "r", "type": "range", "output": "y", "data": "/nonexistent/x.csv"}])
    assert probs and "r" in probs[0]


def test_pass_correlations_flag_ridges():
    from calipro.engine import pass_correlations
    rng = np.random.default_rng(10)
    a = 10 ** rng.uniform(-6, -4, 400)
    b = 1e-10 / a * 10 ** rng.normal(0, 0.05, 400)   # a*b ~ const: a ridge
    cfg = parse({"parameters": [{"name": "a", "min": 1e-6, "max": 1e-4, "scale": "log"},
                                {"name": "b", "min": 1e-6, "max": 1e-3, "scale": "log"}],
                 "model": {"command": "x"},
                 "pass_set": {"rules": [{"type": "threshold", "output": "y", "op": "<", "value": 1, "time": 1}]}}, Path("."))
    runs = pd.DataFrame({"a": a, "b": b, "passed": True})
    pairs = pass_correlations(cfg, runs)
    assert pairs[0]["rho"] < -0.9


def test_box_overlap():
    from calipro.engine import _box_overlap
    assert _box_overlap([0, 1], [0, 1], False) == 1.0
    assert _box_overlap([0, 1], [2, 3], False) == 0.0
    assert abs(_box_overlap([0, 2], [1, 3], False) - 1 / 3) < 1e-12
    assert abs(_box_overlap([1, 100], [10, 1000], True) - 1 / 3) < 1e-12
