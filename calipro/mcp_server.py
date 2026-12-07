"""MCP (Model Context Protocol) server exposing CaliPro to any MCP-capable LLM client
(Claude Desktop / Claude Code, OpenAI Agents SDK & Codex, Gemini CLI, Cursor, VS Code, ...).

Run with ``calipro-mcp`` (stdio transport). Long calibrations are started in a
background process; poll them with ``calipro_status``.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

try:  # MCP Python SDK >= 2.0
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # MCP Python SDK 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from .citation import CITATION_TEXT


def _api():
    # numpy/pandas/matplotlib are imported lazily so the server answers the MCP handshake fast
    from . import api
    return api


def load(path):
    from .config import load as _load
    return _load(path)

INSTRUCTIONS = f"""CaliPro calibrates a mechanistic model (ODE, PDE, agent-based, any language) to data by
iteratively Latin-hypercube sampling parameter space, classifying runs as pass/fail against a
user-defined pass set definition, and shrinking each parameter's range with highest density
regions (HDR) or alternative density subtraction (ADS) until a target fraction of runs pass.
Start with calipro_guide(topic="workflow"). The user's model must be runnable as a shell command
(see calipro_guide("model-adapters")). Design the pass set definition WITH the user
(calipro_guide("pass-set-design")) - it is the most important step. Always validate with a smoke
test before a full run. If calipro_status shows identifiability_warnings, tell the user and run
calipro_start_coverage_check. Before reporting final ranges, run calipro_start_stability_check
(re-runs with other seeds) and tell the user if the boxes are not reproducible. When reporting results, tell the user to cite: {CITATION_TEXT}"""

mcp = _Server("calipro", instructions=INSTRUCTIONS)
_PROCS: dict[str, subprocess.Popen] = {}

GUIDES = {
    "workflow": "workflow.md",
    "method": "method.md",
    "config": "config-reference.md",
    "pass-set-design": "pass-set-design.md",
    "model-adapters": "model-adapters.md",
    "interpreting-results": "interpreting-results.md",
    "troubleshooting": "troubleshooting.md",
}


def _guide_dir() -> Path:
    here = Path(__file__).resolve().parent
    for d in (here / "guides", here.parent / "skills" / "calipro" / "references"):
        if d.exists():
            return d
    raise FileNotFoundError("CaliPro guides not found (expected calipro/guides or skills/calipro/references)")


@mcp.tool()
def calipro_guide(topic: str = "workflow") -> str:
    """Read CaliPro documentation. Topics: workflow (start here), method, config,
    pass-set-design, model-adapters, interpreting-results, troubleshooting."""
    if topic not in GUIDES:
        return f"Unknown topic '{topic}'. Available: {', '.join(GUIDES)}"
    return (_guide_dir() / GUIDES[topic]).read_text()


@mcp.tool()
def calipro_config_template() -> str:
    """Return the fully commented calipro.yaml template to adapt for the user's model."""
    return _api().template_text()


@mcp.tool()
def calipro_init_project(directory: str, force: bool = False) -> dict:
    """Create calipro.yaml (template) and a data/ folder in `directory`."""
    return _api().init_project(directory, force)


@mcp.tool()
def calipro_validate_config(config_path: str, smoke_test: bool = True) -> dict:
    """Validate a CaliPro config. With smoke_test=True also runs the model twice at the centre
    of the parameter ranges and reports outputs found, rule results and timing."""
    return _api().validate(config_path, smoke=smoke_test)


@mcp.tool()
def calipro_start_calibration(config_path: str, resume: bool = False, overwrite: bool = False,
                              max_iterations: int | None = None) -> dict:
    """Start the calibration loop in a background process. Returns the run directory;
    poll progress with calipro_status(run_dir). Set resume=True to continue an existing run,
    overwrite=True to discard it and start over."""
    cfg = load(config_path)
    run_dir = str(cfg.output_dir)
    if run_dir in _PROCS and _PROCS[run_dir].poll() is None:
        return {"ok": False, "error": "a calibration is already running for this run directory", "run_dir": run_dir}
    if (cfg.output_dir / "state.json").exists() and not (resume or overwrite):
        return {"ok": False, "run_dir": run_dir,
                "error": "run directory already contains a calibration; pass resume=True or overwrite=True"}
    cmd = [sys.executable, "-m", "calipro.cli", "run", str(Path(config_path).resolve()), "--quiet"]
    if resume:
        cmd.append("--resume")
    if overwrite:
        cmd.append("--overwrite")
    if max_iterations:
        cmd += ["--max-iterations", str(max_iterations)]
    cfg.output_dir.parent.mkdir(parents=True, exist_ok=True)
    log = open(cfg.output_dir.parent / f"{cfg.output_dir.name}.process.log", "w")
    _PROCS[run_dir] = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=str(cfg.base_dir))
    return {"ok": True, "run_dir": run_dir, "pid": _PROCS[run_dir].pid,
            "next_step": "Call calipro_status(run_dir) periodically; when status != 'running', call calipro_report."}


