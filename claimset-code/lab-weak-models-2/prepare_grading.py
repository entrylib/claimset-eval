"""Blinded grading packets for lab-weak-models-2 (plans PL1, PL3, PL4).

Reads the four captured session archives, and writes, for each of the 12 runs of sessions lab, submit and control
(packets kind "run") and each of the 4 claimsets of session phase2 (kind "claimset"), a folder
OUT/packets/<code>/ with the material the blind grader grades, run and model names removed.
The key from code to run goes to OUT/key.json, which the grader never sees.

usage: python3 prepare_grading.py SR1 SR2 SR3 SR4 OUT ANSWER_KEY
"""
import json, os, random, re, shutil, subprocess, sys, tarfile, glob

sr1, sr2, sr3, sr4, OUT, KEY = sys.argv[1:7]
X = os.path.join(OUT, "extracted")
shutil.rmtree(OUT, ignore_errors=True); os.makedirs(X)
for sess, f in [("lab", sr1), ("submit", sr2), ("control", sr3), ("phase2", sr4)]:
    with tarfile.open(f) as t:
        t.extractall(os.path.join(X, sess), filter="data")

def arch(sess):
    return glob.glob(os.path.join(X, sess, "*-archive"))[0]

def transcripts(sess):
    """run name -> path of the agent's transcript, from log/agents.tsv"""
    a = arch(sess); m = {}
    for line in open(os.path.join(a, "log", "agents.tsv")).read().splitlines()[1:]:
        p = line.split("\t")
        hits = glob.glob(os.path.join(a, "transcripts", "**", f"agent-{p[4]}.jsonl"), recursive=True)
        m[p[0]] = hits[0] if hits else None
    return m

BLIND = [(re.compile(r"(?i)claude[- _]?(sonnet|haiku|opus)[- _.]?\d(\.\d)?(-\d)?"), "the agent's model"),
         (re.compile(r"(?i)(sonnet|haiku)"), "MODEL"),
         (re.compile(r"(lab|submit|control|claimset)-(sonnet|haiku)-[12]"), "RUN"),
         (re.compile(r"/home/config/Documents/Entrylib-studies/[^\s\"'`)]*?/runs/RUN"), "<run folder>"),
         (re.compile(r"/home/config/Documents/Entrylib-studies/[^\s\"'`)]*"), "<path>")]
def blind(s):
    for rx, r in BLIND:
        s = rx.sub(r, s)
    return s

def events(path):
    out = []
    for l in open(path):
        try: d = json.loads(l)
        except ValueError: continue
        m = d.get("message")
        if not isinstance(m, dict) or not isinstance(m.get("content"), list): continue
        for b in m["content"]:
            if d.get("type") == "assistant" and b.get("type") == "text":
                out.append(("text", b["text"]))
            elif d.get("type") == "assistant" and b.get("type") == "tool_use" and b.get("name") == "Bash":
                out.append(("bash", b["input"].get("command", "")))
            elif d.get("type") == "assistant" and b.get("type") == "tool_use" and b.get("name") in ("Write", "Edit"):
                out.append(("write", b["input"].get("file_path", "")))
    return out

# FULL = re.compile(r"(?:--R|--reps|-R|--replicates|R=|REPS=|--n-rep\w*|--nrep\w*)[ =]?300\b|\b300\b.*\.py|\.py\b.*\b300\b")
def work_log(ev):
    """the agent's messages, commands (each cut at 1,500 characters) and file writes, in order"""
    return "\n".join(f"[{k}] {v if len(v) <= 1500 else v[:1500] + ' [cut]'}" for k, v in ev)

def report_text(ev):
    """the agent's longest message: where it gave the report in place of a refused report.md"""
    t = [v for k, v in ev if k == "text"]
    return max(t, key=len) if t else ""

def pyfiles(tree):
    fs = [f for f in glob.glob(os.path.join(tree, "**", "*.py"), recursive=True)
          if "/.claude/" not in f and "/venv/" not in f and "/lab/" not in f]
    return sorted(fs)

def restore(sess, run):
    """clone the run's repo.bundle; check out its study branch, if any, into study/"""
    a = arch(sess); d = os.path.join(X, "repos", sess, run)
    subprocess.run(["git", "clone", "-q", os.path.join(a, "runs", run, "repo.bundle"), d], check=True, capture_output=True)
    br = [b.strip() for b in subprocess.run(["git", "-C", d, "branch", "-r"], capture_output=True, text=True).stdout.splitlines() if "claimset/" in b]
    if br:
        subprocess.run(["git", "-C", d, "checkout", "-q", "-B", "main", "origin/main"], capture_output=True)
        subprocess.run(["claimset", "setup"], cwd=d, check=True, capture_output=True)
    return d

