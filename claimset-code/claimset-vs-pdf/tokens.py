"""claimset-vs-pdf: the input tokens of each attached file, as one provider's API counts them (exploration).

    python3 tokens.py --attachments study/attachments [--model mistral-large-4-0] [--out DIR]

The hosted apps report no token counts, so the chats hold none. This script sends each file of the chats
(`<paper>.pdf` and `<paper>.claimset.txt` in --attachments) to Mistral's chat completions API (api.mistral.ai) with
one short message and reads the prompt tokens the API reports: the PDF as a document, as the API takes PDFs, the
claimset's reading view as text. The tokens of the file are the prompt tokens minus those of the message alone.
The reply is cut at two tokens and not kept.

It measures what this API makes of each file, not what the hosted apps read: an app may add images of the pages,
or read only the parts of a file it retrieves.

Writes tokens.json (the API's usage for every request) to --out and results.json (to $CLAIMSET_RESULTS when set):
for each paper and condition the file's input tokens, the PDF's pages, the claimset's tokens over the PDF's, and
the same over the papers' totals. The key is $MISTRAL_API_KEY. --out defaults to $CLAIMSET_RUN_DIR. Standard
library only.
"""
import argparse
import base64
import json
import os
import sys
import urllib.request

MISTRAL = "https://api.mistral.ai/v1/chat/completions"
MESSAGE = "Reply with the word ok."
CONDITIONS = ("pdf", "claimset")


def dump(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")


def usage(content, model):
    """The usage Mistral reports for one user message with this content."""
    key = os.environ.get("MISTRAL_API_KEY") or "proxy-injected"  # the proxy replaces it with the saved key
    body = {"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": 2}
    req = urllib.request.Request(MISTRAL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.load(r)["usage"]


def content(path, condition):
    """The message with the file attached: a PDF as a document, a reading view as text."""
    part = {"type": "text", "text": MESSAGE}
    if condition == "pdf":
        with open(path, "rb") as f:
            data = base64.b64encode(f.read()).decode()
        return [part, {"type": "document_url", "document_url": "data:application/pdf;base64," + data}]
    with open(path, encoding="utf-8") as f:
        return [part, {"type": "text", "text": f.read()}]


def papers(directory):
    """The papers with both files in the directory, and each file's path by condition."""
    names = sorted(n[:-4] for n in os.listdir(directory) if n.endswith(".pdf"))
    found = {n: {"pdf": os.path.join(directory, n + ".pdf"),
                 "claimset": os.path.join(directory, n + ".claimset.txt")} for n in names}
    return {n: p for n, p in found.items() if os.path.exists(p["claimset"])}


def results(base, used, model):
    """Results from the usage of the message alone (base) and of each paper's file per condition (used)."""
    out, total = [], dict.fromkeys(CONDITIONS, 0)
    for paper, by in sorted(used.items()):
        tokens = {c: by[c]["prompt_tokens"] - base["prompt_tokens"] for c in CONDITIONS}
        for c in CONDITIONS:
            total[c] += tokens[c]
            out.append({"variable": "input tokens of the attached file", "value": tokens[c], "unit": "tokens",
                        "conditions": {"paper": paper, "condition": c, "model": model}})
        out.append({"variable": "pages of the PDF", "value": by["pdf"].get("prompt_document_pages"),
                    "conditions": {"paper": paper}})
        out.append({"variable": "input tokens of the claimset over those of the PDF",
                    "value": tokens["claimset"] / tokens["pdf"], "conditions": {"paper": paper, "model": model}})
    for c in CONDITIONS:
        out.append({"variable": "input tokens of the attached files, all papers", "value": total[c],
                    "unit": "tokens", "conditions": {"condition": c, "model": model, "papers": str(len(used))}})
    out.append({"variable": "input tokens of the claimsets over those of the PDFs, all papers",
                "value": total["claimset"] / total["pdf"], "conditions": {"model": model, "papers": str(len(used))}})
    return [r for r in out if r["value"] is not None]


def main(argv=None, ask=usage):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--attachments", required=True)
    p.add_argument("--model", default="mistral-large-4-0")
    p.add_argument("--out", default=os.environ.get("CLAIMSET_RUN_DIR"))
    args = p.parse_args(argv)
    if not args.out:
        sys.exit("--out or $CLAIMSET_RUN_DIR is needed")
    files = papers(args.attachments)
    if not files:
        sys.exit(f"no paper with a .pdf and a .claimset.txt in {args.attachments}")

    base = ask(MESSAGE, args.model)
    used = {paper: {c: ask(content(by[c], c), args.model) for c in CONDITIONS} for paper, by in files.items()}
    dump(os.path.join(args.out, "tokens.json"), {"model": args.model, "message": MESSAGE, "base": base, "files": used})
    res = results(base, used, args.model)
    dump(os.environ.get("CLAIMSET_RESULTS") or os.path.join(args.out, "results.json"), res)
    for r in res:
        print(r["variable"], round(r["value"], 4), r["conditions"])


if __name__ == "__main__":
    main()
