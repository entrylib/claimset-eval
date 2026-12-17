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
        (the analysis without web use, DC16). --cross FILE (the cross questions) with a cross answer key: the score
        of the cross questions alone, under one label given as --hypotheses (exploration; no paper term). When the
        model fails at every structure (rare flags), a paired t-test decides instead, and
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
    python3 analysis.py followups --chat-key RN/key.json --key answer-key.json --grades FILE [FILE] --f1 FILE --f3 FILE
                                  [--out DIR]
        The follow-ups F1 and F3 (exploration; see followups): the F3 codes by condition with a sign test over the
        pairs, and how the answers each F1 reply names as least sure scored against the chat's other answers.
    python3 analysis.py extras --key answer-key.json --questions DIR --grades FILE [FILE] --answers answers.json
                               --cross-key FILE --cross-questions FILE --cross-grades FILE [FILE]
                               [--out DIR]
        The rest of the plan's exploration (§6; see extras): the score by question type, the answers' length in
        words (all, and per configuration), and the cross questions' score split by whether the claimsets hold
        the answer; each with its mean per condition and claimset minus pdf tested over questions.
    python3 analysis.py fake --key answer-key.json --questions DIR --seed SEED [--judges 2] [--out DIR]
        Made-up grades for every answer of the key, drawn at random, unrelated to the answers and to their
        condition, the flags rare (most questions never show them): grades-fake-N.json, in the judges' format. For
        rehearsing `fit` before its deciding run; they say nothing about the study.

