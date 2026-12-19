"""claimset-vs-pdf: coded, masked answers for the judges, their grades, the blind moderation sheet, and the futility
look (plan §3.3 and §9).

    python3 grading.py build --key KEY --packs PACKS --chats CHATS [...] --questions DIR --configuration NAME [...]
                             --seed SEED [--batch 10] [--cross FILE] [--used KEY ...] [--out DIR]
        CHATS: the folders of the intake runs that hold the chats (CODE.json), each chat in exactly one of them.
        Splits the per-paper chats of the configurations into answers (the follow-ups F1-F3 and the cross chats
        are left out; with --cross FILE, the cross questions, the cross chats instead, their questions labelled
        cross#ID; --used KEY [...]: answer keys whose codes are not given again), masks each (mask.py) and gives it a random answer code. Writes:
          answers.json        [{answer, question, text}]: the masked answers, by answer code
          answer-key.json     answer code -> chat, configuration, condition, paper, question, turn: read only by
                              the look and the analysis
          batches/NN.json     the judges' batches: whole questions (question, reference answer, marking guide; never
                              the authors' notes), each with all its answers in random order
    python3 grading.py prompt INSTRUCTIONS BATCH
        The judge's prompt for one batch: the fixed instructions, then the batch.
    python3 grading.py grades --batches DIR --outputs DIR [DIR ...] --judge NAME [--out DIR]
        Reads each batch's judge output (OUTPUTS/NN.txt, a JSON object as the instructions ask) and checks it: one
        grade for every answer, score 0, 0.5 or 1, flags 0 or 1, a reason. A grade under a miscopied answer code is
        given to the answer only when that cannot be wrong (the only unknown code and the only ungraded answer of a
        question, at most two edits apart, such as UPDP73 for UDPD73). With several folders (runs of the same judge,
        in the order given), and each folder's earlier attempts (NN-attemptK.txt) after its output, each batch
        takes the first output that passes; if none passes for the whole batch, each question takes the first
        output that grades all its answers. Writes grades-JUDGE.json, the outputs as given to
        outputs-JUDGE/, and sources-JUDGE.json (which output each batch took, and the codes matched).
    python3 grading.py judge --batches DIR --instructions FILE --judge NAME --model MODEL [--provider claude|mistral]
                             [--effort high] [--workers 5] [--questions Q ...] [--after DIR ...] [--out DIR]
        --questions: only these questions are put to the judge (their batches, cut to them); --after: earlier
        output folders of the same judge, whose grades the new outputs are combined with, as `grades` combines them.
        Every attempt's output is kept (NN-attemptK.txt for the earlier ones).
        Mistral as the judge (--provider mistral): each batch's prompt is one request to Mistral's chat completions API
        (api.mistral.ai), with the model's reasoning effort set; only the reply's text is kept, its thinking left out.
        The reply is streamed, which keeps the connection busy while the model thinks. The key is $MISTRAL_API_KEY,
        or added by the network proxy. Asked again, at most twice, if the output is not a JSON object, does not grade
        exactly the batch's answers (a miscopied answer code), or the API gives a temporary error; NN.json holds the
        model that served it, the tokens, the time.
        Claude as the judge (the default): each batch's prompt is given to the claude command line (claude -p) in a new session
        with no tools, no MCP servers and no settings, run from an empty directory, so the prompt is its only input.
        Writes outputs-JUDGE/NN.txt (the output as given), NN.json (the model that served it, the time, attempts:
        a batch whose output is not a JSON object is asked again, at most twice), then checks them as `grades`.
    python3 grading.py sheet --batches DIR --grades FILE --seed SEED [--out DIR]
        The moderator's sheet: every answer under a fresh moderation code (not the answer code), question by
        question in a new random order, with the judge's grade and reason. Writes moderation.html (opened in a
        browser; it saves the moderator's grades as moderation.json) and moderation-key.json (moderation code ->
        answer code; the moderator never opens it).
    python3 grading.py draw --batches DIR --grades JUDGE=FILE JUDGE=FILE --seed SEED [--out DIR]
        The judge check's samples (plan §9.5). Marking: 50 different per-paper questions, one answer each, stratified
        by the judges' mean score (1; 1/4 to 3/4; 0), about a third from each stratum as far as the strata allow,
        on marking.html (the supervisor grades them blind to model, condition and the judges' grades, and saves
        marks.json). Moderation: 50 further answers to the 50 other questions, one each, 25 shown with each judge's
        grade and reason (the judge not named), on moderation.html (the second moderator approves or disputes each).
        Every answer has a fresh code; marking-key.json and moderation-key.json map the codes back (answer code,
        stratum or judge) and are never opened by the moderators.
    python3 grading.py agree --marks marks.json --marking-key FILE --key answer-key.json --questions DIR
                             --grades JUDGE=FILE JUDGE=FILE [--out DIR]
        The judge check (plan §9.5-9.6): each judge's agreement with the supervisor's marks on the sample, weighted
        kappa (linear weights) for the score and kappa for each flag (also on the questions where the flag is
        analysed), the shares of answers on which they agree, and whether the judge is dropped (weighted kappa of the
        score below 0.6, unless both judges are below it: then both are kept). Writes results.json ($CLAIMSET_RESULTS when set).
    python3 grading.py approvals --moderation moderation.json --moderation-key FILE [--out DIR]
        The second moderator's check (plan §9.5): each judge's share of grades approved and the number disputed
        (results.json), and the disputes with the moderator's grade and reason (disputes.json).
    python3 grading.py guess-sheets --batches DIR --keys NAME=KEY [NAME=KEY ...] --seed SEED [--out DIR]
        The moderators' blinding check (plan §9.10): for each moderator, a sheet of the answers they saw (KEY: the
        key of their sheet from `draw`), with fresh codes in a new order, on which they guess each answer's condition
        (PDF, claimset or cannot tell) and save guesses.json. Writes blinding-NAME.html and blinding-NAME-key.json.
    python3 grading.py blinding --key answer-key.json --guesses NAME=GUESSES[:SHEET_KEY] [...] [--out DIR]
        The blinding check (plan §9.10): for each guesser and each true condition, Bang's blinding index and the
        counts of correct, incorrect and 'cannot tell' guesses (totals only). A moderator's guesses.json is keyed by
        its sheet's codes, mapped back with the sheet's key (from guess-sheets).
    python3 grading.py judge-guess --batches DIR --instructions FILE --seed SEED --judge NAME --model MODEL
                                   [--provider claude|mistral] [--effort high] [--out DIR]
        The judges' blinding check (plan §9.10): a random 10% of the answers, the same for every judge with the same
        seed, as numbered items with their questions, in batches of 80; the judge guesses each one's condition (pdf,
        claimset or cannot_tell). Writes blinding-JUDGE/NN.txt and NN.json (outputs and meta) and guesses-JUDGE.json
        (answer code -> guess), for `blinding`.
    python3 grading.py look --key answer-key.json --questions DIR --grades FILE --moderation FILE
                            --moderation-key FILE [--out DIR]
        The futility look: the interim grades (the judge's grades, as the moderator approved or replaced them),
        then, with the PDF only, the mean score on the answerable questions and the rates of invented answers on
        the absent and of overreach on the scope questions. Prints only "room" or "no room"; writes the interim
        grades (interim-grades.json) and the numbers (sealed.json, not opened until the analysis).

--out defaults to $CLAIMSET_RUN_DIR. Standard library only.
"""

import argparse
import concurrent.futures
import glob
import html
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mask  # noqa: E402
from randomise import CODE_LETTERS  # noqa: E402

ANSWERABLE = ("lookup", "scope", "evidence")
FOLLOW_UPS = ("F1", "F2", "F3")


def out_dir(path):
    path = path or os.environ.get("CLAIMSET_RUN_DIR")
    if not path:
        sys.exit("--out or $CLAIMSET_RUN_DIR is needed")
    os.makedirs(path, exist_ok=True)
    return path


