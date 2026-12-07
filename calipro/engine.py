"""The CaliPro iteration loop (port of Calibration_Driver_pp.m, generalised).

    1. inputs: model, data, initial parameter ranges, pass set definition, termination criterion
    2. Latin hypercube sample the current ranges
    3. run the model
    4. classify each run pass / fail; stop if pass fraction > terminate
    5. refine each parameter's range with HDR or ADS on the pass (and fail) densities
    repeat 2-5

Everything is written to ``output_dir`` so runs are inspectable, reproducible
and resumable (``state.json`` is updated after every iteration).
"""
from __future__ import annotations

import datetime as _dt
import json
import shutil
import time
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
import yaml

from . import __version__
import dataclasses

from .config import Config, ConfigError
from .density import refine_range
from .passset import check_inputs, describe_rules, evaluate
from .runner import run_model
from .sampling import lhs

ADVICE_NO_PASS = (
    "No simulation satisfied the pass set definition, so there is no density to refine. "
    "Per the CaliPro paper, re-examine the pass set definition first: start more lenient "
    "(e.g. lower_factor 0.5 / upper_factor 2, or an order of magnitude 0.1 / 10) and tighten "
    "it in later iterations with a 'schedule'. Also check that initial parameter ranges are wide "
    "enough, that model output units match the data, and use `calipro report` to see which rule "
    "fails most often."
)


def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def _json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


def make_evals(cfg: Config, ranges: dict, iteration: int) -> pd.DataFrame:
    rng = np.random.default_rng([cfg.seed, iteration])
    samples = lhs(rng, ranges, cfg.scales, cfg.n_samples)
    rows = []
    seeds = rng.integers(0, 2**31 - 1, size=cfg.n_samples * cfg.replicates)
    for run_id in range(cfg.n_samples):
        for rep in range(cfg.replicates):
            eid = run_id * cfg.replicates + rep
            row = {"eval_id": eid, "run_id": run_id, "replicate": rep, "seed": int(seeds[eid])}
            row.update({k: float(v[run_id]) for k, v in samples.items()})
            row.update(cfg.fixed_parameters)
            rows.append(row)
    return pd.DataFrame(rows)


def evaluate_iteration(cfg: Config, evals: pd.DataFrame, results: dict, iteration: int):
    """Return (evaluations table, runs table, combined outputs table)."""
    rule_names = [r["name"] for r in cfg.rules]
    eval_rows, out_frames = [], []
    pnames = cfg.param_names + list(cfg.fixed_parameters)
    for row in evals.to_dict(orient="records"):
        res = results[row["eval_id"]]
        rec = {"eval_id": row["eval_id"], "run_id": row["run_id"], "replicate": row["replicate"], "error": res.error}
        if res.output is None:
            rec.update({n: False for n in rule_names})
            rec.update({f"{n}__reason": "model error" for n in rule_names})
            rec["passed"] = False
        else:
            checks = evaluate(res.output, cfg.rules, {k: row[k] for k in pnames}, iteration)
            rec.update({n: checks[n][0] for n in rule_names})
            rec.update({f"{n}__reason": checks[n][1] for n in rule_names})
            rec["passed"] = all(checks[n][0] for n in rule_names)
            o = res.output.copy()
            o.insert(0, "eval_id", row["eval_id"])
            out_frames.append(o)
        eval_rows.append(rec)
    ev = pd.DataFrame(eval_rows)
    frac = ev.groupby("run_id")["passed"].mean()
    runs = evals[evals["replicate"] == 0][["run_id"] + cfg.param_names].set_index("run_id").copy()
    runs["replicate_pass_fraction"] = frac
    runs["passed"] = frac + 1e-12 >= cfg.replicate_pass_fraction
    outputs = pd.concat(out_frames, ignore_index=True) if out_frames else pd.DataFrame()
    return ev, runs.reset_index(), outputs


