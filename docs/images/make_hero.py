import json, sys
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
run = sys.argv[1]; data_dir = sys.argv[2]; out = sys.argv[3]
PASS, FAIL, INK, MUTED, GRID = "#257de0", "#f47230", "#1f2328", "#59636e", "#d0d7de"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED,
                     "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False, "font.family": "DejaVu Sans"})
st = json.load(open(f"{run}/state.json")); hist = st["history"]; last = hist[-1]["iteration"]
data = pd.read_csv(f"{data_dir}/prey.csv")
fig = plt.figure(figsize=(12, 3.9), dpi=160)
gs = fig.add_gridspec(1, 3, width_ratios=[1, 1, 1.05], wspace=0.28)

def traj(ax, it, title):
    o = pd.read_csv(f"{run}/iter_{it:03d}/outputs.csv.gz"); r = pd.read_csv(f"{run}/iter_{it:03d}/runs.csv").set_index("run_id")
    ids = o["eval_id"].unique(); rng = np.random.default_rng(0); ids = rng.choice(ids, min(200, len(ids)), replace=False)
    for passed, col, a, z in ((False, FAIL, 0.18, 1), (True, PASS, 0.35, 2)):
        for e in ids:
            if bool(r.loc[e, "passed"]) != passed: continue
            g = o[o["eval_id"] == e]; ax.plot(g["time"], g["prey"] / 1e3, color=col, lw=0.8, alpha=a, zorder=z)
    ax.vlines(data["time"], data["min"] / 1e3, data["max"] / 1e3, color=INK, lw=2.2, zorder=5)
    ax.set_yscale("log"); ax.set_ylim(1, 400); ax.set_xlabel("time"); ax.set_ylabel("prey (thousands)")
    frac = hist[it - 1]["pass_fraction"]
    ax.set_title(f"{title}\n{frac:.0%} of runs fit the data", loc="left", fontsize=10.5, color=INK)
    ax.grid(axis="y", color=GRID, lw=0.5, alpha=0.6)

ax1 = fig.add_subplot(gs[0]); traj(ax1, 1, "Iteration 1: wide parameter ranges")
ax2 = fig.add_subplot(gs[1], sharey=ax1); traj(ax2, last, f"Iteration {last}: calibrated ranges")
ax2.set_ylabel("")
ax1.plot([], [], color=PASS, lw=2, label="run fits data"); ax1.plot([], [], color=FAIL, lw=2, label="run does not fit")
ax1.plot([], [], color=INK, lw=2.2, label="data (min–max)"); ax1.legend(frameon=False, fontsize=8.5, loc="lower left")

ax3 = fig.add_subplot(gs[2])
names = list(st["initial_ranges"]); truth = {"alpha": (0.5, 0.7), "beta": (0.02, 0.035), "sigma": (0.6, 0.9), "delta": (0.02, 0.03)}
for i, n in enumerate(names):
    lo0, hi0 = st["initial_ranges"][n]; lo, hi = st["calibrated_ranges"][n]; f = lambda v: (v - lo0) / (hi0 - lo0)
    y = len(names) - 1 - i
    ax3.barh(y, 1, left=0, height=0.5, color="#eef1f4", edgecolor=GRID, lw=0.6)
    ax3.barh(y, f(hi) - f(lo), left=f(lo), height=0.5, color=PASS)
    t0, t1 = truth[n]; ax3.plot([f(t0), f(t1)], [y + 0.38, y + 0.38], color=INK, lw=1.6, solid_capstyle="butt")
    ax3.text(-0.03, y, {"alpha": "α", "beta": "β", "sigma": "σ", "delta": "δ"}[n], ha="right", va="center", fontsize=12, color=INK)
ax3.set_xlim(0, 1); ax3.set_ylim(-0.6, len(names) - 0.2); ax3.set_yticks([]); ax3.spines["left"].set_visible(False)
ax3.set_xticks([0, 1]); ax3.set_xticklabels(["initial min", "initial max"])
ax3.set_title("Each parameter's range, narrowed\nblue = calibrated, line = true range", loc="left", fontsize=10.5, color=INK)
fig.savefig(out, bbox_inches="tight", facecolor="white")
