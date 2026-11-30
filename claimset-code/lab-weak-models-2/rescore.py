"""PL2: score the pilot's seven claimsets with entrylib-rubric 0.7.0, unchanged, without --novelty and without
validator warnings (the rubric alone). A claimset with no principal claim has no Support and is left out of the comparison. A claimset's Support is that of its lowest principal claim (the plan's
definition); the rubric's own paper score (the mean of the principal claims) is reported beside it.

usage: python rescore.py FILE...   (run with the interpreter of an environment that has entrylib-rubric 0.7.0)
"""
import json, os, re, sys
import rubric

out = []; support = {}
for f in sys.argv[1:]:
    name = f.split("/runs/")[1].split("/")[0]          # the pilot's run name
    s = rubric.score(json.load(open(f)))
    p = s["paper"]
    cond = {"claimset": name, "rubric": s["rubric"]}
    if p is None:            # no principal claim: the rubric gives no paper score, so the claimset has no Support
        out.append({"variable": "claimsets without a principal claim (no Support)", "value": 1, "conditions": cond})
        continue
    support[name] = p["lowest_score"]
    out.append({"variable": "Support (lowest principal claim)", "value": p["lowest_score"], "conditions": cond})
    out.append({"variable": "rubric paper score (mean of principal claims)", "value": p["score"], "conditions": cond})
planned = ["claimset-sonnet-1", "claimset-sonnet-2", "claimset-haiku-1", "claimset-haiku-2", "lab-sonnet-1", "lab-sonnet-2"]
out.append({"variable": "Support of the unplanned claimset minus the highest Support of the planned ones",
            "value": support["lab-haiku-1"] - max(support[c] for c in planned if c in support)})
out.append({"variable": "Support of claimset-haiku-2 minus Support of claimset-sonnet-1",
            "value": support["claimset-haiku-2"] - support["claimset-sonnet-1"]})
print(json.dumps(out, indent=1))
if os.environ.get("CLAIMSET_RESULTS"):
    json.dump(out, open(os.environ["CLAIMSET_RESULTS"], "w"))
