"""Target-cell-limited model of influenza infection (Baccam et al. 2006 style).

    dT/dt = -beta * T * V
    dI/dt =  beta * T * V - delta * I
    dV/dt =  p * I - c * V

T: uninfected target cells, I: infected cells, V: viral titer (TCID50/mL).
"""
import numpy as np
from scipy.integrate import solve_ivp


def simulate(beta, p, c, delta, T0=4e8, V0=9.3e-2, days=8.0):
    """Return dict with 't' (days, every 0.1 d), 'T', 'I', 'V' (linear TCID50/mL)."""
    def rhs(t, y):
        T, I, V = y
        return [-beta * T * V, beta * T * V - delta * I, p * I - c * V]
    t = np.round(np.arange(0, days + 1e-9, 0.1), 10)
    sol = solve_ivp(rhs, (0, days), [T0, 0.0, V0], t_eval=t, method="LSODA", rtol=1e-8, atol=1e-10)
    T, I, V = sol.y
    return {"t": sol.t, "T": T, "I": I, "V": np.maximum(V, 0.0)}