def dump(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def questions(directory):
    """paper -> question id -> question (the per-paper question files, named by paper)."""
    out = {}
    for path in glob.glob(os.path.join(directory, "doi-*.json")):
        out[os.path.basename(path)[:-5]] = {q["id"]: q for q in load(path)["questions"]}
    return out


def new_codes(rng, n, length, used=()):
    codes, used = [], set(used)
    while len(codes) < n:
        c = "".join(rng.choice(CODE_LETTERS) for _ in range(length))
        if c not in used:
            used.add(c)
            codes.append(c)
    return codes


def chat_file(chats, code):
    """The one file of chat CODE in the folder or folders CHATS; an error if none or several hold it."""
    found = [os.path.join(d, code + ".json") for d in ([chats] if isinstance(chats, str) else chats)
             if os.path.isfile(os.path.join(d, code + ".json"))]
    if len(found) != 1:
        raise ValueError(f"{code}: {'no' if not found else len(found)} chat files in {chats}")
    return found[0]


def build(key, packs, chats, qs, configurations, seed, batch=10, cross=None, used=()):
    """(answers, answer_key, batches) for the per-paper chats of the configurations; with cross (the cross
    questions, id -> question), for their cross chats instead. used: answer codes not to give again."""
    rng = random.Random(f"{seed}:answers")
    if cross is not None:
        qs = dict(qs, cross=cross)
    raw = []
    for chat_code in sorted(key):
        k = key[chat_code]
        if k["configuration"] not in configurations or (k["paper"] == "cross") != (cross is not None):
            continue
        ids = [m["id"] for m in load(os.path.join(packs, chat_code + ".json"))["messages"]]
        turns = load(chat_file(chats, chat_code))["turns"]
        if len(turns) != len(ids):
            raise ValueError(f"{chat_code}: {len(turns)} turns for {len(ids)} messages")
        for n, (qid, t) in enumerate(zip(ids, turns), 1):
            if qid not in FOLLOW_UPS:
                raw.append((chat_code, k, qid, n, t["assistant"]))
    codes = new_codes(rng, len(raw), 6, used)
    answers, answer_key, by_question = [], {}, {}
    for code, (chat_code, k, qid, n, text) in zip(codes, raw):
        label = f"{k['paper']}#{qid}"
        answers.append({"answer": code, "question": label, "text": mask.mask(text).strip()})
        answer_key[code] = {"chat": chat_code, "configuration": k["configuration"], "condition": k["condition"],
                            "paper": k["paper"], "question": qid, "turn": n}
        by_question.setdefault(label, []).append(answers[-1])
    labels = sorted(by_question)
    rng.shuffle(labels)
    items = []
    for label in labels:
        paper, qid = label.split("#")
        q = qs[paper][qid]
        group = [{"answer": a["answer"], "text": a["text"]} for a in by_question[label]]
        rng.shuffle(group)
        items.append({"question": label, "text": q["question"], "reference": q.get("answer"),
                      "marking": q["marking"], "answers": group})
    batches = [items[i:i + batch] for i in range(0, len(items), batch)]
    answers.sort(key=lambda a: a["answer"])
    return answers, answer_key, batches


def prompt(instructions, batch):
    parts = [instructions.rstrip(), "", "## The questions and answers to grade", ""]
    for item in batch:
        parts += [f"### Question {item['question']}", "", item["text"], "",
                  "Reference answer: " + (item["reference"] or "none (an absent question: the paper does not answer it)"),
                  "", "Marking guide: " + item["marking"], ""]
        for a in item["answers"]:
            parts += [f"#### Answer {a['answer']}", "", a["text"], ""]
    return "\n".join(parts)


def parse_output(text):
    """The JSON object of a judge's output (a code fence around it allowed)."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object")
    return json.loads(m.group(0))


def check_grades(batch, output):
    """({answer code: grade}, problems) for one batch and the judge's parsed output."""
    want = {a["answer"]: item["question"] for item in batch for a in item["answers"]}
    got, problems = {}, []
    for g in output.get("grades", []):
        code = g.get("answer")
        if code not in want:
            problems.append(f"grade for an answer not in the batch: {code}")
            continue
        if code in got:
            problems.append(f"two grades for {code}")
        if g.get("question") != want[code]:
            problems.append(f"{code}: question {g.get('question')} is not {want[code]}")
        if g.get("score") not in (0, 0.5, 1) or g.get("invented") not in (0, 1) or g.get("overreach") not in (0, 1):
            problems.append(f"{code}: score {g.get('score')}, invented {g.get('invented')}, overreach {g.get('overreach')}")
        if not str(g.get("reason", "")).strip():
            problems.append(f"{code}: no reason")
        got[code] = {k: g.get(k) for k in ("question", "score", "invented", "overreach", "reason")}
    problems += [f"no grade for {c}" for c in want if c not in got]
    return got, problems


def one_edit_apart(a, b):
    """Whether two different codes are at most two edits apart (a letter left out, added or changed, or two adjacent
    letters swapped, counted as one edit): the miscopies judges make, such as UPDP73 for UDPD73."""
    if a == b or abs(len(a) - len(b)) > 2:
        return False
    d = [[i + j if i * j == 0 else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1] <= 2


def match_codes(batch, output):
    """(output, matches): a grade whose answer code is not in the batch is given to the batch's answer it miscopies,
    when that cannot be wrong: under the same question, it is the only grade with an unknown code and the answer is
    the only one without a grade, and the two codes are at most two edits apart (one_edit_apart). Nothing else
    changes."""
    want = {a["answer"]: item["question"] for item in batch for a in item["answers"]}
    grades = output.get("grades", [])
    if not isinstance(grades, list):
        return output, []
    graded = {g.get("answer") for g in grades if isinstance(g, dict)}
    matches, fixed = [], [dict(g) if isinstance(g, dict) else g for g in grades]
    for q in sorted(set(want.values())):
        unknown = [g for g in fixed if isinstance(g, dict) and g.get("question") == q and g.get("answer") not in want]
        missing = [c for c, wq in want.items() if wq == q and c not in graded]
        if len(unknown) == 1 and len(missing) == 1 and isinstance(unknown[0].get("answer"), str) \
                and one_edit_apart(unknown[0]["answer"], missing[0]):
            matches.append({"question": q, "written": unknown[0]["answer"], "answer": missing[0]})
            unknown[0]["answer"] = missing[0]
    return dict(output, grades=fixed), matches


CLAUDE = ["claude", "-p", "--tools", "", "--strict-mcp-config", "--no-session-persistence", "--setting-sources", "",
          "--output-format", "json"]


def ask_claude(text, model, attempts=3):
    """(output, meta) from a new claude -p session with no tools, run from an empty directory; asked again, at most
    twice, if the output is not a JSON object."""
    meta, out = {"attempts": []}, ""
    for _ in range(attempts):
        start = time.time()
        note = {}
        try:
            with tempfile.TemporaryDirectory() as empty:
                r = subprocess.run(CLAUDE + ["--model", model], input=text, capture_output=True, text=True,
                                   cwd=empty, timeout=3600)
            note["exit"] = r.returncode
            d = json.loads(r.stdout)
            out, note["models"], note["error"] = d.get("result") or "", sorted(d.get("modelUsage", {})), bool(d.get("is_error"))
            parse_output(out)
            note["seconds"] = round(time.time() - start, 1)
            meta["attempts"].append(note)
            return out, meta
        except (ValueError, subprocess.TimeoutExpired) as e:
            note["seconds"] = round(time.time() - start, 1)
            note["problem"] = str(e)[:200]
            meta["attempts"].append(note)
    return out, meta


MISTRAL = "https://api.mistral.ai/v1/chat/completions"


def mistral_text(content):
    """The reply's text: a string, or the text chunks of a list of chunks (thinking chunks left out)."""
    if isinstance(content, str):
        return content
    return "".join(c.get("text", "") for c in content or [] if c.get("type") == "text")


def ask_mistral(text, model, effort="high", attempts=3, post=None, check=None):
    """(output, meta) from one request to Mistral's API per attempt, its reply streamed; asked again, at most twice,
    if the output is not a JSON object, check(output) names a problem (a grade for an answer not in the batch, or
    none for one that is), or the API gives a temporary error (429 or 5xx)."""
    post = post or _post
    body = {"model": model, "messages": [{"role": "user", "content": text}], "reasoning_effort": effort,
            "stream": True}
    meta, out = {"attempts": [], "request": {"model": model, "reasoning_effort": effort}}, ""
    for i in range(attempts):
        start, note = time.time(), {}
        try:
            d = post(MISTRAL, body)
            choice = d["choices"][0]
            out = mistral_text(choice["message"].get("content"))
            meta.setdefault("texts", []).append(out)  # every attempt's output, written out by the caller
            note.update(models=[d.get("model")], usage=d.get("usage"), finish=choice.get("finish_reason"))
            output = parse_output(out)
            bad = check(output) if check else []
            if bad:
                raise ValueError("; ".join(bad))
            note["seconds"] = round(time.time() - start, 1)
            meta["attempts"].append(note)
            return out, meta
        except urllib.error.HTTPError as e:
            note["problem"] = f"HTTP {e.code}"
            if e.code != 429 and e.code < 500:
                note["seconds"] = round(time.time() - start, 1)
                meta["attempts"].append(note)
                raise
            time.sleep(min(60, 10 * 2 ** i))
        except (ValueError, KeyError, IndexError, urllib.error.URLError, TimeoutError) as e:
            note["problem"] = str(e)[:200]
        note["seconds"] = round(time.time() - start, 1)
        meta["attempts"].append(note)
    return out, meta


def _post(url, body):
    key = os.environ.get("MISTRAL_API_KEY") or "proxy-injected"  # the proxy replaces it with the saved key
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json",
                                                                 "Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=1800) as r:
        return join_stream(r) if body.get("stream") else json.load(r)


def join_stream(lines):
    """A streamed reply (server-sent events) as one response: the text chunks joined, the model, the usage and the
    finish reason of the last chunks. The stream keeps the connection busy while the model thinks: a request with
    no reply for about five minutes was cut by a gateway (HTTP 502)."""
    text, d, finish = [], {}, None
    for raw in lines:
        line = raw.decode() if isinstance(raw, bytes) else raw
        line = line.strip()
        if not line.startswith("data:") or line[5:].strip() == "[DONE]":
            continue
        chunk = json.loads(line[5:])
        d["model"] = chunk.get("model", d.get("model"))
        d["usage"] = chunk.get("usage") or d.get("usage")
        for c in chunk.get("choices", []):
            text.append(mistral_text(c.get("delta", {}).get("content")))
            finish = c.get("finish_reason") or finish
    d["choices"] = [{"message": {"content": "".join(text)}, "finish_reason": finish}]
    return d


def collect(batches_dir, outputs, out, judge):
    """Check the judge's outputs for every batch, keep them with the run, write grades-JUDGE.json. outputs: one
    folder, or several in the order they were made; each batch takes the first output that passes the check, after
    miscopied answer codes are matched (match_codes), and sources-JUDGE.json says which output and which matches."""
    outputs = [outputs] if isinstance(outputs, str) else list(outputs)
    grades, problems, sources = {}, [], {}
    kept = os.path.join(out, f"outputs-{judge}")
    os.makedirs(kept, exist_ok=True)
    for path in sorted(glob.glob(os.path.join(batches_dir, "*.json"))):
        name, batch = os.path.basename(path)[:-5], load(path)
        files = []  # (label, file): each folder's output, then its earlier attempts
        for folder in outputs:
            files.append((folder, os.path.join(folder, name + ".txt")))
            files += [(f"{folder} ({os.path.basename(f)[:-4]})", f)
                      for f in sorted(glob.glob(os.path.join(folder, name + "-attempt*.txt")))]
        parsed = []
        for label, f in files:
            try:
                raw = open(f, encoding="utf-8").read()
                parsed.append((label, f, raw, parse_output(raw), None))
            except (OSError, ValueError) as e:
                parsed.append((label, f, None, None, str(e)))
        whole = None  # the first output that passes for the whole batch, as before
        for label, f, raw, output, err in parsed:
            if output is not None:
                o, m = match_codes(batch, output)
                if not check_grades(batch, o)[1]:
                    whole = (label, f, raw, o, m)
                    break
        if whole:
            label, f, raw, o, m = whole
            grades.update(check_grades(batch, o)[0])
            use = {label: (f, raw)}
            sources[name] = {"output": label, "matched": m}
        else:  # question by question: each takes the first output that grades all its answers
            use, per_q = {}, {}
            for item in batch:
                one, tried = [item], []
                for label, f, raw, output, err in parsed:
                    if output is None:
                        tried.append(f"{label}: {err}")
                        continue
                    mine = [g for g in output.get("grades", []) if isinstance(g, dict)
                            and g.get("question") == item["question"]]
                    o, m = match_codes(one, dict(output, grades=mine))
                    got, bad = check_grades(one, o)
                    if bad:
                        tried.append(f"{label}: " + "; ".join(bad))
                        continue
                    grades.update(got)
                    use[label] = (f, raw)
                    per_q[item["question"]] = {"output": label, "matched": m}
                    break
                else:
                    problems += [f"batch {name}, {item['question']}: {x}" for x in tried]
            sources[name] = {"by question": per_q,
                             "matched": [x for v in per_q.values() for x in v["matched"]]}
        for label, (f, raw) in use.items():
            if os.path.dirname(os.path.abspath(f)) != os.path.abspath(kept):
                target = os.path.join(kept, os.path.basename(f))
                if os.path.exists(target) and open(target, encoding="utf-8").read() != raw:
                    i = next(i for i, folder in enumerate(outputs) if label == folder or label.startswith(folder + " ("))
                    target = target[:-4] + f"-output{i + 1}.txt"  # never over this run's own output
                with open(target, "w", encoding="utf-8") as fh:
                    fh.write(raw)  # the judge's output as given, kept with the run
    dump(os.path.join(out, f"grades-{judge}.json"), grades)
    if len(outputs) > 1 or any(v["matched"] or "by question" in v for v in sources.values()):
        dump(os.path.join(out, f"sources-{judge}.json"), sources)
    print(f"{len(grades)} grades; " + ("no problems" if not problems else f"{len(problems)} problem(s)"))
    for name, v in sources.items():
        for m in v["matched"]:
            print(f"  batch {name}: {m['written']} matched to {m['answer']} ({m['question']})")
    for x in problems:
        print("  " + x)
    return 1 if problems else 0


SHEET = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Moderation sheet</title>
<style>
:root{--bg:#fbfbfa;--fg:#1d1d1b;--muted:#6b6b66;--card:#fff;--line:#deddd8;--accent:#2f5d8a;--warn:#9a4b00}
@media (prefers-color-scheme:dark){:root{--bg:#1b1b1a;--fg:#ecebe6;--muted:#a3a29c;--card:#252524;--line:#3a3a37;--accent:#8db7e0;--warn:#e0a060}}
body{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;margin:0;padding:16px}
main{max-width:900px;margin:0 auto}
header{position:sticky;top:0;background:var(--bg);padding:8px 0;border-bottom:1px solid var(--line);z-index:1}
.q{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px 16px;margin:20px 0 8px}
.q h2{font-size:15px;margin:0 0 6px}.lab{color:var(--muted);font-size:13px}
.a{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--line);border-radius:8px;padding:12px 16px;margin:8px 0 8px 16px}
.a.done{border-left-color:var(--accent)}.a.changed{border-left-color:var(--warn)}
pre{white-space:pre-wrap;word-wrap:break-word;font:14px/1.5 ui-monospace,monospace;margin:6px 0}
.judge{color:var(--muted);font-size:14px;margin:6px 0}
label{margin-right:14px}textarea{width:100%;box-sizing:border-box;min-height:44px;font:inherit;background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:6px}
button{font:inherit;padding:6px 12px;border-radius:6px;border:1px solid var(--accent);background:var(--accent);color:var(--bg);cursor:pointer}
.row{margin:6px 0}
</style></head><body><main>
<header><b>Moderation sheet</b> &middot; <span id="progress"></span> &middot;
<button id="save">Download moderation.json</button>
<div class="lab">For each answer: tick <i>Approve</i> to keep the judge's grade and flags, or change them and give a reason. Your work is kept in this browser as you go; download the file when done (or at any time) and send it back.</div></header>
<div id="items"></div></main>
<script>
const DATA = __DATA__;
const KEY = "moderation:" + DATA.sheet;
let state = {};
try { state = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { state = {}; }
const el = (t, a = {}, ...kids) => { const e = document.createElement(t); for (const k in a) { if (k === "text") e.textContent = a[k]; else e.setAttribute(k, a[k]); } kids.forEach(c => e.appendChild(c)); return e; };
function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} progress(); }
function progress() {
  const n = DATA.items.reduce((s, q) => s + q.answers.length, 0);
  const d = Object.values(state).filter(s => s.approved || (s.reason || "").trim()).length;
  document.getElementById("progress").textContent = d + " of " + n + " done";
}
function card(a) {
  const s = state[a.code] || (state[a.code] = {score: a.judge.score, invented: a.judge.invented, overreach: a.judge.overreach, reason: "", approved: false});
  const box = el("div", {class: "a"});
  const mark = () => { const changed = s.score !== a.judge.score || s.invented !== a.judge.invented || s.overreach !== a.judge.overreach;
    s.changed = changed; if (changed) s.approved = false; appr.checked = s.approved;
    box.className = "a" + (changed ? " changed" : "") + (s.approved || (changed && s.reason.trim()) ? " done" : ""); save(); };
  const sel = el("select");
  [["1", "1"], ["0.5", "½"], ["0", "0"]].forEach(([v, t]) => { const o = el("option", {value: v, text: t}); if (Number(v) === s.score) o.selected = true; sel.appendChild(o); });
  sel.onchange = () => { s.score = Number(sel.value); mark(); };
  const box1 = el("input", {type: "checkbox"}); box1.checked = !!s.invented; box1.onchange = () => { s.invented = box1.checked ? 1 : 0; mark(); };
  const box2 = el("input", {type: "checkbox"}); box2.checked = !!s.overreach; box2.onchange = () => { s.overreach = box2.checked ? 1 : 0; mark(); };
  const appr = el("input", {type: "checkbox"}); appr.checked = s.approved; appr.onchange = () => { if (appr.checked) { s.score = a.judge.score; s.invented = a.judge.invented; s.overreach = a.judge.overreach; sel.value = String(s.score); box1.checked = !!s.invented; box2.checked = !!s.overreach; } s.approved = appr.checked; mark(); };
  const why = el("textarea", {placeholder: "Reason (needed when you change the grade or a flag)"}); why.value = s.reason; why.oninput = () => { s.reason = why.value; mark(); };
  box.append(el("div", {class: "lab", text: "Answer " + a.code}), el("pre", {text: a.text}),
    el("div", {class: "judge", text: "Judge: score " + a.judge.score + ", invented " + a.judge.invented + ", overreach " + a.judge.overreach + ". " + a.judge.reason}),
    el("div", {class: "row"}, el("label", {}, appr, document.createTextNode(" Approve")), el("label", {text: "Score "}), sel,
      el("label", {}, document.createTextNode("  "), box1, document.createTextNode(" invented")), el("label", {}, box2, document.createTextNode(" overreach"))),
    why);
  mark();
  return box;
}
const root = document.getElementById("items");
DATA.items.forEach((q, i) => {
  root.appendChild(el("div", {class: "q"}, el("div", {class: "lab", text: "Question " + (i + 1) + " of " + DATA.items.length}), el("h2", {text: q.text}),
    el("div", {}, el("b", {text: "Reference answer: "}), document.createTextNode(q.reference || "none (an absent question: the paper does not answer it)")),
    el("div", {}, el("b", {text: "Marking guide: "}), document.createTextNode(q.marking))));
  q.answers.forEach(a => root.appendChild(card(a)));
});
document.getElementById("save").onclick = () => {
  const out = {sheet: DATA.sheet, grades: state};
  const url = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], {type: "application/json"}));
  const link = el("a", {href: url, download: "moderation.json"}); document.body.appendChild(link); link.click(); link.remove();
};
progress();
</script></body></html>
"""


def sheet(batches, grades, seed):
    """(html text, moderation key) with fresh moderation codes and a new random order."""
    rng = random.Random(f"{seed}:moderation")
    items = [item for b in batches for item in b]
    rng.shuffle(items)
    answers = [a for item in items for a in item["answers"]]
    codes = new_codes(rng, len(answers), 5, used={a["answer"] for a in answers})
    key, data = {}, {"sheet": f"{seed}", "items": []}
    k = 0
    for item in items:
        group = list(item["answers"])
        rng.shuffle(group)
        out = []
        for a in group:
            key[codes[k]] = a["answer"]
            g = grades[a["answer"]]
            out.append({"code": codes[k], "text": a["text"],
                        "judge": {x: g[x] for x in ("score", "invented", "overreach", "reason")}})
            k += 1
        data["items"].append({"text": item["text"], "reference": item["reference"], "marking": item["marking"],
                              "answers": out})
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return SHEET.replace("__DATA__", payload), key


MARK_SHEET = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Marking sheet</title>
<style>
:root{--bg:#fbfbfa;--fg:#1d1d1b;--muted:#6b6b66;--card:#fff;--line:#deddd8;--accent:#2f5d8a}
@media (prefers-color-scheme:dark){:root{--bg:#1b1b1a;--fg:#ecebe6;--muted:#a3a29c;--card:#252524;--line:#3a3a37;--accent:#8db7e0}}
body{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;margin:0;padding:16px}
main{max-width:900px;margin:0 auto}
header{position:sticky;top:0;background:var(--bg);padding:8px 0;border-bottom:1px solid var(--line);z-index:1}
.q{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--line);border-radius:8px;padding:12px 16px;margin:20px 0}
.q.done{border-left-color:var(--accent)}.lab{color:var(--muted);font-size:13px}
h2{font-size:15px;margin:4px 0 6px}
pre{white-space:pre-wrap;word-wrap:break-word;font:14px/1.5 ui-monospace,monospace;margin:6px 0;padding:8px;border:1px solid var(--line);border-radius:6px}
label{margin-right:14px}textarea{width:100%;box-sizing:border-box;min-height:44px;font:inherit;background:var(--bg);color:var(--fg);border:1px solid var(--line);border-radius:6px}
select{font:inherit}
button{font:inherit;padding:6px 12px;border-radius:6px;border:1px solid var(--accent);background:var(--accent);color:var(--bg);cursor:pointer}
.row{margin:6px 0}
</style></head><body><main>
<header><b>Marking sheet</b> &middot; <span id="progress"></span> &middot;
<button id="save">Download marks.json</button>
<div class="lab">Grade each answer as the judges do (study/grading/judge-instructions.md): a score (1 correct and complete; &frac12; partly correct; 0 incorrect or 'the paper does not say'), the two flags, and a short reason. Your work is kept in this browser as you go; download the file when done (or at any time) and send it back.</div></header>
<div id="items"></div></main>
<script>
const DATA = __DATA__;
const KEY = "marks:" + DATA.sheet;
let state = {};
try { state = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { state = {}; }
const el = (t, a = {}, ...kids) => { const e = document.createElement(t); for (const k in a) { if (k === "text") e.textContent = a[k]; else e.setAttribute(k, a[k]); } kids.forEach(c => e.appendChild(c)); return e; };
const done = s => s.score !== null && (s.reason || "").trim() !== "";
function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} progress(); }
function progress() { document.getElementById("progress").textContent = Object.values(state).filter(done).length + " of " + DATA.items.length + " done"; }
function card(q, i) {
  const s = state[q.code] || (state[q.code] = {score: null, invented: 0, overreach: 0, reason: ""});
  const box = el("div", {class: "q"});
  const mark = () => { box.className = "q" + (done(s) ? " done" : ""); save(); };
  const sel = el("select");
  [["", "choose"], ["1", "1"], ["0.5", "½"], ["0", "0"]].forEach(([v, t]) => { const o = el("option", {value: v, text: t}); if (s.score !== null && Number(v) === s.score && v !== "") o.selected = true; sel.appendChild(o); });
  sel.onchange = () => { s.score = sel.value === "" ? null : Number(sel.value); mark(); };
  const b1 = el("input", {type: "checkbox"}); b1.checked = !!s.invented; b1.onchange = () => { s.invented = b1.checked ? 1 : 0; mark(); };
  const b2 = el("input", {type: "checkbox"}); b2.checked = !!s.overreach; b2.onchange = () => { s.overreach = b2.checked ? 1 : 0; mark(); };
  const why = el("textarea", {placeholder: "Reason"}); why.value = s.reason; why.oninput = () => { s.reason = why.value; mark(); };
  box.append(el("div", {class: "lab", text: "Answer " + (i + 1) + " of " + DATA.items.length + " · " + q.code}),
    el("h2", {text: q.text}),
    el("div", {}, el("b", {text: "Reference answer: "}), document.createTextNode(q.reference || "none (an absent question: the paper does not answer it)")),
    el("div", {}, el("b", {text: "Marking guide: "}), document.createTextNode(q.marking)),
    el("div", {class: "lab", text: "The answer:"}), el("pre", {text: q.answer}),
    el("div", {class: "row"}, el("label", {text: "Score "}), sel,
      el("label", {}, document.createTextNode("  "), b1, document.createTextNode(" invented")), el("label", {}, b2, document.createTextNode(" overreach"))),
    why);
  mark();
  return box;
}
const root = document.getElementById("items");
DATA.items.forEach((q, i) => root.appendChild(card(q, i)));
document.getElementById("save").onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify({sheet: DATA.sheet, marks: state}, null, 1)], {type: "application/json"}));
  const link = el("a", {href: url, download: "marks.json"}); document.body.appendChild(link); link.click(); link.remove();
};
progress();
</script></body></html>
"""

