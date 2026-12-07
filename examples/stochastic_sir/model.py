"""Stochastic SIR epidemic (tau-leaping), per_run adapter. Stands in for any stochastic
simulator / agent-based model that takes ONE parameter set per call.

CaliPro calls (per simulation):
    python model.py {params_json} {output_file}
params_json holds beta, gamma, N, I0, seed, ...; the model writes time,S,I,R (daily).
"""
import json
import sys

import numpy as np


def simulate(beta, gamma, N=1000, I0=5, days=60, dt=0.1, seed=0):
    rng = np.random.default_rng(seed)
    S, I, R = N - I0, I0, 0
    steps_per_day = int(round(1 / dt))
    rows = [(0, S, I, R)]
    for day in range(1, days + 1):
        for _ in range(steps_per_day):
            p_inf = 1 - np.exp(-beta * I / N * dt)
            p_rec = 1 - np.exp(-gamma * dt)
            new_inf = rng.binomial(S, p_inf)
            new_rec = rng.binomial(I, p_rec)
            S, I, R = S - new_inf, I + new_inf - new_rec, R + new_rec
        rows.append((day, S, I, R))
    return np.array(rows, dtype=float)


if __name__ == "__main__":
    params_json, output_file = sys.argv[1], sys.argv[2]
    p = json.load(open(params_json))
    out = simulate(p["beta"], p["gamma"], int(p.get("N", 1000)), int(p.get("I0", 5)), seed=int(p["seed"]))
    np.savetxt(output_file, out, delimiter=",", header="time,S,I,R", comments="", fmt="%g")
