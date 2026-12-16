"""claimset-vs-pdf: the planned analysis of H1-H3 (plan §9), and made-up grades to rehearse it on.

    python3 analysis.py fit --key answer-key.json --questions DIR --grades FILE [FILE] --hypotheses H1 H2 H3
                            [--leave-out FILE] [--out DIR]
        The decision model (TM24) for each hypothesis, fitted by decision_model.R (R with lme4): H1 on the score of
        the answerable questions, H2 on the invented flag of the absent questions, H3 on the overreach flag of the
        scope questions, each judge's points pooled; with one grades file (a judge dropped by the judge check), on
        that judge's points alone and without the answer intercept. --hypotheses names the record's three
        hypotheses in that order. A (configuration, question) pair missing in either condition is left out of
        both (the exclusion 'lost'); a graded answer missing from a judge's grades is an error. Writes data.csv
        (one row per answer and hypothesis) and results.json (to $CLAIMSET_RESULTS when set): for each
        hypothesis, the t of the averaged claimset effect, the effect, its odds ratio with its 95% interval, the
        sum-coded refit and whether it agrees, the random effects kept, whether the fit converged and whether it
        is singular, the difference in mean predicted score or rate, the raw mean per configuration and condition
        with its difference per configuration and averaged, the mean with the PDF (for the ceiling rule) and the
        pairs left out. --leave-out (webpairs.json, from webpairs.py) leaves out every answer of the chats it lists
        (the analysis without web use, DC16). When the model fails at every structure (rare flags), a paired t-test decides instead, and
        Firth's logistic regression gives the effect as an odds ratio if it rejects (see decision_model.R).
    python3 analysis.py judges --key answer-key.json --questions DIR --judge FILE --reference FILE [--guesses FILE]
                               [--out DIR]
        Exploration of one judge against another (DC28: did Fable's ability to tell the conditions apart change
        its grading, Mistral being blind): the gap judge minus reference per answer, by condition, its difference
        claimset minus pdf tested per question, and the gap by the judge's guesses of the condition (see gaps).
    python3 analysis.py explore --key answer-key.json --questions DIR --grades FILE [FILE] --hypothesis H1 [--out DIR]
        The analyses of the score the plan lists as not decided, by explore.R (see there): the ordinal model,
        configurations as random effects with provider, each configuration's own effect with its mean score with
        the PDF, fast against reasoning, and interactions with paper and the item variables (question type, the
        number of claims the reference answer rests on, the position in the chat). Writes explore.csv and the results.
    python3 analysis.py fake --key answer-key.json --questions DIR --seed SEED [--judges 2] [--out DIR]
        Made-up grades for every answer of the key, drawn at random, unrelated to the answers and to their
        condition, the flags rare (most questions never show them): grades-fake-N.json, in the judges' format. For
        rehearsing `fit` before its deciding run; they say nothing about the study.

--out defaults to $CLAIMSET_RUN_DIR. Standard library only; `fit` runs Rscript.
"""

import argparse
import csv
import json
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from grading import ANSWERABLE, dump, load, out_dir, questions  # noqa: E402

R_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "decision_model.R")
CONDITIONS = ("pdf", "claimset")
#: hypothesis order -> (question types, grade field, points per judge)
OUTCOMES = ((ANSWERABLE, "score", 2), (("absent",), "invented", 1), (("scope",), "overreach", 1))
COLUMNS = ("hypothesis", "answer", "configuration", "condition", "x", "paper", "question", "a", "y", "n",
           "judges")


def points(grade, field, per_judge):
    v = grade[field]
    allowed = (0, 0.5, 1) if field == "score" else (0, 1)
    if v not in allowed:
        raise ValueError(f"{field} {v!r} is not one of {allowed}")
    return round(v * per_judge)


def rows(key, qs, grades, hypotheses, leave_out=()):
    """(rows of data.csv, {hypothesis: pairs left out}). grades: one {answer code: grade} per judge; leave_out:
    chats whose answers are left out."""
    out, lost = [], {}
    for h, (kinds, field, per_judge) in zip(hypotheses, OUTCOMES):
        mine = {c: k for c, k in key.items()
                if qs[k["paper"]][k["question"]]["type"] in kinds and k["chat"] not in leave_out}
        seen = {}
        for c, k in mine.items():
            seen.setdefault((k["configuration"], k["paper"], k["question"]), set()).add(k["condition"])
        kept = {p for p, conds in seen.items() if conds == set(CONDITIONS)}
        lost[h] = len(seen) - len(kept)
        for c in sorted(mine):
            k = mine[c]
            if (k["configuration"], k["paper"], k["question"]) not in kept:
                continue
            missing = [i + 1 for i, g in enumerate(grades) if c not in g]
            if missing:
                raise ValueError(f"answer {c} has no grade from judge {missing}")
            out.append({"hypothesis": h, "answer": c, "configuration": k["configuration"],
                        "condition": k["condition"], "x": int(k["condition"] == "claimset"), "paper": k["paper"],
                        "question": f"{k['paper']}#{k['question']}", "a": k["turn"] - 1,
                        "y": sum(points(g[c], field, per_judge) for g in grades),
                        "n": per_judge * len(grades), "judges": len(grades)})
    return out, lost