--out defaults to $CLAIMSET_RUN_DIR. Standard library only; `fit` runs Rscript.
"""

import argparse
import csv
import json
import math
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


CROSS_OUTCOMES = ((("cross",), "score", 2),)


def rows(key, qs, grades, hypotheses, leave_out=(), outcomes=OUTCOMES):
    """(rows of data.csv, {hypothesis: pairs left out}). grades: one {answer code: grade} per judge; leave_out:
    chats whose answers are left out."""
    out, lost = [], {}
    for h, (kinds, field, per_judge) in zip(hypotheses, outcomes):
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
    outcomes = OUTCOMES
    if args.cross:
        qs = {"cross": {q["id"]: q for q in load(args.cross)["questions"]}}
        outcomes = CROSS_OUTCOMES
    if len(grades) not in (1, 2) or len(args.hypotheses) != len(outcomes):
        sys.exit("one or two grades files, and one label per outcome (three, or one with --cross)")
    leave_out = set(load(args.leave_out)["leave_out"]) if args.leave_out else set()
    data, lost = rows(key, qs, grades, args.hypotheses, leave_out, outcomes)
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


def sign_test(plus, minus):
    """Two-sided exact sign test on the discordant pairs."""
    n = plus + minus
    if n == 0:
        return 1.0
    k = min(plus, minus)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def followups(chat_key, answer_key, grades, f1, f3):
    """Results of the follow-ups (exploration). F3: the codes by condition, overall and per configuration, and a
    sign test over the pairs of chats (claimset chat says yes or possibly, its PDF chat does not, and the reverse).
    F1: in each per-paper chat whose reply names answers, the mean score of the named answers (both judges
    averaged) minus the mean of the chat's other answers; its mean and t over chats per condition, and the
    difference claimset minus pdf."""
    out = []
    codes = f3["chats"]
    for cond in CONDITIONS:
        chats = [c for c in codes if chat_key[c]["condition"] == cond]
        for code in ("yes", "possibly", "can't tell"):
            out.append({"variable": "F3 replies", "value": sum(codes[c]["code"] == code for c in chats),
                        "conditions": {"condition": cond, "code": code, "chats": str(len(chats))}})
    for cf in sorted({k["configuration"] for c, k in chat_key.items() if c in codes}):
        for cond in CONDITIONS:
            chats = [c for c in codes if chat_key[c]["configuration"] == cf and chat_key[c]["condition"] == cond]
            out.append({"variable": "F3 replies yes or possibly", "value": sum(codes[c]["code"] != "can't tell"
                                                                                for c in chats),
                        "conditions": {"configuration": cf, "condition": cond, "chats": str(len(chats))}})
    pairs = {}
    for c in codes:
        k = chat_key[c]
        pairs.setdefault((k["configuration"], k["pair"]), {})[k["condition"]] = codes[c]["code"] != "can't tell"
    plus = sum(1 for p in pairs.values() if p.get("claimset") and not p.get("pdf"))
    minus = sum(1 for p in pairs.values() if p.get("pdf") and not p.get("claimset"))
    out.append({"variable": "F3 pairs, only the claimset chat says yes or possibly", "value": plus, "conditions": {}})
    out.append({"variable": "F3 pairs, only the PDF chat says yes or possibly", "value": minus, "conditions": {}})
    out.append({"variable": "p of the sign test, F3", "value": sign_test(plus, minus), "conditions": {}})
    score = {}
    for a, k in answer_key.items():
        score.setdefault(k["chat"], {})[k["question"]] = sum(g[a]["score"] for g in grades) / len(grades)
    gaps = {cond: [] for cond in CONDITIONS}
    for c, v in f1["chats"].items():
        if c not in score or not v["primary"]:
            continue
        named = [score[c][q] for q in v["primary"] if q in score[c]]
        others = [s for q, s in score[c].items() if q not in v["primary"]]
        if named and others:
            gaps[chat_key[c]["condition"]].append(sum(named) / len(named) - sum(others) / len(others))
    for cond in CONDITIONS:
        m, sd = mean_sd(gaps[cond])
        se = sd / len(gaps[cond]) ** 0.5
        out.append({"variable": "F1 named answers' mean score minus the chat's other answers", "value": m,
                    "unit": "difference in score", "uncertainty": [{"kind": "se", "value": se}],
                    "conditions": {"condition": cond, "chats": str(len(gaps[cond]))}})
        out.append({"variable": "t of F1 named minus other answers", "value": m / se if se else 0.0,
                    "conditions": {"condition": cond, "df": str(len(gaps[cond]) - 1)}})
    (mc, sc), (mp, sp) = mean_sd(gaps["claimset"]), mean_sd(gaps["pdf"])
    se = (sc ** 2 / len(gaps["claimset"]) + sp ** 2 / len(gaps["pdf"])) ** 0.5
    out.append({"variable": "F1 named minus other answers, claimset minus pdf", "value": mc - mp,
                "uncertainty": [{"kind": "se", "value": se}], "conditions": {}})
    out.append({"variable": "t of F1 named minus other answers, claimset minus pdf (Welch)",
                "value": (mc - mp) / se if se else 0.0, "conditions": {}})
    return out


def followups_cmd(args):
    out = out_dir(args.out)
    results = followups(load(args.chat_key), load(args.key), [load(p) for p in args.grades], load(args.f1),
                        load(args.f3))
    dump(os.environ.get("CLAIMSET_RESULTS") or os.path.join(out, "results.json"), results)
    for r in results:
        print(r["variable"], round(r["value"], 3), r["conditions"])


def compared(key, value, group, name, unit=None):
    """Results: for each group of answers, the mean of value per condition, and claimset minus pdf averaged over
    questions (each question's mean over its answers in each condition) with its paired t over questions.
    value(code, key entry) is a number or None (left out); group(key entry) is a dict of conditions."""
    per = {}
    for code, k in key.items():
        v = value(code, k)
        if v is not None:
            g = json.dumps(group(k), sort_keys=True)
            per.setdefault(g, {}).setdefault((k["paper"], k["question"]), {}).setdefault(k["condition"], []).append(v)
    out = []
    for g in sorted(per):
        cond_g, qs = json.loads(g), per[g]
        for cond in CONDITIONS:
            vals = [v for q in qs.values() for v in q.get(cond, [])]
            out.append({"variable": f"mean {name}", "value": sum(vals) / len(vals),
                        **({"unit": unit} if unit else {}),
                        "conditions": dict(cond_g, condition=cond, answers=str(len(vals)))})
        diffs = [sum(q["claimset"]) / len(q["claimset"]) - sum(q["pdf"]) / len(q["pdf"])
                 for q in qs.values() if q.get("claimset") and q.get("pdf")]
        m, sd = mean_sd(diffs)
        se = sd / len(diffs) ** 0.5
        out.append({"variable": f"{name}, claimset minus pdf, averaged over questions", "value": m,
                    **({"unit": unit} if unit else {}), "uncertainty": [{"kind": "se", "value": se}],
                    "conditions": dict(cond_g, questions=str(len(diffs)))})
        out.append({"variable": f"t of {name}, claimset minus pdf", "value": m / se if se else 0.0,
                    "conditions": dict(cond_g, df=str(len(diffs) - 1))})
    return out


def extras(key, qs, grades, answers, cross_key, cross_qs, cross_grades):
    """Results of the rest of the plan's exploration (§6): the score (both judges averaged) by question type, the
    answers' length in words (all, and per configuration), and the cross questions' score by whether the
    claimsets hold the answer (in_claimset)."""
    def score(gs):
        return lambda code, k: sum(g[code]["score"] for g in gs) / len(gs)

    words = {a["answer"]: len(a["text"].split()) for a in answers}
    out = compared(key, score(grades), lambda k: {"question type": qs[k["paper"]][k["question"]]["type"]}, "score")
    out += compared(key, lambda code, k: words[code], lambda k: {"configurations": "all"}, "answer length",
                    "words")
    out += compared(key, lambda code, k: words[code], lambda k: {"configuration": k["configuration"]},
                    "answer length", "words")
    held = {q["id"]: q["in_claimset"] for q in cross_qs["questions"]}
    out += compared(cross_key, score(cross_grades),
                    lambda k: {"cross questions": "answer in the claimsets" if held[k["question"]]
                               else "answer not in the claimsets"}, "cross score")
    return out


def extras_cmd(args):
    out = out_dir(args.out)
    results = extras(load(args.key), questions(args.questions), [load(p) for p in args.grades], load(args.answers),
                     load(args.cross_key), load(args.cross_questions), [load(p) for p in args.cross_grades])
    dump(os.environ.get("CLAIMSET_RESULTS") or os.path.join(out, "results.json"), results)
    for r in results:
        print(r["variable"], round(r["value"], 3), r["conditions"])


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
    f.add_argument("--hypotheses", nargs="+", required=True)
    f.add_argument("--cross")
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
    u = sub.add_parser("followups")
    u.add_argument("--chat-key", required=True)
    u.add_argument("--key", required=True)
    u.add_argument("--grades", nargs="+", required=True)
    u.add_argument("--f1", required=True)
    u.add_argument("--f3", required=True)
    u.add_argument("--out")
    e = sub.add_parser("extras")
    for a in ("--key", "--questions", "--answers", "--cross-key", "--cross-questions"):
        e.add_argument(a, required=True)
    e.add_argument("--grades", nargs="+", required=True)
    e.add_argument("--cross-grades", nargs="+", required=True)
    e.add_argument("--out")
    k = sub.add_parser("fake")
    k.add_argument("--key", required=True)
    k.add_argument("--questions", required=True)
    k.add_argument("--seed", required=True)
    k.add_argument("--judges", type=int, default=2)
    k.add_argument("--out")
    args = p.parse_args(argv)
    {"fit": fit, "judges": judges, "explore": explore, "followups": followups_cmd,
     "extras": extras_cmd, "fake": fake}[args.command](args)


if __name__ == "__main__":
    main()
