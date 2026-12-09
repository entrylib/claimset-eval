"""claimset-vs-pdf: what a saved chat page shows of the app's web use, reply by reply.

    python3 webuse.py --key RN/key.json --packs RN/packs --configuration grok-fast --pages DIR [--out DIR]

The analysis without web use (plan §4, DC16) needs each chat's web use, and some of it is shown only on the page,
which is not kept (it holds the titles of the account's other chats): Grok's source chips (favicons of the sites it
read), Kimi's tool calls ("Searched web for ...", "Downloaded PDF ..."), links to other sites, source chips naming
something other than the chat's files (Gemini). This script records those traces, so that the pages are not needed
again; it records nothing else from the page.

Each trace is given to the reply it sits in: the page's text is searched for the messages as sent, from the
transcript request back (a page may hold only the last turns), and a trace between message n and message n+1 belongs
to reply n; one after the request, to "T" (the transcript); one before the first message found on the page, to "?".
A page saved before the chat ended (Grok's first KPFJ) is read from its last message.

Writes, to --out (default $CLAIMSET_RUN_DIR), webuse.json: per directory of pages, per chat, the page's file name and hash, the messages
found on the page, the number of tool calls, the traces per reply ({"kind": "favicon" | "link" | "tool" | "source",
"text": ...}) and the replies with any trace. Standard library only.
"""

import argparse
import email
import hashlib
import html.parser
import json
import os
import re
import sys
import urllib.parse

# The apps' own sites and the trackers their pages load: links to them are not web use.
OWN = re.compile(r"(^|\.)(kimi\.ai|moonshot\.cn|google\.com|google\.co\.uk|gstatic\.com|googleusercontent\.com|grok\.com|"
                 r"x\.ai|x\.com|twitter\.com|t\.co|chatgpt\.com|openai\.com|oaistatic\.com|qwen\.ai|aliyun\.com|"
                 r"alibaba\.com|alicdn\.com|deepseek\.com|cloudflare\.com|cookielaw\.org|stackadapt\.com)$")
# A tool call that reached the web, by its title (Kimi: "Searched web for ...", "Found 7 web pages", "Fetched ...");
# a search is the web's unless its title says it searched the chat's own files ("local search", "Searched PDF").
WEB_TOOL = re.compile(r"\bweb\b|\bdownload|\bfetch|\bbrows|https?://|\bwww\.|\.(?:com|org|net|edu|ac\.uk)\b|"
                      r"\b(?:wiley|researchgate|arxiv|sciencedirect|springer|doi)\b", re.I)
SEARCH = re.compile(r"\bsearch", re.I)
LOCAL = re.compile(r"\b(?:local|files?|pdfs?|texts?|documents?|papers?|preprints?|claimsets?|claims|grep|uploaded|attached)\b", re.I)


def web_tool(title):
    return bool(WEB_TOOL.search(title) or (SEARCH.search(title) and not LOCAL.search(title)))


def pages_html(path):
    with open(path, "rb") as f:
        raw = f.read()
    if path.endswith(".html"):
        return raw.decode("utf-8", "replace")
    msg = email.message_from_bytes(raw)
    parts = [p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "replace")
             for p in msg.walk() if p.get_content_type() == "text/html"]
    return parts[0] if parts else ""


class Stream(html.parser.HTMLParser):
    """The page's text, and the traces at their places in it."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text, self.events, self.stack, self.skip = [], [], [], 0
        self.tool_calls = 0

    def pos(self):
        return sum(len(t) for t in self.text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag in ("script", "style"):
            self.skip += 1
        if "toolcall-title-name-text" in cls.split():
            self.stack.append(("tool", tag, self.pos()))
            self.tool_calls += 1
        elif re.search(r"\bsource-title\b", cls):
            self.stack.append(("source", tag, self.pos()))
        if tag == "img" and a.get("src"):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(a["src"]).query)
            if "favicon" in a["src"] and q.get("domain"):
                self.events.append((self.pos(), {"kind": "favicon", "text": q["domain"][0]}))
        if tag == "a" and (a.get("href") or "").startswith("http"):
            host = urllib.parse.urlparse(a["href"]).netloc.lower().split(":")[0]
            if host and not OWN.search(host):
                self.events.append((self.pos(), {"kind": "link", "text": host}))

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1
        if self.stack and self.stack[-1][1] == tag:
            kind, _, start = self.stack.pop()
            title = re.sub(r"\s+", " ", "".join(self.text)[start:]).strip()
            self.events.append((start, {"kind": kind, "text": title}))

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data + " ")


def key_of(text):
    """Lower-case letters and digits only, with each one's place in `text`."""
    chars, where = [], []
    for i, ch in enumerate(text):
        if ch.isalnum():
            chars.append(ch.lower())
            where.append(i)
    return "".join(chars), where