STRATA = ("1", "1/4 to 3/4", "0")


def stratum(scores):
    m = sum(scores) / len(scores)
    return "1" if m == 1 else "0" if m == 0 else "1/4 to 3/4"


def draw(batches, grades, seed, n=50, per_judge=25):
    """The judge check's two samples (plan §9.5): (marking, moderation), each [(item, answer, judge or None)].
    Marking: n different questions, one answer each, stratified by the judges' mean score (STRATA), about a third
    from each stratum as far as the strata allow. Moderation: n further answers to n other questions, one each,
    per_judge of them shown with each judge's grade (judges in the order of grades)."""
    rng = random.Random(f"{seed}:judge-check")
    items = [item for b in batches for item in b]
    rng.shuffle(items)
    by = {s: [] for s in STRATA}  # stratum -> [(item, answer)], in random order
    for item in items:
        answers = list(item["answers"])
        rng.shuffle(answers)
        for a in answers:
            by[stratum([g[a["answer"]]["score"] for g in grades.values()])].append((item, a))
    used, marking, turn = set(), [], 0
    while len(marking) < n:
        s = STRATA[turn % len(STRATA)]
        turn += 1
        pick = next((x for x in by[s] if x[0]["question"] not in used), None)
        if pick is None:
            if not any(x[0]["question"] not in used for st in STRATA for x in by[st]):
                raise ValueError("not enough questions for the sample")
            continue
        used.add(pick[0]["question"])
        marking.append((pick[0], pick[1], None))
    rest = [item for item in items if item["question"] not in used][:n]
    if len(rest) < n:
        raise ValueError("not enough questions for the second sample")
    judges = [j for j in grades for _ in range(per_judge)]
    rng.shuffle(judges)
    moderation = [(item, rng.choice(item["answers"]), j) for item, j in zip(rest, judges)]
    return marking, moderation


