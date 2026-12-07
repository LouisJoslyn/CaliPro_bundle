# CaliPro_bundle: CaliPro for LLM agents

> **This bundle is built for LLM agents to use.** Bring your own LLM (Claude, ChatGPT/Codex,
> Gemini, a local model, …), your own mechanistic model (ODE, PDE, agent-based, stochastic;
> in any language), and your own data. The agent follows the included instructions to
> calibrate your model with **CaliPro**.

## 📌 Please cite

If you use CaliPro, through an LLM agent or directly, **please cite the paper**:

> Joslyn LR, Kirschner DE, Linderman JJ. **CaliPro: A Calibration Protocol That Utilizes
> Parameter Density Estimation to Explore Parameter Space and Calibrate Complex Biological
> Models.** *Cellular and Molecular Bioengineering.* 2021;14(1):31–47.
> doi:[10.1007/s12195-020-00650-z](https://doi.org/10.1007/s12195-020-00650-z).
> PMCID: [PMC7878626](https://pmc.ncbi.nlm.nih.gov/articles/PMC7878626/). PMID: 33643465.

```bibtex
@article{joslyn2021calipro,
  title   = {{CaliPro}: A Calibration Protocol That Utilizes Parameter Density Estimation to Explore Parameter Space and Calibrate Complex Biological Models},
  author  = {Joslyn, Louis R. and Kirschner, Denise E. and Linderman, Jennifer J.},
  journal = {Cellular and Molecular Bioengineering},
  year    = {2021}, volume = {14}, number = {1}, pages = {31--47},
  doi     = {10.1007/s12195-020-00650-z}
}
```
(`calipro cite --bibtex` prints this; `CITATION.cff` gives GitHub a "Cite this repository"
button.)

**Agents:** remind the user of this citation whenever you report or save CaliPro results.

---

## What CaliPro does

Calibrating a complex biological model usually means finding parameter values that make it
reproduce data. Often the data are ranges from several studies, sparse points, or
qualitative outcomes, and there is no likelihood to optimise. CaliPro does not hunt for a
single best fit. It finds the **region of parameter space** in which the model robustly
reproduces the data:

```
initial ranges ─► Latin hypercube sample ─► run model ─► pass/fail vs data (pass set definition)
      ▲                                                               │
      └──── shrink each range: HDR of pass densities, or ADS (pass − fail) ◄┘
                    until > 75–90% of runs pass  ─►  calibrated parameter space
```

It resembles ABC (approximate Bayesian computation) in being likelihood-free and
rejection-based. It differs by iteratively *narrowing a sampling box* with density
estimation and by working from a binary pass set definition. The paper and
[`method.md`](https://github.com/LouisJoslyn/CaliPro_bundle/blob/main/skills/calipro/references/method.md) cover the details.

## What's in the bundle

| Piece | For |
|---|---|
| [`AGENTS.md`](https://github.com/LouisJoslyn/CaliPro_bundle/blob/main/AGENTS.md) | entry point for any coding agent |
| [`skills/calipro/`](https://github.com/LouisJoslyn/CaliPro_bundle/blob/main/skills/calipro/SKILL.md) | Agent Skill: the step-by-step procedure, pass set interview, model adapters, interpretation, troubleshooting |
| `calipro` (Python package) | the engine: LHS, KDE/HDR/ADS (ports of the original MATLAB), pass set rules, model runner, reports |
| `calipro` CLI | `init · template · validate --smoke · run · status · report · coverage · stability · sample · passing · cite` |
| `calipro-mcp` | MCP server exposing the same functions as tools to any MCP client |
| `.claude-plugin/`, `.mcp.json`, `gemini-extension.json` | one-step install for Claude Code and Gemini CLI |
| [`docs/integrations.md`](https://github.com/LouisJoslyn/CaliPro_bundle/blob/main/docs/integrations.md) | setup for Claude, OpenAI (Codex, Agents SDK), Gemini, Cursor/VS Code, others |
| `examples/predator_prey/` | reproduction of the paper's Example 1 |
| `examples/stochastic_sir/` | stochastic model: per-run mode, replicates, log scales, custom rules |
| `legacy/matlab/` | the original 2020 MATLAB implementation (supplementary material) |

## Quick start

```bash
git clone https://github.com/LouisJoslyn/CaliPro_bundle.git && cd CaliPro_bundle
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[all]"
cd examples/predator_prey
calipro validate calipro.yaml --smoke
calipro run calipro.yaml
open calipro_runs/predator_prey/report/report.md
```

Then connect your LLM ([`docs/integrations.md`](https://github.com/LouisJoslyn/CaliPro_bundle/blob/main/docs/integrations.md)) and ask it something
like:

> "Use CaliPro to calibrate my model in `./my_model` to the data in `./data`."

The agent will ask you about your model, data, and parameter ranges. It will design the
pass set definition with you, wrap your model as a command, smoke-test it, run the
calibration, and explain the report.

## Bring your own model

CaliPro calls your model through a shell command, so anything runnable works: Python, R,
MATLAB, Julia, C++, Java ABMs, NetLogo, or cluster job scripts. The model reads parameter
values from a CSV/JSON file that CaliPro writes, and writes its outputs as CSV
(`time,<output1>,<output2>,…`). [`model-adapters.md`](https://github.com/LouisJoslyn/CaliPro_bundle/blob/main/skills/calipro/references/model-adapters.md)
has templates.

## Reproducing the paper (Example 1, predator–prey)

`examples/predator_prey` uses the supplementary data and the original settings: 500 LHS
samples per iteration, HDR with coverage 0.85, termination at 90%, and pass windows of 2×
the data range for iterations 1–2 and 1.25× from iteration 3. A typical run (seed 2020):

| iteration | 1 | 2 | 3 (tightened) | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| runs passing | 1.8% | 27% | 9.6% | 39% | 74% | **94% ✓** |

| parameter | initial | calibrated (this bundle) | paper (Table 1) | data-generating |
|---|---|---|---|---|
| alpha | 0.1–0.9 | 0.54–0.67 | 0.53–0.66 | 0.5–0.7 |
| beta | 0.01–0.1 | 0.030–0.044 | 0.03–0.042 | 0.02–0.035 |
| sigma | 0.1–0.99 | 0.71–0.86 | 0.70–0.88 | 0.6–0.9 |
| delta | 0.001–0.1 | 0.021–0.028 | 0.02–0.027 | 0.02–0.03 |

## Relation to the original MATLAB code

The density routines are ports of `ks_density_twice.m`, `find_hdr.m`, `find_hdrcde.m`, and
`find_ads.m`, and the sampler ports `lhs_ode_unif_new.m`. The code generalises to any
number of parameters and outputs and to any modelling language. It adds log-scale
sampling, stochastic replicates, scheduled pass criteria, and reports. A few small
deviations from the MATLAB code are listed in
[`method.md`](https://github.com/LouisJoslyn/CaliPro_bundle/blob/main/skills/calipro/references/method.md#differences-between-this-implementation-and-the-2020-matlab-code).

## Development

```bash
pip install -e ".[dev]"
pytest -q          # includes the end-to-end paper reproduction (~15 s)
```

## License

MIT (see [`LICENSE`](https://github.com/LouisJoslyn/CaliPro_bundle/blob/main/LICENSE)). Please cite the paper above in scholarly work.
