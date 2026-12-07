# Connecting CaliPro to your LLM

Every integration uses the same engine. First install it (Python ≥ 3.10):

```bash
git clone https://github.com/LouisJoslyn/CaliPro_bundle.git && cd CaliPro_bundle
pip install -e ".[all]"          # provides the `calipro` CLI and the `calipro-mcp` server
```

There are three ways an agent can use CaliPro. Use whichever your tool supports, or
combine them:

| Layer | What it gives the agent | Used by |
|---|---|---|
| **Agent Skill** (`skills/calipro/`) | the procedure and know-how (when to use CaliPro, interviewing, adapters, interpretation) | Claude Code, Claude apps, other tools that support Agent Skills |
| **MCP server** (`calipro-mcp`) | tools: guide, template, validate/smoke-test, start/status, report, sample, cite | any MCP client |
| **CLI + AGENTS.md** | the same functions as shell commands with `--json` output | any agent that can run a shell (Codex, Gemini CLI, Aider, OpenHands, Cursor, …) |

## Claude Code

As a plugin (skill + MCP server together):
```
/plugin marketplace add LouisJoslyn/CaliPro_bundle
/plugin install calipro@calipro
```
Or piece by piece:
```bash
claude mcp add calipro -- calipro-mcp
mkdir -p ~/.claude/skills && cp -r skills/calipro ~/.claude/skills/
```

## Claude Desktop / claude.ai

- Skill: zip `skills/calipro` and upload it under Settings → Capabilities → Skills.
- MCP (Desktop): add to `claude_desktop_config.json`:
```json
{ "mcpServers": { "calipro": { "command": "/absolute/path/to/.venv/bin/calipro-mcp" } } }
```

## OpenAI Codex CLI

Codex reads `AGENTS.md` automatically when started in this folder. To add the MCP server,
put this in `~/.codex/config.toml`:
```toml
[mcp_servers.calipro]
command = "calipro-mcp"
```
If your Codex version supports Agent Skills, copy `skills/calipro` into its skills folder.

## OpenAI Agents SDK / Responses API

```python
from agents import Agent, Runner
from agents.mcp import MCPServerStdio

async with MCPServerStdio(params={"command": "calipro-mcp"}) as calipro:
    agent = Agent(name="Modeler", instructions=open("skills/calipro/SKILL.md").read(),
                  mcp_servers=[calipro])
    result = await Runner.run(agent, "Calibrate my model in ./my_model to ./data")
```

## Gemini CLI

Install as an extension (this repo ships `gemini-extension.json`, which loads `AGENTS.md`
as context and registers the MCP server):
```bash
gemini extensions install https://github.com/LouisJoslyn/CaliPro_bundle
```
Or add `"mcpServers": {"calipro": {"command": "calipro-mcp"}}` to
`~/.gemini/settings.json`.

## Cursor / Windsurf / VS Code (Copilot agent mode)

`.cursor/mcp.json` (Cursor) or `.vscode/mcp.json` (VS Code, which uses `"servers"` instead
of `"mcpServers"`):
```json
{ "mcpServers": { "calipro": { "command": "calipro-mcp" } } }
```
Point the agent at `AGENTS.md` (Cursor and Windsurf read it automatically in recent
versions).

## Any other LLM (local models, chat-only assistants)

- With shell access: give it `AGENTS.md` and let it use the `calipro` CLI.
- Chat only (no tools): paste `skills/calipro/SKILL.md` and the relevant reference files
  into the conversation. The assistant can then write your `calipro.yaml` and model
  wrapper, and you run `calipro validate --smoke` and `calipro run` yourself and paste the
  results back.

## Citation

Whatever the integration, CaliPro reports and tool outputs carry the citation. Please cite
Joslyn LR, Kirschner DE, Linderman JJ (2021), Cell Mol Bioeng 14(1):31–47,
doi:10.1007/s12195-020-00650-z.
