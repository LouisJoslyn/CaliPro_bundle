"""The pass set definition: rules that decide whether one simulation "passes".

A simulation passes only if *every* rule passes (as in the original MATLAB
code, which intersected the prey and predator pass sets). Any rule field can be
changed from a given iteration onward with a ``schedule`` entry, so pass
criteria can start lenient and become stricter (see the paper, Example 1).

Rule types
----------
range      model output must lie inside [min * lower_factor, max * upper_factor]
           of the data at each data timepoint (model output is linearly
           interpolated to the data times). The MATLAB default "passCriteria = 2"
           is lower_factor 0.5, upper_factor 2.
threshold  output compared with a constant at one time or over a time window.
python     user function ``f(outputs: DataFrame, params: dict, iteration: int) -> bool``.
"""
from __future__ import annotations

import importlib.util
import operator
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}


def rule_at_iteration(rule: dict, iteration: int) -> dict:
    """Apply schedule overrides whose from_iteration <= iteration (in order)."""
    r = {k: v for k, v in rule.items() if k != "schedule"}
    for entry in sorted(rule.get("schedule") or [], key=lambda e: e["from_iteration"]):
        if iteration >= entry["from_iteration"]:
            r.update({k: v for k, v in entry.items() if k != "from_iteration"})
    return r


@lru_cache(maxsize=64)
def _load_data_csv(path: str, output: str | None) -> pd.DataFrame:
    df = pd.read_csv(path, sep=None, engine="python")  # comma, tab or semicolon
    df.columns = [c.strip().lower() for c in df.columns]
    if "output" in df.columns and output is not None:
        df = df[df["output"].astype(str) == str(output)]
    if "time" not in df.columns:
        raise ValueError(f"{path}: data CSV needs a 'time' column")
    if {"min", "max"} <= set(df.columns):
        out = df[["time", "min", "max"]].copy()
        # blank / NaN bounds mean "unbounded" (e.g. min blank for values below a detection limit)
        out["min"] = pd.to_numeric(out["min"], errors="coerce")
        out["max"] = pd.to_numeric(out["max"], errors="coerce")
    elif "value" in df.columns:  # raw observations -> min/max envelope per timepoint
        out = df.groupby("time")["value"].agg(["min", "max"]).reset_index()
    else:
        raise ValueError(f"{path}: data CSV needs 'min' and 'max' columns, or a 'value' column")
    if out.empty:
        raise ValueError(f"{path}: no rows for output '{output}'")
    return out.sort_values("time").reset_index(drop=True)


def data_envelope(rule: dict) -> pd.DataFrame:
    """Return the time/min/max table a range rule compares against."""
    if "points" in rule:
        df = pd.DataFrame(rule["points"])[["time", "min", "max"]].sort_values("time")
    else:
        df = _load_data_csv(rule["data"], rule.get("data_output", rule["output"]))
    if rule.get("times") is not None:
        df = df[df["time"].isin(rule["times"])]
    return df.reset_index(drop=True)


@lru_cache(maxsize=32)
def _load_function(spec: str):
    file, func = spec.rsplit(":", 1)
    module_spec = importlib.util.spec_from_file_location(f"calipro_user_{Path(file).stem}", file)
    if module_spec is None or module_spec.loader is None:
        raise ValueError(f"cannot import pass-set function file {file}")
    mod = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(mod)
    return getattr(mod, func)


def _series(df: pd.DataFrame, output: str):
    if output not in df.columns:
        raise KeyError(f"model output '{output}' not found; columns are {list(df.columns)}")
    t = df["time"].to_numpy(dtype=float)
    y = df[output].to_numpy(dtype=float)
    order = np.argsort(t)
    return t[order], y[order]


def window(env: pd.DataFrame, rule: dict):
    """Pass window per data time; NaN data bounds become -inf / +inf (unbounded)."""
    lo = env["min"].to_numpy(float) * float(rule.get("lower_factor", 1.0)) - float(rule.get("lower_offset", 0.0))
    hi = env["max"].to_numpy(float) * float(rule.get("upper_factor", 1.0)) + float(rule.get("upper_offset", 0.0))
    return np.where(np.isnan(lo), -np.inf, lo), np.where(np.isnan(hi), np.inf, hi)


def check_inputs(rules: list[dict]) -> list[str]:
    """Static checks run before any simulation: data files readable, functions importable."""
    problems = []
    for r in rules:
        try:
            if r["type"] == "range":
                env = data_envelope(r)
                if (env["min"] > env["max"]).any():
                    problems.append(f"rule {r['name']}: some data rows have min > max")
            elif r["type"] == "python":
                _load_function(r["function"])
        except Exception as exc:
            problems.append(f"rule {r['name']}: {exc}")
    return problems


