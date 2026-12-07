"""Create the synthetic 'experimental' data for this example (already in data/; rerun to regenerate).
Truth: beta = 0.4, gamma = 0.1; 20 stochastic replicates; infected counted every 5 days."""
import numpy as np
import pandas as pd

from model import simulate

runs = np.stack([simulate(0.4, 0.1, seed=s) for s in range(20)])
days = np.arange(0, 61, 5)
obs = [{"time": d, "value": v} for r in runs for d, v in zip(r[:, 0], r[:, 2]) if d in days]
pd.DataFrame(obs).to_csv("data/infected_observations.csv", index=False)  # raw replicates: time,value
print(pd.DataFrame(obs).groupby("time")["value"].agg(["min", "max"]))