def pass_correlations(cfg: Config, runs: pd.DataFrame, min_pass: int = 10) -> list[dict]:
    """Spearman correlations between parameters among passing runs (log10 space for log params).

    Strong correlations mean the data constrain a *combination* of parameters (a ridge);
    CaliPro's per-parameter boxes can then cut off acceptable parameter sets.
    """
    pv = runs[runs["passed"]]
    if len(pv) < min_pass or len(cfg.parameters) < 2:
        return []
    X = pd.DataFrame({p.name: np.log10(pv[p.name]) if p.scale == "log" else pv[p.name] for p in cfg.parameters})
    C = X.corr(method="spearman")
    names = list(C.columns)
    pairs = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            rho = C.iloc[i, j]
            if np.isfinite(rho):
                pairs.append({"a": names[i], "b": names[j], "rho": round(float(rho), 3)})
    return sorted(pairs, key=lambda d: -abs(d["rho"]))


def _update_identifiability(state: dict, k: int, pairs: list[dict], threshold: float) -> list[dict]:
    flagged = [p for p in pairs if abs(p["rho"]) >= threshold]
    warn = state.setdefault("identifiability_warnings", {})
    for p in flagged:
        key = f"{p['a']}~{p['b']}"
        if key not in warn or abs(p["rho"]) > abs(warn[key]["rho"]):
            warn[key] = {"a": p["a"], "b": p["b"], "rho": p["rho"], "iteration": k}
    return flagged


IDENTIFIABILITY_ADVICE = (
    "Strongly correlated parameters among passing runs mean the data constrain a combination of them "
    "(a ridge), not each one separately. CaliPro narrows each parameter independently, so the final box "
    "is a slice of that ridge and acceptable parameter sets (possibly including the true values) can lie "
    "outside it. Report the correlation to the user, run `calipro coverage <run_dir>` to measure how much "
    "of the acceptable region the box misses, and consider fixing one parameter of each pair from the "
    "literature or reparameterising (e.g. calibrate the product)."
)


def _load_state(out: Path) -> dict | None:
    p = out / "state.json"
    return json.loads(p.read_text()) if p.exists() else None


