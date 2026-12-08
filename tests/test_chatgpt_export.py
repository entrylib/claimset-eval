import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "claimset-code", "claimset-vs-pdf"))
import chatgpt_cut  # noqa: E402
import chatgpt_export as ce  # noqa: E402
import randomise as rz  # noqa: E402
import transcript as tr  # noqa: E402


def node(i, parent, role, content, metadata=None):
    return {"id": i, "parent": parent, "message": {"author": {"role": role}, "content": content,
                                                   "metadata": metadata or {}}}


def conversation(pack, files=None, web_at=None, code_at=None, branch=False):
    """A conversation as ChatGPT's export stores it: user, thoughts, recap, reply for every message, then T."""
    files = files if files is not None else pack["files"]
    mapping = {"root": {"id": "root", "parent": None, "message": None}}
    last = "root"
    sent = [m["text"] for m in pack["messages"]] + [pack["transcript_request"]]
    for n, msg in enumerate(sent, 1):
        md = {"attachments": [{"name": f} for f in files]} if n == 1 else {}
        steps = [("user", {"content_type": "text", "parts": [msg]}, md)]
        icons = ["https://www.google.com/s2/favicons?domain=doi.org"] if n == web_at else ["code"] if n == code_at else []
        summary = "Searched 6 websites" if n == web_at else "Searched PDF for key terms"
        steps += [("assistant", {"content_type": "thoughts", "thoughts": [{"summary": summary, "content": ""}]},
                   {"tool_icons": icons, "resolved_model_slug": "m-1"}),
                  ("assistant", {"content_type": "reasoning_recap", "content": "Worked for 3s"}, {}),
                  ("assistant", {"content_type": "text", "parts": [f"Reply {n}. <FileCite ref_id=\"turn0file0\"/>"]},
                   {"resolved_model_slug": "m-1"})]
        for k, (role, content, meta) in enumerate(steps):
            i = f"{n}.{k}"
            mapping[i] = node(i, last, role, content, meta)
            last = i
    if branch:
        mapping["alt"] = node("alt", "1.0", "assistant", {"content_type": "text", "parts": ["Another reply."]})
    return {"title": "A chat", "create_time": 1796038720.0, "current_node": last, "mapping": mapping}


class ChatGPTExportTest(unittest.TestCase):
    def setUp(self):
        key, packs = rz.draw()
        self.key = key
        self.packs = {p["code"]: p for p in packs if p["configuration"] == "chatgpt-fast"}
        self.codes = sorted(self.packs)

    def convert(self, export):
        return ce.convert(export, self.key, self.packs, "chatgpt-fast")

    def test_every_chat_is_matched_and_written_as_a_transcript_the_checks_read(self):
        out, problems = self.convert([conversation(self.packs[c]) for c in reversed(self.codes)])
        self.assertEqual(problems, [])
        self.assertEqual(sorted(out), self.codes)
        code = self.codes[0]
        md, report = out[code]
        turns = tr.split_turns(md)
        sent = [m["text"] for m in self.packs[code]["messages"]]
        self.assertEqual([t[:2] for t in turns],
                         [x for i in range(1, len(sent) + 1) for x in (("user", i), ("assistant", i))])
        self.assertEqual(tr.norm(turns[0][2]), tr.norm(sent[0]))
        self.assertIn(f"[file: {self.packs[code]['files'][0]}]", turns[0][2])
        self.assertEqual(turns[1][2], 'Reply 1. <FileCite ref_id="turn0file0"/>')
        self.assertNotIn(self.packs[code]["transcript_request"], md)
        self.assertEqual((report["turns"], report["models"], report["web"], report["code"]), (len(sent), ["m-1"], [], []))

    def test_web_search_and_code_are_reported_by_reply(self):
        out, _ = self.convert([conversation(self.packs[self.codes[0]], web_at=4, code_at=2)])
        self.assertEqual((out[self.codes[0]][1]["web"], out[self.codes[0]][1]["code"]), ([4], [2]))

    def test_a_file_name_the_app_numbered_is_the_packs_file(self):
        pack = self.packs[self.codes[0]]
        numbered = ["(1).".join(f.rsplit(".", 1)) for f in pack["files"]]
        out, problems = self.convert([conversation(pack, files=numbered)])
        self.assertNotIn(True, [self.codes[0] + ": files" in p for p in problems])
        self.assertEqual(out[self.codes[0]][1]["files"], numbered)

    def test_a_chat_with_other_files_is_a_problem(self):
        _, problems = self.convert([conversation(self.packs[self.codes[0]], files=["other.pdf"])])
        self.assertTrue(any(p.startswith(self.codes[0] + ": files") for p in problems), problems)

    def test_a_conversation_that_is_no_chat_and_a_missing_chat_are_problems(self):
        pack = dict(self.packs[self.codes[0]], messages=[{"text": "Something else."}])
        out, problems = self.convert([conversation(pack)])
        self.assertEqual(out, {})
        self.assertIn("conversation 1 matches no chat of chatgpt-fast", problems)
        self.assertIn(f"no conversation for {self.codes[0]}", problems)

    def test_a_regenerated_reply_is_a_problem(self):
        _, problems = self.convert([conversation(self.packs[self.codes[0]], branch=True)])
        self.assertTrue(any("off the displayed branch" in p for p in problems), problems)

    def test_the_command_writes_the_transcripts_and_the_report(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        key, packs = rz.draw()
        rz.write(d, key, packs)
        export = os.path.join(d, "export.json")
        with open(export, "w") as f:
            json.dump([conversation(self.packs[c]) for c in self.codes], f)
        out = os.path.join(d, "out")
        code = ce.main(["--export", export, "--key", os.path.join(d, "key.json"), "--packs", os.path.join(d, "packs"),
                        "--configuration", "chatgpt-fast", "--out", out])
        self.assertEqual(code, 0)
        self.assertEqual(sorted(f for f in os.listdir(out) if f.endswith(".md")), [c + ".md" for c in self.codes])
        with open(os.path.join(out, "export.json")) as f:
            self.assertEqual(sorted(json.load(f)["chats"]), self.codes)


    def test_the_cut_keeps_the_study_chats_of_the_given_days(self):
        study = conversation(self.packs[self.codes[0]])
        other_day = dict(study, create_time=study["create_time"] + 86400 * 3)
        other_chat = dict(study, mapping={"root": {"id": "root", "parent": None, "message": {
            "author": {"role": "user"}, "content": {"content_type": "text", "parts": ["A recipe, please."]}}}})
        kept = chatgpt_cut.cut([study, other_day, other_chat], {chatgpt_cut.day(study)})
        self.assertEqual(kept, [study])


if __name__ == "__main__":
    unittest.main()
