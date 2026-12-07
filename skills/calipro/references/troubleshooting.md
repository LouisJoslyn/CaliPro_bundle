# Troubleshooting

The paper's advice comes first: **if CaliPro fails, evaluate the pass set definition
before anything else.** Then check the initial ranges, then the model itself.

| Symptom | Likely cause | What to do |
|---|---|---|
| `model_error`: every run errored | Wrapper bug, `python` not on PATH, wrong `workdir` | Read `iter_001/model.log` (batch) or `iter_001/runs/eval_000000/model.log`. Use `{python}` in the command. Run `calipro validate --smoke` |
| Smoke test lists `missing_outputs_needed_by_rules` | Output column names don't match the rules' `output:` | Rename in the wrapper or in the rules |
| Every rule fails at every timepoint | Unit or scale mismatch (e.g. thousands vs individuals), or the wrong time base | Compare the smoke-test output to the data. Rescale in the wrapper |
| `data times ... outside model output times` | The model output doesn't cover the data time span | Simulate long enough, or restrict with `times:` |
| `no_passing_runs` at iteration 1 | Pass set too strict, or initial ranges miss the good region | Loosen the factors (0.5/2, or 0.1/10) and tighten later with `schedule`. Widen the ranges, use `scale: log` for wide ones, increase `n_samples`. Check `rule_failures` to find the binding rule |
| Very few passes (< `min_pass_for_density`) | As above | CaliPro used a padded span of the passing values, because a density from a handful of points is unreliable. A 1–2% pass rate in iteration 1 is a warning sign: loosen the first-iteration rules (use a `schedule` to tighten later) or increase `n_samples`, so the first refinement rests on dozens of passing runs |
| `identifiability_warnings` in status | Correlated parameters: the data constrain a combination | Run `calipro coverage <run_dir>`. Report the ridge. Consider fixing one parameter of the pair |
| Coverage check: most passing sets are outside the box | The box is a slice of a ridge, or iteration 1 had too few passes | Report the coverage extents. Rerun with a more lenient iteration-1 pass set and/or `method: ads` |
| Stability check: boxes disagree across seeds | Ridge between parameters, or ranges shrink too fast for the sample size | Report the envelope. Increase `n_samples`, raise `min_width_fraction` or `coverage`, lower `terminate`. Fix one parameter of a ridge from independent data |
| `pass set inputs are invalid` before any run | A data file is missing or unreadable, or a Python rule doesn't import | Fix the path or the file. `calipro validate` lists every problem |
| Pass fraction plateaus below `terminate` | Correlated parameters (failing corners in the box), conflicting rules, or a strict `terminate` | Try `method: ads`. Lower `terminate` to 0.75 (the paper's value for complex models). Check whether two rules can't both be satisfied. Consider whether the model structure can reproduce the data at all |
| Pass fraction drops after a `schedule` change | Expected | Let it run. Example 1 went 35% → 16% → … → >90% |
| A parameter's range never narrows | Insensitive or unidentifiable | Report it. Consider fixing it at a literature value |
| A range sits at its initial bound | The good region extends beyond the initial range | Widen that bound (if plausible) and rerun |
| Stochastic runs pass and fail at random | Too few replicates, or `replicate_pass_fraction` too strict | Use 3–5 replicates and a fraction of 0.6–0.67. Use summary-based rules |
| Oscillating outputs fail because of phase shifts | Raw trajectory matching | Use `python` rules on features (peak time, period, amplitude) |
| A run was interrupted | Session or machine stopped | `calipro run calipro.yaml --resume` |
| `already holds a calibration` | The output dir exists | `--resume` to continue, or `--overwrite` to start over |
| Iterations too slow | Expensive model | Use `per_run` with `n_jobs` = cores, cluster batch submission, or fewer `n_samples` (≥ 100) |
