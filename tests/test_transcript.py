import json
import os
import sys
import tempfile
import unittest
from email.message import EmailMessage
from html import escape

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "claimset-code", "claimset-vs-pdf"))
import transcript as tr  # noqa: E402

EXPECTED = ["I'm reading this paper. What MASE did HWS reach?", "Which software was used?",
            "Where did the information in your answers come from?"]
REPLIES = ["HWS reached a mean MASE of **0.812**, against 0.861 for ETS.\n\n| Method | MASE |\n|---|---:|\n| HWS | 0.812 |",
           "The paper does not say which software was used.",
           "Everything came from the PDF you uploaded, [file: paper.pdf] apart from my own arithmetic."]


def transcript_text(expected=EXPECTED, replies=REPLIES):
    out = []
    for i, (u, a) in enumerate(zip(expected, replies), 1):
        out += [f"### User {i}", u, "", f"### Assistant {i}", a, ""]
    return "\n".join(out)


def page(shown_replies, code, mhtml=True, messages=()):
    """A saved chat page: the replies as displayed (the last ones only, as ChatGPT keeps), then the transcript
    in a code block; wrapped in MHTML like Chrome's 'Webpage, Single File'."""
    body = "".join(f'<div data-role="user">{escape(m)}</div>' for m in messages)
    body += "".join(f'<div data-role="assistant"><p>{escape(r).replace("**", "")}</p>'
                   f'<span class="chip">paper.pdf</span></div>' for r in shown_replies)
    body += f'<div data-role="assistant"><pre><div>markdown</div><code>{escape(code)}</code></pre></div>'
    html = f"<!DOCTYPE html><html><body><nav>Other chat title</nav>{body}<script>var x=1;</script></body></html>"
    if not mhtml:
        return html.encode()
    m = EmailMessage()
    m.set_content(html, subtype="html", cte="quoted-printable")
    m.add_related("body{}", subtype="css")
    return m.as_bytes()