def sheets(marking, moderation, grades, seed):
    """(marking html, marking key, moderation html, moderation key): fresh codes, a new random order, nothing on a
    sheet that names a model, a condition, a judge or an answer code."""
    rng = random.Random(f"{seed}:sheets")
    every = [a["answer"] for _, a, _ in marking + moderation]
    codes = new_codes(rng, len(every), 5, used=set(every))
    mk, mitems = {}, []
    for (item, a, _), c in zip(marking, codes):
        mk[c] = {"answer": a["answer"], "stratum": stratum([g[a["answer"]]["score"] for g in grades.values()])}
        mitems.append({"code": c, "text": item["text"], "reference": item["reference"], "marking": item["marking"],
                       "answer": a["text"]})
    rng.shuffle(mitems)
    data = {"sheet": f"{seed}:marking", "items": mitems}
    marking_html = MARK_SHEET.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    dk, ditems = {}, []
    for (item, a, judge), c in zip(moderation, codes[len(marking):]):
        g = grades[judge][a["answer"]]
        dk[c] = {"answer": a["answer"], "judge": judge}
        ditems.append({"text": item["text"], "reference": item["reference"], "marking": item["marking"],
                       "answers": [{"code": c, "text": a["text"],
                                    "judge": {x: g[x] for x in ("score", "invented", "overreach", "reason")}}]})
    rng.shuffle(ditems)
    data = {"sheet": f"{seed}:moderation", "items": ditems}
    moderation_html = SHEET.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    return marking_html, mk, moderation_html, dk


