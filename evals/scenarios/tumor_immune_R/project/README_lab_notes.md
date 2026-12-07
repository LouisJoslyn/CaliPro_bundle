# Lab notes: B16-like tumor + adoptive T cell model

- `sim/tumor_immune.R`: my stochastic tumor / effector T cell simulator (tau-leaping, daily output).
  Run: `Rscript sim/tumor_immune.R <config_file> <output_tsv>`; config is `key = value` lines.
- `data/tumor_volumes.csv`: caliper tumor volumes (mm^3) for 8 mice, days 0-35.
  We use the standard conversion 1 mm^3 ~ 1e6 tumor cells.
- Flow cytometry (not quantitative enough to fit directly): effector T cells in the tumor peak
  somewhere between day 12 and day 22 in every mouse.
- No tumor was ever eliminated in this cohort (all escaped).
