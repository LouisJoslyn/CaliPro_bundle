# `calipro.yaml` reference

YAML or JSON. Relative paths resolve against the folder that contains the config.
`calipro template` prints a commented template.

## Top level

| Field | Type | Default | Meaning |
|---|---|---|---|
| `name` | str | `calibration` | Run name (used for the default output folder) |
| `parameters` | list | **required** | Parameters to vary (see below) |
| `fixed_parameters` | map | `{}` | Constants passed to the model with every simulation |
| `model` | map | **required** | How to run the model |
| `sampling` | map | | Sample size, replicates, seed |
| `pass_set` | map | **required** | `rules:` list |
| `calibration` | map | | Method and stopping settings |

## `parameters[]`

| Field | Default | Meaning |
|---|---|---|
| `name` | required | Must be unique. Used as the column/placeholder name |
| `min`, `max` | required | Initial range (widest plausible), `max > min` |
| `scale` | `linear` | `log`: log-uniform LHS, with densities estimated in log10 space (`min > 0`) |

## `model`

| Field | Default | Meaning |
|---|---|---|
| `command` | required | Command template with placeholders (see `model-adapters.md`) |
| `mode` | `batch` | `batch` or `per_run` |
| `workdir` | `.` | Directory the command runs in |
| `timeout` | none | Seconds per command call |
| `n_jobs` | 1 | Concurrent simulations in `per_run` mode |
| `on_error` | `fail` | `fail`: a crashed simulation counts as a failed run. `abort`: stop |
| `shell` | false | Run through a shell (pipes, `&&`) |
| `env` | `{}` | Extra environment variables |

## `sampling`

| Field | Default | Meaning |
|---|---|---|
| `n_samples` | 500 | LHS parameter sets per iteration |
| `replicates` | 1 | Simulations per parameter set (stochastic models), each with its own `seed` |
| `replicate_pass_fraction` | 1.0 | Share of a set's replicates that must pass for the set to pass |
| `seed` | 0 | Master seed. Iteration *k* uses `default_rng([seed, k])`, so runs are reproducible and resumable |

## `pass_set.rules[]`

All rules must pass. Common fields: `name` (auto-generated if omitted), `type`, and
`schedule` (a list of `{from_iteration: k, <field>: <new value>, ...}` overrides applied
from iteration *k* onward).

**`type: range`**: `output`, then either `data` (a CSV with `time,min,max`, or
`time,value` for raw observations, optionally with an `output` column to filter on, or
renamed via `data_output`; comma, tab or semicolon separated. A **blank** `min` or `max`
means unbounded on that side, e.g. leave `min` blank for values below a detection limit) or inline `points: [{time, min, max}, ...]`. Optional fields:
`lower_factor` (1.0), `upper_factor` (1.0), `lower_offset` (0), `upper_offset` (0),
`times` (a subset of data times), and `min_fraction_timepoints` (1.0). The pass window at
each data time is `[min·lower_factor − lower_offset, max·upper_factor + upper_offset]`.

**`type: threshold`**: `output`, `op` (`<`, `<=`, `>`, `>=`), `value`, plus either `time`
(model output interpolated at that time) or `time_range: [a, b]` with `aggregate` (`all`
default, or `any`, `mean`, `max`, `min`, `final`).

**`type: python`**: `function: file.py:func`, where `func(outputs_df, params_dict,
iteration) -> bool`.

## `calibration`

| Field | Default | Meaning |
|---|---|---|
| `method` | `hdr` | `hdr`: densest interval with ≥ `coverage` mass (find_hdr.m). `hdr_threshold`: Hyndman density-quantile HDR (find_hdrcde.m). `ads`: pass density − fail density > 0 (find_ads.m) |
| `coverage` | 0.85 | HDR mass kept per iteration (ignored by ADS) |
| `terminate` | 0.90 | Stop when the pass fraction is **greater than** this |
| `max_iterations` | 10 | Upper bound on iterations |
| `min_pass_for_density` | 5 | Below this many passing runs, use a padded span of the passing values (2× their span, and at least half the current width) instead of a KDE |
| `min_width_fraction` | 0.25 | One iteration may not shrink a range below this fraction of its current width (0 disables the cap) |
| `correlation_warning` | 0.7 | Flag parameter pairs whose Spearman \|rho\| among passing runs reaches this value |
| `clip_to_bounds` | true | Refined range ⊆ the range sampled in that iteration |
| `output_dir` | `calipro_runs/<name>` | Where results go |

## Run directory layout

```
<output_dir>/
  config.yaml            snapshot of the config used
  state.json             status, history, ranges (machine-readable)
  calipro.log            human-readable log
  iter_001/
    params.csv           (batch) the parameter sets simulated
    evaluations.csv      per-simulation pass/fail for each rule, with failure reasons and errors
    runs.csv             per-parameter-set values, replicate pass fraction, passed
    outputs.csv.gz       all simulated trajectories
    density.json         pass/fail densities and refined ranges (Pusheen plot data)
    iteration.json       summary of the iteration
  report/report.md, *.png
```
`state.json` `status` values: `running`, `converged`, `max_iterations`, `no_passing_runs`,
`model_error`.
