"""Blinded grading packets for PL6: each completion's claimset, with the script of its lab run's last planned run.

usage: python3 prepare_completion.py SR1 SR6 OUT ANSWER_KEY
Uses prepare_grading.py's blinding; packets are of kind "run" with the completed claimset as the write-up.
"""
import glob, json, os, random, shutil, subprocess, sys, tarfile
sr1, sr6, OUT, KEY = sys.argv[1:5]
sys.argv = [sys.argv[0]]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prepare_grading.py")).read()
ns = {}; exec(src[src.index("BLIND = "):src.index("def events")], {"re": __import__("re")}, ns)
blind = lambda s: [s := rx.sub(r, s) for rx, r in ns["BLIND"]][-1]
X = os.path.join(OUT, "extracted"); shutil.rmtree(OUT, ignore_errors=True); os.makedirs(X)
for k, f in (("lab", sr1), ("complete", sr6)):
    with tarfile.open(f) as t: t.extractall(os.path.join(X, k), filter="data")
arch = lambda k: glob.glob(os.path.join(X, k, "*-archive"))[0]
packets = []
for run in ("complete-sonnet-1", "complete-sonnet-2", "complete-haiku-1", "complete-haiku-2"):
    lab = "lab-" + run[len("complete-"):]
    d = os.path.join(X, "repos", lab)
    subprocess.run(["git", "clone", "-q", os.path.join(arch("lab"), "runs", lab, "repo.bundle"), d], check=True, capture_output=True)
    subprocess.run(["git", "-C", d, "checkout", "-q", "-B", "main", "origin/main"], capture_output=True)
    subprocess.run(["claimset", "setup"], cwd=d, check=True, capture_output=True)
    ev = [json.loads(l) for l in open(glob.glob(os.path.join(d, "claimset", "*", "lab", "lab.jsonl"))[0])]
    runs = [e for e in ev if e["type"] == "run"]; dec = [e for e in runs if e["body"].get("plan")] or runs
    last = dec[-1]["body"]
    scripts = {t: subprocess.run(["git", "-C", d, "show", f"{last['code_version']}:{t}"], capture_output=True, text=True).stdout
               for t in last["command"] if t.endswith(".py")}
    tree = os.path.join(arch("complete"), "runs", run, "tree")
    cs = [f for f in glob.glob(os.path.join(tree, "claimset", "*", "*.claimset.json"))]
    packets.append((run, open(cs[0]).read(), scripts, "The script(s) of the run's last planned run, command: " + " ".join(last["command"])))
rng = random.Random(20261130_6)
key = {}
for (run, cs, scripts, note), c in zip(packets, rng.sample(range(100, 1000), len(packets))):
    code = f"Q{c}"; key[code] = {"arm": "complete", "run": run, "kind": "run"}
    pd = os.path.join(OUT, "packets", code); os.makedirs(os.path.join(pd, "scripts"))
    open(os.path.join(pd, "answer_key.md"), "w").write(blind(open(KEY).read()))
    open(os.path.join(pd, "write-up.claimset.json"), "w").write(blind(cs))
    for n, t in scripts.items(): open(os.path.join(pd, "scripts", blind(n).replace("/", "__")), "w").write(blind(t))
    open(os.path.join(pd, "scripts", "NOTE.txt"), "w").write(blind(note))
json.dump(key, open(os.path.join(OUT, "key.json"), "w"), indent=1)
print(sorted(key))
