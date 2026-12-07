"""Loading and validating a CaliPro configuration file (YAML or JSON).

See docs/config-reference.md for every field. Relative paths in the file are
resolved against the directory that contains the configuration file.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

METHODS = ("hdr", "hdr_threshold", "ads")
RULE_TYPES = ("range", "threshold", "python")
THRESHOLD_OPS = ("<", "<=", ">", ">=")
AGGREGATES = ("all", "any", "mean", "max", "min", "final")


class ConfigError(ValueError):
    """Raised for an invalid configuration; message is written for an LLM/user to act on."""


@dataclass
class Parameter:
    name: str
    min: float
    max: float
    scale: str = "linear"  # "linear" | "log"


@dataclass
class ModelSpec:
    command: str
    mode: str = "batch"          # "batch" | "per_run"
    workdir: Path = Path(".")
    timeout: float | None = None  # seconds per command invocation
    n_jobs: int = 1               # concurrency for per_run mode
    on_error: str = "fail"        # "fail" (count run as failed) | "abort"
    shell: bool = False
    env: dict[str, str] = field(default_factory=dict)


@dataclass
class Config:
    name: str
    parameters: list[Parameter]
    model: ModelSpec
    rules: list[dict]
    fixed_parameters: dict[str, Any] = field(default_factory=dict)
    n_samples: int = 500
    replicates: int = 1
    replicate_pass_fraction: float = 1.0
    seed: int = 0
    method: str = "hdr"
    coverage: float = 0.85
    terminate: float = 0.90
    max_iterations: int = 10
    min_pass_for_density: int = 5
    min_width_fraction: float = 0.25
    correlation_warning: float = 0.7
    clip_to_bounds: bool = True
    output_dir: Path = Path("calipro_runs")
    base_dir: Path = Path(".")
    raw: dict = field(default_factory=dict)

    @property
    def param_names(self) -> list[str]:
        return [p.name for p in self.parameters]

    @property
    def initial_ranges(self) -> dict[str, tuple[float, float]]:
        return {p.name: (p.min, p.max) for p in self.parameters}

    @property
    def scales(self) -> dict[str, str]:
        return {p.name: p.scale for p in self.parameters}


def _req(d: dict, key: str, where: str):
    if key not in d:
        raise ConfigError(f"missing required field '{key}' in {where}")
    return d[key]


def load_raw(path: str | Path) -> dict:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"config file not found: {path}")
    text = path.read_text()
    data = json.loads(text) if path.suffix.lower() == ".json" else yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ConfigError("config file must contain a mapping at the top level")
    return data


def parse(data: dict, base_dir: Path) -> Config:
    data = copy.deepcopy(data)
    base_dir = Path(base_dir).resolve()

    params = []
    seen = set()
    for i, p in enumerate(_req(data, "parameters", "top level")):
        where = f"parameters[{i}]"
        name = str(_req(p, "name", where))
        if name in seen:
            raise ConfigError(f"duplicate parameter name '{name}'")
        seen.add(name)
        lo, hi = float(_req(p, "min", where)), float(_req(p, "max", where))
        scale = p.get("scale", "linear")
        if scale not in ("linear", "log"):
            raise ConfigError(f"{where}.scale must be 'linear' or 'log', got {scale!r}")
        if not hi > lo:
            raise ConfigError(f"{where} ('{name}'): max ({hi}) must be greater than min ({lo})")
        if scale == "log" and lo <= 0:
            raise ConfigError(f"{where} ('{name}'): log-scale parameters need min > 0")
        params.append(Parameter(name, lo, hi, scale))
    if not params:
        raise ConfigError("at least one parameter must be varied")

    m = _req(data, "model", "top level")
    mode = m.get("mode", "batch")
    if mode not in ("batch", "per_run"):
        raise ConfigError("model.mode must be 'batch' or 'per_run'")
    on_error = m.get("on_error", "fail")
    if on_error not in ("fail", "abort"):
        raise ConfigError("model.on_error must be 'fail' or 'abort'")
    model = ModelSpec(
        command=str(_req(m, "command", "model")),
        mode=mode,
        workdir=(base_dir / m.get("workdir", ".")).resolve(),
        timeout=m.get("timeout"),
        n_jobs=int(m.get("n_jobs", 1)),
        on_error=on_error,
        shell=bool(m.get("shell", False)),
        env={str(k): str(v) for k, v in (m.get("env") or {}).items()},
    )

    ps = _req(data, "pass_set", "top level")
    rules = _req(ps, "rules", "pass_set")
    if not rules:
        raise ConfigError("pass_set.rules must contain at least one rule")
    for i, r in enumerate(rules):
        where = f"pass_set.rules[{i}]"
        t = r.get("type", "range")
        r["type"] = t
        r.setdefault("name", f"{t}_{r.get('output', i)}_{i}")
        if t not in RULE_TYPES:
            raise ConfigError(f"{where}.type must be one of {RULE_TYPES}")
        if t in ("range", "threshold"):
            _req(r, "output", where)
        if t == "range":
            if "data" not in r and "points" not in r:
                raise ConfigError(f"{where}: range rules need 'data' (CSV path) or inline 'points'")
            if "data" in r:
                r["data"] = str((base_dir / r["data"]).resolve())
        if t == "threshold":
            if r.get("op") not in THRESHOLD_OPS:
                raise ConfigError(f"{where}.op must be one of {THRESHOLD_OPS}")
            _req(r, "value", where)
            if "time" not in r and "time_range" not in r:
                raise ConfigError(f"{where}: threshold rules need 'time' or 'time_range'")
            if r.get("aggregate", "all") not in AGGREGATES:
                raise ConfigError(f"{where}.aggregate must be one of {AGGREGATES}")
        if t == "python":
            fn = str(_req(r, "function", where))
            if ":" not in fn:
                raise ConfigError(f"{where}.function must look like 'path/to/file.py:function_name'")
            file, func = fn.rsplit(":", 1)
            r["function"] = f"{(base_dir / file).resolve()}:{func}"
        for j, s in enumerate(r.get("schedule") or []):
            if "from_iteration" not in s:
                raise ConfigError(f"{where}.schedule[{j}] needs 'from_iteration'")

    s = data.get("sampling", {}) or {}
    c = data.get("calibration", {}) or {}
    cfg = Config(
        name=str(data.get("name", "calibration")),
        parameters=params,
        model=model,
        rules=rules,
        fixed_parameters=dict(data.get("fixed_parameters") or {}),
        n_samples=int(s.get("n_samples", 500)),
        replicates=int(s.get("replicates", 1)),
        replicate_pass_fraction=float(s.get("replicate_pass_fraction", 1.0)),
        seed=int(s.get("seed", 0)),
        method=str(c.get("method", "hdr")),
        coverage=float(c.get("coverage", 0.85)),
        terminate=float(c.get("terminate", 0.90)),
        max_iterations=int(c.get("max_iterations", 10)),
        min_pass_for_density=int(c.get("min_pass_for_density", 5)),
        min_width_fraction=float(c.get("min_width_fraction", 0.25)),
        correlation_warning=float(c.get("correlation_warning", 0.7)),
        clip_to_bounds=bool(c.get("clip_to_bounds", True)),
        output_dir=(base_dir / c.get("output_dir", f"calipro_runs/{data.get('name', 'calibration')}")).resolve(),
        base_dir=base_dir,
        raw=data,
    )
    if cfg.method not in METHODS:
        raise ConfigError(f"calibration.method must be one of {METHODS}")
    if not 0 < cfg.coverage < 1:
        raise ConfigError("calibration.coverage must be between 0 and 1 (e.g. 0.85)")
    if not 0 < cfg.terminate <= 1:
        raise ConfigError("calibration.terminate must be in (0, 1] (e.g. 0.90 = stop when >90% of runs pass)")
    if not 0 <= cfg.min_width_fraction < 1:
        raise ConfigError("calibration.min_width_fraction must be in [0, 1) (0 disables the shrink cap)")
    if cfg.n_samples < 2:
        raise ConfigError("sampling.n_samples must be >= 2")
    if cfg.replicates < 1 or not 0 < cfg.replicate_pass_fraction <= 1:
        raise ConfigError("sampling.replicates must be >= 1 and replicate_pass_fraction in (0, 1]")
    overlap = set(cfg.fixed_parameters) & set(cfg.param_names)
    if overlap:
        raise ConfigError(f"parameters both varied and fixed: {sorted(overlap)}")
    return cfg


def load(path: str | Path) -> Config:
    path = Path(path).resolve()
    return parse(load_raw(path), path.parent)
