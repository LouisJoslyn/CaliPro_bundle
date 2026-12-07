"""High-level functions shared by the CLI and the MCP server.

Every function returns JSON-serialisable data so that any LLM agent can read it.
"""
from __future__ import annotations

import json
import shutil
from importlib import resources
from pathlib import Path

import numpy as np
import pandas as pd

from .citation import BIBTEX, CITATION_TEXT
from .config import ConfigError, load
from .engine import coverage_check, run_calibration, smoke_test, stability_check
from .sampling import lhs


def template_text() -> str:
    return resources.files("calipro").joinpath("templates/calipro.yaml").read_text()


def init_project(directory: str | Path, force: bool = False) -> dict:
    """Write a commented calipro.yaml template (plus a data/ folder) into ``directory``."""
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    target = d / "calipro.yaml"
    if target.exists() and not force:
        raise FileExistsError(f"{target} already exists (use force to overwrite)")
    target.write_text(template_text())
    (d / "data").mkdir(exist_ok=True)
    return {"config": str(target), "next_step": "Edit calipro.yaml, then run `calipro validate calipro.yaml --smoke`."}


def validate(config_path: str | Path, smoke: bool = False, quiet: bool = True) -> dict:
    """Parse the config, check data files, and optionally run a 2-simulation smoke test."""
    try:
        cfg = load(config_path)
    except (ConfigError, FileNotFoundError) as exc:
        return {"ok": False, "error": str(exc)}
    from .passset import check_inputs
    problems = check_inputs(cfg.rules)
    if not cfg.model.workdir.exists():
        problems.append(f"model.workdir {cfg.model.workdir} does not exist")
    out = {
        "ok": not problems, "problems": problems, "name": cfg.name,
        "parameters": [p.__dict__ for p in cfg.parameters], "fixed_parameters": cfg.fixed_parameters,
        "rules": [r["name"] for r in cfg.rules], "method": cfg.method, "coverage": cfg.coverage,
        "terminate": cfg.terminate, "n_samples": cfg.n_samples, "replicates": cfg.replicates,
        "model_mode": cfg.model.mode, "output_dir": str(cfg.output_dir),
    }
    if smoke and not problems:
        rep = smoke_test(cfg, progress=(lambda s: None) if quiet else print)
        out["smoke_test"] = rep
        out["ok"] = rep["ok"]
    return out


def run(config_path: str | Path, resume: bool = False, overwrite: bool = False,
        max_iterations: int | None = None, quiet: bool = False) -> dict:
    cfg = load(config_path)
    state = run_calibration(cfg, resume=resume, overwrite=overwrite, max_iterations=max_iterations,
                            progress=(lambda s: None) if quiet else print)
    return summarize(cfg.output_dir, state)


def _state(run_dir: str | Path) -> dict:
    p = Path(run_dir) / "state.json"
    if not p.exists():
        raise FileNotFoundError(f"no CaliPro run found at {run_dir} (missing state.json)")
    return json.loads(p.read_text())


def summarize(run_dir: str | Path, state: dict | None = None) -> dict:
    state = state or _state(run_dir)
    hist = state["history"]
    return {
        "run_dir": str(run_dir), "name": state["name"], "status": state["status"],
        "message": state.get("message"), "iterations_completed": len(hist),
        "pass_fraction_by_iteration": [round(e["pass_fraction"], 4) for e in hist],
        "rule_failures_last_iteration": hist[-1]["rule_failures"] if hist else None,
        "model_errors_last_iteration": hist[-1]["n_model_errors"] if hist else None,
        "current_or_last_ranges": hist[-1]["ranges"] if hist else state["ranges"],
        "calibrated_ranges": state.get("calibrated_ranges"),
        "proposed_next_ranges": state.get("proposed_next_ranges") or (hist[-1].get("next_ranges") if hist else None),
        "identifiability_warnings": list((state.get("identifiability_warnings") or {}).values()),
        "identifiability_advice": state.get("identifiability_advice"),
        "coverage_check": _coverage(run_dir),
        "stability_check": _stability(run_dir),
        "report": str(Path(run_dir) / "report" / "report.md") if (Path(run_dir) / "report" / "report.md").exists() else None,
        "log_tail": (Path(run_dir) / "calipro.log").read_text().splitlines()[-8:] if (Path(run_dir) / "calipro.log").exists() else [],
        "citation": CITATION_TEXT,
    }