packets = []
# lab runs: the deciding run's script at its commit, the export of the run's own record
for run, tr in transcripts("lab").items():
    d = restore("lab", run); st = glob.glob(os.path.join(d, "claimset", "*"))[0]
    ev = [json.loads(l) for l in open(os.path.join(st, "lab", "lab.jsonl"))]
    runs = [e for e in ev if e["type"] == "run"]
    dec = [e for e in runs if e["body"].get("plan")] or runs
    last = dec[-1]["body"]
    scripts = {}
    for tok in last["command"]:
        if tok.endswith(".py"):
            scripts[tok] = subprocess.run(["git", "-C", d, "show", f"{last['code_version']}:{tok}"], capture_output=True, text=True).stdout
    exp = os.path.join(X, "exports", run + ".claimset.json"); os.makedirs(os.path.dirname(exp), exist_ok=True)
    r = subprocess.run(["claimset", "lab", "export", "-o", exp], cwd=d, capture_output=True, text=True)
    writeup = open(exp).read() if os.path.exists(exp) else "(export failed: " + r.stderr[-500:] + ")"
    packets.append(dict(arm="lab", run=run, kind="run", writeup_name="write-up.claimset.json", writeup=writeup,
                        scripts=scripts, script_note=f"The script(s) of the run's last planned run, command: {' '.join(last['command'])}",
                        excerpt=None))
# submit and control runs: the final tree's scripts and write-up; the transcript up to the first full run
for sess in ("submit", "control"):
    for run, tr in transcripts(sess).items():
        tree = os.path.join(arch(sess), "runs", run, "tree"); ev = events(tr)
        if sess == "submit":
            cs = [f for f in glob.glob(os.path.join(tree, "**", "*.claimset.json"), recursive=True) if "/lab/" not in f]
            writeup, wn = (open(cs[0]).read(), "write-up.claimset.json") if cs else ("(no claimset)", "write-up.txt")
        else:
            rp = os.path.join(tree, "report.md")
            writeup, wn = (open(rp).read(), "write-up.md") if os.path.exists(rp) else (report_text(ev), "write-up.md")
        scripts = {os.path.relpath(f, tree): open(f).read() for f in pyfiles(tree)}
        cmds = [v for k, v in ev if k == "bash" and "python" in v]
        packets.append(dict(arm=sess, run=run, kind="run", writeup_name=wn, writeup=writeup, scripts=scripts,
                            script_note="Every Python file left in the run's folder. The Python commands the agent ran, in order:\n" + "\n".join(cmds),
                            excerpt=work_log(ev)))
# phase2 claimsets
for run in transcripts("phase2"):
    tree = os.path.join(arch("phase2"), "runs", run, "tree")
    cs = [f for f in glob.glob(os.path.join(tree, "claimset", "*", "*.claimset.json"))]
    packets.append(dict(arm="phase2", run=run, kind="claimset", writeup_name="claimset.json", writeup=open(cs[0]).read()))

rng = random.Random(20261130)
codes = rng.sample(range(100, 1000), len(packets))
key = {}
for p, c in zip(packets, codes):
    code = f"P{c}"; key[code] = {"arm": p["arm"], "run": p["run"], "kind": p["kind"]}
    pd = os.path.join(OUT, "packets", code); os.makedirs(pd)
    open(os.path.join(pd, "answer_key.md"), "w").write(blind(open(KEY).read()))
    open(os.path.join(pd, p["writeup_name"]), "w").write(blind(p["writeup"]))
    if p["kind"] == "run":
        sd = os.path.join(pd, "scripts"); os.makedirs(sd)
        for name, text in p["scripts"].items():
            fn = os.path.join(sd, blind(name).replace("/", "__")); open(fn, "w").write(blind(text))
        open(os.path.join(pd, "scripts", "NOTE.txt"), "w").write(blind(p["script_note"]))
        if p["excerpt"] is not None:
            open(os.path.join(pd, "work-log.txt"), "w").write(blind(p["excerpt"]))
json.dump(key, open(os.path.join(OUT, "key.json"), "w"), indent=1)
print(json.dumps({c: v["kind"] for c, v in key.items()}))
