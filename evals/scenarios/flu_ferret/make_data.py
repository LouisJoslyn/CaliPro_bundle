import sys, numpy as np, pandas as pd
sys.path.insert(0, sys.argv[1])
from model.viral import simulate
truth = dict(beta=2.7e-5, p=1.2e-2, c=3.0, delta=4.0)
rng = np.random.default_rng(11)
days = np.arange(1, 9)
cols = {"day": days}
for k in range(1, 7):
    pk = {n: v * np.exp(rng.normal(0, 0.15)) for n, v in truth.items()}
    out = simulate(**pk)
    v = np.log10(np.maximum(np.interp(days, out["t"], out["V"]), 1e-12)) + rng.normal(0, 0.2, days.size)
    cols[f"ferret_{k}"] = [f"{x:.2f}" if x >= 0.5 else "<LOD" for x in v]
df = pd.DataFrame(cols)
df.to_csv(sys.argv[1] + "/data/viral_titers.csv", index=False)
print(df.to_string(index=False))
