"""Language-agnostic model adapter: CaliPro talks to any model through a shell command.

Two modes (see docs/model-adapters.md):

batch    One command call per iteration. CaliPro writes ``{params_file}`` (CSV,
         one row per simulation) and the model writes ``{outputs_file}`` (CSV).
         Best for fast models (ODEs) and for scripts that parallelise internally
         or submit to a cluster and wait.

per_run  One command call per simulation, run ``n_jobs`` at a time. CaliPro writes
         ``{params_json}`` and the model writes ``{output_file}``. Best for
         agent-based / stochastic simulators that take one parameter set at a time.

Output files may be *wide* (``time,<output1>,<output2>,...``) or *long*
(``time,output,value``). In batch mode each row also carries ``eval_id``.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .config import ModelSpec

PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _fmt(v) -> str:
    if isinstance(v, float):
        return format(v, ".17g")
    return str(v)


def model_python() -> str:
    """Interpreter substituted for {python}: $CALIPRO_PYTHON if set, else the one running CaliPro.

    Set CALIPRO_PYTHON when CaliPro runs in an isolated environment (e.g. uvx) but the model
    needs packages from another Python environment."""
    return os.environ.get("CALIPRO_PYTHON") or sys.executable


def build_command(template: str, values: dict, shell: bool):
    """Substitute ``{name}`` placeholders. Unknown placeholders are left untouched."""
    if shell:
        return PLACEHOLDER.sub(lambda m: shlex.quote(_fmt(values[m.group(1)])) if m.group(1) in values else m.group(0), template)
    tokens = shlex.split(template)
    return [PLACEHOLDER.sub(lambda m: _fmt(values[m.group(1)]) if m.group(1) in values else m.group(0), t) for t in tokens]


def _run(cmd, spec: ModelSpec, env_extra: dict, log_path: Path) -> tuple[int, str]:
    env = {**os.environ, **spec.env, **{k: _fmt(v) for k, v in env_extra.items()}}
    try:
        proc = subprocess.run(
            cmd, shell=spec.shell, cwd=spec.workdir, env=env,
            capture_output=True, text=True, timeout=spec.timeout,
        )
        log_path.write_text(f"$ {cmd if isinstance(cmd, str) else shlex.join(cmd)}\n--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}")
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-5:]
        return proc.returncode, "\n".join(tail)
    except subprocess.TimeoutExpired:
        log_path.write_text(f"$ {cmd}\nTIMEOUT after {spec.timeout} s")
        return -1, f"timeout after {spec.timeout} s"
    except FileNotFoundError as exc:
        log_path.write_text(f"$ {cmd}\n{exc}")
        return -2, f"command not found: {exc}"


def to_wide(df: pd.DataFrame, id_cols: list[str]) -> pd.DataFrame:
    """Accept wide or long output tables and return wide (id_cols + time + outputs)."""
    df = df.rename(columns={c: c.strip() for c in df.columns})
    if "time" not in df.columns:
        raise ValueError(f"model output needs a 'time' column; got {list(df.columns)}")
    if {"output", "value"} <= set(df.columns):
        df = df.pivot_table(index=id_cols + ["time"], columns="output", values="value", aggfunc="first").reset_index()
        df.columns.name = None
    return df


@dataclass
class EvalResult:
    eval_id: int
    output: pd.DataFrame | None
    error: str = ""


def run_batch(spec: ModelSpec, evals: pd.DataFrame, iter_dir: Path, iteration: int) -> dict[int, EvalResult]:
    params_file = iter_dir / "params.csv"
    outputs_file = iter_dir / "model_outputs.csv"
    evals.to_csv(params_file, index=False)
    if outputs_file.exists():
        outputs_file.unlink()
    values = {"python": model_python(), "params_file": str(params_file), "outputs_file": str(outputs_file),
              "iteration": iteration, "iter_dir": str(iter_dir), "n_evals": len(evals)}
    cmd = build_command(spec.command, values, spec.shell)
    env = {f"CALIPRO_{k.upper()}": v for k, v in values.items() if k != "python"}
    code, msg = _run(cmd, spec, env, iter_dir / "model.log")
    ids = evals["eval_id"].tolist()
    if code != 0 or not outputs_file.exists():
        err = f"model command failed (exit {code}): {msg}" if code != 0 else f"model did not write {outputs_file}"
        return {i: EvalResult(i, None, err) for i in ids}
    out = to_wide(pd.read_csv(outputs_file, sep=None, engine="python"), ["eval_id"])
    if "eval_id" not in out.columns:
        err = "batch outputs file needs an 'eval_id' column"
        return {i: EvalResult(i, None, err) for i in ids}
    groups = {int(k): g.drop(columns=["eval_id"]).reset_index(drop=True) for k, g in out.groupby("eval_id")}
    return {i: EvalResult(i, groups.get(i), "" if i in groups else "no rows for this eval_id in outputs file") for i in ids}


def run_per_run(spec: ModelSpec, evals: pd.DataFrame, iter_dir: Path, iteration: int) -> dict[int, EvalResult]:
    runs_dir = iter_dir / "runs"
    runs_dir.mkdir(exist_ok=True)

    def one(row: dict) -> EvalResult:
        eid = int(row["eval_id"])
        edir = runs_dir / f"eval_{eid:06d}"
        edir.mkdir(exist_ok=True)
        pj, of = edir / "params.json", edir / "output.csv"
        pj.write_text(json.dumps(row, indent=2, default=float))
        if of.exists():
            of.unlink()
        values = {**row, "python": model_python(), "params_json": str(pj), "output_file": str(of), "eval_dir": str(edir), "iteration": iteration}
        cmd = build_command(spec.command, values, spec.shell)
        env = {"CALIPRO_PARAMS_JSON": str(pj), "CALIPRO_OUTPUT_FILE": str(of), "CALIPRO_EVAL_DIR": str(edir),
               "CALIPRO_SEED": row["seed"], "CALIPRO_ITERATION": iteration}
        code, msg = _run(cmd, spec, env, edir / "model.log")
        if code != 0:
            return EvalResult(eid, None, f"exit {code}: {msg}")
        if not of.exists():
            return EvalResult(eid, None, f"model did not write {of}")
        try:
            return EvalResult(eid, to_wide(pd.read_csv(of, sep=None, engine="python"), []))
        except Exception as exc:
            return EvalResult(eid, None, f"could not read output: {exc}")

    rows = evals.to_dict(orient="records")
    results: dict[int, EvalResult] = {}
    with ThreadPoolExecutor(max_workers=max(1, spec.n_jobs)) as pool:
        for res in pool.map(one, rows):
            results[res.eval_id] = res
            if res.error and spec.on_error == "abort":
                raise RuntimeError(f"model run eval_id={res.eval_id} failed: {res.error}")
    return results


def run_model(spec: ModelSpec, evals: pd.DataFrame, iter_dir: Path, iteration: int) -> dict[int, EvalResult]:
    fn = run_batch if spec.mode == "batch" else run_per_run
    results = fn(spec, evals, iter_dir, iteration)
    if spec.on_error == "abort":
        bad = [r for r in results.values() if r.error]
        if bad:
            raise RuntimeError(f"{len(bad)} model run(s) failed; first error: {bad[0].error}")
    return results
