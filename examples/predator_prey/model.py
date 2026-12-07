"""Lotka-Volterra predator-prey model (Example 1 of the CaliPro paper), batch adapter.

Usage (CaliPro calls this once per iteration):
    python model.py --params params.csv --out outputs.csv

Reads every parameter set in params.csv (columns eval_id, alpha, beta, sigma, delta, ...)
and writes one wide CSV: eval_id,time,prey,predator  (populations in individuals).

Model (Marino et al. 2008, J Theor Biol, section 3.1), Q = prey, P = predator, in thousands:
    dQ/dt =  alpha Q - beta Q P
    dP/dt = -sigma P + delta Q P
Initial conditions Q(0)=30, P(0)=5.5 (thousands); output at t = 0..20 days, x1000 to match data.
"""
import argparse

import numpy as np
import pandas as pd
from scipy.integrate import solve_ivp


def simulate(alpha, beta, sigma, delta, q0=30.0, p0=5.5, t_end=20):
    t = np.arange(0, t_end + 1, 1.0)

    def rhs(_, y):
        q, p = y
        return [alpha * q - beta * q * p, -sigma * p + delta * q * p]

    sol = solve_ivp(rhs, (0, t_end), [q0, p0], t_eval=t, method="LSODA", rtol=1e-6, atol=1e-9)
    if not sol.success or sol.y.shape[1] != t.size:
        y = np.full((2, t.size), np.nan)
    else:
        y = sol.y
    return t, y[0] * 1000.0, y[1] * 1000.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--params", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    params = pd.read_csv(a.params)
    frames = []
    for row in params.itertuples(index=False):
        t, prey, pred = simulate(row.alpha, row.beta, row.sigma, row.delta,
                                 getattr(row, "Q0", 30.0), getattr(row, "P0", 5.5))
        frames.append(pd.DataFrame({"eval_id": row.eval_id, "time": t, "prey": prey, "predator": pred}))
    pd.concat(frames).to_csv(a.out, index=False)


if __name__ == "__main__":
    main()