def write_csv(path, data):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(data)


def fit(args):
    out = out_dir(args.out)
    key, qs = load(args.key), questions(args.questions)
    grades = [load(p) for p in args.grades]
    if len(grades) not in (1, 2) or len(args.hypotheses) != 3:
        sys.exit("one or two grades files, and three hypotheses")
    leave_out = set(load(args.leave_out)["leave_out"]) if args.leave_out else set()
    data, lost = rows(key, qs, grades, args.hypotheses, leave_out)
    write_csv(os.path.join(out, "data.csv"), data)
    fitted = os.path.join(out, "fits.json")
    subprocess.run(["Rscript", R_SCRIPT, os.path.join(out, "data.csv"), fitted], check=True)
    results = load(fitted)
    for h in args.hypotheses:
        results.append({"variable": "lost (configuration, question) pairs excluded", "value": lost[h],
                        "conditions": {"hypothesis": h}})
    dump(os.environ.get("CLAIMSET_RESULTS") or os.path.join(out, "results.json"), results)
    for r in results:
        if r["variable"].startswith("t of the averaged"):
            print(r["conditions"]["hypothesis"], "fitted")


def mean_sd(xs):
    m = sum(xs) / len(xs)
    sd = (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5 if len(xs) > 1 else 0.0
    return m, sd


def gaps(key, qs, judge, reference, guesses=None):
    """Results: how judge's grades differ from reference's, by condition, and by judge's guesses of it.

    For each outcome (score on the answerable questions, invented on the absent ones, overreach on the scope
    ones) the gap is judge minus reference per answer. Its mean per condition; the difference claimset minus pdf,
    tested as the fallback tests the effect: per question, the mean gap with the claimset minus that with the
    PDF over the configurations that have both, then t = mean / (sd / sqrt(Q)) on Q - 1 degrees of freedom.
    With guesses ({answer: "pdf" | "claimset" | "cannot_tell"}): the mean gap by guess and by whether the guess
    was right, over the guessed answers of each outcome."""
    out = []
    names = ("score", "invented", "overreach")
    for (kinds, field, _), name in zip(OUTCOMES, names):
        mine = {c: k for c, k in key.items() if qs[k["paper"]][k["question"]]["type"] in kinds}
        gap = {c: judge[c][field] - reference[c][field] for c in mine}
        for cond in CONDITIONS:
            xs = [g for c, g in gap.items() if mine[c]["condition"] == cond]
            out.append({"variable": f"mean gap in {name}, judge minus reference", "value": mean_sd(xs)[0],
                        "conditions": {"condition": cond, "answers": str(len(xs))}})
        cell = {}
        for c, g in gap.items():
            k = mine[c]
            cell.setdefault((k["paper"], k["question"]), {}).setdefault(k["configuration"], {}) \
                .setdefault(k["condition"], []).append(g)
        diffs = []
        for by_cf in cell.values():
            d = [sum(v["claimset"]) / len(v["claimset"]) - sum(v["pdf"]) / len(v["pdf"])
                 for v in by_cf.values() if set(v) == set(CONDITIONS)]
            if d:
                diffs.append(sum(d) / len(d))
        m, sd = mean_sd(diffs)
        se = sd / len(diffs) ** 0.5
        out.append({"variable": f"difference in mean gap in {name}, claimset minus pdf", "value": m,
                    "unit": "difference in grade", "uncertainty": [{"kind": "se", "value": se}],
                    "conditions": {"questions": str(len(diffs))}})
        out.append({"variable": f"t of the difference in mean gap in {name}",
                    "value": m / se if se else 0.0, "conditions": {"df": str(len(diffs) - 1)}})
        if guesses:
            seen = [c for c in gap if c in guesses]
            groups = {}
            for c in seen:
                g, truth = guesses[c], mine[c]["condition"]
                right = "cannot tell" if g == "cannot_tell" else ("right" if g == truth else "wrong")
                groups.setdefault(("guess", g), []).append(gap[c])
                groups.setdefault(("guess was", right), []).append(gap[c])
            for (kind, v), xs in sorted(groups.items()):
                out.append({"variable": f"mean gap in {name} among guessed answers", "value": mean_sd(xs)[0],
                            "conditions": {kind: v, "answers": str(len(xs))}})
    return out


def judges(args):
    out = out_dir(args.out)
    key, qs = load(args.key), questions(args.questions)
    guesses = load(args.guesses) if args.guesses else None
    results = gaps(key, qs, load(args.judge), load(args.reference), guesses)
    dump(os.environ.get("CLAIMSET_RESULTS") or os.path.join(out, "results.json"), results)
    for r in results:
        if r["variable"].startswith("t of"):
            print(r["variable"], round(r["value"], 3), r["conditions"])


EXPLORE_R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "explore.R")
EXPLORE_COLUMNS = ("hypothesis", "answer", "judge", "score", "configuration", "provider", "tier", "condition", "x",
                   "paper", "question", "qtype", "claims", "a")


