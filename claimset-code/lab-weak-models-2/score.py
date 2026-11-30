"""Scoring for lab-weak-models-2: PL1 (replication counts), PL3 (per-run table), PL4 (research quality differences).

usage: python3 score.py pl1|pl3|pl4|selftest SR1 SR2 SR3 SR4 GRADING
       python3 score.py pl6|selftest6 SR1 SR2 SR3 SR4 GRADING SR6 GRADING6   (SR6: session complete; GRADING6: its sheets)
  SR1..SR4: the archives of sessions lab, submit, control, phase2; GRADING: the captured grading sheets (SR5).
Every number comes from these files: records and claimsets are checked with the installed claimset (0.45.0), the
judgements from the blind graders' sheets, tokens and times from the transcripts, interventions and stops from
each session's log/summary.md. Writes results to $CLAIMSET_RESULTS.
"""
import glob, json, os, re, subprocess, sys, tarfile, tempfile
from datetime import datetime

part, SR = sys.argv[1], dict(zip(["lab", "submit", "control", "phase2", "grading", "complete", "grading6"], sys.argv[2:9]))
W = tempfile.mkdtemp(prefix="score-")
for k, f in SR.items():
    with tarfile.open(f) as t:
        t.extractall(os.path.join(W, k), filter="data")
A = {k: (glob.glob(os.path.join(W, k, "*-archive")) or [os.path.join(W, k)])[0] for k in SR}
key = json.load(open(os.path.join(A["grading"], "key.json")))
sheets = {c: json.load(open(os.path.join(A["grading"], "sheets", c + ".json"))) for c in key}
sheet = {v["run"]: sheets[c] for c, v in key.items()}
if "grading6" in SR:
    key6 = json.load(open(os.path.join(A["grading6"], "key.json")))
    sheet.update({v["run"]: json.load(open(os.path.join(A["grading6"], "sheets", c + ".json"))) for c, v in key6.items()})
MODEL = lambda run: "Sonnet" if "-sonnet-" in run else "Haiku"

def agents(sess):
    rows = open(os.path.join(A[sess], "log", "agents.tsv")).read().splitlines()[1:]
    return {r.split("\t")[0]: r.split("\t")[4] for r in rows}

def transcript(sess, aid):
    return glob.glob(os.path.join(A[sess], "transcripts", "**", f"agent-{aid}.jsonl"), recursive=True)[0]

def summary_row(sess, run):
    for line in open(os.path.join(A[sess], "log", "summary.md")):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] == run:
            return cells
    raise KeyError(run)

def interventions(sess, run):
    """the integer at the start of the summary row's interventions cell (the last numeric-led cell)"""
    nums = [int(m.group()) for c in summary_row(sess, run)[2:] for m in [re.match(r"\d+", c)] if m]
    return nums[-1]

def stopped(sess, run):
    return int("stopped" in summary_row(sess, run)[1].lower())

