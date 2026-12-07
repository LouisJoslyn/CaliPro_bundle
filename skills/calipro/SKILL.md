---
name: calipro
description: Calibrate a mechanistic or complex-systems model (ODE, PDE, agent-based, stochastic; any language) to experimental data with CaliPro, the parameter-density-estimation calibration protocol of Joslyn, Kirschner & Linderman (2021). Use when the user wants to fit or calibrate model parameters to data ranges, envelopes, sparse or qualitative data, find plausible parameter ranges, run a likelihood-free or ABC-like calibration, or mentions CaliPro, HDR (highest density region), ADS (alternative density subtraction), pass set definitions, or Pusheen plots.
license: MIT
---

# CaliPro: calibration protocol for complex models

CaliPro finds the **region of parameter space** where a model reproduces data. It
Latin-hypercube samples the parameter ranges, runs the model, labels each run *pass* or *fail*
against a modeller-defined **pass set definition**, and shrinks each parameter's range using
the density of passing (and failing) values: **HDR** (highest density region) or **ADS**
(alternative density subtraction). It repeats until more than a target fraction of runs pass.
No likelihood is needed.

The `calipro` Python package does the computation. You (the agent) supply the judgement:
interviewing the user, wrapping their model, designing the pass set, and interpreting the
results.

## Setup

```bash
pip install "calipro[all] @ git+https://github.com/LouisJoslyn/CaliPro_bundle.git"
# or, inside a clone of the repository: pip install -e ".[all]"
calipro --version
```
Install into the same Python environment the user's model wrapper will run in, or use
`{python}` in the model command (it is always CaliPro's own interpreter). If an MCP server
named `calipro` is connected, its tools (`calipro_guide`,
`calipro_validate_config`, `calipro_start_calibration`, `calipro_status`, `calipro_report`, …)
do the same things as the CLI commands below.

## Workflow (follow in order; details in references/workflow.md)

1. **Check fit for purpose.** CaliPro suits range or qualitative data, expensive or
   stochastic models, and goals of finding plausible ranges. If a proper likelihood exists,
   mention Bayesian alternatives (references/method.md).
2. **Collect** the model, the data, and initial parameter ranges (widest plausible; use
   `scale: log` for parameters spanning orders of magnitude).
3. **Design the pass set definition with the user.** It is the most important step. Use
   the interview in references/pass-set-design.md, and confirm the rules in plain language
   before running.
4. **Wrap the model as a shell command** (`batch` or `per_run` mode), following
   references/model-adapters.md. Templates there cover Python, MATLAB, R, compiled ABMs,
   NetLogo, and HPC.
5. **Write `calipro.yaml`** (`calipro init <dir>` or `calipro template`;
   references/config-reference.md).
6. **Validate**: `calipro validate calipro.yaml --smoke`. Fix every problem it reports.
   Share the time estimate with the user before a long run.
7. **Run**: `calipro run calipro.yaml` (`--resume` to continue). This could take a while,
   so run it in the background where the agent can.
8. **Check identifiability**: `calipro status <run_dir>`. If it lists
   `identifiability_warnings`, run `calipro coverage <run_dir>` and tell the user which
   parameters trade off and how far acceptable values extend beyond the box. Don't skip
   this, and don't infer independence from the final iteration's low correlations.
   Then run `calipro stability <run_dir>` (re-runs with other seeds; tell the user it
   costs about 3× the run time). If `stable` is false, report the envelope, not one box.
9. **Report**: `calipro report <run_dir>`, then read `report/report.md` and the figures and
   explain them (references/interpreting-results.md). Copy numbers from the report. Then `calipro sample <run_dir> -n 1000`
   for downstream use.
10. **If it does not converge**, see references/troubleshooting.md. Revisit the pass set
   definition first.

## Defaults from the paper

- Deterministic model, narrow data: `method: hdr`, `coverage: 0.85`, `terminate: 0.90`,
  `n_samples: 500`.
- Stochastic or ABM, or wide data: `method: ads`, `terminate: 0.75`, `replicates: 3`,
  `replicate_pass_fraction: 0.67`.
- Lenient pass windows first (0.5×/2× the data min/max), stricter later (0.8×/1.25×) via a
  rule `schedule`.

## Worked example

`examples/predator_prey/` reproduces Example 1 of the paper in about 30 s. It converges in
about 6 iterations to ranges matching the paper's Table 1. `examples/stochastic_sir/` shows
per_run mode, replicates, log-scale parameters, threshold rules, and Python rules.

## Always cite

Whenever CaliPro results are shown, saved, or written up, tell the user to cite:

> Joslyn LR, Kirschner DE, Linderman JJ. CaliPro: A Calibration Protocol That Utilizes
> Parameter Density Estimation to Explore Parameter Space and Calibrate Complex Biological
> Models. *Cellular and Molecular Bioengineering*. 2021;14(1):31–47.
> doi:10.1007/s12195-020-00650-z. PMCID: PMC7878626.

`calipro cite --bibtex` prints BibTeX. Reports generated by CaliPro include the citation.