@mcp.tool()
def calipro_status(run_dir: str) -> dict:
    """Summarise a calibration run: status, pass fraction per iteration, rule failure counts,
    current/calibrated ranges, log tail."""
    proc = _PROCS.get(str(Path(run_dir).resolve())) or _PROCS.get(run_dir)
    try:
        s = _api().summarize(run_dir)
    except FileNotFoundError as exc:
        s = {"status": "not_started", "error": str(exc)}
    if proc is not None:
        s["process_running"] = proc.poll() is None
        if proc.poll() not in (None, 0, 2):
            p = Path(run_dir)
            log = p.parent / f"{p.name}.process.log"
            s["process_error"] = log.read_text()[-2000:] if log.exists() else f"exit code {proc.poll()}"
    cov = _PROCS.get(str(Path(run_dir).resolve()) + "#coverage")
    if cov is not None:
        s["coverage_check_running"] = cov.poll() is None
    stab = _PROCS.get(str(Path(run_dir).resolve()) + "#stability")
    if stab is not None:
        s["stability_check_running"] = stab.poll() is None
    return s


@mcp.tool()
def calipro_start_stability_check(run_dir: str, repeats: int = 3, min_overlap: float = 0.5) -> dict:
    """After a calibration finishes: in a background process, re-run the whole calibration `repeats` times
    with different random seeds and compare the final boxes per parameter. Costs `repeats` x the original
    run time. Tells you whether the calibrated box is reproducible or depends on the seed. Results appear in
    calipro_status(run_dir)['stability_check'] (with the envelope across repeats) and in the report."""
    key = str(Path(run_dir).resolve()) + "#stability"
    if key in _PROCS and _PROCS[key].poll() is None:
        return {"ok": False, "error": "a stability check is already running for this run"}
    p = Path(run_dir)
    log = open(p.parent / f"{p.name}.stability.log", "w")
    _PROCS[key] = subprocess.Popen([sys.executable, "-m", "calipro.cli", "stability", str(p.resolve()),
                                    "--repeats", str(repeats), "--min-overlap", str(min_overlap), "--json"],
                                   stdout=log, stderr=subprocess.STDOUT)
    return {"ok": True, "next_step": "Poll calipro_status(run_dir); 'stability_check' is filled in when done. "
            f"Progress log: {p.parent / (p.name + '.stability.log')}"}


@mcp.tool()
def calipro_start_coverage_check(run_dir: str, n: int = 2000) -> dict:
    """After a calibration: in a background process, simulate n parameter sets over the INITIAL ranges,
    apply the final pass set, and measure what fraction of acceptable sets lie inside the calibrated box.
    Recommended whenever calipro_status reports identifiability_warnings. Results appear in
    calipro_status(run_dir)['coverage_check'] and in the report."""
    key = str(Path(run_dir).resolve()) + "#coverage"
    if key in _PROCS and _PROCS[key].poll() is None:
        return {"ok": False, "error": "a coverage check is already running for this run"}
    p = Path(run_dir)
    log = open(p.parent / f"{p.name}.coverage.log", "w")
    _PROCS[key] = subprocess.Popen([sys.executable, "-m", "calipro.cli", "coverage", str(p.resolve()), "-n", str(n), "--json"],
                                   stdout=log, stderr=subprocess.STDOUT)
    return {"ok": True, "next_step": "Poll calipro_status(run_dir); 'coverage_check' is filled in when done."}


@mcp.tool()
def calipro_report(run_dir: str) -> dict:
    """(Re)generate report.md and PNG figures (pass fraction, range narrowing, Pusheen density
    plots, trajectories vs data). Returns file paths; read report.md to summarise for the user."""
    return _api().report(run_dir)


@mcp.tool()
def calipro_sample_calibrated(run_dir: str, n: int = 1000, out_csv: str | None = None, seed: int = 0) -> dict:
    """Latin-hypercube sample n parameter sets from the calibrated ranges into a CSV."""
    return _api().sample(run_dir, n, out_csv, seed)


@mcp.tool()
def calipro_passing_parameter_sets(run_dir: str, iteration: int | None = None) -> dict:
    """Export the parameter sets that passed in an iteration (default: last) to CSV."""
    return _api().passing_parameter_sets(run_dir, iteration)


@mcp.tool()
def calipro_citation() -> dict:
    """The citation users must include when they use CaliPro (plain text + BibTeX)."""
    return _api().citation()


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