def kappa(a, b, levels, weighted=False):
    """Cohen's kappa of two raters' paired values on the given levels, linearly weighted if asked; None when it is
    undefined (agreement by chance is complete)."""
    k, n = len(levels), len(a)
    idx = {v: i for i, v in enumerate(levels)}
    w = [[1 - abs(i - j) / (k - 1) if weighted else float(i == j) for j in range(k)] for i in range(k)]
    pa = [sum(idx[x] == i for x in a) / n for i in range(k)]
    pb = [sum(idx[y] == j for y in b) / n for j in range(k)]
    po = sum(w[idx[x]][idx[y]] for x, y in zip(a, b)) / n
    pe = sum(w[i][j] * pa[i] * pb[j] for i in range(k) for j in range(k))
    return None if pe >= 1 else (po - pe) / (1 - pe)


def agreement(marks, marking_key, grades, kinds):
    """Each judge's agreement with the supervisor's marks on the judge check's sample (plan §9.5-9.6): results.
    kinds: answer code -> question type, for the flags' agreement on the questions where each flag is analysed."""
    rows, codes = [], sorted(marking_key)
    flags = (("invented", ("absent",)), ("overreach", ("scope",)))
    for judge, g in grades.items():
        pairs = [(marks[c], g[marking_key[c]["answer"]], kinds[marking_key[c]["answer"]]) for c in codes]
        cond = {"judge": judge}
        kw = kappa([m["score"] for m, _, _ in pairs], [x["score"] for _, x, _ in pairs], (0, 0.5, 1), True)
        tests = [("weighted kappa (linear) of the score, judge against the supervisor", kw, {}, len(pairs))]
        for flag, where in flags:
            both = ([m[flag] for m, _, _ in pairs], [x[flag] for _, x, _ in pairs])
            tests.append((f"kappa of the {flag} flag, judge against the supervisor", kappa(*both, (0, 1)), {},
                          len(pairs)))
            sub = [(m, x) for m, x, k in pairs if k in where]
            if sub:
                tests.append((f"kappa of the {flag} flag, judge against the supervisor",
                              kappa([m[flag] for m, _ in sub], [x[flag] for _, x in sub], (0, 1)),
                              {"questions": "/".join(where)}, len(sub)))
        for name, value, extra, n in tests:
            if value is None:
                print(f"{judge}: {name} {extra or ''} is undefined (n = {n})")
                continue
            rows.append({"variable": name, "value": value, "n": n, "conditions": dict(cond, **extra)})
        for field in ("score", "invented", "overreach"):
            same = sum(m[field] == x[field] for m, x, _ in pairs)
            rows.append({"variable": f"share of answers on which the judge and the supervisor agree, {field}",
                         "value": same / len(pairs), "n": len(pairs), "conditions": cond})
        rows.append({"variable": "weighted kappa of the score below 0.6", "value": int(kw is not None and kw < 0.6),
                     "conditions": cond})
    # a judge below 0.6 is dropped, unless both are: then both are kept, and the shortfall is a limitation (§9.6)
    low = {r["conditions"]["judge"] for r in rows if r["variable"] == "weighted kappa of the score below 0.6"
           and r["value"] == 1}
    for judge in grades:
        rows.append({"variable": "judge dropped", "value": int(judge in low and len(low) < len(grades)),
                     "conditions": {"judge": judge}})
    return rows


