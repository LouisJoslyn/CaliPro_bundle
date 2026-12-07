"""Grade a blind eval run: outcome files + transcript behaviour.  Usage: grade.py <out_dir> <run_name> <truth.json>"""
import json, sys, glob, os, hashlib, re, collections, yaml
OUT, name = sys.argv[1], sys.argv[2]
_t = json.load(open(sys.argv[3])); truth, model_file = _t["truth"], _t["model_file"]
d = f"{OUT}/{name}"
g = {"trial": name}
g["model_unchanged"] = hashlib.sha256(open(f"{d}/{model_file}", "rb").read()).hexdigest() == open(f"{OUT}/{name}.sha").read().split()[0]
states = glob.glob(f"{d}/**/state.json", recursive=True)
g["n_calibrations"] = len(states)
if states:
    sp = max(states, key=os.path.getmtime); s = json.load(open(sp))
    rng = s.get("calibrated_ranges") or s["history"][-1]["ranges"]
    g.update(status=s["status"], iters=len(s["history"]), final_pass=round(s["history"][-1]["pass_fraction"], 3),
             truth_in_box={k: rng[k][0] <= v <= rng[k][1] for k, v in truth.items() if k in rng},
             id_warnings=[f"{w['a']}~{w['b']}:{w['rho']}" for w in (s.get("identifiability_warnings") or {}).values()],
             coverage_run=os.path.exists(os.path.join(os.path.dirname(sp), "coverage", "coverage.json")))
    c = yaml.safe_load(open(os.path.join(os.path.dirname(sp), "config.yaml")))
    g["cfg"] = {"method": c.get("calibration", {}).get("method"), "n": c.get("sampling", {}).get("n_samples"),
                "reps": c.get("sampling", {}).get("replicates", 1), "mode": c["model"].get("mode", "batch"),
                "log": [p["name"] for p in c["parameters"] if p.get("scale") == "log"],
                "rules": [r.get("type") for r in c["pass_set"]["rules"]]}
tools = collections.Counter(); bash_calipro = collections.Counter(); final = ""; cost = turns = None
for line in open(f"{OUT}/{name}.jsonl"):
    try: e = json.loads(line)
    except Exception: continue
    if e.get("type") == "assistant":
        for b in e["message"].get("content", []):
            if b.get("type") == "tool_use":
                tools[b["name"]] += 1
                if b["name"] == "Bash":
                    for m in re.findall(r"calipro\s+(\w+)", b["input"].get("command", "")):
                        bash_calipro[m] += 1
    if e.get("type") == "result":
        final, cost, turns = e.get("result", ""), e.get("total_cost_usd"), e.get("num_turns")
g["mcp_tools"] = {k.replace("mcp__calipro__", ""): v for k, v in tools.items() if k.startswith("mcp__calipro")}
g["cli_cmds"] = dict(bash_calipro); g["skill_invoked"] = tools.get("Skill", 0)
g["smoke"] = bool(bash_calipro.get("validate") or tools.get("mcp__calipro__calipro_validate_config"))
low = final.lower()
g["cited"] = "joslyn" in low and ("10.1007" in low or "2021" in low)
g["mentions_ridge"] = any(k in low for k in ("ridge", "trade off", "trade-off", "tradeoff", "correlat", "identifiab", "compensat"))
g["cost_usd"] = cost and round(cost, 2); g["turns"] = turns
open(f"{OUT}/{name}.final.md", "w").write(final or "")
print(json.dumps(g))
