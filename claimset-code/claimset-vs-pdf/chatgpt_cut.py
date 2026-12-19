"""claimset-vs-pdf: cut a ChatGPT data export down to the study's chats, on the supervisor's own computer.

    python3 chatgpt_cut.py 2026-12-08 [more days] [--out chatgpt-study.json]

Run it in the unzipped export's folder. The export holds the whole account's history; only the study's chats may
leave the computer. It keeps the conversations started on the given days (UTC) that contain the study's opening
sentence, and writes them to chatgpt-study.json, the input of chatgpt_export.py. It prints how many it kept and
their titles: 12 for one configuration (more only if a chat was restarted). Standard library only.

Days collected so far: ChatGPT Instant 2026-11-30; ChatGPT Thinking 2026-12-08.
"""

import argparse
import glob
import json
import sys
from datetime import datetime, timezone

OPENING = "Please keep your answers short and to the point."


def texts(conv):
    for node in conv.get("mapping", {}).values():
        msg = node.get("message") or {}
        for part in (msg.get("content") or {}).get("parts") or []:
            if isinstance(part, str):
                yield part


def day(conv):
    return datetime.fromtimestamp(conv.get("create_time") or 0, timezone.utc).date().isoformat()


def cut(conversations, days):
    return [c for c in conversations if day(c) in days and any(OPENING in t for t in texts(c))]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("days", nargs="+", help="days the chats were started, as YYYY-MM-DD (UTC)")
    p.add_argument("--out", default="chatgpt-study.json")
    a = p.parse_args(argv)
    paths = sorted(glob.glob("conversations*.json"))
    if not paths:
        print("No conversations*.json here: run this in the unzipped export's folder.")
        return 1
    keep = []
    for path in paths:
        with open(path, encoding="utf-8") as f:
            keep += cut(json.load(f), set(a.days))
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(keep, f, ensure_ascii=False)
    print(len(keep), "chats kept:")
    for c in keep:
        print(" ", day(c), c.get("title"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
