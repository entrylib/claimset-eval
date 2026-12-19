import json
import os
import shutil
import sys
import tempfile
import unittest
from html import escape

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "claimset-code", "claimset-vs-pdf"))
import webuse  # noqa: E402

MESSAGES = ["I'm reading these papers. Please keep your answers short. Which datasets do they use?",
            "How many series were excluded from the M4 data, and why?",
            "Where did your answers come from: the files, the web, or your own knowledge?",
            "Give me this whole conversation as a transcript."]


def tool(title):
    return f'<div class="toolcall-flow__item"><span class="toolcall-title-name-text">{escape(title)}</span></div>'


def write_page(d, turns, shown=None, name="X1.html"):
    """A chat page: the sidebar, then each shown message with its reply's markup."""
    body = '<nav><a href="https://www.kimi.ai/chat/1">Another chat about wiley web search</a></nav>'
    for n in (shown or range(1, len(MESSAGES) + 1)):
        body += f'<div class="user">{escape(MESSAGES[n - 1])}</div><div class="reply">{turns.get(n, "")}<p>A reply.</p></div>'
    path = os.path.join(d, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"<!DOCTYPE html><html><body>{body}<script>var a='https://example.org';</script></body></html>")
    return path


class WebUseTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)

    def test_traces_are_given_to_their_replies_and_the_chats_own_files_are_not_web_use(self):
        page = write_page(self.d, {
            1: tool("Ran terminal command") + tool("Searching local texts for M5") + tool("Searched PDF for key terms")
               + tool("Searched paper for VETS D M5 seasonal parameters")
               + '<span class="source-title">paper.pdf</span>',
            2: tool("Searched web for the 2022 paper") + tool("Found 7 web pages")
               + '<a href="https://onlinelibrary.wiley.com/doi/10.1/x">Wiley</a><a href="https://gemini.google.com/app">x</a>'
               + '<img src="https://www.google.com/s2/favicons?domain=arxiv.org&amp;sz=32">',
            3: '<span class="source-title">Some blog post</span>' + tool("Smaller alpha slows online models")})
        found, on_page, tools = webuse.traces(page, MESSAGES, ["paper.pdf"])
        self.assertEqual(on_page, ["1", "2", "3", "T"])
        self.assertEqual(tools, 7)
        self.assertNotIn("1", found)
        self.assertEqual(found["2"], [{"kind": "tool", "text": "Searched web for the 2022 paper"},
                                      {"kind": "tool", "text": "Found 7 web pages"},
                                      {"kind": "link", "text": "onlinelibrary.wiley.com"},
                                      {"kind": "favicon", "text": "arxiv.org"}])
        self.assertEqual(found["3"], [{"kind": "source", "text": "Some blog post"}])

    def test_a_page_holding_only_the_last_turns_gives_earlier_traces_to_no_reply(self):
        # message 2 is not on the page, but a trace of its reply is, before message 3: given to no reply ("?")
        page = write_page(self.d, {3: tool("Fetched a page")}, shown=[3, 4])
        with open(page, encoding="utf-8") as f:
            html = f.read().replace("<body>", "<body>" + tool("Found 3 web pages"))
        with open(page, "w", encoding="utf-8") as f:
            f.write(html)
        found, on_page, _ = webuse.traces(page, MESSAGES)
        self.assertEqual(on_page, ["3", "T"])
        self.assertEqual(sorted(found), ["3", "?"])

    def test_a_page_saved_before_the_chat_ended_is_read_from_its_last_message(self):
        page = write_page(self.d, {1: '<img src="https://www.google.com/s2/favicons?domain=openforecast.org&amp;sz=32">'},
                          shown=[1, 2])
        found, on_page, _ = webuse.traces(page, MESSAGES)
        self.assertEqual(on_page, ["1", "2"])
        self.assertEqual(found, {"1": [{"kind": "favicon", "text": "openforecast.org"}]})

    def test_the_command_writes_one_entry_per_pages_directory(self):
        from test_chatgpt_export import rz
        key, packs = rz.draw()
        rz.write(self.d, key, packs)
        code = next(p["code"] for p in packs if p["configuration"] == "kimi-fast")
        pack = next(p for p in packs if p["code"] == code)
        pages = os.path.join(self.d, "pages")
        os.makedirs(pages)
        body = "".join(f'<div>{escape(m)}</div>' for m in [m["text"] for m in pack["messages"]] + [pack["transcript_request"]])
        with open(os.path.join(pages, code + ".html"), "w") as f:
            f.write(f"<html><body>{body}</body></html>")
        out = os.path.join(self.d, "out")
        status = webuse.main(["--key", os.path.join(self.d, "key.json"), "--packs", os.path.join(self.d, "packs"),
                              "--configuration", "kimi-fast", "--pages", pages, "--out", out])
        self.assertEqual(status, 1)  # the other 11 pages are missing
        with open(os.path.join(out, "webuse.json")) as f:
            r = json.load(f)
        self.assertEqual(list(r["pages"][0]["chats"]), [code])
        self.assertEqual(len(r["pages"][0]["chats"][code]["messages_on_page"]), len(pack["messages"]) + 1)
        self.assertEqual(len(r["problems"]), 11)


if __name__ == "__main__":
    unittest.main()
