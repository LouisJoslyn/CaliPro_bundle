"""Plots and a Markdown report for a CaliPro run directory.

Figures (PNG, in <run>/report/):
  pass_fraction.png         pass fraction per iteration vs the termination criterion
  ranges.png                each parameter's sampled range per iteration
  pusheen_iter_XXX.png      pass vs fail parameter densities ("Pusheen plots"), with
                            the sampled range and the refined range for the next iteration
  trajectories_iter_XXX.png simulated outputs (pass vs fail) against the data envelope
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .citation import CITATION_TEXT  # noqa: E402
from .config import load_raw, parse  # noqa: E402
from .passset import data_envelope, rule_at_iteration, window  # noqa: E402

PASS = "#257de0"   # categorical slot 1 (blue)
FAIL = "#f47230"   # categorical slot 2 (orange)
INK = "#191919"
INK2 = "#666666"
GRID = "#e6e6e6"


def _style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.grid(True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def _grid_shape(n):
    cols = min(4, n)
    return int(np.ceil(n / cols)), cols


def plot_pass_fraction(state, path):
    h = state["history"]
    it = [e["iteration"] for e in h]
    frac = [100 * e["pass_fraction"] for e in h]
    fig, ax = plt.subplots(figsize=(6, 3.2))
    ax.bar(it, frac, color=PASS, width=0.6)
    term = state.get("terminate")
    if term is not None:
        ax.axhline(100 * term, color=INK, linestyle="--", linewidth=1)
        ax.text(it[-1] + 0.35, 100 * term, f"terminate {term:.0%}", va="bottom", ha="right", fontsize=8, color=INK)
    for x, y in zip(it, frac):
        ax.text(x, y + 1.5, f"{y:.0f}%", ha="center", fontsize=8, color=INK)
    ax.set_xticks(it)
    ax.set_ylim(0, 105)
    ax.set_xlabel("iteration", fontsize=9, color=INK)
    ax.set_ylabel("runs passing (%)", fontsize=9, color=INK)
    ax.set_title("Pass fraction per iteration", fontsize=10, color=INK, loc="left")
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_ranges(state, path):
    names = list(state["initial_ranges"])
    rows, cols = _grid_shape(len(names))
    fig, axes = plt.subplots(rows, cols, figsize=(3.2 * cols, 2.4 * rows), squeeze=False)
    entries = [(e["iteration"], e["ranges"]) for e in state["history"]]
    if state["history"] and state["history"][-1].get("next_ranges"):
        entries.append((state["history"][-1]["iteration"] + 1, state["history"][-1]["next_ranges"]))
    for ax, n in zip(axes.flat, names):
        log = state["scales"].get(n) == "log"
        for i, r in entries:
            lo, hi = r[n]
            proposed = i > state["history"][-1]["iteration"]
            ax.plot([i, i], [lo, hi], color=PASS, linewidth=6, solid_capstyle="butt", alpha=0.35 if proposed else 1)
        lo0, hi0 = state["initial_ranges"][n]
        ax.set_ylim(lo0, hi0) if not log else ax.set_ylim(lo0 * 0.9, hi0 * 1.1)
        if log:
            ax.set_yscale("log")
        ax.set_xticks([i for i, _ in entries])
        ax.set_title(n, fontsize=9, color=INK, loc="left")
        _style(ax)
    for ax in list(axes.flat)[len(names):]:
        ax.axis("off")
    fig.suptitle("Sampled parameter range per iteration (faded = proposed next range)", fontsize=10, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_pusheen(it_dir: Path, entry: dict, path: Path, scales: dict):
    dj = json.loads((it_dir / "density.json").read_text())
    runs = pd.read_csv(it_dir / "runs.csv")
    names = list(dj["parameters"])
    rows, cols = _grid_shape(len(names))
    fig, axes = plt.subplots(rows, cols, figsize=(3.2 * cols, 2.5 * rows), squeeze=False)
    for ax, n in zip(axes.flat, names):
        d = dj["parameters"][n]
        log = scales.get(n) == "log"
        tf = (lambda v: 10 ** np.asarray(v)) if log else np.asarray
        if d["grid_pass"]:
            ax.fill_between(tf(d["grid_pass"]), d["density_pass"], color=PASS, alpha=0.35, linewidth=0)
            ax.plot(tf(d["grid_pass"]), d["density_pass"], color=PASS, linewidth=2, label="pass")
        else:  # too few passes for a density: show the pass values as a rug
            pv = runs.loc[runs["passed"], n]
            ax.plot(pv, np.zeros_like(pv), "|", color=PASS, markersize=12, label="pass")
        if d["grid_fail"]:
            ax.plot(tf(d["grid_fail"]), d["density_fail"], color=FAIL, linewidth=2, label="fail")
        lo, hi = entry["ranges"][n]
        nlo, nhi = d["low"], d["high"]
        ax.axvspan(nlo, nhi, color=PASS, alpha=0.08, linewidth=0)
        for v in (nlo, nhi):
            ax.axvline(v, color=INK, linestyle="--", linewidth=1)
        ax.set_xlim(lo, hi)
        if log:
            ax.set_xscale("log")
        ax.set_ylim(bottom=0)
        ax.set_title(n, fontsize=9, color=INK, loc="left")
        ax.set_yticks([])
        _style(ax)
    for ax in list(axes.flat)[len(names):]:
        ax.axis("off")
    axes.flat[0].legend(fontsize=8, frameon=False)
    fig.suptitle(f"Iteration {entry['iteration']}: parameter densities of pass vs fail runs "
                 f"({dj['method']}; dashed = next range)", fontsize=10, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_trajectories(it_dir: Path, entry: dict, rules: list, path: Path, max_lines: int = 150) -> bool:
    f = it_dir / "outputs.csv.gz"
    if not f.exists():
        return False
    out = pd.read_csv(f)
    ev = pd.read_csv(it_dir / "evaluations.csv")
    passed = set(ev.loc[ev["passed"], "eval_id"])
    outputs = []
    for r in rules:
        if r.get("output") and r["output"] in out.columns and r["output"] not in [o for o, _ in outputs]:
            outputs.append((r["output"], r))
    if not outputs:
        return False
    rng = np.random.default_rng(0)
    fig, axes = plt.subplots(1, len(outputs), figsize=(4.6 * len(outputs), 3.4), squeeze=False)
    ids = out["eval_id"].unique()
    pids = [i for i in ids if i in passed]
    fids = [i for i in ids if i not in passed]
    pick = lambda arr: rng.choice(arr, size=min(len(arr), max_lines), replace=False) if len(arr) else []
    show_f, show_p = set(pick(fids)), set(pick(pids))
    for ax, (o, rule) in zip(axes.flat, outputs):
        for eid, g in out.groupby("eval_id"):
            if eid in show_f:
                ax.plot(g["time"], g[o], color=FAIL, alpha=0.25, linewidth=0.8)
        for eid, g in out.groupby("eval_id"):
            if eid in show_p:
                ax.plot(g["time"], g[o], color=PASS, alpha=0.5, linewidth=1)
        if rule["type"] == "range":
            r = rule_at_iteration(rule, entry["iteration"])
            env = data_envelope(r)
            both = env["min"].notna() & env["max"].notna()
            ax.vlines(env["time"][both], env["min"][both], env["max"][both], color=INK, linewidth=2, label="data min–max")
            upper_only = env["min"].isna() & env["max"].notna()
            if upper_only.any():  # censored (e.g. below detection): only an upper bound
                ax.plot(env["time"][upper_only], env["max"][upper_only], "v", color=INK, markersize=6, label="data upper bound only")
            lo, hi = window(env, r)
            ax.plot(env["time"], np.where(np.isfinite(lo), lo, np.nan), color=INK, linestyle=":", linewidth=1, label="pass window")
            ax.plot(env["time"], np.where(np.isfinite(hi), hi, np.nan), color=INK, linestyle=":", linewidth=1)
        elif rule["type"] == "threshold":
            ax.axhline(rule_at_iteration(rule, entry["iteration"])["value"], color=INK, linestyle=":", linewidth=1, label="threshold")
        ax.plot([], [], color=PASS, label=f"pass ({len(pids)})")
        ax.plot([], [], color=FAIL, label=f"fail ({len(fids)})")
        ax.set_title(o, fontsize=9, color=INK, loc="left")
        ax.set_xlabel("time", fontsize=8, color=INK)
        _style(ax)
        ax.legend(fontsize=7, frameon=False)
    fig.suptitle(f"Iteration {entry['iteration']}: simulations vs data (up to {max_lines} of each shown)",
                 fontsize=10, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return True


def _fmt_range(r):
    return f"[{r[0]:.4g}, {r[1]:.4g}]"


def _narrowing(initial, final, scale):
    if scale == "log":
        d0, d1 = np.log10(initial[1] / initial[0]), np.log10(final[1] / final[0])
        return f"{d0:.2f} → {d1:.2f} decades"
    return f"{(final[1] - final[0]) / (initial[1] - initial[0]):.3f} of initial width"


def write_report(run_dir: str | Path) -> Path:
    run_dir = Path(run_dir)
    state = json.loads((run_dir / "state.json").read_text())
    cfg = parse(load_raw(run_dir / "config.yaml"), Path(state["base_dir"]))
    state.setdefault("terminate", cfg.terminate)
    rep = run_dir / "report"
    rep.mkdir(exist_ok=True)

    plot_pass_fraction(state, rep / "pass_fraction.png")
    plot_ranges(state, rep / "ranges.png")
    figs = {}
    for e in state["history"]:
        it_dir = run_dir / f"iter_{e['iteration']:03d}"
        if (it_dir / "density.json").exists():
            plot_pusheen(it_dir, e, rep / f"pusheen_iter_{e['iteration']:03d}.png", state["scales"])
            figs.setdefault(e["iteration"], []).append(f"pusheen_iter_{e['iteration']:03d}.png")
    hist = state["history"]
    for e in {hist[0]["iteration"]: hist[0], hist[-1]["iteration"]: hist[-1]}.values() if hist else []:
        it_dir = run_dir / f"iter_{e['iteration']:03d}"
        name = f"trajectories_iter_{e['iteration']:03d}.png"
        if plot_trajectories(it_dir, e, cfg.rules, rep / name):
            figs.setdefault(e["iteration"], []).insert(0, name)

    L = [f"# CaliPro report: {state['name']}", ""]
    L += [f"**Status:** `{state['status']}`  ", f"**Message:** {state.get('message', '(running)')}", ""]
    L += [f"Method: `{cfg.method}` (coverage {cfg.coverage}) · samples/iteration: {cfg.n_samples} × "
          f"{cfg.replicates} replicate(s) · terminate when > {cfg.terminate:.0%} of runs pass · seed {cfg.seed}", ""]
    L += ["## Pass fraction", "", "![pass fraction](pass_fraction.png)", ""]
    L += ["| iteration | runs | passed | pass % | model errors | failures by rule |", "|---|---|---|---|---|---|"]
    for e in hist:
        rf = ", ".join(f"{k}: {v}" for k, v in e["rule_failures"].items())
        L.append(f"| {e['iteration']} | {e['n_runs']} | {e['n_passed']} | {100 * e['pass_fraction']:.1f} | {e['n_model_errors']} | {rf} |")
    L += ["", "## Parameter ranges", "", "![ranges](ranges.png)", ""]
    names = list(state["initial_ranges"])
    head = "| parameter | scale | initial | " + " | ".join(f"iter {e['iteration']}" for e in hist) + " | proposed next | narrowing (initial → last sampled) |"
    L += [head, "|" + "---|" * (5 + len(hist))]
    for n in names:
        nxt = hist[-1].get("next_ranges", {}).get(n) if hist else None
        L.append(f"| {n} | {state['scales'][n]} | {_fmt_range(state['initial_ranges'][n])} | "
                 + " | ".join(_fmt_range(e["ranges"][n]) for e in hist) + f" | {_fmt_range(nxt) if nxt else '—'} | "
                 + (_narrowing(state['initial_ranges'][n], hist[-1]['ranges'][n], state['scales'][n]) if hist else '') + " |")
    if state.get("calibrated_ranges"):
        L += ["", "### Calibrated parameter space", "",
              f"In the final iteration more than {cfg.terminate:.0%} of runs sampled from these ranges satisfied the pass set definition:", ""]
        L += [f"- **{n}**: {_fmt_range(v)}" for n, v in state["calibrated_ranges"].items()]
        L += ["", "Use `calipro sample <run_dir>` to draw parameter sets from this space for downstream analysis."]
    warn = state.get("identifiability_warnings") or {}
    L += ["", "## Identifiability (parameter correlations among passing runs)", ""]
    if warn:
        L += ["**Warning:** these parameter pairs were strongly correlated (|Spearman rho| ≥ "
              f"{cfg.correlation_warning}) among passing runs in at least one iteration:", ""]
        L += [f"- **{w['a']} ~ {w['b']}**: rho = {w['rho']} (iteration {w['iteration']})" for w in warn.values()]
        L += ["", state.get("identifiability_advice", "")]
    else:
        L.append(f"No parameter pair exceeded |rho| = {cfg.correlation_warning} among passing runs.")
    cov_p = run_dir / "coverage" / "coverage.json"
    if cov_p.exists():
        cov = json.loads(cov_p.read_text())
        L += ["", "## Coverage check", "",
              f"{cov['n_simulated']} parameter sets sampled over the **initial** ranges; {cov['n_passing']} satisfied the "
              f"final pass set definition (iteration {cov['rules_iteration']} rules).", "", f"**{cov['interpretation']}**", "",
              "| parameter | box | passing sets span | passing sets outside box |", "|---|---|---|---|"]
        for n, v in cov["per_parameter"].items():
            span = _fmt_range([v['passing_min'], v['passing_max']]) if v['passing_min'] is not None else "—"
            out_f = f"{v['fraction_of_passing_outside_box']:.0%}" if v['fraction_of_passing_outside_box'] is not None else "—"
            L.append(f"| {n} | {_fmt_range(v['box'])} | {span} | {out_f} |")
    else:
        L += ["", "_Coverage check not run. Run `calipro coverage <run_dir>` to measure how much of the acceptable "
              "parameter space the calibrated box contains (recommended when parameters are correlated)._"]
    st_p = run_dir / "stability" / "stability.json"
    if st_p.exists():
        st = json.loads(st_p.read_text())
        L += ["", "## Stability check (repeat calibrations with different seeds)", "",
              f"**{st['interpretation']}**", "",
              "| parameter | " + " | ".join(f"repeat {r['repeat']} (seed {r['seed']}, {r['status']})" for r in st["repeats"])
              + " | min overlap | envelope |",
              "|---|" + "---|" * (len(st["repeats"]) + 2)]
        for n, v in st["per_parameter"].items():
            L.append(f"| {n} | " + " | ".join(_fmt_range(b) for b in v["boxes"])
                     + f" | {v['min_pairwise_overlap']:.0%}{'' if v['stable'] else ' ⚠'} | {_fmt_range(v['envelope'])} |")
    else:
        L += ["", "_Stability check not run. Run `calipro stability <run_dir>` to re-run the calibration with other "
              "seeds and check that the calibrated box is reproducible._"]
    L += ["", "## Pass set definition per iteration", ""]
    for e in hist:
        L.append(f"- iteration {e['iteration']}: " + "; ".join(e["active_rules"]))
    L += ["", "## Iteration detail", ""]
    for e in hist:
        L.append(f"### Iteration {e['iteration']}")
        for fname in figs.get(e["iteration"], []):
            L += ["", f"![{fname}]({fname})"]
        L.append("")
    L += ["---", "", "## How to cite", "", CITATION_TEXT, ""]
    path = rep / "report.md"
    path.write_text("\n".join(L))
    return path
