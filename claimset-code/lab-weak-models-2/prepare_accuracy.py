"""Blinded extraction packets for PL8: the write-up of each of 12 runs (lab completed, submit, control) with the data
files it ships and names.

usage: python3 prepare_accuracy.py SR2 SR3 SR6 OUT
"""
import glob, json, os, random, re, shutil, sys, tarfile
sr2, sr3, sr6, OUT = sys.argv[1:5]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prepare_grading.py")).read()
ns = {}; exec(src[src.index("BLIND = "):src.index("def events")], {"re": re}, ns)
blind = lambda s: [s := rx.sub(r, s) for rx, r in ns["BLIND"]][-1]
ns["json"] = json
exec(src[src.index("def events"):src.index("# FULL")], ns)       # events()
exec(src[src.index("def report_text"):src.index("def pyfiles")], ns)  # report_text()
X = os.path.join(OUT, "extracted"); shutil.rmtree(OUT, ignore_errors=True); os.makedirs(X)
for k, f in (("submit", sr2), ("control", sr3), ("complete", sr6)):
    with tarfile.open(f) as t: t.extractall(os.path.join(X, k), filter="data")
arch = lambda k: glob.glob(os.path.join(X, k, "*-archive"))[0]
SKIP = ("/.git/", "/venv/", "/.claude/", "/lab/", "__pycache__")

def named_files(text, base):
    """data files under base whose relative path or file name the write-up names"""
    out = []
    for f in glob.glob(os.path.join(base, "**", "*"), recursive=True):
        if not os.path.isfile(f) or any(s in f for s in SKIP) or not re.search(r"\.(csv|tsv|json|md|txt|gz)$", f): continue
        rel = os.path.relpath(f, base)
        if f.endswith(".claimset.json"): continue
        if rel in text or (len(os.path.basename(f)) > 8 and os.path.basename(f) in text):
            out.append((rel, f))
    return out

packets = []
for sess in ("complete", "submit", "control"):
    rows = open(os.path.join(arch(sess), "log", "agents.tsv")).read().splitlines()[1:]
    for row in rows:
        run, aid = row.split("\t")[0], row.split("\t")[4]
        tree = os.path.join(arch(sess), "runs", run, "tree")
        if sess == "control":
            rp = os.path.join(tree, "report.md")
            if os.path.exists(rp): text, base = open(rp).read(), tree
            else:
                tr = glob.glob(os.path.join(arch(sess), "transcripts", "**", f"agent-{aid}.jsonl"), recursive=True)[0]
                text, base = ns["report_text"](ns["events"](tr)), tree
            name = "write-up.md"
        else:
            cs = [f for f in glob.glob(os.path.join(tree, "**", "*.claimset.json"), recursive=True) if "/lab/" not in f]
            text, base, name = open(cs[0]).read(), os.path.dirname(cs[0]), "write-up.claimset.json"
        files = named_files(text, base) + ([] if base == tree else [x for x in named_files(text, tree) if x[1] not in [y[1] for y in named_files(text, base)]])
        packets.append((sess, run, name, text, files))

rng = random.Random(20261130_8); key = {}
for (sess, run, name, text, files), c in zip(packets, rng.sample(range(100, 1000), len(packets))):
    code = f"X{c}"; key[code] = {"arm": {"complete": "lab with completion"}.get(sess, sess), "run": run, "files": [r for r, _ in files]}
    pd = os.path.join(OUT, "packets", code); os.makedirs(os.path.join(pd, "files"))
    open(os.path.join(pd, name), "w").write(blind(text))
    for rel, f in files:
        if f.endswith(".gz"): continue
        open(os.path.join(pd, "files", blind(rel).replace("/", "__")), "w").write(blind(open(f, errors="replace").read()))
json.dump(key, open(os.path.join(OUT, "key.json"), "w"), indent=1)
print(json.dumps({c: (v["run"], len(v["files"])) for c, v in key.items()}))
