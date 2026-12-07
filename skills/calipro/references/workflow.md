# CaliPro agent workflow

This is the step-by-step procedure an LLM agent follows to calibrate a user's model with
CaliPro. Follow it in order. Do not skip the interview (step 2) or the smoke test (step 5).

> **Citation (required):** whenever CaliPro results are reported, written up, or used in a
> manuscript, tell the user to cite: Joslyn LR, Kirschner DE, Linderman JJ. *CaliPro: A
> Calibration Protocol That Utilizes Parameter Density Estimation to Explore Parameter Space
> and Calibrate Complex Biological Models.* Cell Mol Bioeng. 2021;14(1):31–47.
> doi:10.1007/s12195-020-00650-z (`calipro cite --bibtex` prints BibTeX).

## 0. Is CaliPro the right tool?

CaliPro finds a **robust region of parameter space** in which a model reproduces data. It
classifies each run as pass or fail and does not need a likelihood. Recommend it when:

- the data are ranges, envelopes, sparse points, or qualitative criteria (e.g. "bacteria are
  cleared by day 200"), and there is no defensible likelihood or error model;
- the model is expensive, stochastic, or agent-based, and/or gives discontinuous outcomes;
- the user wants a *range of plausible parameters* (for uncertainty or sensitivity analysis,
  virtual populations), not one best-fit point.

Point the user to likelihood-based or Bayesian methods instead (MCMC, SIR, ABC, or least
squares) when the data can be described by a distribution with a defensible likelihood. The
paper itself recommends this. CaliPro's output can still give those methods informative
priors.

## 1. Get the inputs

Ask for, or locate:
1. **The model**: how it runs today (language, command line, how parameters go in, what it
   writes out, typical run time, whether it is stochastic).
2. **The data**: which model outputs each dataset corresponds to, the units, and timepoints.
3. **The parameters**: which to vary, and for each the *widest plausible range*, covering all
   literature estimates. Ask which parameters span orders of magnitude; those use `scale: log`.
   Everything else goes in `fixed_parameters` or stays inside the model.

## 2. Design the pass set definition *with the user*

This is the most important step. Read `pass-set-design.md` and interview the user. Don't
invent criteria silently. Summarise your proposed rules back to the user in plain language
and get agreement before running anything.

## 3. Wrap the model as a command

Read `model-adapters.md`. Choose `batch` mode (fast models, or one script that loops or
parallelises over many parameter sets) or `per_run` mode (one simulation per call, run
`n_jobs` at a time). Write the smallest wrapper possible and never change the model's
science. Use `{python}` in the command if the wrapper is Python.

## 4. Write `calipro.yaml`

Start from `calipro init <dir>` or `calipro template`. See `config-reference.md`. Defaults
that match the paper:
- `method: hdr`, `coverage: 0.85`, `terminate: 0.90` for fast deterministic models with
  narrow data. Use `method: ads` with `terminate: 0.75` for wide or noisy data, stochastic
  models, or ABMs (the paper's Examples 2 and 4).
- `n_samples`: 500 (paper default). Fewer for expensive models (100–200), more (1000+) for
  many parameters (more than ~10).
- Stochastic models: `replicates: 3` and `replicate_pass_fraction: 0.67`.
- Lenient first, then stricter: put a `schedule` on range rules, e.g. factors 0.5/2 → 0.8/1.25
  from iteration 3.

## 5. Validate and smoke-test

```bash
calipro validate calipro.yaml --smoke
```
This runs 2 simulations at the centre of the ranges and reports the outputs found, any missing
outputs a rule needs, each rule's result, and timing. Fix every problem before going on. Tell
the user the estimated time per iteration × `max_iterations` and confirm before starting a
long run.

## 6. Run

```bash
calipro run calipro.yaml            # add --resume to continue, --overwrite to restart
```
Through MCP: `calipro_start_calibration`, then poll `calipro_status` until `status` is no
longer `running`. Each iteration logs its pass fraction, failures per rule, and new ranges.

## 7. Check identifiability and coverage (mandatory)

Run `calipro status <run_dir>` and look at `identifiability_warnings`.
- **If any are listed**, the data constrain a *combination* of those parameters (a ridge),
  and the calibrated box is only a slice of the acceptable region. The true values can lie
  outside the box. Run the coverage check:
  ```bash
  calipro coverage <run_dir> -n 2000      # MCP: calipro_start_coverage_check
  ```
  It samples the **initial** ranges, applies the final pass set, and reports what fraction
  of acceptable parameter sets lie inside the box and how far they extend beyond it, per
  parameter. Report both the box and these extents.
- Don't judge correlation from the final iteration alone. Correlations shrink as the box
  narrows onto a slice of the ridge, so a low final correlation does not mean the
  parameters are independent. The warnings record the strongest correlation seen in any
  iteration.
- For expensive models, use a smaller `-n` (e.g. 300–500) and say so.

### Check that the box is reproducible

Run the whole calibration again with different random seeds and compare the boxes:
```bash
calipro stability <run_dir> --repeats 3      # MCP: calipro_start_stability_check
```
It costs `repeats` × the original run time, so tell the user the estimate first (for
very expensive models, `--repeats 1` still catches gross instability). Read
`stability_check` in `calipro status`:
- `stable: true`: every parameter's boxes overlap by at least 50% across seeds.
- `stable: false`: the box depends on the seed. Don't report one repeat's box as "the"
  calibrated range. Report the `envelope` (union across repeats), name the unstable
  parameters, and see troubleshooting.md. Instability almost always goes with an
  identifiability warning.

## 8. Interpret and report

Run `calipro report <run_dir>` and read `report/report.md`, then look at the figures (see
`interpreting-results.md`). Copy numbers from the report; don't estimate them. Tell the
user:
- the final status and pass fraction per iteration;
- the calibrated range for every parameter, and how far it narrowed from the initial range;
- which parameters barely narrowed (they may be unidentifiable from these data) and which
  hit a bound of their initial range (that bound may be too tight);
- whether the stability check found the box reproducible across seeds (and the envelope if not);
- every identifiability warning and the coverage-check result, in plain language (e.g.
  "beta and p trade off; the data constrain beta·p, and 70% of acceptable sets lie outside
  the box");
- caveats: CaliPro returns a *region*, not a unique optimum, and it cannot reproduce
  behaviour that is absent from the data.

Then suggest next steps: `calipro sample <run_dir> -n 1000` for downstream analyses (e.g.
LHS-PRCC sensitivity analysis), a stricter pass set, or validation against held-out data.
**End with the citation.**

## 9. If it does not converge

Read `troubleshooting.md`. As the paper advises, the first thing to revisit is the pass set
definition, then the initial ranges, then the model structure.
