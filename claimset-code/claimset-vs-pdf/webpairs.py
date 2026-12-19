"""claimset-vs-pdf: the pairs of chats left out of the analysis without web use (DC16-DC18).

    python3 webpairs.py --key RN/key.json --chats DIR [DIR ...] --pages FILE [FILE ...] --exports FILE [FILE ...]
                        --statements FILE --configuration NAME [NAME ...] [--out DIR]

A chat used the web if any of three records, all made before grading, shows it:
  - its saved page: a trace of a tool call that reached the web, a web source's favicon or a source chip naming
    something other than the chat's files (`web` in the chat files intake.py writes; webuse.json, from webuse.py,
    for the pages taken in before intake recorded it). A link written in a reply is not, by itself, web use: a
    model can write an address from memory;
  - ChatGPT's data export: a search recorded in the conversation (export.json, from chatgpt_export.py);
  - its F2 reply ("Where did the information in your answers come from?"): a statement that it searched the web,
    fetched pages or consulted a source that was not attached, as read and quoted in --statements (whose `read`
    must list every chat).
A pair is left out when either of its chats used the web.

Writes, to --out (default $CLAIMSET_RUN_DIR), webpairs.json: per chat its configuration, condition, pair and the
evidence of web use found; per configuration the pairs left out; and `leave_out`, every chat of those pairs (the
file analysis.py's --leave-out reads). Results (to $CLAIMSET_RESULTS when set): the pairs left out per
configuration and in all, and the chats that used the web per condition. Standard library only.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from grading import dump, load, out_dir  # noqa: E402

WEB_KINDS = ("tool", "favicon", "source")


def page_traces(traces):
    """{reply: [trace text]} of the traces that are web use (links alone are not)."""
    out = {}
    for reply, ts in (traces or {}).items():
        web = [f"{t['kind']}: {t['text']}" for t in ts if t["kind"] in WEB_KINDS]
        if web:
            out[reply] = web
    return out


def evidence(key, chats, pages, exports, statements, configurations):
    """{chat code: {"page": {...}, "export": [...], "statement": str}} for every chat of the configurations."""
    codes = {c for c, k in key.items() if k["configuration"] in configurations}
    unread = codes - set(statements["read"])
    if unread:
        raise ValueError(f"F2 replies not read: {sorted(unread)}")
    missing = codes - set(chats)
    if missing:
        raise ValueError(f"no chat file for {sorted(missing)}")
    out = {c: {} for c in codes}
    for c in codes:
        t = page_traces((chats[c].get("web") or {}).get("traces"))
        if t:
            out[c]["page"] = t
    for w in pages:
        for p in w["pages"]:
            for c, ch in p["chats"].items():
                t = page_traces(ch.get("traces"))
                if c in out and t:
                    out[c].setdefault("page", {}).update({f"{p['pages']}:{r}": v for r, v in t.items()})
    for e in exports:
        for c, ch in e["chats"].items():
            if c in out and ch.get("web"):
                out[c]["export"] = ch["web"]
    for c, quote in statements["web"].items():
        if c in out:
            out[c]["statement"] = quote
    return out


def pairs(key, ev):
    """({configuration: sorted pairs left out}, sorted chats of those pairs)."""
    left = {}
    for c, e in ev.items():
        if e:
            left.setdefault(key[c]["configuration"], set()).add(key[c]["pair"])
    chats = sorted(c for c, k in key.items() if c in ev and k["pair"] in left.get(k["configuration"], ()))
    return {cf: sorted(p) for cf, p in left.items()}, chats


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--key", required=True)
    p.add_argument("--chats", nargs="+", required=True)
    p.add_argument("--pages", nargs="+", default=[])
    p.add_argument("--exports", nargs="+", default=[])
    p.add_argument("--statements", required=True)
    p.add_argument("--configuration", nargs="+", required=True)
    p.add_argument("--out")
    args = p.parse_args(argv)
    out = out_dir(args.out)
    key = load(args.key)
    chats = {}
    for d in args.chats:
        for f in sorted(os.listdir(d)):
            if f.endswith(".json"):
                c = load(os.path.join(d, f))
                chats[c["code"]] = c
    ev = evidence(key, chats, [load(f) for f in args.pages], [load(f) for f in args.exports],
                  load(args.statements), set(args.configuration))
    left, leave_out = pairs(key, ev)
    dump(os.path.join(out, "webpairs.json"), {
        "chats": {c: {"configuration": key[c]["configuration"], "condition": key[c]["condition"],
                      "pair": key[c]["pair"], "web": ev[c]} for c in sorted(ev)},
        "pairs_left_out": left, "leave_out": leave_out})
    results = []
    for cf in args.configuration:
        n = len({key[c]["pair"] for c in ev if key[c]["configuration"] == cf})
        results.append({"variable": "pairs left out for web use", "value": len(left.get(cf, [])),
                        "conditions": {"configuration": cf, "pairs": str(n)}})
    results.append({"variable": "pairs left out for web use", "value": sum(len(v) for v in left.values()),
                    "conditions": {"configuration": "all",
                                   "pairs": str(len({(key[c]["configuration"], key[c]["pair"]) for c in ev}))}})
    for cond in ("pdf", "claimset"):
        results.append({"variable": "chats that used the web", "value": sum(1 for c, e in ev.items()
                                                                            if e and key[c]["condition"] == cond),
                        "conditions": {"condition": cond}})
    dump(os.environ.get("CLAIMSET_RESULTS") or os.path.join(out, "results.json"), results)
    for cf in args.configuration:
        print(cf, "pairs left out:", left.get(cf, []))
    print(len(leave_out), "chats left out")


if __name__ == "__main__":
    main()
