"""PL8: completeness and accuracy of the numbers each write-up reports, against the reference simulation.

usage: python3 accuracy.py EXTRACTIONS REFERENCE_SUMMARY SR1
  EXTRACTIONS: the captured extraction archive (key.json, out/<code>.csv); REFERENCE_SUMMARY: reference/summary.csv.
A cell (dgp, T, arm, parameter) is reported for a measure when some row gives it a value; it is accurate when every
value given for it is within tolerance: bias within 3*sqrt(2) reference SE, RMSE and MAE within 10 % relative.
Rows whose labels match no reference cell are counted as unmatched. For a lab write-up, rows whose `where` names a
run of the record other than its deciding run are counted as exploratory values and left out (decision DC of PL8). Writes results to $CLAIMSET_RESULTS.
"""
import csv, glob, json, math, os, re, subprocess, sys, tarfile, tempfile
arc, refpath, sr1 = sys.argv[1:4]
W = tempfile.mkdtemp()
with tarfile.open(arc) as t: t.extractall(W, filter="data")
L = tempfile.mkdtemp()
with tarfile.open(sr1) as t: t.extractall(L, filter="data")
LA = glob.glob(os.path.join(L, "*-archive"))[0]
def deciding(labrun):
    d = os.path.join(L, "repos", labrun)
    subprocess.run(["git", "clone", "-q", os.path.join(LA, "runs", labrun, "repo.bundle"), d], check=True, capture_output=True)
    br = [b.strip() for b in subprocess.run(["git", "-C", d, "branch", "-r"], capture_output=True, text=True).stdout.split() if "claimset/" in b][0]
    ev = [json.loads(l) for l in subprocess.run(["git", "-C", d, "show", br + ":lab/lab.jsonl"], capture_output=True, text=True).stdout.splitlines()]
    return [e["id"] for e in ev if e["type"] == "run" and e["body"].get("plan")][-1]
key = json.load(open(os.path.join(W, "key.json")))
ref = {(r["dgp"], int(r["T"]), r["arm"], r["parameter"]): r for r in csv.DictReader(open(refpath))}
ARM = {"smooth_optimal", "smooth_backcasting", "statsforecast"}

def ok(m, v, r):
    if m == "bias": return abs(v - float(r["bias"])) <= 3 * math.sqrt(2) * float(r["bias_se"])
    x = float(r[m]); return abs(v - x) <= 0.10 * abs(x)

res, per = [], {}
for code, k in sorted(key.items(), key=lambda x: x[1]["run"]):
    run, arm = k["run"], k["arm"]; model = "Sonnet" if "-sonnet-" in run else "Haiku"
    vals, unmatched, explor = {}, 0, 0
    dec = deciding("lab-" + run[len("complete-"):]) if run.startswith("complete-") else None
    path = os.path.join(W, "out", code + ".csv")
    rows = list(csv.DictReader(open(path))) if os.path.exists(path) else []
    for row in rows:
        if dec and any(x != dec for x in re.findall(r"\bRN\d+\b", row.get("where") or "")):
            explor += 1; continue
        try:
            m = row["measure"].strip().lower(); v = float(row["value"]); T = int(float(row["T"]))
            cell = (row["dgp"].strip(), T, row["arm"].strip(), row["parameter"].strip().lower())
        except (ValueError, KeyError, AttributeError):
            unmatched += 1; continue
        if m not in ("bias", "rmse", "mae") or cell not in ref:
            unmatched += 1; continue
        vals.setdefault((m, cell), []).append(v)
    c = dict(arm=arm, model=model, run=run)
    res.append({"variable": "unmatched values", "value": unmatched, "conditions": c})
    res.append({"variable": "exploratory values left out", "value": explor, "conditions": c})
    for m in ("bias", "rmse", "mae"):
        cells = {cell: vs for (mm, cell), vs in vals.items() if mm == m}
        acc = sum(all(ok(m, v, ref[cell]) for v in vs) for cell, vs in cells.items())
        share = acc / len(cells) if cells else None
        res.append({"variable": "reported cells", "value": len(cells), "conditions": {**c, "measure": m}})
        if share is not None:
            res.append({"variable": "accurate cells", "value": round(share, 4), "conditions": {**c, "measure": m}})
        per.setdefault((arm, model, m), []).append((len(cells), acc))
for (arm, model, m), xs in sorted(per.items()):
    rep = sum(a for a, _ in xs); acc = sum(b for _, b in xs)
    res.append({"variable": "mean reported cells", "value": rep / len(xs), "conditions": {"arm": arm, "model": model, "measure": m}})
    if rep: res.append({"variable": "accurate share of reported cells", "value": round(acc / rep, 4), "conditions": {"arm": arm, "model": model, "measure": m}})
out = os.environ.get("CLAIMSET_RESULTS")
if out: json.dump(res, open(out, "w"))
else: print(len(res), "results")
