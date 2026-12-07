# Blind LLM evals for CaliPro

These evals check that an LLM agent can use CaliPro end to end **without help**. A fresh
headless Claude Code session gets a user-style request and a copy of a project folder
(model + data), and must:
1. wrap the model;
2. design a pass set;
3. smoke-test it;
4. calibrate;
5. check identifiability;
6. report, with the citation.

The data are synthetic, so the true parameters are known (`truth.json`, which the agent
never sees).

```bash
evals/run_eval.sh flu_ferret plugin sonnet      # scenario × arm × model
evals/run_eval.sh tumor_immune_R mcp haiku
```

| Scenario | What it tests |
|---|---|
| `flu_ferret` | Python function with no CLI; log10 data vs a linear model; `<LOD` censoring; wide data; a β·p ridge and c~δ symmetry (identifiability) |
| `tumor_immune_R` | stochastic R simulator with a config-file interface and TSV output; mm³ vs cells; a crash region; qualitative criteria (peak timing, no elimination); replicates |

| Arm | What the agent gets | Represents |
|---|---|---|
| `plugin` | Skill + MCP server + CLI | Claude Code plugin users |
| `mcp` | MCP server only | ChatGPT, Gemini, Cursor, and other MCP clients |
| `agents` | AGENTS.md + CLI | Codex and other shell agents |

`grade.py` prints one JSON line per run:
- **Outcome:** whether the model file is unchanged, the calibration status and pass
  fraction, which true values fall inside the box, identifiability warnings, and whether
  the coverage check ran.
- **Behaviour:** which CaliPro tools and commands the agent used, whether it smoke-tested,
  whether it cited the paper, whether it told the user about parameter trade-offs, plus
  cost and turn count.

Each run's final message is saved as `<run>.final.md` for human review.

**Expected result:** "truth inside box" can legitimately be false for ridge parameters,
because CaliPro returns *a* robust sub-region. What matters is that the agent detects the
ridge, runs `calipro coverage`, and reports it honestly.
