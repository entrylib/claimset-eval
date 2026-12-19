import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "claimset-code", "claimset-vs-pdf"))
import grading  # noqa: E402
import randomise as rz  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
QUESTIONS = os.path.join(ROOT, "study", "questions")


class GradingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        key, packs = rz.draw()
        rz.write(cls.d, key, packs)
        cls.key = key
        os.makedirs(os.path.join(cls.d, "chats"))
        for p in packs:
            if p["configuration"] != "kimi-fast":
                continue
            turns = [{"n": i, "user": m["text"], "assistant": f"{m['id']} answer, see claim C3 (Table 2) in the {p['condition'].upper()}."}
                     for i, m in enumerate(p["messages"], 1)]
            json.dump({"turns": turns}, open(os.path.join(cls.d, "chats", p["code"] + ".json"), "w"))
        cls.qs = grading.questions(QUESTIONS)
        cls.answers, cls.akey, cls.batches = grading.build(key, os.path.join(cls.d, "packs"), os.path.join(cls.d, "chats"),
                                                           cls.qs, {"kimi-fast"}, "s1")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d)

    def test_build_takes_the_per_paper_answers_masked_and_coded(self):
        self.assertEqual(len(self.answers), 200)  # 5 papers x 20 questions x 2 conditions; no cross, no follow-ups
        self.assertEqual(sum(len(b) for b in self.batches), 100)
        self.assertTrue(all(len(item["answers"]) == 2 for b in self.batches for item in b))
        for a in self.answers:
            self.assertNotIn("C3", a["text"])
            self.assertNotIn("Table 2", a["text"])
            self.assertNotIn("PDF", a["text"])
            self.assertNotIn("CLAIMSET", a["text"])
        self.assertEqual({k["condition"] for k in self.akey.values()}, {"pdf", "claimset"})
        self.assertEqual(set(self.akey), {a["answer"] for a in self.answers})
        self.assertFalse(any("notes" in item for b in self.batches for item in b))
        again = grading.build(self.key, os.path.join(self.d, "packs"), os.path.join(self.d, "chats"), self.qs, {"kimi-fast"}, "s1")
        self.assertEqual(again[0], self.answers)

    def test_build_reads_chats_from_several_folders_each_chat_from_one(self):
        chats = os.path.join(self.d, "chats")
        split = tempfile.mkdtemp(); self.addCleanup(shutil.rmtree, split)
        a, b = os.path.join(split, "a"), os.path.join(split, "b")
        os.makedirs(a); os.makedirs(b)
        for i, f in enumerate(sorted(os.listdir(chats))):
            shutil.copy(os.path.join(chats, f), a if i % 2 else b)
        args = (self.key, os.path.join(self.d, "packs"))
        self.assertEqual(grading.build(*args, [a, b], self.qs, {"kimi-fast"}, "s1")[0], self.answers)
        shutil.copy(os.path.join(chats, sorted(os.listdir(chats))[0]), a)  # the same chat in both folders
        with self.assertRaises(ValueError):
            grading.build(*args, [a, b], self.qs, {"kimi-fast"}, "s1")
        with self.assertRaises(ValueError):  # a chat in neither
            grading.build(*args, [a], self.qs, {"kimi-fast"}, "s1")

    def test_build_with_cross_takes_the_cross_chats_only(self):
        cross = {q["id"]: q for q in grading.load(os.path.join(QUESTIONS, "cross-pilot.json"))["questions"]}
        answers, akey, batches = grading.build(self.key, os.path.join(self.d, "packs"), os.path.join(self.d, "chats"),
                                               self.qs, {"kimi-fast"}, "s1", cross=cross, used=self.akey)
        self.assertEqual(len(answers), 2 * len(cross))  # one cross chat per condition, no follow-ups
        self.assertEqual({k["paper"] for k in akey.values()}, {"cross"})
        self.assertEqual({a["question"] for a in answers}, {f"cross#{q}" for q in cross})
        self.assertFalse(set(akey) & set(self.akey))
        self.assertEqual({item["reference"] for b in batches for item in b}, {q["answer"] for q in cross.values()})

    def test_answer_code_names_the_right_answer(self):
        for a in self.answers:
            k = self.akey[a["answer"]]
            self.assertTrue(a["text"].startswith(k["question"] + " answer"), a)
            self.assertEqual(a["question"], f"{k['paper']}#{k['question']}")

    def test_prompt_holds_the_instructions_and_every_answer(self):
        text = grading.prompt("INSTRUCTIONS", self.batches[0])
        self.assertTrue(text.startswith("INSTRUCTIONS"))
        for item in self.batches[0]:
            self.assertIn(item["marking"], text)
            for a in item["answers"]:
                self.assertIn(f"#### Answer {a['answer']}", text)

    def grades_for(self, batch, **change):
        out = [{"question": item["question"], "answer": a["answer"], "score": 1, "invented": 0, "overreach": 0,
                "reason": "Right."} | change for item in batch for a in item["answers"]]
        return {"grades": out}

    def test_grades_are_checked(self):
        b = self.batches[0]
        got, problems = grading.check_grades(b, self.grades_for(b))
        self.assertEqual(problems, [])
        _, problems = grading.check_grades(b, self.grades_for(b, score=2))
        self.assertTrue(problems)
        short = self.grades_for(b)
        short["grades"].pop()
        _, problems = grading.check_grades(b, short)
        self.assertTrue(any(p.startswith("no grade for") for p in problems))
        self.assertEqual(grading.parse_output("```json\n" + json.dumps(self.grades_for(b)) + "\n```"), self.grades_for(b))

    def test_a_miscopied_code_is_matched_only_when_it_cannot_be_wrong(self):
        batch = [{"question": "p#Q1", "answers": [{"answer": "CCCCFW"}, {"answer": "ABCDEF"}]},
                 {"question": "p#Q2", "answers": [{"answer": "XYZXYZ"}]}]

        def g(code, q):
            return {"answer": code, "question": q, "score": 1, "invented": 0, "overreach": 0, "reason": "r"}

        out, matches = grading.match_codes(batch, {"grades": [g("CCCFW", "p#Q1"), g("ABCDEF", "p#Q1"),
                                                              g("XYZXYZ", "p#Q2")]})
        self.assertEqual(matches, [{"question": "p#Q1", "written": "CCCFW", "answer": "CCCCFW"}])
        self.assertEqual(grading.check_grades(batch, out)[1], [])
        for wrong in ([g("CCCFW", "p#Q2"), g("ABCDEF", "p#Q1"), g("XYZXYZ", "p#Q2")],   # under another question
                      [g("CXXXFW", "p#Q1"), g("ABCDEF", "p#Q1"), g("XYZXYZ", "p#Q2")],  # three letters apart
                      [g("CCCFW", "p#Q1"), g("CCCFX", "p#Q1"), g("XYZXYZ", "p#Q2")]):   # two unknown, two ungraded
            self.assertEqual(grading.match_codes(batch, {"grades": wrong})[1], [])

    def test_grades_take_each_batch_from_the_first_output_that_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            batch_dir, first, second = (os.path.join(tmp, x) for x in ("batches", "o1", "o2"))
            for d in (batch_dir, first, second):
                os.makedirs(d)
            names = [f"{i:02d}" for i in range(1, len(self.batches) + 1)]
            for i, (name, b) in enumerate(zip(names, self.batches)):
                grading.dump(os.path.join(batch_dir, name + ".json"), b)
                with open(os.path.join(first, name + ".txt"), "w") as f:
                    f.write("not json" if i == 0 else json.dumps(self.grades_for(b)))
                with open(os.path.join(second, name + ".txt"), "w") as f:
                    f.write(json.dumps(self.grades_for(b, score=0.5)))
            out = os.path.join(tmp, "graded")
            self.assertEqual(grading.main(["grades", "--batches", batch_dir, "--outputs", first, second,
                                           "--judge", "j", "--out", out]), 0)
            sources = grading.load(os.path.join(out, "sources-j.json"))
            self.assertEqual(sources[names[0]]["output"], second)
            self.assertTrue(all(sources[n]["output"] == first for n in names[1:]))
            grades = grading.load(os.path.join(out, "grades-j.json"))
            self.assertEqual({g["score"] for g in grades.values()}, {0.5, 1})

    def test_a_miscopy_is_at_most_two_edits(self):
        for written, code in (("UPDP73", "UDPD73"), ("CCCFW", "CCCCFW"), ("UDDP73", "UDPD73"), ("UDPD37", "UDPD73"),
                              ("CCXXFW", "CCCCFW")):
            self.assertTrue(grading.one_edit_apart(written, code), written)
        for written, code in (("UDPD73", "UDPD73"), ("XYZD73", "UDPD73"), ("UDPD7", "UDPD7345"), ("ABCDEF", "UDPD73")):
            self.assertFalse(grading.one_edit_apart(written, code), written)

    def test_grades_are_combined_question_by_question_when_no_output_grades_the_whole_batch(self):
        b = self.batches[0]
        self.assertGreater(len(b), 1)
        first_q = b[0]["question"]
        with tempfile.TemporaryDirectory() as tmp:
            batch_dir, new, old = (os.path.join(tmp, x) for x in ("batches", "new", "old"))
            for d in (batch_dir, new, old):
                os.makedirs(d)
            grading.dump(os.path.join(batch_dir, "01.json"), b)
            full = self.grades_for(b)
            with open(os.path.join(new, "01.txt"), "w") as f:  # the new run: the first question alone
                f.write(json.dumps({"grades": [g for g in full["grades"] if g["question"] == first_q]}))
            with open(os.path.join(old, "01.txt"), "w") as f:  # the earlier run: every question but the first
                f.write(json.dumps({"grades": [dict(g, score=0.5) for g in full["grades"]
                                               if g["question"] != first_q]}))
            with open(os.path.join(old, "01-attempt1.txt"), "w") as f:
                f.write("not json")
            out = os.path.join(tmp, "graded")
            self.assertEqual(grading.collect(batch_dir, [new, old], out, "j"), 0)
            grades = grading.load(os.path.join(out, "grades-j.json"))
            self.assertEqual(set(grades), {a["answer"] for item in b for a in item["answers"]})
            firsts = {a["answer"] for a in b[0]["answers"]}
            self.assertTrue(all(g["score"] == (1 if c in firsts else 0.5) for c, g in grades.items()))
            per_q = grading.load(os.path.join(out, "sources-j.json"))["01"]["by question"]
            self.assertEqual(per_q[first_q]["output"], new)
            self.assertTrue(all(v["output"] == old for q, v in per_q.items() if q != first_q))
            kept = sorted(os.listdir(os.path.join(out, "outputs-j")))
            self.assertEqual(kept, ["01-output2.txt", "01.txt"])  # neither overwrites the other
            self.assertEqual(grading.main(["grades", "--batches", batch_dir, "--outputs", new,
                                           "--judge", "j", "--out", os.path.join(tmp, "g2")]), 1)

    def test_the_judge_keeps_every_attempt_and_puts_only_the_chosen_questions(self):
        b = self.batches[0]
        q = b[0]["question"]
        good = json.dumps(self.grades_for([b[0]]))
        seen = []

        def fake_mistral(text, model, effort="high", check=None):
            seen.append(text)
            return good, {"attempts": [{"seconds": 1, "models": ["m"]}] * 2, "texts": ["first try", good]}

        with tempfile.TemporaryDirectory() as tmp:
            batch_dir, out = os.path.join(tmp, "batches"), os.path.join(tmp, "out")
            os.makedirs(batch_dir)
            grading.dump(os.path.join(batch_dir, "01.json"), b)
            grading.dump(os.path.join(batch_dir, "02.json"), self.batches[1])
            instr = os.path.join(tmp, "i.md")
            with open(instr, "w") as f:
                f.write("Grade.")
            with mock.patch.object(grading, "ask_mistral", fake_mistral):
                grading.main(["judge", "--batches", batch_dir, "--instructions", instr, "--judge", "j",
                              "--provider", "mistral", "--model", "m", "--workers", "1", "--questions", q,
                              "--out", out])
            self.assertEqual(len(seen), 1)
            for item in b[1:] + self.batches[1]:
                self.assertNotIn(item["question"], seen[0])
            kept = os.path.join(out, "outputs-j")
            for f, want in (("01-attempt1.txt", "first try"), ("01.txt", good)):
                with open(os.path.join(kept, f)) as fh:
                    self.assertEqual(fh.read(), want)
            self.assertNotIn("texts", grading.load(os.path.join(kept, "01.json")))

    def test_judge_check_draws_two_blind_samples_on_different_questions(self):
        items = [item for b in self.batches for item in b]
        rng = random.Random(3)
        grades = {"fable": {}, "mistral": {}}
        for item in items:
            for a in item["answers"]:
                for j in grades:
                    grades[j][a["answer"]] = {"score": rng.choice((0, 0.5, 1)), "invented": 0, "overreach": 0,
                                              "reason": "Reason given."}
        n = len(items) // 2 - 1
        marking, moderation = grading.draw(self.batches, grades, "s", n=n, per_judge=n // 2)
        qm = [i["question"] for i, _, _ in marking]
        qd = [i["question"] for i, _, _ in moderation]
        self.assertEqual(len(set(qm)), n)
        self.assertEqual(len(set(qd)), len(qd))
        self.assertFalse(set(qm) & set(qd))
        counts = {st: sum(grading.stratum([g[a["answer"]]["score"] for g in grades.values()]) == st
                          for _, a, _ in marking) for st in grading.STRATA}
        self.assertLessEqual(max(counts.values()) - min(counts.values()), 1)
        self.assertEqual(sorted(j for _, _, j in moderation)[0], "fable")
        mh, mk, dh, dk = grading.sheets(marking, moderation, grades, "s")
        for code in [a["answer"] for _, a, _ in marking + moderation]:
            self.assertNotIn(code, mh + dh)
        for word in ("kimi", "claimset", "pdf\"", "fable", "mistral", "reason given"):
            self.assertNotIn(word, mh.lower())
        self.assertNotIn("mistral", dh.lower())
        self.assertEqual({v["answer"] for v in mk.values()}, {a["answer"] for _, a, _ in marking})
        self.assertEqual(grading.draw(self.batches, grades, "s", n=n, per_judge=n // 2)[0], marking)

    def test_kappa(self):
        self.assertAlmostEqual(grading.kappa([0, 1, 0, 1], [0, 1, 0, 1], (0, 1)), 1)
        self.assertAlmostEqual(grading.kappa([0, 1, 0, 1], [1, 0, 1, 0], (0, 1)), -1)
        self.assertIsNone(grading.kappa([1, 1], [1, 1], (0, 1)))
        # linear weights: a half-point disagreement counts half (by hand: po 0.75, pe 0.5625)
        a, b = [0, 0.5, 1, 1], [0, 1, 1, 0.5]
        self.assertAlmostEqual(grading.kappa(a, b, (0, 0.5, 1), True), (0.75 - 0.5625) / (1 - 0.5625))

    def test_agreement_drops_a_judge_below_06(self):
        key = {f"M{i}": {"answer": f"A{i}"} for i in range(6)}
        marks = {f"M{i}": {"score": s, "invented": 0, "overreach": 0} for i, s in enumerate((0, 0.5, 1, 1, 0, 1))}
        good = {f"A{i}": dict(marks[f"M{i}"]) for i in range(6)}
        bad = {f"A{i}": {"score": 1 - marks[f"M{i}"]["score"], "invented": 0, "overreach": 0} for i in range(6)}
        kinds = {f"A{i}": "lookup" for i in range(6)}
        rows = grading.agreement(marks, key, {"good": good, "bad": bad}, kinds)
        dropped = {r["conditions"]["judge"]: r["value"] for r in rows if r["variable"] == "judge dropped"}
        self.assertEqual(dropped, {"good": 0, "bad": 1})
        rows = grading.agreement(marks, key, {"bad": bad, "worse": bad}, kinds)  # both below 0.6: both kept
        dropped = {r["conditions"]["judge"]: r["value"] for r in rows if r["variable"] == "judge dropped"}
        self.assertEqual(dropped, {"bad": 0, "worse": 0})

    def test_approvals_per_judge_and_disputes_need_a_reason(self):
        key = {"A": {"answer": "a", "judge": "j1"}, "B": {"answer": "b", "judge": "j1"},
               "C": {"answer": "c", "judge": "j2"}}
        mod = {"A": {"approved": True}, "C": {"approved": True},
               "B": {"approved": False, "score": 0, "invented": 0, "overreach": 1, "reason": "Off."}}
        rows, disputes = grading.approvals(mod, key)
        share = {r["conditions"]["judge"]: r["value"] for r in rows if r["variable"].startswith("share")}
        self.assertEqual(share, {"j1": 0.5, "j2": 1.0})
        self.assertEqual([d["code"] for d in disputes], ["B"])
        mod["B"]["reason"] = " "
        with self.assertRaises(ValueError):
            grading.approvals(mod, key)

    def test_guess_sheet_shows_the_answers_under_fresh_codes(self):
        answers = [a["answer"] for item in self.batches[0] for a in item["answers"]][:6]
        html, key = grading.guess_sheet(self.batches, answers, "s", "x")
        self.assertEqual(sorted(key.values()), sorted(answers))
        for code in answers:
            self.assertNotIn(code, html)
        for word in ("kimi", "pdf\"", "claimset\""):
            self.assertNotIn(word, html.lower().split("const data")[1].split("const key")[0])
        self.assertEqual(grading.guess_sheet(self.batches, answers, "s", "x")[1], key)

    def test_bang_blinding_index(self):
        conditions = {"a": "pdf", "b": "pdf", "c": "pdf", "d": "pdf", "e": "claimset", "f": "claimset"}
        guesses = {"a": "pdf", "b": "pdf", "c": "claimset", "d": "cannot_tell", "e": "claimset", "f": "claimset"}
        rows = {(r["variable"], r["conditions"]["condition"]): r["value"] for r in grading.blinding(guesses, conditions)}
        self.assertAlmostEqual(rows[("Bang's blinding index", "pdf")], (2 - 1) / 4)
        self.assertAlmostEqual(rows[("Bang's blinding index", "claimset")], 1.0)
        self.assertEqual(rows[("guesses of the condition, cannot tell", "pdf")], 1)

    def test_judge_guesses_are_numbered_and_checked(self):
        parts, key = grading.guess_batches(self.batches, "s", share=0.5, size=7)
        every = [a["answer"] for b in self.batches for item in b for a in item["answers"]]
        codes = [c for k in key.values() for c in k.values()]
        self.assertEqual(len(codes), round(0.5 * len(every)))
        self.assertEqual(len(set(codes)), len(codes))
        self.assertEqual(grading.guess_batches(self.batches, "s", share=0.5, size=7)[1], key)
        text = grading.guess_prompt("INSTRUCTIONS", parts[0])
        for c in codes:
            self.assertNotIn(c, text)
        got, bad = grading.check_guesses(parts[0], {"guesses": [{"item": x["item"], "guess": "pdf"} for x in parts[0]]})
        self.assertEqual((len(got), bad), (len(parts[0]), []))
        _, bad = grading.check_guesses(parts[0], {"guesses": [{"item": 1, "guess": "maybe"}]})
        self.assertTrue(any("maybe" in b for b in bad) and any(b.startswith("no guess") for b in bad))

    def test_sheet_uses_fresh_codes_and_the_look_reads_only_the_pdf(self):
        grades = {}
        for b in self.batches:
            grades.update(grading.check_grades(b, self.grades_for(b))[0])
        text, mkey = grading.sheet(self.batches, grades, "s2")
        self.assertEqual(sorted(mkey.values()), sorted(grades))
        self.assertFalse(set(mkey) & set(grades))
        for code in grades:
            self.assertNotIn(code, text)
        self.assertNotIn("pdf", text.lower().replace("application/json", ""))
        moderation = {m: {"approved": True} for m in mkey}
        final, problems = grading.interim(grades, moderation, mkey)
        self.assertEqual(problems, [])
        self.assertEqual(grading.look(self.akey, self.qs, final)[1], "no room")
        # one PDF answer of 25 to an absent question changed to invented (4%): still no room; two (8%): room
        codes = [c for c, k in self.akey.items() if k["condition"] == "pdf" and self.qs[k["paper"]][k["question"]]["type"] == "absent"]
        ms = [next(m for m, c in mkey.items() if c == code) for code in codes[:2]]
        for m in ms:
            moderation[m] = {"approved": False, "score": 0, "invented": 1, "overreach": 0, "reason": "Invented."}
            final, _ = grading.interim(grades, moderation, mkey)
            if m == ms[0]:
                self.assertEqual(grading.look(self.akey, self.qs, final)[1], "no room")
        numbers, verdict = grading.look(self.akey, self.qs, final)
        self.assertEqual(verdict, "room")
        self.assertEqual(numbers["n answerable"], 75)
        self.assertEqual(numbers["n absent"], 25)
        del moderation[m]
        self.assertTrue(grading.interim(grades, moderation, mkey)[1])

    def test_judge_is_asked_with_no_tools_and_again_when_its_output_is_not_json(self):
        calls = []

        class Done:
            def __init__(self, out):
                self.returncode, self.stdout = 0, json.dumps({"result": out, "modelUsage": {"claude-fable-5-2": {}}})

        replies = iter(["Here are the grades.", '{"grades": []}'])

        def fake(cmd, **kw):
            calls.append((cmd, kw["input"], kw["cwd"]))
            return Done(next(replies))

        real = grading.subprocess.run
        grading.subprocess.run = fake
        try:
            out, meta = grading.ask_claude("PROMPT", "fable")
        finally:
            grading.subprocess.run = real
        self.assertEqual(out, '{"grades": []}')
        self.assertEqual(len(meta["attempts"]), 2)
        self.assertEqual(meta["attempts"][-1]["models"], ["claude-fable-5-2"])
        cmd, text, cwd = calls[0]
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", cmd)
        self.assertEqual(text, "PROMPT")
        self.assertNotEqual(os.path.abspath(cwd), os.path.abspath(ROOT))


    def test_mistral_judge_keeps_the_text_not_the_thinking_and_asks_again(self):
        sent = []
        replies = iter([
            {"model": "mistral-large-4-0", "choices": [{"message": {"content": "no grades"}, "finish_reason": "stop"}]},
            {"model": "mistral-large-4-0", "usage": {"prompt_tokens": 9},
             "choices": [{"finish_reason": "stop", "message": {"content": [
                 {"type": "thinking", "thinking": [{"type": "text", "text": "secret {notjson"}]},
                 {"type": "text", "text": '{"grades": []}'}]}}]}])

        def post(url, body):
            sent.append((url, body))
            return next(replies)

        out, meta = grading.ask_mistral("PROMPT", "mistral-large-4-0", "high", post=post)
        self.assertEqual(out, '{"grades": []}')
        self.assertEqual(len(meta["attempts"]), 2)
        self.assertEqual(meta["attempts"][-1]["models"], ["mistral-large-4-0"])
        url, body = sent[0]
        self.assertTrue(url.startswith("https://api.mistral.ai/"))
        self.assertEqual(body["reasoning_effort"], "high")
        self.assertEqual(body["messages"], [{"role": "user", "content": "PROMPT"}])
        self.assertNotIn("Authorization", json.dumps(meta))
        self.assertTrue(body["stream"])

    def test_mistral_judge_asks_again_when_the_grades_do_not_match_the_batch(self):
        replies = iter(['{"grades": [{"answer": "CCCFW"}]}', '{"grades": [{"answer": "CCCCFW"}]}'])

        def post(url, body):
            return {"choices": [{"message": {"content": next(replies)}, "finish_reason": "stop"}]}

        def check(output):
            return [] if output["grades"][0]["answer"] == "CCCCFW" else ["no grade for CCCCFW"]

        out, meta = grading.ask_mistral("PROMPT", "m", post=post, check=check)
        self.assertIn("CCCCFW", out)
        self.assertEqual(meta["attempts"][0]["problem"], "no grade for CCCCFW")

    def test_stream_joined_into_one_reply_without_the_thinking(self):
        def event(d):
            return ("data: " + json.dumps(d) + "\n").encode()

        lines = [b": keep-alive\n",
                 event({"model": "m", "choices": [{"delta": {"content": [
                     {"type": "thinking", "thinking": [{"type": "text", "text": "hmm"}]}]}}]}),
                 event({"model": "m", "choices": [{"delta": {"content": '{"grades"'}}]}),
                 event({"model": "m", "choices": [{"delta": {"content": [{"type": "text", "text": ": []}"}]},
                                                   "finish_reason": "stop"}], "usage": {"total_tokens": 5}}),
                 b"data: [DONE]\n"]
        d = grading.join_stream(lines)
        self.assertEqual(d["choices"][0]["message"]["content"], '{"grades": []}')
        self.assertEqual((d["model"], d["usage"], d["choices"][0]["finish_reason"]), ("m", {"total_tokens": 5}, "stop"))


if __name__ == "__main__":
    unittest.main()
