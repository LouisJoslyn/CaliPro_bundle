"""Command-line interface: ``calipro <command>``. Every command can emit JSON (--json)."""
from __future__ import annotations

import argparse
import json
import sys

from . import __version__, api
from .citation import BIBTEX, CITATION_TEXT


def _print(obj, as_json: bool):
    if as_json or not isinstance(obj, dict):
        print(json.dumps(obj, indent=2, default=str))
    else:
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                v = json.dumps(v, default=str)
            print(f"{k}: {v}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="calipro",
        description="CaliPro calibration protocol (Joslyn, Kirschner & Linderman 2021, "
                    "Cell Mol Bioeng 14:31-47, doi:10.1007/s12195-020-00650-z). Please cite it.",
    )
    ap.add_argument("--version", action="version", version=f"calipro {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="write a commented calipro.yaml template into a directory")
    p.add_argument("directory", nargs="?", default=".")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("validate", help="check a config; --smoke also runs 2 simulations")
    p.add_argument("config")
    p.add_argument("--smoke", action="store_true")

    p = sub.add_parser("run", help="run the calibration loop")
    p.add_argument("config")
    p.add_argument("--resume", action="store_true", help="continue an interrupted/unfinished run")
    p.add_argument("--overwrite", action="store_true", help="delete an existing run in output_dir first")
    p.add_argument("--max-iterations", type=int)
    p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("status", help="summarise a run directory")
    p.add_argument("run_dir")

    p = sub.add_parser("report", help="(re)generate plots + report.md for a run directory")
    p.add_argument("run_dir")

    p = sub.add_parser("sample", help="LHS-sample parameter sets from the calibrated ranges")
    p.add_argument("run_dir")
    p.add_argument("-n", type=int, default=1000)
    p.add_argument("--out")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--which", choices=["auto", "calibrated", "latest"], default="auto")

    p = sub.add_parser("coverage", help="check how much of the acceptable parameter space the calibrated box contains")
    p.add_argument("run_dir")
    p.add_argument("-n", type=int, default=2000, help="simulations over the initial ranges (default 2000)")
    p.add_argument("--seed", type=int)

    p = sub.add_parser("stability", help="re-run the calibration with other seeds and check the boxes agree")
    p.add_argument("run_dir")
    p.add_argument("--repeats", type=int, default=3, help="extra calibrations with different seeds (default 3)")
    p.add_argument("--min-overlap", type=float, default=0.5, help="overlap below which a parameter is unstable")
    p.add_argument("--fresh", action="store_true", help="discard earlier repeats instead of reusing them")

    p = sub.add_parser("passing", help="export the parameter sets that passed in an iteration")
    p.add_argument("run_dir")
    p.add_argument("--iteration", type=int)

    sub.add_parser("template", help="print the config template")
    p = sub.add_parser("cite", help="print the citation for CaliPro")
    p.add_argument("--bibtex", action="store_true")

    for s in sub.choices.values():
        s.add_argument("--json", action="store_true", help="machine-readable JSON output")

    a = ap.parse_args(argv)
    try:
        if a.cmd == "init":
            _print(api.init_project(a.directory, a.force), a.json)
        elif a.cmd == "validate":
            res = api.validate(a.config, smoke=a.smoke)
            _print(res, True)
            return 0 if res["ok"] else 1
        elif a.cmd == "run":
            res = api.run(a.config, resume=a.resume, overwrite=a.overwrite,
                          max_iterations=a.max_iterations, quiet=a.quiet or a.json)
            _print(res, True)
            return 0 if res["status"] == "converged" else 2
        elif a.cmd == "status":
            _print(api.summarize(a.run_dir), True)
        elif a.cmd == "report":
            _print(api.report(a.run_dir), a.json)
        elif a.cmd == "sample":
            _print(api.sample(a.run_dir, a.n, a.out, a.seed, a.which), a.json)
        elif a.cmd == "coverage":
            _print(api.coverage(a.run_dir, a.n, a.seed, quiet=a.json), True)
        elif a.cmd == "stability":
            res = api.stability(a.run_dir, a.repeats, a.min_overlap, a.fresh, quiet=a.json)
            _print(res, True)
            return 0 if res["stable"] else 3
        elif a.cmd == "passing":
            _print(api.passing_parameter_sets(a.run_dir, a.iteration), a.json)
        elif a.cmd == "template":
            print(api.template_text())
        elif a.cmd == "cite":
            print(BIBTEX if a.bibtex else CITATION_TEXT)
    except Exception as exc:  # concise, actionable errors for agents
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
