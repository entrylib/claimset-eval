"""claimset-vs-pdf: write the transcripts of one configuration's ChatGPT chats from the account's data export.

    python3 chatgpt_export.py --export chatgpt-study.json --key RN/key.json --packs RN/packs
                              --configuration chatgpt-fast [--out DIR]

ChatGPT Instant summarises the start of a long chat for itself, so its transcripts, written from that summary, are
not word for word (NT15). The data export (conversations.json, here cut to the study's chats: chatgpt-study.json)
holds every message and reply as stored. Each conversation is read along its displayed branch (current_node back to
the root); its user messages and its replies (content type "text") are kept, the model's thoughts and tool calls
left out. A conversation is matched to its chat by its messages, which must equal the pack's messages and the
transcript request T exactly; its attached files must be the pack's files (the app adds " (1)", "(2)" to a name
uploaded before). The reply to T is dropped: the transcript written here ends with the last question's reply.

Writes, to --out (default $CLAIMSET_RUN_DIR):

    <code>.md     ### User N / ### Assistant N, the files as [file: name] at the head of User 1, as transcript.py
                  reads them (intake.py takes <code>.md in place of the page's code block)
    export.json   per chat: created (UTC), models, files, turns, branches off the displayed one, and the replies
                  whose turn searched the web (web) or ran code on the files (code)

The export itself is not kept: it is the user's account data. Exit status 0 only if every chat of the configuration
was found once, no other conversation is in the export, and every chat's files and turns are as sent. Standard
library only.
"""

import argparse
import datetime
import json
import os
import re
import sys

WEB_SUMMARY = re.compile(r"\bSearch(?:ed|ing) (?:\d+ )?(?:web ?sites?|the web)\b", re.I)


def displayed(conv):
    """The conversation's messages along its displayed branch, root first."""
    m, n, out = conv["mapping"], conv.get("current_node"), []
    while n:
        node = m[n]
        if node.get("message"):
            out.append(node["message"])
        n = node.get("parent")
    return out[::-1]


def text(msg):
    return "".join(p for p in msg["content"].get("parts") or [] if isinstance(p, str))


def turns(conv):
    """[(message, files, [assistant messages of its turn])] in order."""
    out = []
    for msg in displayed(conv):
        role = msg["author"]["role"]
        if role == "user" and msg["content"].get("content_type") == "text":
            files = [a["name"] for a in (msg.get("metadata") or {}).get("attachments") or []]
            out.append((text(msg), files, []))
        elif out and role in ("assistant", "tool"):
            out[-1][2].append(msg)
    return out


def reply(msgs):
    return "\n\n".join(t for t in (text(m) for m in msgs
                                   if m["author"]["role"] == "assistant" and m["content"].get("content_type") == "text")
                       if t.strip())


def used_web(msgs):
    for m in msgs:
        md = m.get("metadata") or {}
        if md.get("search_result_groups") or any(i.startswith("http") for i in md.get("tool_icons") or []):
            return True
        if any(WEB_SUMMARY.search(t.get("summary") or "") for t in m["content"].get("thoughts") or []):
            return True
        if re.search(r"<Cite\b[^>]*search", text(m)):
            return True
    return False


def ran_code(msgs):
    return any("code" in ((m.get("metadata") or {}).get("tool_icons") or []) for m in msgs)


def plain_name(name):
    """The file name as uploaded first: "x(1).pdf" or "x (2).pdf" -> "x.pdf"."""
    return re.sub(r"\s?\(\d+\)(?=\.[^.]+$)", "", name)


def markdown(ts):
    parts = []
    for n, (msg, files, msgs) in enumerate(ts, 1):
        head = "".join(f"[file: {f}]\n" for f in files)
        parts.append(f"### User {n}\n\n{head + chr(10) if head else ''}{msg}\n\n### Assistant {n}\n\n{reply(msgs)}\n")
    return "\n".join(parts)