def traces(page, messages, files=(), prefix=80):
    """{reply: [trace]} for a page, the messages found on it, and its number of tool calls. `messages` are the
    messages as sent, the transcript request last; `files` the chat's files (a source chip naming one is not web use)."""
    s = Stream()
    s.feed(pages_html(page))
    text = "".join(s.text)
    key, where = key_of(text)
    marks, end = {}, len(key)
    labels = [str(n) for n in range(1, len(messages))] + ["T"]
    for label, msg in reversed(list(zip(labels, messages))):
        k = key_of(re.sub(r"\[file:[^\]]*\]", " ", msg))[0][:prefix]
        at = key.rfind(k, 0, end) if k else -1
        if at < 0:
            if marks:
                break  # the turns before this one are not on the page
            continue  # a page saved before the chat ended: its last messages are not there yet
        marks[label] = where[at]
        end = at
    order = sorted(marks.items(), key=lambda x: x[1])
    own = {f.lower() for f in files}
    out = {}
    for at, ev in sorted(s.events, key=lambda e: e[0]):
        if ev["kind"] == "tool" and not web_tool(ev["text"]):
            continue
        if ev["kind"] == "source" and (ev["text"].lower() in own or not ev["text"]):
            continue
        reply = "?"
        for label, m in order:
            if m <= at:
                reply = label
        out.setdefault(reply, []).append(ev)
    return out, [label for label, _ in order], s.tool_calls


def sha256(path):
    with open(path, "rb") as f:
        return "sha256:" + hashlib.sha256(f.read()).hexdigest()


def chat(page, pack):
    sent = [m["text"] for m in pack["messages"]] + [pack["transcript_request"]]
    found, on_page, tools = traces(page, sent, pack.get("files", ()))
    replies = sorted((r for r in found if r.isdigit()), key=int) + [r for r in ("?", "T") if r in found]
    return {"page": {"file": os.path.basename(page), "hash": sha256(page)}, "messages_on_page": on_page,
            "tool_calls": tools, "traces": found, "web_replies": replies}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--key", required=True)
    p.add_argument("--packs", required=True)
    p.add_argument("--configuration", required=True, nargs="+", help="one per --pages directory; a configuration may be given again for a directory of extra pages (a page saved before the chat ended)")
    p.add_argument("--pages", required=True, nargs="+", help="a directory of pages per configuration, in the same order")
    p.add_argument("--out", default=os.environ.get("CLAIMSET_RUN_DIR"))
    a = p.parse_args(argv)
    if not a.out or len(a.pages) != len(a.configuration):
        p.error("--out (or CLAIMSET_RUN_DIR) and one --pages directory per configuration are required")
    with open(a.key, encoding="utf-8") as f:
        key = json.load(f)
    result, problems, seen = [], [], {}
    for conf, pages in zip(a.configuration, a.pages):
        codes = sorted((c for c, k in key.items() if k["configuration"] == conf),
                       key=lambda c: (key[c]["pair"], key[c]["position"]))
        entry = {"configuration": conf, "pages": os.path.basename(os.path.normpath(pages)), "chats": {}}
        result.append(entry)
        for code in codes:
            page = next((os.path.join(pages, code + e) for e in (".mhtml", ".html")
                         if os.path.exists(os.path.join(pages, code + e))), None)
            if page is None:
                continue
            seen[code] = True
            with open(os.path.join(a.packs, code + ".json"), encoding="utf-8") as f:
                pack = json.load(f)
            r = entry["chats"][code] = chat(page, pack)
            print(f"{conf} {code} ({key[code]['condition']}, {entry['pages']}): messages on page "
                  f"{len(r['messages_on_page'])}{'' if 'T' in r['messages_on_page'] else ' (saved before the end)'}, "
                  f"tool calls {r['tool_calls']}, web traces in replies {r['web_replies']}")
    for conf in dict.fromkeys(a.configuration):
        problems += [f"no page for {c}" for c, k in sorted(key.items()) if k["configuration"] == conf and c not in seen]
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "webuse.json"), "w", encoding="utf-8") as f:
        json.dump({"problems": problems, "pages": result}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    for x in problems:
        print("PROBLEM:", x)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
