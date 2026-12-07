"""End-to-end reproduction of Example 1 (predator-prey) from Joslyn et al. 2021."""
import shutil
from pathlib import Path

import yaml

from calipro import api

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "predator_prey"
TRUTH = {"alpha": (0.5, 0.7), "beta": (0.02, 0.035), "sigma": (0.6, 0.9), "delta": (0.02, 0.03)}


def test_predator_prey_reproduces_paper(tmp_path):
    work = tmp_path / "pp"
    shutil.copytree(EXAMPLE, work, ignore=shutil.ignore_patterns("calipro_runs"))
    cfg = yaml.safe_load((work / "calipro.yaml").read_text())
    cfg["sampling"]["n_samples"] = 300  # a little faster than the paper's 500
    (work / "calipro.yaml").write_text(yaml.safe_dump(cfg))

    smoke = api.validate(work / "calipro.yaml", smoke=True)
    assert smoke["ok"], smoke

    res = api.run(work / "calipro.yaml", quiet=True)
    assert res["status"] == "converged", res
    assert res["pass_fraction_by_iteration"][-1] > 0.9
    assert len(res["pass_fraction_by_iteration"]) <= 10
    for name, (lo, hi) in res["calibrated_ranges"].items():
        tlo, thi = TRUTH[name]
        assert lo < thi and hi > tlo, f"{name} range {lo}-{hi} misses data-generating range {tlo}-{thi}"
        assert (hi - lo) < 0.5 * (thi - tlo) + (thi - tlo), f"{name} did not narrow"
    assert Path(res["report"]).exists()
    s = api.sample(res["run_dir"], n=50)
    assert Path(s["file"]).exists() and s["ranges_used"] == "calibrated"


def test_stability_check_on_predator_prey(tmp_path):
    work = tmp_path / "pp"
    shutil.copytree(EXAMPLE, work, ignore=shutil.ignore_patterns("calipro_runs"))
    cfg = yaml.safe_load((work / "calipro.yaml").read_text())
    cfg["sampling"]["n_samples"] = 200
    (work / "calipro.yaml").write_text(yaml.safe_dump(cfg))
    res = api.run(work / "calipro.yaml", quiet=True)
    st = api.stability(res["run_dir"], repeats=1)
    assert len(st["repeats"]) == 2 and set(st["per_parameter"]) == set(TRUTH)
    for v in st["per_parameter"].values():
        assert 0.0 <= v["min_pairwise_overlap"] <= 1.0
        assert v["envelope"][0] <= v["boxes"][0][0] and v["envelope"][1] >= v["boxes"][0][1]
    assert "stability_check" in api.summarize(res["run_dir"]) and api.summarize(res["run_dir"])["stability_check"]
    assert "Stability check" in (Path(res["run_dir"]) / "report" / "report.md").read_text()
    again = api.stability(res["run_dir"], repeats=1)  # finished repeats are reused
    assert again["per_parameter"] == st["per_parameter"]