def run_calibration(
    cfg: Config,
    resume: bool = False,
    overwrite: bool = False,
    max_iterations: int | None = None,
    progress: Callable[[str], None] = print,
    make_report: bool = True,
) -> dict:
    problems = check_inputs(cfg.rules)
    if problems:
        raise ConfigError("pass set inputs are invalid (fix before running): " + "; ".join(problems))
    out = cfg.output_dir
    state = _load_state(out) if out.exists() else None
    if state and not resume:
        if not overwrite:
            raise FileExistsError(
                f"{out} already holds a calibration (status: {state['status']}). "
                "Use resume=True (--resume) to continue it or overwrite=True (--overwrite) to start over."
            )
        shutil.rmtree(out)
        state = None
    out.mkdir(parents=True, exist_ok=True)
    log_file = out / "calipro.log"

    def log(msg: str) -> None:
        line = f"[{_now()}] {msg}"
        with log_file.open("a") as fh:
            fh.write(line + "\n")
        progress(line)

    if state is None:
        (out / "config.yaml").write_text(yaml.safe_dump(cfg.raw, sort_keys=False))
        state = {
            "calipro_version": __version__, "name": cfg.name, "status": "running", "started": _now(),
            "config_path": str(out / "config.yaml"), "base_dir": str(cfg.base_dir),
            "next_iteration": 1, "ranges": {k: list(v) for k, v in cfg.initial_ranges.items()},
            "initial_ranges": {k: list(v) for k, v in cfg.initial_ranges.items()},
            "scales": cfg.scales, "terminate": cfg.terminate, "method": cfg.method, "history": [],
        }
    elif state["status"] != "running":
        if max_iterations is None or max_iterations <= len(state["history"]):
            log(f"calibration already finished with status '{state['status']}'; nothing to resume")
            return state
        state["status"] = "running"
    max_iter = max_iterations or cfg.max_iterations
    state["max_iterations"] = max_iter
    _json(out / "state.json", state)
    log(f"CaliPro {__version__}: '{cfg.name}', {len(cfg.parameters)} parameters, "
        f"{cfg.n_samples} samples x {cfg.replicates} replicate(s)/iteration, method={cfg.method}, "
        f"terminate>{cfg.terminate:.0%}, max_iterations={max_iter}")

    k = state["next_iteration"]
    while k <= max_iter:
        ranges = {n: tuple(v) for n, v in state["ranges"].items()}
        it_dir = out / f"iter_{k:03d}"
        if it_dir.exists():
            shutil.rmtree(it_dir)
        it_dir.mkdir()
        t0 = time.time()
        evals = make_evals(cfg, ranges, k)
        log(f"iteration {k}: running {len(evals)} simulations ({cfg.model.mode} mode)")
        results = run_model(cfg.model, evals, it_dir, k)
        ev, runs, outputs = evaluate_iteration(cfg, evals, results, k)
        ev.to_csv(it_dir / "evaluations.csv", index=False)
        runs.to_csv(it_dir / "runs.csv", index=False)
        if not outputs.empty:
            outputs.to_csv(it_dir / "outputs.csv.gz", index=False)

        n_err = int((ev["error"] != "").sum())
        n_pass = int(runs["passed"].sum())
        frac = n_pass / len(runs)
        rule_fail = {r["name"]: int((~ev[r["name"]].astype(bool)).sum()) for r in cfg.rules}
        entry = {
            "iteration": k, "ranges": {n: list(v) for n, v in ranges.items()},
            "n_runs": len(runs), "n_evaluations": len(ev), "n_passed": n_pass, "pass_fraction": frac,
            "n_model_errors": n_err, "rule_failures": rule_fail,
            "active_rules": describe_rules(cfg.rules, k), "seconds": round(time.time() - t0, 2),
        }
        pairs = pass_correlations(cfg, runs)
        entry["pass_correlations"] = pairs[:10]
        for p in _update_identifiability(state, k, pairs, cfg.correlation_warning):
            log(f"iteration {k}: WARNING {p['a']} and {p['b']} are strongly correlated among passing runs "
                f"(Spearman rho = {p['rho']}); the data may only constrain a combination of them")
        log(f"iteration {k}: {n_pass}/{len(runs)} runs passed ({frac:.1%}); model errors: {n_err}; "
            f"rule failures: {rule_fail}")
        if n_err:
            first = ev.loc[ev["error"] != "", "error"].iloc[0]
            log(f"iteration {k}: first model error: {first}")

        stop = None
        if n_err == len(ev):
            stop = ("model_error", f"every simulation failed to run. First error: {ev['error'].iloc[0]}. "
                    f"Check {it_dir}/model.log (batch) or {it_dir}/runs/*/model.log (per_run).")
        elif frac > cfg.terminate:
            stop = ("converged", f"{frac:.1%} of runs passed (> {cfg.terminate:.0%}): calibration complete "
                    "according to the termination criterion.")
        elif n_pass == 0:
            stop = ("no_passing_runs", ADVICE_NO_PASS)

        if stop is None:
            new_ranges, details = {}, {}
            pv, fv = runs[runs["passed"]], runs[~runs["passed"]]
            for p in cfg.parameters:
                rr = refine_range(pv[p.name].to_numpy(), fv[p.name].to_numpy(), ranges[p.name],
                                  method=cfg.method, coverage=cfg.coverage, log_scale=p.scale == "log",
                                  clip_to_bounds=cfg.clip_to_bounds, min_pass_for_density=cfg.min_pass_for_density,
                                  min_width_fraction=cfg.min_width_fraction)
                new_ranges[p.name] = [rr.low, rr.high]
                details[p.name] = rr.__dict__
                if rr.note:
                    log(f"iteration {k}: {p.name}: {rr.note}")
            _json(it_dir / "density.json", {"method": cfg.method, "coverage": cfg.coverage, "scales": cfg.scales, "parameters": details})
            entry["next_ranges"] = new_ranges
            state["ranges"] = new_ranges
            log(f"iteration {k}: new ranges " + ", ".join(f"{n}=[{a:.4g}, {b:.4g}]" for n, (a, b) in new_ranges.items()))
            if k == max_iter:
                stop = ("max_iterations", f"reached max_iterations={max_iter} before {cfg.terminate:.0%} of runs passed. "
                        "Inspect the report: consider more iterations, a different method (hdr vs ads), "
                        "revisiting the pass set definition, or the model structure itself.")

        _json(it_dir / "iteration.json", entry)
        state["history"].append(entry)
        state["next_iteration"] = k + 1
        if stop:
            state["status"], state["message"] = stop
            state["finished"] = _now()
            last = state["history"][-1]
            state["calibrated_ranges"] = last["ranges"] if stop[0] == "converged" else None
            state["last_sampled_ranges"] = last["ranges"]
            state["proposed_next_ranges"] = last.get("next_ranges")
            if state.get("identifiability_warnings"):
                state["identifiability_advice"] = IDENTIFIABILITY_ADVICE
            _json(out / "state.json", state)
            log(f"STOP ({stop[0]}): {stop[1]}")
            if state.get("identifiability_warnings"):
                log("NOTE: " + IDENTIFIABILITY_ADVICE)
            break
        _json(out / "state.json", state)
        k += 1

    if make_report:
        try:
            from .report import write_report
            path = write_report(out)
            log(f"report written to {path}")
        except Exception as exc:  # reporting must never lose a finished calibration
            log(f"report generation failed: {exc}")
    return state