def convert(export, key, packs, configuration):
    """{code: (markdown, report)} for the configuration's chats, and a list of problems."""
    codes = [c for c, k in key.items() if k["configuration"] == configuration]
    sent = {c: [m["text"] for m in packs[c]["messages"]] + [packs[c]["transcript_request"]] for c in codes}
    out, problems = {}, []
    for k, conv in enumerate(export):
        ts = turns(conv)
        msgs = [t[0] for t in ts]
        hit = [c for c in codes if sent[c] == msgs]
        if not hit:
            problems.append(f"conversation {k + 1} matches no chat of {configuration}")
            continue
        code = hit[0]
        if code in out:
            problems.append(f"{code}: two conversations")
            continue
        files = [f for t in ts for f in t[1]]
        if sorted(map(plain_name, files)) != sorted(packs[code]["files"]):
            problems.append(f"{code}: files {files} are not the pack's {packs[code]['files']}")
        if ts[0][1] == [] or any(t[1] for t in ts[1:]):
            problems.append(f"{code}: files attached elsewhere than to the first message")
        if not all(reply(t[2]).strip() for t in ts):
            problems.append(f"{code}: an empty reply")
        on = {id(m) for m in displayed(conv)}
        branches = sum(1 for node in conv["mapping"].values() if node.get("message") and id(node["message"]) not in on)
        models = sorted({(m.get("metadata") or {}).get("resolved_model_slug") or (m.get("metadata") or {}).get("model_slug")
                         for t in ts for m in t[2] if m["author"]["role"] == "assistant"} - {None})
        study = ts[:-1]  # the transcript request and its reply dropped
        report = {
            "created": datetime.datetime.fromtimestamp(conv["create_time"], datetime.timezone.utc).isoformat(timespec="seconds"),
            "models": models,
            "files": files,
            "turns": len(study),
            "branches": branches,
            "web": [n for n, t in enumerate(study, 1) if used_web(t[2])],
            "code": [n for n, t in enumerate(study, 1) if ran_code(t[2])],
        }
        if branches:
            problems.append(f"{code}: {branches} message(s) off the displayed branch (a regenerated or edited turn)")
        out[code] = (markdown(study), report)
    for c in sorted(set(codes) - set(out)):
        problems.append(f"no conversation for {c}")
    return out, problems


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--export", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--packs", required=True)
    p.add_argument("--configuration", required=True)
    p.add_argument("--out", default=os.environ.get("CLAIMSET_RUN_DIR"))
    a = p.parse_args(argv)
    if not a.out:
        p.error("--out or CLAIMSET_RUN_DIR is required")
    with open(a.export, encoding="utf-8") as f:
        export = json.load(f)
    with open(a.key, encoding="utf-8") as f:
        key = json.load(f)
    packs = {}
    for c, k in key.items():
        if k["configuration"] == a.configuration:
            with open(os.path.join(a.packs, c + ".json"), encoding="utf-8") as f:
                packs[c] = json.load(f)
    out, problems = convert(export, key, packs, a.configuration)
    os.makedirs(a.out, exist_ok=True)
    for code, (md, _) in out.items():
        with open(os.path.join(a.out, code + ".md"), "w", encoding="utf-8") as f:
            f.write(md)
    order = sorted(out, key=lambda c: (key[c]["pair"], key[c]["position"]))
    with open(os.path.join(a.out, "export.json"), "w", encoding="utf-8") as f:
        json.dump({"configuration": a.configuration, "conversations": len(export), "problems": problems,
                   "chats": {c: out[c][1] for c in order}}, f, indent=1)
        f.write("\n")
    for c in order:
        r = out[c][1]
        print(f"{c}: {r['turns']} turns, models {r['models']}, web {r['web']}, code {r['code']}")
    for x in problems:
        print("PROBLEM:", x)
    return 0 if not problems and len(out) == len(packs) else 1


if __name__ == "__main__":
    sys.exit(main())