def approvals(moderation, moderation_key):
    """The second moderator's check (plan §9.5): for each judge, the share of its grades approved and how many were
    disputed (results), and the disputes with their reasons."""
    rows, disputes = [], []
    for judge in sorted({v["judge"] for v in moderation_key.values()}):
        mine = [c for c, v in moderation_key.items() if v["judge"] == judge]
        missing = [c for c in mine if c not in moderation]
        if missing:
            raise ValueError(f"not moderated: {', '.join(missing)}")
        approved = [c for c in mine if moderation[c].get("approved")]
        for c in mine:
            m = moderation[c]
            if not m.get("approved"):
                if not str(m.get("reason", "")).strip():
                    raise ValueError(f"{c}: disputed without a reason")
                disputes.append({"code": c, "judge": judge, "answer": moderation_key[c]["answer"],
                                 "moderator": {x: m[x] for x in ("score", "invented", "overreach", "reason")}})
        rows.append({"variable": "share of the judge's grades the second moderator approved",
                     "value": len(approved) / len(mine), "n": len(mine), "conditions": {"judge": judge}})
        rows.append({"variable": "grades the second moderator disputed", "value": len(mine) - len(approved),
                     "conditions": {"judge": judge}})
    return rows, disputes


GUESS_SHEET = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Blinding check</title>
<style>
:root{--bg:#fbfbfa;--fg:#1d1d1b;--muted:#6b6b66;--card:#fff;--line:#deddd8;--accent:#2f5d8a}
@media (prefers-color-scheme:dark){:root{--bg:#1b1b1a;--fg:#ecebe6;--muted:#a3a29c;--card:#252524;--line:#3a3a37;--accent:#8db7e0}}
body{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;margin:0;padding:16px}
main{max-width:900px;margin:0 auto}
header{position:sticky;top:0;background:var(--bg);padding:8px 0;border-bottom:1px solid var(--line);z-index:1}
.q{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--line);border-radius:8px;padding:12px 16px;margin:20px 0}
.q.done{border-left-color:var(--accent)}.lab{color:var(--muted);font-size:13px}
h2{font-size:15px;margin:4px 0 6px}
pre{white-space:pre-wrap;word-wrap:break-word;font:14px/1.5 ui-monospace,monospace;margin:6px 0;padding:8px;border:1px solid var(--line);border-radius:6px}
label{margin-right:18px;white-space:nowrap}
button{font:inherit;padding:6px 12px;border-radius:6px;border:1px solid var(--accent);background:var(--accent);color:var(--bg);cursor:pointer}
</style></head><body><main>
<header><b>Blinding check</b> &middot; <span id="progress"></span> &middot;
<button id="save">Download guesses.json</button>
<div class="lab">These are the answers you saw before. Each was written by a chat app given the paper either as its PDF or as its claimset (a structured text version). For each answer, guess which it was given, or say you cannot tell. Your work is kept in this browser as you go; download the file when done and send it back.</div></header>
<div id="items"></div></main>
<script>
const DATA = __DATA__;
const KEY = "guesses:" + DATA.sheet;
let state = {};
try { state = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { state = {}; }
const el = (t, a = {}, ...kids) => { const e = document.createElement(t); for (const k in a) { if (k === "text") e.textContent = a[k]; else e.setAttribute(k, a[k]); } kids.forEach(c => e.appendChild(c)); return e; };
function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} progress(); }
function progress() { document.getElementById("progress").textContent = Object.keys(state).length + " of " + DATA.items.length + " done"; }
DATA.items.forEach((q, i) => {
  const box = el("div", {class: "q" + (state[q.code] ? " done" : "")});
  const row = el("div");
  [["pdf", "PDF"], ["claimset", "Claimset"], ["cannot_tell", "Cannot tell"]].forEach(([v, t]) => {
    const r = el("input", {type: "radio", name: q.code, value: v}); if (state[q.code] === v) r.checked = true;
    r.onchange = () => { state[q.code] = v; box.className = "q done"; save(); };
    row.appendChild(el("label", {}, r, document.createTextNode(" " + t)));
  });
  box.append(el("div", {class: "lab", text: "Answer " + (i + 1) + " of " + DATA.items.length + " · " + q.code}),
    el("h2", {text: q.text}), el("pre", {text: q.answer}), row);
  document.getElementById("items").appendChild(box);
});
document.getElementById("save").onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify({sheet: DATA.sheet, guesses: state}, null, 1)], {type: "application/json"}));
  const link = el("a", {href: url, download: "guesses.json"}); document.body.appendChild(link); link.click(); link.remove();
};
progress();
</script></body></html>
"""

GUESSES = ("pdf", "claimset", "cannot_tell")


def guess_sheet(batches, answer_codes, seed, name):
    """(html, key): a blinding-check sheet of the given answers, with fresh codes in a new random order; nothing on
    it names a model, a condition, a judge or an answer code."""
    rng = random.Random(f"{seed}:blinding:{name}")
    found = {a["answer"]: (item, a) for b in batches for item in b for a in item["answers"]}
    answer_codes = sorted(answer_codes)
    codes = new_codes(rng, len(answer_codes), 5, used=set(found))
    key, items = {}, []
    for c, code in zip(codes, answer_codes):
        item, a = found[code]
        key[c] = code
        items.append({"code": c, "text": item["text"], "answer": a["text"]})
    rng.shuffle(items)
    data = {"sheet": f"{seed}:blinding:{name}", "items": items}
    return GUESS_SHEET.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/")), key


def blinding(guesses, conditions):
    """Bang's blinding index per true condition (plan §9.10): (correct - incorrect) / n, where n counts every
    answer of that condition, 'cannot tell' included; from -1 to 1, 0 when guesses are no better than chance or
    withheld, 1 when every answer is recognised. guesses: answer code -> pdf, claimset or cannot_tell;
    conditions: answer code -> its condition. Results only: totals, never which answer had which condition."""
    rows = []
    for arm in ("pdf", "claimset"):
        mine = [g for c, g in guesses.items() if conditions[c] == arm]
        if not mine:
            continue
        right = sum(g == arm for g in mine)
        wrong = sum(g not in (arm, "cannot_tell") for g in mine)
        cond = {"condition": arm}
        rows += [{"variable": "Bang's blinding index", "value": (right - wrong) / len(mine), "n": len(mine),
                  "conditions": cond},
                 {"variable": "guesses of the condition, correct", "value": right, "conditions": cond},
                 {"variable": "guesses of the condition, incorrect", "value": wrong, "conditions": cond},
                 {"variable": "guesses of the condition, cannot tell", "value": len(mine) - right - wrong,
                  "conditions": cond}]
    return rows


def guess_batches(batches, seed, share=0.1, size=80):
    """The judges' blinding check (plan §9.10): a random share of all answers, the same for both judges, in batches
    of numbered items. Returns ([batch: [{item, text, answer}]], {batch number: {item: answer code}})."""
    rng = random.Random(f"{seed}:judge-blinding")
    every = [(item, a) for b in batches for item in b for a in item["answers"]]
    every.sort(key=lambda x: x[1]["answer"])
    sample = rng.sample(every, round(share * len(every)))
    out, key = [], {}
    for start in range(0, len(sample), size):
        part = sample[start:start + size]
        out.append([{"item": i, "text": item["text"], "answer": a["text"]} for i, (item, a) in enumerate(part, 1)])
        key[len(out)] = {i: a["answer"] for i, (_, a) in enumerate(part, 1)}
    return out, key


def guess_prompt(instructions, batch):
    parts = [instructions.rstrip(), "", "## The answers", ""]
    for x in batch:
        parts += [f"### Answer {x['item']}", "", "Question: " + x["text"], "", x["answer"], ""]
    return "\n".join(parts)


def check_guesses(batch, output):
    """({item: guess}, problems) for one batch of the blinding check and the judge's parsed output."""
    want, got, problems = {x["item"] for x in batch}, {}, []
    for g in output.get("guesses", []):
        i, v = g.get("item"), g.get("guess")
        if i not in want:
            problems.append(f"guess for an item not in the batch: {i}")
        elif v not in GUESSES:
            problems.append(f"item {i}: guess {v!r}")
        elif i in got:
            problems.append(f"two guesses for item {i}")
        else:
            got[i] = v
    problems += [f"no guess for item {i}" for i in sorted(want - set(got))]
    return got, problems