def check_range(df: pd.DataFrame, rule: dict) -> tuple[bool, str]:
    env = data_envelope(rule)
    t, y = _series(df, rule["output"])
    times = env["time"].to_numpy(dtype=float)
    if times.min() < t.min() - 1e-9 or times.max() > t.max() + 1e-9:
        return False, f"data times {times.min()}..{times.max()} outside model output times {t.min()}..{t.max()}"
    ym = np.interp(times, t, y)
    lo, hi = window(env, rule)
    inside = (ym >= lo) & (ym <= hi) & np.isfinite(ym)
    frac_needed = float(rule.get("min_fraction_timepoints", 1.0))
    frac = inside.mean()
    if frac + 1e-12 >= frac_needed:
        return True, ""
    bad = times[~inside]
    return False, f"outside data window at {len(bad)}/{len(times)} timepoints (first: t={bad[0]:g})"


def check_threshold(df: pd.DataFrame, rule: dict) -> tuple[bool, str]:
    t, y = _series(df, rule["output"])
    op = OPS[rule["op"]]
    value = float(rule["value"])
    if "time" in rule:
        tt = float(rule["time"])
        if tt < t.min() or tt > t.max():
            return False, f"time {tt} outside model output times"
        vals = np.array([np.interp(tt, t, y)])
        agg = "all"
    else:
        a, b = map(float, rule["time_range"])
        vals = y[(t >= a) & (t <= b)]
        if vals.size == 0:
            return False, f"no model output inside time_range [{a}, {b}]"
        agg = rule.get("aggregate", "all")
    if not np.all(np.isfinite(vals)):
        return False, "non-finite model output"
    if agg == "all":
        ok = bool(np.all(op(vals, value)))
    elif agg == "any":
        ok = bool(np.any(op(vals, value)))
    else:
        reducer = {"mean": np.mean, "max": np.max, "min": np.min, "final": lambda v: v[-1]}[agg]
        ok = bool(op(reducer(vals), value))
    return ok, "" if ok else f"{rule['output']} {agg} {rule['op']} {value} not satisfied"


def check_python(df: pd.DataFrame, rule: dict, params: dict, iteration: int) -> tuple[bool, str]:
    fn = _load_function(rule["function"])
    ok = bool(fn(df.copy(), dict(params), iteration))
    return ok, "" if ok else "custom function returned False"


def evaluate(df: pd.DataFrame, rules: list[dict], params: dict, iteration: int) -> dict[str, tuple[bool, str]]:
    """Evaluate every rule for a single simulation output table.

    Returns {rule_name: (passed, reason)}.
    """
    results = {}
    for raw in rules:
        rule = rule_at_iteration(raw, iteration)
        try:
            if rule["type"] == "range":
                results[rule["name"]] = check_range(df, rule)
            elif rule["type"] == "threshold":
                results[rule["name"]] = check_threshold(df, rule)
            else:
                results[rule["name"]] = check_python(df, rule, params, iteration)
        except Exception as exc:  # a broken rule should fail the run, not crash calibration
            results[rule["name"]] = (False, f"rule error: {exc}")
    return results


def describe_rules(rules: list[dict], iteration: int) -> list[str]:
    """Human-readable summary of the active rules at an iteration (for reports)."""
    lines = []
    for raw in rules:
        r = rule_at_iteration(raw, iteration)
        if r["type"] == "range":
            lo = f"min x {r.get('lower_factor', 1.0)}" + (f" - {r['lower_offset']}" if r.get("lower_offset") else "")
            hi = f"max x {r.get('upper_factor', 1.0)}" + (f" + {r['upper_offset']}" if r.get("upper_offset") else "")
            lines.append(
                f"{r['name']}: {r['output']} within [{lo}, {hi}] of data"
                + (f" at >= {r['min_fraction_timepoints']:.0%} of timepoints" if r.get("min_fraction_timepoints", 1.0) < 1 else "")
            )
        elif r["type"] == "threshold":
            when = f"t = {r['time']}" if "time" in r else f"t in {r['time_range']} ({r.get('aggregate', 'all')})"
            lines.append(f"{r['name']}: {r['output']} {r['op']} {r['value']} at {when}")
        else:
            lines.append(f"{r['name']}: custom function {r['function']}")
    return lines
