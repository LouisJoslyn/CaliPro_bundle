# The CaliPro method

Source: Joslyn LR, Kirschner DE, Linderman JJ (2021). *CaliPro: A Calibration Protocol That
Utilizes Parameter Density Estimation to Explore Parameter Space and Calibrate Complex
Biological Models.* Cell Mol Bioeng 14(1):31–47. doi:10.1007/s12195-020-00650-z.
https://pmc.ncbi.nlm.nih.gov/articles/PMC7878626/

## Idea

Calibration here means finding the *region* of parameter space where model outputs are
consistent with experimental data. It is not about finding one best-fit point. Complex
biological models (ODE, PDE, agent-based, hybrid multi-scale) often have:

- data that are ranges or sparse observations from many studies, with no defensible
  likelihood;
- stochastic or discontinuous outputs that break gradient-based or single-objective
  optimisers;
- parameters that are only identifiable as ranges.

CaliPro is a model-agnostic, likelihood-free protocol. It classifies runs with a binary
**pass set definition** and uses **density estimation** of passing vs failing parameter
values to shrink the sampled parameter space iteratively.

## Definitions (Box 1 of the paper)

- **Initial parameter ranges**: the widest feasible range for each parameter, including
  previous experimental and modelling estimates.
- **Pass set definition**: modeller-defined rules that say whether a simulation fits the
  data acceptably, e.g. the output lies within the data min–max at each timepoint, for each
  dataset.
- **Pass run set / fail run set**: the simulations that do / do not satisfy the pass set
  definition.
- **Pass parameter range set / fail parameter range set**: the parameter values of those
  runs.
- **Termination criterion**: a single fraction (0–100%). Calibration ends when the share of
  runs in the pass set is *greater than* this value. The authors usually use 75–90% to avoid
  overfitting to any one dataset.

## Algorithm

1. **Inputs**: model, datasets, initial ranges, pass set definition, termination criterion.
2. **Sample** the current ranges with Latin hypercube sampling (LHS), uniform or
   log-uniform per parameter.
3. **Run** the model for every sample, with replicates if it is stochastic.
4. **Evaluate**: label each run pass or fail. If the pass fraction exceeds the termination
   criterion, stop: the current ranges are the calibrated parameter space.
5. **Refine**: for each parameter, estimate the density of its values in the pass set (and
   fail set) and pick a sub-range:
   - **HDR (highest density region)**: keep the densest region that holds `coverage` (e.g.
     85%) of the pass-set density. Narrows quickly. Best when the data are narrow and the
     model is deterministic (paper Examples 1 and 3).
   - **ADS (alternative density subtraction)**: keep the region where the pass density is
     greater than the fail density, p(x) − d(x) > 0. It uses failure information, narrows
     more conservatively, and suits widely varying data or stochastic models. The paper's
     authors generally prefer ADS (Examples 2 and 4).
   - If the region is disjoint (multimodal), CaliPro takes its overall min and max, so each
     parameter keeps one interval.
6. Repeat steps 2–5 with the new ranges.

Densities are Gaussian KDEs evaluated on 100 points, using **half** of MATLAB `ksdensity`'s
default normal-reference bandwidth. The authors found the default over-smooths the
pass/fail distributions.

## The pass set should become stricter over iterations

The paper starts lenient, so early iterations have passing runs to learn from, and tightens
later. Example 1 used 2× (iterations 1–2) and then 1.25× (iterations 3+) around the data
min/max. Expect the pass fraction to drop right after tightening. In Example 1 it went from
35% at iteration 2 to 16% at iteration 3, then climbed to over 90%. The paper also notes the
number of iterations is inversely related to how lenient the definition is.

## The paper's four examples

| # | Model | Varied params | Method | Samples/iter | Terminate | Outcome |
|---|---|---|---|---|---|---|
| 1 | Lotka–Volterra predator–prey ODE, synthetic data | 4 | HDR 0.85 | 500 | 90% | <1% → 35% → 16% (tightened) → … → >90% by iteration 6 |
| 2 | TB granuloma ODE (16 ODEs, 108 params), NHP data | 80 | ADS | 500 | 75% | 6.8% → 46.8% → … → 91% |
| 3 | STI transmission ODE (Menzies et al.) | 7 of 11 | HDR 0.75 | 500,000 initial, then 10,000 | 75% | 97% after 4 iterations; agreed with a SIR/likelihood calibration |
| 4 | GranSim agent-based model (TB granuloma) | 52 of 131 | ADS | 1000 × 3 replicates | 75% | 62% → 67.5% → 83% |

`examples/predator_prey` in this bundle reproduces Example 1.

## Limitations (from the paper)

- CaliPro does not guarantee a global or even local optimum. It returns a robust region.
- It cannot find behaviour that is absent from the calibration data (e.g. chaotic dynamics
  in Example 1).
- Results depend on the pass set definition and on the choice of HDR vs ADS.
- Oscillating or timing-sensitive outputs (common in ABMs) can fail just because of phase
  shifts. Compare features such as peak time, period, or frequency-domain summaries instead
  (use a `python` rule).
- Ranges are refined one parameter at a time, so correlations between parameters are not
  modelled. A box-shaped region can hold failing corners. That is why the termination
  criterion is below 100%.

## After calibration

- Sample the calibrated space (`calipro sample`) for uncertainty or sensitivity analyses
  (e.g. LHS-PRCC, Marino et al. 2008) or for virtual populations.
- The pass-set densities can serve as informative priors for a subsequent Bayesian
  analysis.
- Density plots that stay flat across iterations point to parameters that are insensitive
  or unidentifiable from these data.

## Differences between this implementation and the 2020 MATLAB code

`legacy/matlab/` holds the original code. This package:

- generalises to any number of parameters, outputs, and rule types (the MATLAB driver
  hard-coded four parameters and two datasets);
- talks to models through a shell command, so they can be written in any language;
- adds log-uniform sampling with densities estimated in log10 space;
- adds stochastic replicates, a per-rule `schedule`, threshold rules, and Python rules;
- clips refined ranges to the range sampled in that iteration by default
  (`clip_to_bounds: true`). In MATLAB, the KDE grid's tails could push a range slightly
  outside;
- in ADS, evaluates the fail density on the pass density's grid before subtracting. MATLAB
  subtracted two vectors evaluated on different grids;
- with fewer than `min_pass_for_density` passing runs, uses a padded span of the passing
  values (MATLAB errored). A plain min/max of a few points was found in testing to discard
  acceptable regions;
- caps the shrinkage of any range in one iteration (`min_width_fraction`, default 0.25);
- reports parameter correlations among passing runs (`identifiability_warnings`) and
  provides a coverage check (`calipro coverage`) that measures how much of the acceptable
  space lies outside the final box. This addresses the paper's limitation that ranges are
  refined one parameter at a time;
- defaults to `find_hdr.m`'s densest-interval HDR (`method: hdr`), which produced the
  published Example 1. The Hyndman threshold HDR of `find_hdrcde.m` is available as
  `method: hdr_threshold`.