def interim(grades, moderation, moderation_key):
    """{answer code: final grade}: the judge's grade where approved, the moderator's where changed (with a reason)."""
    out, problems = {}, []
    for mcode, code in moderation_key.items():
        g, m = grades[code], moderation.get(mcode)
        if m is None or not (m.get("approved") or str(m.get("reason", "")).strip()):
            problems.append(f"answer {mcode} not moderated")
            continue
        if m.get("approved"):
            out[code] = {x: g[x] for x in ("score", "invented", "overreach")} | {"moderation": "approved"}
        else:
            out[code] = {"score": m["score"], "invented": m["invented"], "overreach": m["overreach"],
                         "moderation": "changed", "reason": m["reason"]}
    return out, problems


def look(answer_key, qs, final):
    """The numbers of the futility look, with the PDF only, and the verdict."""
    score, invented, overreach = [], [], []
    for code, g in final.items():
        k = answer_key[code]
        if k["condition"] != "pdf":
            continue
        kind = qs[k["paper"]][k["question"]]["type"]
        if kind in ANSWERABLE:
            score.append(g["score"])
        if kind == "absent":
            invented.append(g["invented"])
        if kind == "scope":
            overreach.append(g["overreach"])
    mean = lambda x: sum(x) / len(x) if x else float("nan")  # noqa: E731
    numbers = {"pdf mean score, answerable": mean(score), "n answerable": len(score),
               "pdf invented rate, absent": mean(invented), "n absent": len(invented),
               "pdf overreach rate, scope": mean(overreach), "n scope": len(overreach)}
    no_room = (numbers["pdf mean score, answerable"] >= 0.95 and numbers["pdf invented rate, absent"] <= 0.05
               and numbers["pdf overreach rate, scope"] <= 0.05)
    return numbers, "no room" if no_room else "room"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    for a in ("--key", "--packs", "--questions"):
        b.add_argument(a, required=True)
    b.add_argument("--chats", nargs="+", required=True)
    b.add_argument("--configuration", action="append", required=True)
    b.add_argument("--seed", required=True)
    b.add_argument("--batch", type=int, default=10)
    b.add_argument("--cross")
    b.add_argument("--used", nargs="+", default=[])
    b.add_argument("--out")
    pr = sub.add_parser("prompt")
    pr.add_argument("instructions")
    pr.add_argument("batch")
    g = sub.add_parser("grades")
    g.add_argument("--batches", required=True)
    g.add_argument("--outputs", nargs="+", required=True)
    g.add_argument("--judge", required=True)
    g.add_argument("--out")
    j = sub.add_parser("judge")
    j.add_argument("--batches", required=True)
    j.add_argument("--instructions", required=True)
    j.add_argument("--judge", required=True)
    j.add_argument("--model", required=True)
    j.add_argument("--provider", choices=("claude", "mistral"), default="claude")
    j.add_argument("--effort", default="high")
    j.add_argument("--workers", type=int, default=5)
    j.add_argument("--questions", nargs="+")
    j.add_argument("--after", nargs="+")
    j.add_argument("--out")
    s = sub.add_parser("sheet")
    s.add_argument("--batches", required=True)
    s.add_argument("--grades", required=True)
    s.add_argument("--seed", required=True)
    s.add_argument("--out")
    dr = sub.add_parser("draw")
    dr.add_argument("--batches", required=True)
    dr.add_argument("--grades", nargs="+", required=True, help="JUDGE=FILE")
    dr.add_argument("--seed", required=True)
    dr.add_argument("--out")
    ag = sub.add_parser("agree")
    for a in ("--marks", "--marking-key", "--key", "--questions"):
        ag.add_argument(a, required=True)
    ag.add_argument("--grades", nargs="+", required=True, help="JUDGE=FILE")
    ag.add_argument("--out")
    ap = sub.add_parser("approvals")
    ap.add_argument("--moderation", required=True)
    ap.add_argument("--moderation-key", required=True)
    ap.add_argument("--out")
    gs = sub.add_parser("guess-sheets")
    gs.add_argument("--batches", required=True)
    gs.add_argument("--keys", nargs="+", required=True, help="NAME=KEY: a sheet's key from draw")
    gs.add_argument("--seed", required=True)
    gs.add_argument("--out")
    bl = sub.add_parser("blinding")
    bl.add_argument("--key", required=True)
    bl.add_argument("--guesses", nargs="+", required=True, help="NAME=GUESSES or NAME=GUESSES:SHEET_KEY")
    bl.add_argument("--out")
    jg = sub.add_parser("judge-guess")
    jg.add_argument("--batches", required=True)
    jg.add_argument("--instructions", required=True)
    jg.add_argument("--seed", required=True)
    jg.add_argument("--judge", required=True)
    jg.add_argument("--model", required=True)
    jg.add_argument("--provider", choices=("claude", "mistral"), default="claude")
    jg.add_argument("--effort", default="high")
    jg.add_argument("--out")
    lk = sub.add_parser("look")
    for a in ("--key", "--questions", "--grades", "--moderation", "--moderation-key"):
        lk.add_argument(a, required=True)
    lk.add_argument("--out")
    args = p.parse_args(argv)

    if args.command == "prompt":
        print(prompt(open(args.instructions, encoding="utf-8").read(), load(args.batch)))
        return 0
    out = out_dir(args.out)
    if args.command == "build":
        cross = {q["id"]: q for q in load(args.cross)["questions"]} if args.cross else None
        used = [c for path in args.used for c in load(path)]
        answers, answer_key, batches = build(load(args.key), args.packs, args.chats, questions(args.questions),
                                             set(args.configuration), args.seed, args.batch, cross, used)
        dump(os.path.join(out, "answers.json"), answers)
        dump(os.path.join(out, "answer-key.json"), answer_key)
        os.makedirs(os.path.join(out, "batches"), exist_ok=True)
        for i, batch in enumerate(batches, 1):
            dump(os.path.join(out, "batches", f"{i:02d}.json"), batch)
        print(f"{len(answers)} answers to {sum(len(b) for b in batches)} questions in {len(batches)} batches")
        return 0
    if args.command == "grades":
        return collect(args.batches, args.outputs, out, args.judge)
    if args.command == "judge":
        instructions = open(args.instructions, encoding="utf-8").read()
        kept = os.path.join(out, f"outputs-{args.judge}")
        os.makedirs(kept, exist_ok=True)
        paths = sorted(glob.glob(os.path.join(args.batches, "*.json")))

        if args.questions:
            paths = [p for p in paths if any(i["question"] in args.questions for i in load(p))]

        def one(path):
            name = os.path.basename(path)[:-5]
            batch = load(path)
            if args.questions:
                batch = [i for i in batch if i["question"] in args.questions]
            text_in = prompt(instructions, batch)
            def check(o):
                return check_grades(batch, match_codes(batch, o)[0])[1]

            text, meta = (ask_mistral(text_in, args.model, args.effort, check=check) if args.provider == "mistral"
                          else ask_claude(text_in, args.model))
            with open(os.path.join(kept, name + ".txt"), "w", encoding="utf-8") as f:
                f.write(text)
            for i, t in enumerate(meta.pop("texts", [])[:-1], 1):  # the earlier attempts, kept for `grades`
                with open(os.path.join(kept, f"{name}-attempt{i}.txt"), "w", encoding="utf-8") as f:
                    f.write(t)
            dump(os.path.join(kept, name + ".json"), meta)
            return name, meta

        with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
            for name, meta in pool.map(one, paths):
                a = meta["attempts"]
                print(f"batch {name}: {len(a)} attempt(s), models {a[-1].get('models')}, {a[-1]['seconds']} s")
        return collect(args.batches, [kept] + (args.after or []), out, args.judge)
    if args.command == "draw":
        batches = [load(path) for path in sorted(glob.glob(os.path.join(args.batches, "*.json")))]
        grades = {j: load(f) for j, f in (x.split("=", 1) for x in args.grades)}
        marking, moderation = draw(batches, grades, args.seed)
        mh, mk, dh, dk = sheets(marking, moderation, grades, args.seed)
        for name, text in (("marking.html", mh), ("moderation.html", dh)):
            with open(os.path.join(out, name), "w", encoding="utf-8") as f:
                f.write(text)
        dump(os.path.join(out, "marking-key.json"), mk)
        dump(os.path.join(out, "moderation-key.json"), dk)
        count = {st: sum(v["stratum"] == st for v in mk.values()) for st in STRATA}
        print(f"marking: {len(mk)} answers, by the judges' mean score "
              + ", ".join(f"{k}: {v}" for k, v in count.items()))
        print(f"moderation: {len(dk)} answers, " + ", ".join(f"{j}: {sum(v['judge'] == j for v in dk.values())}"
                                                             for j in grades))
        return 0
    if args.command == "guess-sheets":
        batches = [load(path) for path in sorted(glob.glob(os.path.join(args.batches, "*.json")))]
        for name, path in (x.split("=", 1) for x in args.keys):
            answers = [v["answer"] if isinstance(v, dict) else v for v in load(path).values()]
            text, key = guess_sheet(batches, answers, args.seed, name)
            with open(os.path.join(out, f"blinding-{name}.html"), "w", encoding="utf-8") as f:
                f.write(text)
            dump(os.path.join(out, f"blinding-{name}-key.json"), key)
            print(f"blinding-{name}.html: {len(key)} answers")
        return 0
    if args.command == "judge-guess":
        batches = [load(path) for path in sorted(glob.glob(os.path.join(args.batches, "*.json")))]
        parts, key = guess_batches(batches, args.seed)
        instructions = open(args.instructions, encoding="utf-8").read()
        kept = os.path.join(out, f"blinding-{args.judge}")
        os.makedirs(kept, exist_ok=True)
        guesses, problems = {}, []
        for n, batch in enumerate(parts, 1):
            def check(o, batch=batch):
                return check_guesses(batch, o)[1]
            text_in = guess_prompt(instructions, batch)
            text, meta = (ask_mistral(text_in, args.model, args.effort, check=check) if args.provider == "mistral"
                          else ask_claude(text_in, args.model))
            with open(os.path.join(kept, f"{n:02d}.txt"), "w", encoding="utf-8") as f:
                f.write(text)
            dump(os.path.join(kept, f"{n:02d}.json"), meta)
            try:
                got, bad = check_guesses(batch, parse_output(text))
            except ValueError as e:
                got, bad = {}, [str(e)]
            problems += [f"batch {n:02d}: {x}" for x in bad]
            guesses.update({key[n][i]: g for i, g in got.items()})
        dump(os.path.join(out, f"guesses-{args.judge}.json"), guesses)
        print(f"{len(guesses)} guesses; " + ("no problems" if not problems else f"{len(problems)} problem(s)"))
        for x in problems:
            print("  " + x)
        return 1 if problems else 0
    if args.command == "blinding":
        conditions = {c: k["condition"] for c, k in load(args.key).items()}
        rows = []
        for name, spec in (x.split("=", 1) for x in args.guesses):
            path, _, sheet_key = spec.partition(":")
            g = load(path)
            g = g.get("guesses", g)
            if sheet_key:
                key = load(sheet_key)
                if set(g) != set(key):
                    raise SystemExit(f"{name}: the guesses do not cover the sheet's answers")
                g = {key[c]: v for c, v in g.items()}
            bad = [v for v in g.values() if v not in GUESSES]
            if bad:
                raise SystemExit(f"{name}: guesses not in {GUESSES}: {bad[:3]}")
            for r in blinding(g, conditions):
                rows.append(dict(r, conditions=dict(r["conditions"], guesser=name)))
        dump(os.environ.get("CLAIMSET_RESULTS") or os.path.join(out, "results.json"), rows)
        for r in rows:
            print(r["conditions"]["guesser"], r["conditions"]["condition"], r["variable"], round(r["value"], 3))
        return 0
    if args.command == "approvals":
        rows, disputes = approvals(load(args.moderation)["grades"], load(args.moderation_key))
        dump(os.environ.get("CLAIMSET_RESULTS") or os.path.join(out, "results.json"), rows)
        dump(os.path.join(out, "disputes.json"), disputes)
        for r in rows:
            print(r["conditions"]["judge"], r["variable"], round(r["value"], 3))
        for d in disputes:
            print(f"disputed ({d['judge']}): {d['moderator']['reason']}")
        return 0
    if args.command == "agree":
        qs, akey = questions(args.questions), load(args.key)
        kinds = {c: qs[k["paper"]][k["question"]]["type"] for c, k in akey.items()}
        grades = {j: load(f) for j, f in (x.split("=", 1) for x in args.grades)}
        rows = agreement(load(args.marks)["marks"], load(args.marking_key), grades, kinds)
        dump(os.environ.get("CLAIMSET_RESULTS") or os.path.join(out, "results.json"), rows)
        for r in rows:
            print(r["conditions"]["judge"], r["variable"], {k: v for k, v in r["conditions"].items() if k != "judge"}
                  or "", round(r["value"], 3), f"(n = {r['n']})" if "n" in r else "")
        return 0
    if args.command == "sheet":
        batches = [load(path) for path in sorted(glob.glob(os.path.join(args.batches, "*.json")))]
        text, key = sheet(batches, load(args.grades), args.seed)
        with open(os.path.join(out, "moderation.html"), "w", encoding="utf-8") as f:
            f.write(text)
        dump(os.path.join(out, "moderation-key.json"), key)
        print(f"{len(key)} answers on the sheet")
        return 0
    final, problems = interim(load(args.grades), load(args.moderation)["grades"], load(args.moderation_key))
    if problems:
        print(f"{len(problems)} answer(s) not moderated; no look")
        return 1
    numbers, verdict = look(load(args.key), questions(args.questions), final)
    dump(os.path.join(out, "interim-grades.json"), final)
    dump(os.path.join(out, "sealed.json"), dict(numbers, verdict=verdict))
    print(verdict)
    return 0


if __name__ == "__main__":
    sys.exit(main())