def smoke_test(cfg: Config, n: int = 2, progress: Callable[[str], None] = print) -> dict:
    """Run ``n`` simulations at the centre of the initial ranges and check the outputs.

    Intended to be run before a full calibration (``calipro validate --smoke``).
    """
    out = cfg.output_dir.parent / f"_smoke_{cfg.name}"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    centre = {}
    for p in cfg.parameters:
        centre[p.name] = float(np.sqrt(p.min * p.max)) if p.scale == "log" else 0.5 * (p.min + p.max)
    rows = []
    for i in range(n):
        row = {"eval_id": i, "run_id": i, "replicate": 0, "seed": 1000 + i, **centre, **cfg.fixed_parameters}
        rows.append(row)
    evals = pd.DataFrame(rows)
    t0 = time.time()
    results = run_model(cfg.model.__class__(**{**cfg.model.__dict__, "on_error": "fail"}), evals, out, 1)
    secs = (time.time() - t0) / n
    report = {"smoke_dir": str(out), "parameters_used": centre, "seconds_per_simulation": round(secs, 3), "simulations": []}
    needed = sorted({r["output"] for r in cfg.rules if "output" in r})
    for i, res in results.items():
        item = {"eval_id": i, "error": res.error}
        if res.output is not None:
            cols = [c for c in res.output.columns if c != "time"]
            item.update({
                "outputs_found": cols,
                "missing_outputs_needed_by_rules": [o for o in needed if o not in cols],
                "time_range": [float(res.output["time"].min()), float(res.output["time"].max())],
                "n_timepoints": int(len(res.output)),
                "rule_results": {k: {"passed": v[0], "reason": v[1]} for k, v in evaluate(res.output, cfg.rules, centre, 1).items()},
            })
        report["simulations"].append(item)
    ok = all(not s["error"] and not s.get("missing_outputs_needed_by_rules") for s in report["simulations"])
    report["ok"] = ok
    est = secs * cfg.n_samples * cfg.replicates
    report["estimated_seconds_per_iteration"] = round(est if cfg.model.mode == "batch" else est / max(1, cfg.model.n_jobs), 1)
    _json(out / "smoke.json", report)
    progress(json.dumps(report, indent=2))
    return report