class TranscriptTest(unittest.TestCase):
    def write(self, data, suffix=".mhtml"):
        f = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
        f.write(data)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def run_check(self, data, expected=EXPECTED, suffix=".mhtml"):
        return tr.check(self.write(data, suffix), expected, tail=2)

    def test_faithful_transcript_passes_and_gives_turns(self):
        r = self.run_check(page(REPLIES[1:], transcript_text()))
        self.assertEqual(r["problems"], [])
        self.assertTrue(all(r["checks"].values()))
        self.assertEqual([t["n"] for t in r["turns"]], [1, 2, 3])
        self.assertEqual(r["turns"][1]["assistant"], REPLIES[1])
        self.assertIn("| HWS | 0.812 |", r["turns"][0]["assistant"])

    def test_plain_html_page_works_too(self):
        r = self.run_check(page(REPLIES[1:], transcript_text(), mhtml=False), suffix=".html")
        self.assertTrue(all(r["checks"].values()))

    def test_a_changed_word_in_the_tail_fails(self):
        changed = REPLIES[:2] + [REPLIES[2].replace("own arithmetic", "own reading")]
        r = self.run_check(page(REPLIES[1:], transcript_text(replies=changed)))
        self.assertFalse(r["checks"]["tail"])
        self.assertTrue(any("reading" in p for p in r["problems"]))

    def test_tables_formatting_and_file_chips_do_not_fail_the_tail(self):
        r = self.run_check(page(REPLIES, transcript_text()), expected=EXPECTED)
        self.assertTrue(r["checks"]["tail"])
        r = tr.check(self.write(page(REPLIES, transcript_text())), EXPECTED, tail=3)
        self.assertTrue(r["checks"]["tail"], r["problems"])

    def test_a_reworded_message_fails(self):
        r = self.run_check(page(REPLIES[1:], transcript_text(expected=[EXPECTED[0], "Which software did they use?",
                                                                        EXPECTED[2]])))
        self.assertFalse(r["checks"]["users"])
        self.assertIn("User 2 differs from the message sent", r["problems"])

    def test_a_missing_turn_fails(self):
        r = self.run_check(page(REPLIES[1:], transcript_text(EXPECTED[:2], REPLIES[:2])))
        self.assertFalse(r["checks"]["complete"])
        self.assertFalse(r["checks"]["users"])

    def test_headings_inside_a_reply_do_not_split_it(self):
        replies = REPLIES[:2] + ["### Sources\nEverything came from the PDF you uploaded."]
        r = self.run_check(page(replies[1:], transcript_text(replies=replies)))
        self.assertTrue(r["checks"]["complete"], r["problems"])
        self.assertIn("### Sources", r["turns"][2]["assistant"])

    def test_qwens_uploaded_note_before_the_first_message_is_not_part_of_it(self):
        code = transcript_text().replace("### User 1\n", "### User 1\n(Uploaded [file: a.pdf] [file: b.pdf]) ", 1)
        r = self.run_check(page(REPLIES[1:], code))
        self.assertTrue(r["checks"]["users"], r["problems"])

    def test_a_link_displayed_without_its_scheme_is_on_the_page(self):
        linked = REPLIES[:2] + ["Everything came from the PDF you uploaded and https://example.org/paper.pdf."]
        shown = [REPLIES[1], "Everything came from the PDF you uploaded and example.org/paper.pdf."]
        r = self.run_check(page(shown, transcript_text(replies=linked)))
        self.assertTrue(r["checks"]["tail"], r["problems"])

    def test_a_reply_written_in_two_parts_under_one_heading_is_one_reply(self):
        code = transcript_text().replace("### User 2", "### Assistant 1\nI'll check the source paper.\n\n### User 2", 1)
        r = self.run_check(page(REPLIES[1:], code))
        self.assertTrue(r["checks"]["complete"], r["problems"])
        self.assertTrue(r["turns"][0]["assistant"].endswith("I'll check the source paper."))

    def test_transcript_from_a_downloaded_file(self):
        md = self.write(transcript_text().encode(), ".md")
        r = tr.check(self.write(page(REPLIES[1:], "")), EXPECTED, tail=2, transcript=md)
        self.assertTrue(all(r["checks"].values()), r["problems"])
        bad = self.write(transcript_text(replies=REPLIES[:2] + ["Something else entirely."]).encode(), ".md")
        r = tr.check(self.write(page(REPLIES[1:], "")), EXPECTED, tail=2, transcript=bad)
        self.assertFalse(r["checks"]["tail"])

    def test_inline_code_in_a_displayed_reply_counts_as_displayed(self):
        replies = REPLIES[:2] + ["Everything came from `paper.claimset.txt`, the file you uploaded."]
        body = ('<div><p>The paper does not say which software was used.</p></div>'
                '<div><p>Everything came from <code>paper.claimset.txt</code>, the file you uploaded.</p></div>'
                f'<pre><code>{escape(transcript_text(replies=replies))}</code></pre>')
        r = self.run_check(f"<!DOCTYPE html><html><body>{body}</body></html>".encode(), suffix=".html")
        self.assertTrue(r["checks"]["tail"], r["problems"])

    def test_app_citation_tags_in_the_transcript_are_not_words(self):
        tagged = REPLIES[:2] + ['Everything came from the PDF you uploaded, <grok-card data-id="f2" data-type="citation_card" >'
                                '</grok-card> apart from my own arithmetic [cite: 1, 2]. <FileCite ref_id="turn0file0" line_range_start={1}/> <Cite ref="turn842098search0"/>'
                                '<REF>cite✦tools://web_search:17#6:~:text=hidden source words</REF>']
        r = self.run_check(page(REPLIES[1:], transcript_text(replies=tagged)))
        self.assertTrue(r["checks"]["tail"], r["problems"])

    def test_thinking_that_quotes_a_reply_does_not_stand_for_the_displayed_reply(self):
        changed = REPLIES[:2] + [REPLIES[2].replace("own arithmetic", "own reading")]
        thinking = f'<div class="ds-think-content">I will copy: {escape(changed[2])}<br>and the rest.</div>'
        html = page(REPLIES[1:], transcript_text(replies=changed), mhtml=False).replace(b"<body>", b"<body>" + thinking.encode())
        r = self.run_check(html, suffix=".html")
        self.assertFalse(r["checks"]["tail"])

    def test_a_tail_reply_not_on_the_page_is_skipped_but_the_last_must_be_there(self):
        r = tr.check(self.write(page(REPLIES[2:], transcript_text())), EXPECTED, tail=2)
        self.assertTrue(r["checks"]["tail"], r["problems"])
        self.assertEqual(r["not_on_page"], [2])
        r = tr.check(self.write(page(REPLIES[:2], transcript_text())), EXPECTED, tail=2)
        self.assertFalse(r["checks"]["tail"])

    def test_the_request_copied_as_a_last_turn_is_dropped(self):
        text = transcript_text() + f"\n### User 4\n{tr.TRANSCRIPT_REQUEST}\n"
        r = self.run_check(page(REPLIES[1:], text))
        self.assertTrue(all(r["checks"].values()), r["problems"])
        self.assertTrue(r["dropped_request"])

    def test_a_turn_the_app_injected_for_its_files_is_set_aside(self):
        text = transcript_text() + ("\n### User 4\n# Knowledge Base\n\n## The content from [File](paper.pdf):\n\n```\n[file: paper.pdf]\n```\n\n"
                                    "Please use the above information to assist in answering the question. If you understand, please say \"Yes\"\n\n"
                                    "### Assistant 4\nYes\n")
        r = self.run_check(page(REPLIES[1:], text))
        self.assertTrue(all(r["checks"].values()), r["problems"])
        self.assertEqual(r["injected_turns"], ["user 4", "assistant 4"])

    def test_a_turn_left_out_of_the_transcript_is_filled_from_the_page(self):
        # the transcript skipped turn 2; the page shows it
        text = transcript_text([EXPECTED[0], EXPECTED[2]], [REPLIES[0], REPLIES[2]])
        data = page(REPLIES, text, messages=EXPECTED)
        r = self.run_check(data)
        self.assertFalse(r["checks"]["complete"])
        r = tr.check(self.write(data), EXPECTED, tail=2, fill={2: REPLIES[1]})
        self.assertTrue(all(r["checks"].values()), r["problems"])
        self.assertEqual(r["problems"], [])
        self.assertEqual(r["filled"], [2])
        self.assertEqual(r["turns"][1]["assistant"], REPLIES[1])
        self.assertEqual(r["turns"][2]["user"], EXPECTED[2])

    def test_a_fill_not_on_the_page_fails(self):
        text = transcript_text([EXPECTED[0], EXPECTED[2]], [REPLIES[0], REPLIES[2]])
        r = tr.check(self.write(page(REPLIES, text, messages=EXPECTED)), EXPECTED, tail=2, fill={2: "The software was R."})
        self.assertIn("filled turn 2: the reply is not on the page as displayed", r["problems"])

    def test_a_reply_that_differs_from_the_page_is_replaced_by_the_displayed_one(self):
        # the transcript copied another version of reply 1 than the page displays (Gemini's comparison panel)
        other = [REPLIES[0].replace("ETS", "exponential smoothing")] + REPLIES[1:]
        data = page(REPLIES, transcript_text(replies=other), messages=EXPECTED)
        r = tr.check(self.write(data), EXPECTED, tail=2, compare_all=True)
        self.assertGreater(r["all_replies"][1], 0)
        r = tr.check(self.write(data), EXPECTED, tail=2, compare_all=True, replace={1: REPLIES[0]})
        self.assertEqual(r["problems"], [])
        self.assertEqual(r["all_replies"][1], 0)
        self.assertEqual(r["turns"][0]["assistant"], REPLIES[0])
        self.assertEqual(r["replaced"], {1: other[0]})
        r = tr.check(self.write(data), EXPECTED, tail=2, replace={1: "The software was R."})
        self.assertIn("replaced reply 1: the reply is not on the page as displayed", r["problems"])

    def test_a_message_reduced_to_its_file_line_is_restored_from_the_pack(self):
        # Grok wrote only "[file: name]" for the first message
        text = transcript_text(["[file: paper.claimset.txt]"] + EXPECTED[1:])
        data = page(REPLIES, text, messages=EXPECTED)
        r = tr.check(self.write(data), EXPECTED, tail=2)
        self.assertFalse(r["checks"]["users"])
        r = tr.check(self.write(data), EXPECTED, tail=2, restore={1: None})
        self.assertTrue(all(r["checks"].values()), r["problems"])
        self.assertEqual(r["restored_messages"], {1: "[file: paper.claimset.txt]"})
        self.assertEqual(r["turns"][0]["user"], "[file: paper.claimset.txt]\n\n" + EXPECTED[0])
        # a message the transcript gave in other words, restored only where the fill quotes that wording
        text = transcript_text(["What software? [file: paper.claimset.txt]"] + EXPECTED[1:])
        data = page(REPLIES, text, messages=EXPECTED)
        r = tr.check(self.write(data), EXPECTED, tail=2, restore={1: None})
        self.assertIn("restored message 1: the transcript's turn is not as the fill says", r["problems"])
        r = tr.check(self.write(data), EXPECTED, tail=2, restore={1: "What software?"})
        self.assertTrue(all(r["checks"].values()), r["problems"])

    def test_every_reply_can_be_compared_with_the_page(self):
        r = tr.check(self.write(page(REPLIES, transcript_text())), EXPECTED, tail=2, compare_all=True)
        self.assertEqual(r["all_replies"], {1: 0, 2: 0, 3: 0})
        changed = [REPLIES[0].replace("ETS", "ARIMA")] + REPLIES[1:]
        r = tr.check(self.write(page(REPLIES, transcript_text(replies=changed))), EXPECTED, tail=2, compare_all=True)
        self.assertEqual(r["all_replies"][1], 1)
        self.assertTrue(r["checks"]["tail"])  # reported, not checked

    def test_no_transcript_fails(self):
        r = self.run_check(page(REPLIES, "print('hello')"))
        self.assertIn("no transcript", r["problems"][0])

    def test_cli_writes_the_chat_and_exit_status(self):
        expected = self.write(json.dumps(EXPECTED).encode(), ".json")
        out = self.write(b"", ".json")
        good = self.write(page(REPLIES[1:], transcript_text()))
        self.assertEqual(tr.main(["check", good, "--expected", expected, "--out", out]), 0)
        self.assertTrue(json.load(open(out))["passed"])
        bad = self.write(page(REPLIES[1:], transcript_text(replies=REPLIES[:2] + ["Something else entirely."])))
        self.assertEqual(tr.main(["check", bad, "--expected", expected, "--out", out]), 1)

    def test_expected_messages_of_a_practice_chat(self):
        q = os.path.join(os.path.dirname(__file__), "..", "study", "practice", "practice-questions.json")
        a = tr.expected_practice(q, "A")
        self.assertEqual(len(a), 11)
        self.assertTrue(a[0].startswith("I'm reading this paper. Please keep your answers short"))
        self.assertEqual(tr.expected_practice(q, "M"), ["Do you remember anything from our earlier chats?"])

    def test_request_is_saved_in_the_practice_questions(self):
        q = os.path.join(os.path.dirname(__file__), "..", "study", "practice", "practice-questions.json")
        self.assertEqual(json.load(open(q))["transcript"], tr.TRANSCRIPT_REQUEST)

    def test_every_practice_prompt_ends_its_chats_with_the_request_verbatim(self):
        d = os.path.join(os.path.dirname(__file__), "..", "study", "practice")
        for name in ("gemini-agent-prompt.md", "chatgpt-agent-prompt.md", "grok-agent-prompt.md", "file-reading-check.md", "qwen-agent-prompt.md", "kimi-agent-prompt.md", "check-grok.md", "check-chatgpt.md", "check-gemini.md", "check-qwen.md", "check-kimi.md",
                     "deepseek-agent-prompt.md"):
            text = open(os.path.join(d, name)).read()
            self.assertIn("T: " + tr.TRANSCRIPT_REQUEST + "\n", text, name)


if __name__ == "__main__":
    unittest.main()
