# Connecting a model: the command adapter

CaliPro runs the user's model through a shell command, so it works with models in any
language and on any simulator. Write a thin wrapper and never change the model's science.

## Choosing a mode

| | `batch` | `per_run` |
|---|---|---|
| Calls | 1 command per iteration | 1 command per simulation (`n_jobs` concurrent) |
| Input | `{params_file}`: CSV, one row per simulation | `{params_json}`: JSON for one simulation, plus each parameter as a `{name}` placeholder |
| Output | `{outputs_file}`: CSV with an `eval_id` column | `{output_file}`: CSV for one simulation |
| Good for | fast ODE/PDE models (loop in one process); scripts that submit cluster jobs and wait | ABMs and stochastic simulators that take one parameter set per invocation |

### Input columns

`params.csv` (batch) and `params.json` (per_run) both contain:
`eval_id` (unique per simulation), `run_id` (parameter-set index), `replicate`
(0..replicates−1), `seed` (use it to seed the RNG of stochastic models), every varied
parameter, and every `fixed_parameters` entry.

### Output format

Wide (preferred):
```
time,prey,predator          # per_run
eval_id,time,prey,predator  # batch
```
or long: `time,output,value` (per_run) / `eval_id,time,output,value` (batch).
Column names must match the `output:` names used in the pass set rules. Times may be any
grid; CaliPro interpolates to the data times.

### Placeholders and environment

- Placeholders: `{python}` (the interpreter running CaliPro, or `$CALIPRO_PYTHON` if set), `{params_file}`,
  `{outputs_file}`, `{iter_dir}`, `{iteration}`, `{n_evals}` (batch); `{params_json}`,
  `{output_file}`, `{eval_dir}`, `{eval_id}`, `{run_id}`, `{replicate}`, `{seed}`, and
  `{<parameter name>}` (per_run).
- The same values are exported as environment variables, e.g. `CALIPRO_PARAMS_FILE`,
  `CALIPRO_OUTPUTS_FILE`, `CALIPRO_PARAMS_JSON`, `CALIPRO_OUTPUT_FILE`, `CALIPRO_SEED`.
- The command is tokenised with shell quoting rules and run without a shell. Set
  `shell: true` for pipes, `&&`, or redirects; values are then shell-quoted.
- Logs: `iter_NNN/model.log` (batch) or `iter_NNN/runs/eval_NNNNNN/model.log` (per_run).
- A non-zero exit code, a timeout, or a missing output file marks that simulation as an
  error. With `on_error: fail` (the default) it counts as a failed run; with
  `on_error: abort`, calibration stops.

## Templates

### Python (batch)
```python
import argparse, pandas as pd
ap = argparse.ArgumentParser(); ap.add_argument("--params"); ap.add_argument("--out"); a = ap.parse_args()
rows = []
for p in pd.read_csv(a.params).to_dict("records"):
    t, y = my_model(p["k1"], p["k2"])              # the user's existing function
    rows.append(pd.DataFrame({"eval_id": p["eval_id"], "time": t, "cells": y}))
pd.concat(rows).to_csv(a.out, index=False)
```
`command: "{python} wrapper.py --params {params_file} --out {outputs_file}"`

### MATLAB (batch)
```matlab
function calipro_wrapper(paramsFile, outFile)
T = readtable(paramsFile); out = [];
for i = 1:height(T)
    p = [T.alpha(i) T.beta(i) T.sigma(i) T.delta(i)];
    [t, y] = ode15s(@(t,y) lhs_ode_predator_prey_ode_c(t, y, p), 0:20, [30 5.5]);
    out = [out; repmat(T.eval_id(i), numel(t), 1) t y*1000];
end
writetable(array2table(out, 'VariableNames', {'eval_id','time','prey','predator'}), outFile);
end
```
`command: "matlab -batch \"calipro_wrapper('{params_file}','{outputs_file}')\""`
Starting MATLAB takes seconds, so use batch mode and keep the loop inside MATLAB. Use
`parfor` for parallelism.

### R (per_run)
```r
args <- commandArgs(trailingOnly = TRUE)
p <- jsonlite::fromJSON(args[1]); set.seed(p$seed)
res <- my_model(p$k1, p$k2)                        # data.frame(time=..., cells=...)
write.csv(res, args[2], row.names = FALSE)
```
`command: "Rscript wrapper.R {params_json} {output_file}"`

### Compiled ABM / simulator binary with its own config format (per_run)
Write a small script that turns `params.json` into the simulator's input file, runs the
binary in `{eval_dir}`, and converts its output to `time,<outputs>` CSV:
`command: "bash run_one.sh {params_json} {eval_dir} {output_file}"`, with `n_jobs` set to
the number of cores.

### NetLogo (per_run, headless)
Use NetLogo's `--headless` BehaviorSpace runs with `--setup-file` generated from
`params.json`, or the `pynetlogo` package inside a Python wrapper. Convert the table output
to `time,<reporter names>`.

### HPC clusters (batch)
The batch command can be a script that splits `params.csv` into job-array chunks, submits
them (`sbatch --wait`, `qsub -sync y`), then concatenates the chunk outputs into
`{outputs_file}`. Set `timeout` generously or to `null`. If the session dies, rerun with
`--resume` to continue from the last completed iteration.

## Before a full run

Always run `calipro validate calipro.yaml --smoke`. It runs two simulations and shows the
outputs found, the outputs the rules expect, each rule's verdict and reason, and the
per-simulation timing.

## Which Python is `{python}`?

`{python}` is the interpreter running CaliPro. If CaliPro was installed in an isolated
environment (for example via `uvx`, as the Claude Code plugin and Gemini extension do),
that interpreter only has CaliPro's own dependencies (numpy, pandas, scipy, matplotlib).
If the model needs other packages, either write the full path to the right interpreter in
`command` (e.g. `/path/to/venv/bin/python wrapper.py ...`) or set the environment variable
`CALIPRO_PYTHON` to it. The smoke test (`calipro validate --smoke`) catches this: an
`ImportError` in the model log means the wrong interpreter.
