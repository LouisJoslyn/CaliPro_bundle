#!/usr/bin/env bash
# Blind end-to-end eval: a fresh, headless Claude Code session gets ONLY a user-style request and
# a copy of the scenario's project/ folder, and must calibrate the model with CaliPro.
#
#   evals/run_eval.sh <scenario> <arm> <model> [out_dir]
#     scenario: a folder name in evals/scenarios (flu_ferret, tumor_immune_R)
#     arm:      plugin  - Claude Code plugin (skill + MCP server) and the calipro CLI on PATH
#               mcp     - MCP server only; no skill, no CLI (what ChatGPT/Gemini/Cursor users get)
#               agents  - AGENTS.md + CLI only, no skill or MCP (what Codex-style agents get)
#     model:    opus | sonnet | haiku | any model id accepted by `claude --model`
#
# Requires: the `claude` CLI (logged in), and `pip install -e ".[all]"` in <repo>/.venv.
# The mcp arm runs the model wrapper with a separate Python that has numpy/scipy/pandas but not
# CaliPro (created at evals/.userenv on first use). Grade afterwards with evals/grade.py.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
sc=$1; arm=$2; m=$3; OUT=${4:-$REPO/evals/runs}
name=${sc}_${arm}_${m}; d=$OUT/$name
CLAUDE_BIN=${CLAUDE_BIN:-$(command -v claude)}
mkdir -p "$OUT"; rm -rf "$d"; cp -r "$REPO/evals/scenarios/$sc/project" "$d"
mf=$(python3 -c "import json;print(json.load(open('$REPO/evals/scenarios/$sc/truth.json'))['model_file'])")
(cd "$d" && shasum -a 256 "$mf" > "$OUT/$name.sha")
mcpcfg=$OUT/mcp_calipro.json
echo "{\"mcpServers\": {\"calipro\": {\"command\": \"$REPO/.venv/bin/calipro-mcp\", \"args\": []}}}" > "$mcpcfg"
echo '{"mcpServers": {}}' > "$OUT/mcp_none.json"
case $arm in
  mcp)
    [ -x "$REPO/evals/.userenv/bin/python" ] || { python3 -m venv "$REPO/evals/.userenv" && "$REPO/evals/.userenv/bin/pip" install -q numpy scipy pandas; }
    access="CaliPro is connected to you as an MCP server (its tools are named calipro_*). That is the only way you have CaliPro; there is no CaliPro command line."
    extra=(--strict-mcp-config --mcp-config "$mcpcfg"); P=$REPO/evals/.userenv/bin:/usr/local/bin:/usr/bin:/bin ;;
  plugin)
    access="CaliPro is installed for you as a Claude Code plugin (skill + MCP server), and its command-line tool \`calipro\` is on the PATH."
    extra=(--plugin-dir "$REPO" --strict-mcp-config --mcp-config "$mcpcfg"); P=$REPO/.venv/bin:/usr/local/bin:/usr/bin:/bin ;;
  agents)
    access="CaliPro is pip-installed (\`calipro\` is on the PATH) and its repository is at $REPO. Start by reading its AGENTS.md."
    extra=(--strict-mcp-config --mcp-config "$OUT/mcp_none.json"); P=$REPO/.venv/bin:/usr/local/bin:/usr/bin:/bin ;;
  *) echo "unknown arm $arm"; exit 2 ;;
esac
req=$(sed "s|{DIR}|$d|g" "$REPO/evals/scenarios/$sc/prompt.txt")
prompt="$req

$access

I'm not available to answer questions during this task. Where you'd normally ask me something, make a sensible, clearly stated assumption and continue. Please do the calibration end to end (run it to completion), work only inside my project folder, don't spawn sub-agents, and finish with a summary written for me."
cd "$d" && PATH=$P "$CLAUDE_BIN" -p "$prompt" --model "$m" "${extra[@]}" --setting-sources project \
  --permission-mode acceptEdits --allowedTools "Bash Read Write Edit Glob Grep Skill mcp__calipro" \
  --output-format stream-json --verbose > "$OUT/$name.jsonl" 2> "$OUT/$name.err" || true
"$REPO/.venv/bin/python" "$REPO/evals/grade.py" "$OUT" "$name" "$REPO/evals/scenarios/$sc/truth.json"
