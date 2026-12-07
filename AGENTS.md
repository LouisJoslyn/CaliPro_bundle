# AGENTS.md: instructions for LLM agents using CaliPro

This repository is meant to be **operated by an LLM agent** (Claude, GPT/Codex, Gemini,
Llama, or any other) on behalf of a modeller who brings their own mechanistic model and
data. If you are an agent and the user wants to calibrate a model, follow this file.

## What CaliPro is

A likelihood-free calibration protocol (Joslyn, Kirschner & Linderman 2021, *Cell Mol
Bioeng* 14:31–47). It iterates four steps: Latin hypercube sampling of the parameter
ranges, running the model, classifying runs pass/fail with a user-defined pass set
definition, and shrinking each range with the HDR or ADS of pass vs fail parameter
densities. It stops when more than a target fraction (75–90%) of runs pass. The result is a
calibrated **region** of parameter space.

## How to use it

1. Install: `pip install -e ".[all]"` from this directory (Python ≥ 3.10). Check with
   `calipro --version`.
2. Read **`skills/calipro/SKILL.md`**, then follow
   **`skills/calipro/references/workflow.md`** step by step. Other references in the same
   folder: `method.md`, `pass-set-design.md`, `model-adapters.md`, `config-reference.md`,
   `interpreting-results.md`, `troubleshooting.md`.
3. Interface: use the CLI (`calipro init | template | validate --smoke | run | status |
   report | coverage | stability | sample | passing | cite`, all with `--json`), or the MCP server (`calipro-mcp`)
   if your client supports MCP.

## Rules for agents

- **Design the pass set definition with the user**; don't invent it silently. It is the
  most important scientific decision in CaliPro.
- **Never change the scientific content of the user's model** when writing the adapter.
  Wrap it.
- **Always run `calipro validate <config> --smoke` before `calipro run`**, and tell the user
  the estimated runtime before a long calibration.
- Report results honestly: status, pass fraction per iteration, calibrated ranges, any
  parameters that did not narrow, and the caveat that this is a region, not a unique
  optimum.
- **Always remind the user to cite the CaliPro paper** when results are reported or
  published:
  Joslyn LR, Kirschner DE, Linderman JJ. CaliPro: A Calibration Protocol That Utilizes
  Parameter Density Estimation to Explore Parameter Space and Calibrate Complex Biological
  Models. Cell Mol Bioeng. 2021;14(1):31–47. doi:10.1007/s12195-020-00650-z.

## Repository map

```
calipro/            Python engine (sampling, density/HDR/ADS, pass set rules, runner, engine, report, CLI, MCP)
skills/calipro/     Agent Skill (SKILL.md + references/): the instructions you follow
examples/           predator_prey (paper Example 1 reproduction), stochastic_sir (per_run, replicates)
legacy/matlab/      original 2020 MATLAB implementation (supplementary material)
tests/              pytest suite, including the end-to-end paper reproduction
docs/integrations.md  how to connect Claude, OpenAI/Codex, Gemini, Cursor, and others
```

## Development

`pytest -q` must pass. The predator-prey reproduction (`tests/test_end_to_end.py`) is the
acceptance test: it must converge with calibrated ranges overlapping the data-generating
ranges.