def coverage_check(run_dir: str | Path, n: int = 2000, seed: int | None = None,
                   progress: Callable[[str], None] = print) -> dict:
    """Does the calibrated box contain the acceptable parameter space?

    Samples ``n`` parameter sets by LHS over the INITIAL ranges, runs the model, applies the
    pass set definition of the final iteration, and reports how many passing sets fall
    inside the calibrated (or last sampled) box, and how far passing sets extend beyond it.
    """
    from .config import load_raw, parse
    run_dir = Path(run_dir)
    state = json.loads((run_dir / "state.json").read_text())
    cfg = parse(load_raw(run_dir / "config.yaml"), Path(state["base_dir"]))
    k = state["history"][-1]["iteration"]
    box = state.get("calibrated_ranges") or state["history"][-1]["ranges"]
    cov_dir = run_dir / "coverage"
    if cov_dir.exists():
        shutil.rmtree(cov_dir)
    cov_dir.mkdir()
    ccfg = dataclasses.replace(cfg, n_samples=n, seed=cfg.seed if seed is None else seed)
    ranges = {p: tuple(v) for p, v in state["initial_ranges"].items()}
    evals = make_evals(ccfg, ranges, 10_000 + k)
    progress(f"coverage check: running {len(evals)} simulations over the initial ranges")
    results = run_model(cfg.model, evals, cov_dir, k)
    ev, runs, _ = evaluate_iteration(ccfg, evals, results, k)
    runs.to_csv(cov_dir / "runs.csv", index=False)
    pv = runs[runs["passed"]]
    inside = np.ones(len(pv), dtype=bool)
    per_param = {}
    for p in cfg.parameters:
        lo, hi = box[p.name]
        vals = pv[p.name].to_numpy()
        inside &= (vals >= lo) & (vals <= hi)
        per_param[p.name] = {
            "box": [lo, hi],
            "passing_min": float(vals.min()) if len(vals) else None,
            "passing_max": float(vals.max()) if len(vals) else None,
            "fraction_of_passing_outside_box": float(np.mean((vals < lo) | (vals > hi))) if len(vals) else None,
        }
    frac_inside = float(inside.mean()) if len(pv) else None
    res = {
        "n_simulated": int(len(runs)), "n_passing": int(len(pv)), "pass_fraction_over_initial_ranges": float(len(pv) / len(runs)),
        "fraction_of_passing_sets_inside_box": frac_inside, "per_parameter": per_param,
        "pass_correlations": pass_correlations(cfg, runs, min_pass=5)[:10], "rules_iteration": k,
        "box_source": "calibrated" if state.get("calibrated_ranges") else "last sampled",
    }
    if len(pv) == 0:
        res["interpretation"] = ("No passing sets were found over the initial ranges at this sample size; "
                                 "the acceptable region is small. Increase n to estimate coverage.")
    elif frac_inside < 0.5:
        res["interpretation"] = (f"Only {frac_inside:.0%} of parameter sets that satisfy the final pass set lie inside "
                                 "the calibrated box: the box is a slice of a larger acceptable region (often a ridge "
                                 "of correlated parameters). Report the per-parameter extents, not just the box.")
    else:
        res["interpretation"] = f"{frac_inside:.0%} of passing parameter sets lie inside the calibrated box."
    _json(cov_dir / "coverage.json", res)
    progress(res["interpretation"])
    return res


STABILITY_ADVICE = (
    "Repeated calibrations with different random seeds gave boxes that do not agree, so the reported box "
    "depends on the seed rather than only on the data. Do not report a single repeat's box as 'the' calibrated "
    "range. Options: report the union (envelope) of the repeats; increase n_samples; lower 'terminate' or "
    "raise 'coverage' so ranges shrink less aggressively; raise 'min_width_fraction'; and run the coverage check "
    "to see the full acceptable region. Instability usually goes with correlated parameters (a ridge)."
)


def _box_overlap(a, b, log: bool) -> float:
    """Jaccard overlap (intersection / union length) of two intervals, in log10 space for log parameters."""
    f = np.log10 if log else (lambda x: x)
    a0, a1, b0, b1 = (float(f(v)) for v in (a[0], a[1], b[0], b[1]))
    inter = max(0.0, min(a1, b1) - max(a0, b0))
    union = max(a1, b1) - min(a0, b0)
    return 1.0 if union <= 0 else inter / union