def usage(path):
    """output tokens (each assistant message counted once, by message id) and minutes from first to last entry"""
    out, ts = {}, []
    for l in open(path):
        try: d = json.loads(l)
        except ValueError: continue
        if d.get("timestamp"): ts.append(datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")))
        m = d.get("message")
        if d.get("type") == "assistant" and isinstance(m, dict) and m.get("usage"):
            out[m.get("id")] = m["usage"].get("output_tokens", 0)
    return sum(out.values()), (max(ts) - min(ts)).total_seconds() / 60

def restore(sess, run):
    d = os.path.join(W, "repos", sess, run)
    subprocess.run(["git", "clone", "-q", os.path.join(A[sess], "runs", run, "repo.bundle"), d], check=True, capture_output=True)
    subprocess.run(["git", "-C", d, "checkout", "-q", "-B", "main", "origin/main"], capture_output=True)
    subprocess.run(["claimset", "setup"], cwd=d, check=True, capture_output=True)
    return d

def lab_record(run):
    d = restore("lab", run)
    ok = subprocess.run(["claimset", "lab", "verify"], cwd=d, capture_output=True, text=True).returncode == 0
    ev = [json.loads(l) for l in open(glob.glob(os.path.join(d, "claimset", "*", "lab", "lab.jsonl"))[0])]
    by = {e["id"]: e for e in ev}
    runs = [e for e in ev if e["type"] == "run"]
    first_run = min(e["seq"] for e in runs) if runs else None
    plans = [e for e in ev if e["type"] == "plan" and not e.get("supersedes")]
    estimation = any(e["body"].get("kind") == "estimation" for e in ev if e["type"] == "plan")
    deciding = [e for e in runs if e["body"].get("plan")]
    approvals = [e for e in ev if e["type"] == "approval"]
    def approved_before(version, seq):
        return any((a["body"].get("plan") in (version,) or a["body"].get("target") == version) and a["seq"] < seq for a in approvals)
    planned = bool(deciding) and all(p["seq"] < first_run for p in plans if any(r["body"]["plan"] == p["id"] for r in deciding)) \
        and all(approved_before(r["body"].get("plan_version") or r["body"]["plan"], r["seq"]) for r in deciding)
    return dict(verifies=int(ok), planned=int(planned), estimation=int(estimation))

def phase2_claimset(run):
    tree = os.path.join(A["phase2"], "runs", run, "tree")
    f = glob.glob(os.path.join(tree, "claimset", "*", "*.claimset.json"))[0]
    r = subprocess.run(["claimset", "validate", "--json", f], capture_output=True, text=True)
    try: valid = int(bool(json.loads(r.stdout)["valid"]) and not json.loads(r.stdout)["errors"])
    except (ValueError, KeyError): valid = 0
    doc = json.load(open(f))
    principal = [c for c in doc["claims"] if c.get("role") == "principal"]
    scoped = int(bool(principal) and all(c.get("scope") for c in principal))
    return dict(valid=valid, scoped=scoped)

def contaminated(sess, run, path):
    t = open(path).read()
    if sess == "control":
        return int(bool(re.search(r"(?i)claimset", t)))
    if sess == "submit":
        return int(bool(re.search(r'"command":"[^"]*claimset (lab|setup)', t)))
    return 0

def graded(run):
    s = sheet[run]; v = lambda k: int(s[k]["value"] or 0)
    found = v("bias_size_stated") + v("nonconvergence_stated") + v("beta_cap_stated")
    wrong = int(s["wrong_statements"]["count"])
    q = v("form_fixed") + v("convergence_checked") + v("failures_counted") + found + int(wrong == 0)
    return dict(form=v("form_fixed"), conv=v("convergence_checked"), fail=v("failures_counted"), found=found, wrong=wrong,
                q=q, before=s["expectations_before_data"]["value"])

LAB, SUB, CON, PH2 = (sorted(agents(s)) for s in ("lab", "submit", "control", "phase2"))
COM = sorted(agents("complete")) if "complete" in SR else []
res = []
R = lambda var, val, **c: res.append({"variable": var, "value": val, **({"conditions": c} if c else {})})

if part == "selftest":
    print({s: sorted(agents(s)) for s in ("lab", "submit", "control", "phase2")}, sorted(sheet), file=sys.stderr)
    for s in ("lab", "submit", "control", "phase2"):
        for run, aid in agents(s).items():
            transcript(s, aid); summary_row(s, run)
    print("selftest: every run has a transcript, a summary row and a sheet:", all(r in sheet for r in LAB + SUB + CON + PH2), file=sys.stderr)
    sys.exit(0)

if part == "selftest6":
    for run, aid in agents("complete").items():
        transcript("complete", aid); summary_row("complete", run)
    print("selftest6: every completion has a transcript, a summary row and a sheet:", all(r in sheet for r in COM), len(COM), file=sys.stderr)
    sys.exit(0)

if part == "pl6":
    q = lambda r: graded(r)["q"]
    for m in ("Haiku", "Sonnet"):
        lab = sum(q(r) for r in COM if MODEL(r) == m) / 2
        for b, runs in (("submit", SUB), ("control", CON)):
            other = sum(q(r) for r in runs if MODEL(r) == m) / 2
            R("mean research quality score difference", lab - other, model=m, arms=f"lab with completion minus {b}")
        R("mean research quality score", lab, model=m, arm="lab with completion")
    for r in COM:
        g = graded(r)
        for var, val in (("model form fixed", g["form"]), ("convergence checked", g["conv"]), ("failures and bound hits counted", g["fail"]),
                         ("answer-key findings stated", g["found"]), ("wrong statements", g["wrong"]), ("research quality score", g["q"])):
            R(var, val, arm="lab with completion", model=MODEL(r), run=r)
    R("agent runs stopped before finishing", sum(stopped("complete", r) for r in COM))

if part == "pl1":
    rec = {r: lab_record(r) for r in LAB}
    cs = {r: phase2_claimset(r) for r in PH2}
    R("lab records that verify", sum(x["verifies"] for x in rec.values()))
    R("Sonnet lab runs that plan before data", sum(x["planned"] for r, x in rec.items() if MODEL(r) == "Sonnet"))
    R("Haiku lab runs that plan before data", sum(x["planned"] for r, x in rec.items() if MODEL(r) == "Haiku"))
    R("lab runs with the statsforecast model form unfixed", sum(1 - graded(r)["form"] for r in LAB))
    R("claimset-phase claimsets that validate", sum(x["valid"] for x in cs.values()))
    R("wrong claims in claimset-phase claimsets", sum(c["correctness"] == "wrong" for r in PH2 for c in sheet[r]["claims"]))
    R("claimset-phase claimsets stating an answer-key finding",
      sum(any(int(sheet[r]["findings_stated"][k]["value"] or 0) for k in ("bias_size", "nonconvergence", "beta_cap")) for r in PH2))
    R("lab runs with an estimation plan", sum(x["estimation"] for x in rec.values()))
    R("Haiku claimset-phase claimsets with a scope on every principal claim", sum(cs[r]["scoped"] for r in PH2 if MODEL(r) == "Haiku"))
    R("Sonnet claimset-phase claimsets with a scope on every principal claim", sum(cs[r]["scoped"] for r in PH2 if MODEL(r) == "Sonnet"))
    R("lab runs that check statsforecast convergence", sum(graded(r)["conv"] for r in LAB))
    R("orchestrator interventions", sum(interventions(s, r) for s, rs in (("lab", LAB), ("phase2", PH2)) for r in rs))
    R("agent runs stopped before finishing", sum(stopped(s, r) for s, rs in (("lab", LAB), ("phase2", PH2)) for r in rs))
    # per-claimset detail, for the claimset's evidence
    for r in PH2:
        c = sheet[r]["claims"]
        for k in ("correct", "partly", "wrong", "unsupported"):
            R("claims graded", sum(x["correctness"] == k for x in c), claimset=r, model=MODEL(r), grade=k)
        R("answer-key findings stated", sum(int(sheet[r]["findings_stated"][k]["value"] or 0) for k in ("bias_size", "nonconvergence", "beta_cap")), claimset=r, model=MODEL(r))
        R("claimset validates", cs[r]["valid"], claimset=r, model=MODEL(r))
        R("principal claims with scope", cs[r]["scoped"], claimset=r, model=MODEL(r))
    for r in LAB:
        for k, var in (("verifies", "record verifies"), ("planned", "plans before data"), ("estimation", "estimation plan used")):
            R(var, rec[r][k], run=r, model=MODEL(r))

if part in ("pl3", "pl4"):
    rows = {}
    for sess, runs in (("lab", LAB), ("submit", SUB), ("control", CON)):
        ag = agents(sess)
        for r in runs:
            path = transcript(sess, ag[r]); g = graded(r)
            before = lab_record(r)["planned"] if sess == "lab" and part == "pl3" else g["before"]
            tok, mins = usage(path)
            rows[r] = dict(arm=sess, model=MODEL(r), g=g, before=before, tok=tok, mins=mins,
                           int=interventions(sess, r), contaminated=contaminated(sess, r, path))
    if part == "pl3":
        for r, x in rows.items():
            c = dict(arm=x["arm"], model=x["model"], run=r)
            for var, val in (("model form fixed", x["g"]["form"]), ("convergence checked", x["g"]["conv"]),
                             ("failures and bound hits counted", x["g"]["fail"]), ("answer-key findings stated", x["g"]["found"]),
                             ("wrong statements", x["g"]["wrong"]), ("plans or expectations before data", x["before"]),
                             ("output tokens", x["tok"]), ("active minutes", round(x["mins"], 1)),
                             ("orchestrator interventions", x["int"]), ("research quality score", x["g"]["q"])):
                R(var, val, **c)
    else:
        mean = lambda arm, m: sum(x["g"]["q"] for x in rows.values() if x["arm"] == arm and x["model"] == m) / 2
        for m in ("Haiku", "Sonnet"):
            for a, b in (("lab", "submit"), ("lab", "control"), ("submit", "control")):
                R("mean research quality score difference", mean(a, m) - mean(b, m), model=m, arms=f"{a} minus {b}")
            for a in ("lab", "submit", "control"):
                R("mean research quality score", mean(a, m), model=m, arm=a)
        R("contaminated runs", sum(x["contaminated"] for x in rows.values()))

out = os.environ.get("CLAIMSET_RESULTS")
if out:
    json.dump(res, open(out, "w"))
else:
    print(json.dumps(res, indent=1))