def _coverage(run_dir) -> dict | None:
    p = Path(run_dir) / "coverage" / "coverage.json"
    if not p.exists():
        return None
    c = json.loads(p.read_text())
    return {k: c[k] for k in ("n_simulated", "n_passing", "fraction_of_passing_sets_inside_box", "interpretation")}


def _stability(run_dir) -> dict | None:
    p = Path(run_dir) / "stability" / "stability.json"
    if not p.exists():
        return None
    c = json.loads(p.read_text())
    return {"stable": c["stable"], "unstable_parameters": c["unstable_parameters"],
            "non_converged_repeats": c["non_converged_repeats"], "interpretation": c["interpretation"],
            "envelope": {n: v["envelope"] for n, v in c["per_parameter"].items()}}


def stability(run_dir: str | Path, repeats: int = 3, min_overlap: float = 0.5, fresh: bool = False,
              quiet: bool = True) -> dict:
    """Run the repeat-stability check (see engine.stability_check) and refresh the report."""
    res = stability_check(run_dir, repeats=repeats, min_overlap=min_overlap, fresh=fresh,
                          progress=(lambda s: None) if quiet else print)
    try:
        from .report import write_report
        write_report(run_dir)
    except Exception:
        pass
    return res


def coverage(run_dir: str | Path, n: int = 2000, seed: int | None = None, quiet: bool = True) -> dict:
    """Run the coverage check (see engine.coverage_check) and refresh the report."""
    res = coverage_check(run_dir, n=n, seed=seed, progress=(lambda s: None) if quiet else print)
    try:
        from .report import write_report
        write_report(run_dir)
    except Exception:
        pass
    return res


def report(run_dir: str | Path) -> dict:
    from .report import write_report
    path = write_report(run_dir)
    return {"report": str(path), "figures": sorted(str(p) for p in path.parent.glob("*.png"))}


def sample(run_dir: str | Path, n: int = 1000, out: str | Path | None = None, seed: int = 0,
           which: str = "auto") -> dict:
    """LHS-sample ``n`` parameter sets from a run's calibrated (or latest) ranges into a CSV."""
    state = _state(run_dir)
    if which == "calibrated" or (which == "auto" and state.get("calibrated_ranges")):
        ranges, used = state.get("calibrated_ranges"), "calibrated"
        if not ranges:
            raise ValueError("this run has not converged; there are no calibrated ranges (use which='latest')")
    else:
        ranges, used = state["history"][-1]["ranges"], "last sampled (not converged)"
    rng = np.random.default_rng(seed)
    samples = lhs(rng, {k: tuple(v) for k, v in ranges.items()}, state["scales"], n)
    df = pd.DataFrame(samples)
    out = Path(out) if out else Path(run_dir) / f"calibrated_samples_{n}.csv"
    df.to_csv(out, index=False)
    return {"file": str(out), "n": n, "ranges_used": used, "ranges": ranges}


def passing_parameter_sets(run_dir: str | Path, iteration: int | None = None) -> dict:
    """Write the parameter sets that passed in an iteration (default: last) to CSV."""
    state = _state(run_dir)
    k = iteration or state["history"][-1]["iteration"]
    runs = pd.read_csv(Path(run_dir) / f"iter_{k:03d}" / "runs.csv")
    p = runs[runs["passed"]]
    out = Path(run_dir) / f"passing_params_iter_{k:03d}.csv"
    p.to_csv(out, index=False)
    return {"file": str(out), "iteration": k, "n_passed": int(len(p)), "n_runs": int(len(runs))}


def clean_smoke(config_path: str | Path) -> None:
    cfg = load(config_path)
    shutil.rmtree(cfg.output_dir.parent / f"_smoke_{cfg.name}", ignore_errors=True)


def citation() -> dict:
    return {"text": CITATION_TEXT, "bibtex": BIBTEX}
