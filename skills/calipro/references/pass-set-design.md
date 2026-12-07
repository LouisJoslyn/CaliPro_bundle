# Designing the pass set definition (interview guide)

The paper calls the pass set definition "perhaps the most crucial step". It is a
*scientific* judgement that belongs to the modeller. As the agent, interview the user,
propose rules, explain the trade-offs, and confirm before running.

## Interview questions

Ask in plain language, a few at a time:

1. **Which model outputs correspond to which datasets?** Check names, units, and scaling.
   The paper's predator–prey model ran in thousands while the data were in individuals.
2. **What form does each dataset take?** A min–max envelope per timepoint, raw replicate
   observations (`time,value`), a mean ± SD, a single number, or a qualitative statement?
3. **How much do you trust each dataset?** Data pooled across studies or species, or sparse
   data, call for a lenient window. Tight, well-replicated data allow stricter windows.
4. **Must every timepoint match, or most of them?** (`min_fraction_timepoints`)
5. **Are there qualitative behaviours that must hold?** For example, clearance by day X, a
   peak between days A and B, oscillation, a steady state, or never exceeding a ceiling.
6. **Is the model stochastic?** If so, how many replicates per parameter set are
   affordable, and what share must pass?
7. **What pass fraction means "calibrated"?** 75–90% is typical. Higher risks overfitting.

Then summarise the proposed rules back, e.g.: "A run passes if prey and predator stay within
0.5–2× the data range at all 21 timepoints in iterations 1–2, tightening to 0.8–1.25× from
iteration 3. We stop when more than 90% of runs pass."

## Rule cookbook

**Envelope match (most common).** The paper's standard criterion: inside the data min–max at
every timepoint, widened by a tolerance.
```yaml
- name: prey_matches
  type: range
  output: prey
  data: data/prey.csv            # time,min,max
  lower_factor: 0.5              # MATLAB passCriteria=2 → lower 1/2, upper 2
  upper_factor: 2.0
  schedule: [{from_iteration: 3, lower_factor: 0.8, upper_factor: 1.25}]
```

**Within an order of magnitude** (paper Example 2): `lower_factor: 0.1`, `upper_factor: 10`.

**Raw observations**: give a `time,value` CSV and the envelope is the min and max per
timepoint. Missing timepoints are fine; only the data times are compared, and model output
is linearly interpolated to them.

**Censored data (below a detection limit).** On days where some observations are
"<LOD", you only know the value is below the limit, so leave `min` **blank** (no lower
bound) and set `max` to the largest observed value, or to the LOD if all are censored.
Don't use placeholder numbers like −50 or 0. The trajectory plot shows censored rows as
upper-bound markers.

**Mean ± k·SD data**: precompute `min = mean − k·SD` and `max = mean + k·SD` into a
`time,min,max` CSV.

**Counts near zero**: multiplicative factors are harsh near 0, so add an absolute slack with
`lower_offset` / `upper_offset`.

**Only some timepoints must match**: `min_fraction_timepoints: 0.8`.

**Threshold / qualitative outcome** (paper Example 4: bacteria < 10⁴ at day 175):
```yaml
- {name: controlled, type: threshold, output: bacteria, op: "<", value: 1.0e4, time: 175}
- {name: no_blowup, type: threshold, output: bacteria, op: "<=", value: 36000,
   time_range: [90, 200], aggregate: all}
```
`aggregate` is one of `all`, `any`, `mean`, `max`, `min`, `final`.

**Anything else** (peak timing, oscillation period, ratios between outputs, Fourier
features, spatial summaries): use a Python rule. The model itself can be in any language.
```yaml
- {name: peak_window, type: python, function: pass_rules.py:peak_in_window}
```
```python
def peak_in_window(outputs, params, iteration):   # outputs: DataFrame with time + output columns
    return 10 <= outputs.loc[outputs["I"].idxmax(), "time"] <= 35
```
A rule can also change per iteration, because it receives `iteration`.

**Changing a threshold over iterations**: any field can go in a `schedule` entry, e.g.
`schedule: [{from_iteration: 2, value: 1.0e4, time: 175}]` reproduces the change between the
paper's Example 4 iterations 1 and 2.

## Pitfalls

- **Too strict at iteration 1**: zero passing runs means nothing to refine. Start lenient.
  Even 1–5% passing is enough.
- **Too lenient overall**: if almost everything passes from the start, the "calibrated"
  ranges are just the initial ranges.
- **Unit mismatch**: the smoke test shows rule failure reasons. Look for failures at every
  timepoint.
- **Phase-sensitive oscillations**: compare features, not raw trajectories.
- **Bias from visual inspection**: the paper notes that inspecting snapshots "introduces
  modeler bias". Encode criteria as rules wherever possible.
