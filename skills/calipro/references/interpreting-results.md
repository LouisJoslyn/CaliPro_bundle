# Interpreting CaliPro results

Run `calipro report <run_dir>` (or the MCP tool `calipro_report`) and read
`report/report.md`. It links the figures below.

## Status

- **converged**: the pass fraction exceeded `terminate`. The ranges sampled in the final
  iteration are the **calibrated parameter space** (`calibrated_ranges` in `state.json`).
- **max_iterations**: not converged. `proposed_next_ranges` holds where CaliPro would sample
  next, so continue with `calipro run --resume --max-iterations N`, or see troubleshooting.
- **no_passing_runs**: nothing passed, so nothing could be refined. Revisit the pass set
  definition or the initial ranges.
- **model_error**: every simulation crashed. Read the model logs.

## Figures

- **pass_fraction.png**: the pass % per iteration against the termination line. A dip right
  after the pass set is tightened (a `schedule`) is expected; Example 1 in the paper went
  35% → 16%. A plateau suggests the box-shaped search space contains failing regions
  because parameters are correlated, or that the pass set is internally inconsistent.
- **ranges.png**: the sampled range per parameter per iteration, on the initial-range axis.
  - Strong narrowing: the parameter is well constrained by the data.
  - Little narrowing: the parameter is insensitive or not identifiable from these data.
    Report this; it is a result, not a failure.
  - A range stuck at an initial bound: the plausible region may extend beyond it. Consider
    widening that bound and rerunning.
- **pusheen_iter_NNN.png** ("Pusheen plots", the authors' name for them): the density of
  each parameter's values among passing (blue) and failing (orange) runs, with the next
  range dashed. A pass density shifted away from the fail density is informative. Two pass
  peaks suggest two distinct regimes; CaliPro keeps both, using their min–max. Consider
  telling the user, who may want to calibrate each regime separately.
- **trajectories_iter_NNN.png**: simulated outputs (pass in blue, fail in orange) against
  the data min–max bars and the pass window (dotted), for the first and last iterations.

## Identifiability warnings and the coverage check

CaliPro narrows each parameter **independently**. When two parameters trade off (e.g. an
infection rate and a production rate whose product sets the growth rate), passing runs lie
along a diagonal ridge. CaliPro then shrinks onto one segment of that ridge, and the final
box can exclude acceptable values, including the true ones. CaliPro now detects this:

- `identifiability_warnings` (in `state.json`, `calipro status`, and the report) lists
  parameter pairs whose Spearman correlation among passing runs reached |rho| ≥ 0.7 in any
  iteration. The strongest correlation usually appears in the early iterations; by the
  end it fades because the box has cut through the ridge.
- `calipro coverage <run_dir>` measures the consequence directly: what fraction of
  parameter sets that satisfy the final pass set lie inside the box, and their full span
  per parameter.

How to report it: "The data constrain the combination of A and B, not each separately.
The box is one representative slice. Acceptable values of A range from … to … (coverage
check)." Suggest fixing one parameter of the pair from independent data, reparameterising,
or collecting data that separates them.

## Stability across seeds

`calipro stability <run_dir>` re-runs the calibration with new seeds. Each repeat's box is
a sample of what CaliPro could have returned. When parameters trade off, different seeds
can land on different segments of the ridge and give tight boxes that don't overlap
(observed in testing: kmax 0.13–0.22, 0.22–0.32 and 0.33–0.49 from three seeds). A tight
box that is not reproducible is false precision. Report the envelope and say the
individual boxes disagree.

## Numbers to report

From `state.json` / `calipro status`:
- `pass_fraction_by_iteration`
- the initial range → calibrated range for each parameter, with the narrowing column of the
  report (fraction of initial width, or decades for log-scale parameters). Copy it; don't
  estimate it
- `rule_failures` per iteration: which criterion was hardest to satisfy

## What the calibrated space is (and is not)

- It is a box of ranges in which more than `terminate` of LHS samples reproduce the data
  according to the pass set definition. Downstream analyses should sample from the whole
  box (`calipro sample`), not pick one point.
- It is **not** a posterior distribution. There is no likelihood, and densities are
  per-parameter (marginal).
- If one representative parameter set is needed, take a passing set near the centre of the
  final pass densities (`calipro passing <run_dir>` exports the passing sets), and say it is
  one of many acceptable sets.

## Suggested next steps

1. Global sensitivity analysis over the calibrated space (e.g. LHS + PRCC, Marino et al.
   2008, J Theor Biol 254:178–196).
2. Validation against data not used in the pass set.
3. Optionally, a Bayesian analysis using the calibrated ranges or pass densities as priors.
4. **Cite CaliPro** (Joslyn, Kirschner & Linderman 2021, Cell Mol Bioeng 14:31–47,
   doi:10.1007/s12195-020-00650-z).