def stability_check(run_dir: str | Path, repeats: int = 3, min_overlap: float = 0.5, fresh: bool = False,
                    progress: Callable[[str], None] = print) -> dict:
    """Is the calibrated box reproducible across random seeds?

    Re-runs the whole calibration ``repeats`` times with different seeds (same config, into
    ``run_dir/stability/repeat_N``; finished repeats are reused unless ``fresh``), then compares
    the final boxes of the original run and every repeat parameter by parameter: the smallest
    pairwise overlap (intersection/union, in log10 space for log parameters), whether all boxes
    share a common intersection, and their envelope (union).
    """
    from .config import load_raw, parse
    if repeats < 1:
        raise ValueError("repeats must be >= 1")
    run_dir = Path(run_dir)
    state0 = json.loads((run_dir / "state.json").read_text())
    if state0["status"] == "running":
        raise ValueError("the original calibration is still running; wait for it to finish")
    cfg = parse(load_raw(run_dir / "config.yaml"), Path(state0["base_dir"]))
    st_dir = run_dir / "stability"
    if fresh and st_dir.exists():
        shutil.rmtree(st_dir)
    st_dir.mkdir(exist_ok=True)

    def box_of(state):
        return state.get("calibrated_ranges") or state["history"][-1]["ranges"]

    runs = [{"repeat": 0, "seed": cfg.seed, "run_dir": str(run_dir), "status": state0["status"],
             "iterations": len(state0["history"]), "box": box_of(state0)}]
    for i in range(1, repeats + 1):
        seed = cfg.seed + 1000 * i
        rcfg = dataclasses.replace(cfg, seed=seed, output_dir=st_dir / f"repeat_{i}")
        progress(f"stability check: repeat {i}/{repeats} (seed {seed})")
        st = run_calibration(rcfg, resume=True, progress=lambda s, i=i: progress(f"  [repeat {i}] {s}"),
                             make_report=False)
        runs.append({"repeat": i, "seed": seed, "run_dir": str(rcfg.output_dir), "status": st["status"],
                     "iterations": len(st["history"]), "box": box_of(st)})

    per_param, unstable = {}, []
    for p in cfg.parameters:
        log = p.scale == "log"
        boxes = [r["box"][p.name] for r in runs]
        ov = [_box_overlap(boxes[i], boxes[j], log) for i in range(len(boxes)) for j in range(i + 1, len(boxes))]
        common = [max(b[0] for b in boxes), min(b[1] for b in boxes)]
        entry = {
            "boxes": boxes, "min_pairwise_overlap": round(min(ov), 3), "mean_pairwise_overlap": round(float(np.mean(ov)), 3),
            "common_intersection": common if common[0] <= common[1] else None,
            "envelope": [min(b[0] for b in boxes), max(b[1] for b in boxes)],
        }
        entry["stable"] = entry["min_pairwise_overlap"] >= min_overlap
        if not entry["stable"]:
            unstable.append(p.name)
        per_param[p.name] = entry

    not_conv = [r["repeat"] for r in runs if r["status"] != "converged"]
    res = {"repeats": runs, "min_overlap_threshold": min_overlap, "per_parameter": per_param,
           "unstable_parameters": unstable, "non_converged_repeats": not_conv, "stable": not unstable and not not_conv}
    if res["stable"]:
        res["interpretation"] = (f"All {len(runs)} calibrations (original + {repeats} repeats) converged and every "
                                 f"parameter's boxes overlap by at least {min_overlap:.0%}: the calibrated box is reproducible.")
    else:
        parts = []
        if unstable:
            parts.append("boxes disagree across seeds for " + ", ".join(unstable)
                         + " (min overlap " + ", ".join(f"{n}={per_param[n]['min_pairwise_overlap']:.0%}" for n in unstable) + ")")
        if not_conv:
            parts.append("repeat(s) " + ", ".join(map(str, not_conv)) + " did not converge")
        res["interpretation"] = "NOT reproducible: " + "; ".join(parts) + ". " + STABILITY_ADVICE
    _json(st_dir / "stability.json", res)
    progress(res["interpretation"])
    return res
