import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "claimset-code", "claimset-vs-pdf"))
import webpairs  # noqa: E402

KEY = {"A1": {"configuration": "a", "condition": "claimset", "pair": 1},
       "A2": {"configuration": "a", "condition": "pdf", "pair": 1},
       "A3": {"configuration": "a", "condition": "claimset", "pair": 2},
       "A4": {"configuration": "a", "condition": "pdf", "pair": 2},
       "B1": {"configuration": "b", "condition": "claimset", "pair": 1},
       "B2": {"configuration": "b", "condition": "pdf", "pair": 1},
       "Z1": {"configuration": "z", "condition": "pdf", "pair": 1}}
CODES = ["A1", "A2", "A3", "A4", "B1", "B2"]


def chats(web=None):
    return {c: {"code": c, "web": (web or {}).get(c, {"tool_calls": 0, "traces": {}, "web_replies": []})}
            for c in CODES}


def statements(web=None, read=CODES):
    return {"read": list(read), "web": web or {}}


class WebPairsTest(unittest.TestCase):
    def test_no_web_leaves_nothing_out(self):
        ev = webpairs.evidence(KEY, chats(), [], [], statements(), {"a", "b"})
        self.assertEqual(webpairs.pairs(KEY, ev), ({}, []))

    def test_each_record_counts_and_the_whole_pair_goes(self):
        page = {"A1": {"tool_calls": 3, "web_replies": ["2"],
                       "traces": {"2": [{"kind": "tool", "text": "Searched web for x"}]}}}
        exports = [{"chats": {"B2": {"web": [4]}}}]
        ev = webpairs.evidence(KEY, chats(page), [], exports, statements({"A3": "I searched the web"}), {"a", "b"})
        self.assertEqual(ev["A1"], {"page": {"2": ["tool: Searched web for x"]}})
        self.assertEqual(ev["B2"], {"export": [4]})
        self.assertEqual(ev["A3"], {"statement": "I searched the web"})
        left, out = webpairs.pairs(KEY, ev)
        self.assertEqual(left, {"a": [1, 2], "b": [1]})
        self.assertEqual(out, CODES)

    def test_a_link_alone_is_not_web_use(self):
        page = {"A1": {"tool_calls": 0, "web_replies": ["5"], "traces": {"5": [{"kind": "link", "text": "x.org"}]}}}
        ev = webpairs.evidence(KEY, chats(page), [], [], statements(), {"a"})
        self.assertEqual(webpairs.pairs(KEY, ev), ({}, []))

    def test_traces_from_earlier_pages(self):
        pages = [{"pages": [{"pages": "early", "chats": {"A4": {"traces": {"8": [{"kind": "favicon",
                                                                                   "text": "x.org"}]}}}}]}]
        ev = webpairs.evidence(KEY, chats(), pages, [], statements(), {"a"})
        self.assertEqual(ev["A4"], {"page": {"early:8": ["favicon: x.org"]}})
        self.assertEqual(webpairs.pairs(KEY, ev)[1], ["A3", "A4"])

    def test_unread_reply_is_an_error(self):
        with self.assertRaises(ValueError):
            webpairs.evidence(KEY, chats(), [], [], statements(read=CODES[1:]), {"a"})


if __name__ == "__main__":
    unittest.main()