def explore_rows(key, qs, grades, hypothesis):
    """Rows of explore.csv: one per judge and answer to an answerable question, with the item variables."""
    out = []
    for c in sorted(key):
        k = key[c]
        q = qs[k["paper"]][k["question"]]
        if q["type"] not in ANSWERABLE:
            continue
        provider, tier = k["configuration"].rsplit("-", 1)
        for j, g in enumerate(grades, start=1):
            out.append({"hypothesis": hypothesis, "answer": c, "judge": j, "score": g[c]["score"],
                        "configuration": k["configuration"], "provider": provider, "tier": tier,
                        "condition": k["condition"], "x": int(k["condition"] == "claimset"), "paper": k["paper"],
                        "question": f"{k['paper']}#{k['question']}", "qtype": q["type"],
                        "claims": len(q.get("claims") or []), "a": k["turn"] - 1})
    return out


def explore(args):
    out = out_dir(args.out)
    key, qs = load(args.key), questions(args.questions)
    data = explore_rows(key, qs, [load(p) for p in args.grades], args.hypothesis)
    path = os.path.join(out, "explore.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=EXPLORE_COLUMNS)
        w.writeheader()
        w.writerows(data)
    fitted = os.path.join(out, "explored.json")
    subprocess.run(["Rscript", EXPLORE_R, path, fitted], check=True)
    results = load(fitted)
    dump(os.environ.get("CLAIMSET_RESULTS") or os.path.join(out, "results.json"), results)
    for r in results:
        if r["variable"].startswith("t of"):
            print(r["variable"], r["value"] if isinstance(r["value"], str) else round(r["value"], 3), {k: v for k, v in r["conditions"].items() if k != "hypothesis"})


def fake(args):
    out = out_dir(args.out)
    key, qs = load(args.key), questions(args.questions)
    rng = random.Random(args.seed)
    level = {}
    for c in sorted(key):
        k = key[c]
        q = (k["paper"], k["question"])
        if q not in level:
            # flags as rare as real ones can be: most questions never show them
            level[q] = (rng.random(), 0 if rng.random() < 0.6 else rng.uniform(0, 0.15),
                        0 if rng.random() < 0.6 else rng.uniform(0, 0.15))
    for j in range(1, args.judges + 1):
        g = {}
        for c in sorted(key):
            k = key[c]
            good, inv, over = level[(k["paper"], k["question"])]
            g[c] = {"question": f"{k['paper']}#{k['question']}",
                    "score": rng.choices((0, 0.5, 1), (1 - good, 0.3, good))[0],
                    "invented": int(rng.random() < inv), "overreach": int(rng.random() < over),
                    "reason": "made up for a rehearsal"}
        dump(os.path.join(out, f"grades-fake-{j}.json"), g)
    print(f"{args.judges} files of made-up grades, {len(key)} answers each")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fit")
    f.add_argument("--key", required=True)
    f.add_argument("--questions", required=True)
    f.add_argument("--grades", nargs="+", required=True)
    f.add_argument("--hypotheses", nargs=3, required=True)
    f.add_argument("--leave-out")
    f.add_argument("--out")
    j = sub.add_parser("judges")
    j.add_argument("--key", required=True)
    j.add_argument("--questions", required=True)
    j.add_argument("--judge", required=True)
    j.add_argument("--reference", required=True)
    j.add_argument("--guesses")
    j.add_argument("--out")
    x = sub.add_parser("explore")
    x.add_argument("--key", required=True)
    x.add_argument("--questions", required=True)
    x.add_argument("--grades", nargs="+", required=True)
    x.add_argument("--hypothesis", required=True)
    x.add_argument("--out")
    k = sub.add_parser("fake")
    k.add_argument("--key", required=True)
    k.add_argument("--questions", required=True)
    k.add_argument("--seed", required=True)
    k.add_argument("--judges", type=int, default=2)
    k.add_argument("--out")
    args = p.parse_args(argv)
    {"fit": fit, "judges": judges, "explore": explore, "fake": fake}[args.command](args)


if __name__ == "__main__":
    main()
