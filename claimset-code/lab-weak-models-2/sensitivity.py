"""Post-hoc sensitivity analysis (exploratory): the research quality score without item 4 ("bias size stated, with
numbers"), which asks for numbers in a write-up's text that a claimset keeps in its evidence. From the captured
sheets only (SR5 for lab drafts, submit and control; SR7 for the completions); no new grading.

usage: python3 sensitivity.py GRADING GRADING6
"""
import json, os, sys, tarfile, tempfile
res = []; rows = {}
for arc in sys.argv[1:3]:
    W = tempfile.mkdtemp()
    with tarfile.open(arc) as t: t.extractall(W, filter="data")
    key = json.load(open(os.path.join(W, "key.json")))
    for code, k in key.items():
        if k.get("kind", "run") != "run": continue
        s = json.load(open(os.path.join(W, "sheets", code + ".json"))); v = lambda x: int(s[x]["value"] or 0)
        q = v("form_fixed") + v("convergence_checked") + v("failures_counted") + v("nonconvergence_stated") + v("beta_cap_stated") \
            + int(int(s["wrong_statements"]["count"]) == 0)
        arm = {"complete": "lab with completion"}.get(k["arm"], k["arm"])
        rows[k["run"]] = (arm, "Sonnet" if "-sonnet-" in k["run"] else "Haiku", q)
for run, (arm, m, q) in sorted(rows.items()):
    res.append({"variable": "research quality score without item 4", "value": q, "conditions": {"arm": arm, "model": m, "run": run}})
mean = lambda a, m: sum(q for (aa, mm, q) in rows.values() if aa == a and mm == m) / 2
for m in ("Haiku", "Sonnet"):
    for a in ("lab", "lab with completion", "submit", "control"):
        res.append({"variable": "mean research quality score without item 4", "value": mean(a, m), "conditions": {"arm": a, "model": m}})
out = os.environ.get("CLAIMSET_RESULTS")
if out: json.dump(res, open(out, "w"))
else: print(len(res), "results")
