import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "claimset-code", "claimset-vs-pdf"))
import analysis  # noqa: E402
from grading import load  # noqa: E402

QS = {"p": {"Q1": {"type": "lookup"}, "Q2": {"type": "absent"}, "Q3": {"type": "scope"}}}
H = ("H10", "H11", "H12")


def key():
    out = {}
    for cf in ("app-a", "app-b"):
        for cond in ("pdf", "claimset"):
            for turn, q in enumerate(("Q1", "Q2", "Q3"), start=1):
                out[f"{cf}-{cond}-{q}"] = {"chat": "C", "configuration": cf, "condition": cond, "paper": "p",
                                           "question": q, "turn": turn}
    return out


def grade(score=1, invented=0, overreach=0):
    return {"score": score, "invented": invented, "overreach": overreach, "reason": "r"}


class RowsTest(unittest.TestCase):
    def test_points_pooled_over_two_judges(self):
        k = key()
        g1 = {c: grade(0.5, 1, 1) for c in k}
        g2 = {c: grade(1, 0, 1) for c in k}
        data, lost = analysis.rows(k, QS, [g1, g2], H)
        by = {(r["hypothesis"], r["answer"]): r for r in data}
        r = by[("H10", "app-a-claimset-Q1")]
        self.assertEqual((r["y"], r["n"], r["x"], r["a"], r["judges"]), (3, 4, 1, 0, 2))
        r = by[("H11", "app-a-pdf-Q2")]
        self.assertEqual((r["y"], r["n"], r["x"], r["a"]), (1, 2, 0, 1))
        r = by[("H12", "app-b-pdf-Q3")]
        self.assertEqual((r["y"], r["n"], r["question"]), (2, 2, "p#Q3"))
        self.assertEqual(lost, {"H10": 0, "H11": 0, "H12": 0})
        self.assertEqual(len(data), 16)  # the scope question is answerable too (H10)

    def test_one_judge(self):
        k = key()
        data, _ = analysis.rows(k, QS, [{c: grade(0.5) for c in k}], H)
        r = [r for r in data if r["hypothesis"] == "H10"][0]
        self.assertEqual((r["y"], r["n"], r["judges"]), (1, 2, 1))

    def test_pair_missing_in_one_condition_is_left_out_of_both(self):
        k = key()
        del k["app-b-claimset-Q1"]
        g = {c: grade() for c in k}
        data, lost = analysis.rows(k, QS, [g, g], H)
        self.assertEqual(lost["H10"], 1)
        self.assertNotIn("app-b-pdf-Q1", {r["answer"] for r in data})

    def test_leave_out_drops_the_chats_answers(self):
        k = key()
        for c, v in k.items():
            v["chat"] = "W" if v["configuration"] == "app-b" else "C"
        g = {c: grade() for c in k}
        data, lost = analysis.rows(k, QS, [g], H, leave_out={"W"})
        self.assertEqual({r["configuration"] for r in data}, {"app-a"})
        self.assertEqual(lost, {"H10": 0, "H11": 0, "H12": 0})

    def test_cross_rows(self):
        k = {f"{cf}-{cond}-{q}": {"chat": "X", "configuration": cf, "condition": cond, "paper": "cross",
                                  "question": q, "turn": t}
             for cf in ("app-a", "app-b") for cond in ("pdf", "claimset") for t, q in enumerate(("I1", "C1"), 1)}
        qs = {"cross": {"I1": {"type": "cross"}, "C1": {"type": "cross"}}}
        data, lost = analysis.rows(k, qs, [{c: grade(0.5) for c in k}], ["X1"], outcomes=analysis.CROSS_OUTCOMES)
        self.assertEqual(len(data), 8)
        self.assertEqual({(r["hypothesis"], r["question"], r["y"], r["n"]) for r in data},
                         {("X1", "cross#I1", 1, 2), ("X1", "cross#C1", 1, 2)})

    def test_missing_grade_is_an_error(self):
        k = key()
        g = {c: grade() for c in k}
        del g["app-a-pdf-Q1"]
        with self.assertRaises(ValueError):
            analysis.rows(k, QS, [g], H)

    def test_bad_grade_is_an_error(self):
        k = key()
        g = {c: grade(0.7) for c in k}
        with self.assertRaises(ValueError):
            analysis.rows(k, QS, [g], H)


class GapsTest(unittest.TestCase):
    def test_gap_by_condition_and_guess(self):
        k = key()
        ref = {c: grade(0.5) for c in k}
        judge = {c: grade(1 if k[c]["condition"] == "claimset" else 0.5) for c in k}
        guesses = {"app-a-claimset-Q1": "claimset", "app-a-pdf-Q1": "claimset", "app-b-pdf-Q1": "cannot_tell"}
        res = analysis.gaps(k, QS, judge, ref, guesses)
        val = {(r["variable"], tuple(sorted(r["conditions"].items()))): r["value"] for r in res}
        self.assertEqual(val[("mean gap in score, judge minus reference",
                              (("answers", "4"), ("condition", "claimset")))], 0.5)
        self.assertEqual(val[("mean gap in score, judge minus reference",
                              (("answers", "4"), ("condition", "pdf")))], 0)
        self.assertEqual(val[("difference in mean gap in score, claimset minus pdf", (("questions", "2"),))], 0.5)
        self.assertEqual(val[("mean gap in score among guessed answers", (("answers", "1"), ("guess was", "right")))],
                         0.5)
        self.assertEqual(val[("mean gap in score among guessed answers", (("answers", "1"), ("guess was", "wrong")))],
                         0)
        self.assertEqual(val[("mean gap in score among guessed answers",
                              (("answers", "1"), ("guess", "cannot_tell")))], 0)
        self.assertEqual(val[("mean gap in invented, judge minus reference",
                              (("answers", "2"), ("condition", "pdf")))], 0)


class ExploreRowsTest(unittest.TestCase):
    def test_one_row_per_judge_and_answerable_answer(self):
        k = key()
        for v in k.values():
            v["configuration"] = v["configuration"].replace("app-a", "kimi-fast").replace("app-b", "kimi-reasoning")
        qs = {"p": {"Q1": {"type": "lookup", "claims": ["C1", "C2"]}, "Q2": {"type": "absent"},
                    "Q3": {"type": "scope"}}}
        g = {c: grade(0.5) for c in k}
        rows = analysis.explore_rows(k, qs, [g, g], "H10")
        self.assertEqual(len(rows), 16)  # 2 configurations x 2 conditions x 2 answerable questions x 2 judges
        r = [r for r in rows if r["answer"] == "app-b-claimset-Q1" and r["judge"] == 2][0]
        self.assertEqual((r["provider"], r["tier"], r["qtype"], r["claims"], r["a"], r["x"], r["score"]),
                         ("kimi", "reasoning", "lookup", 2, 0, 1, 0.5))
        self.assertEqual({r["qtype"] for r in rows}, {"lookup", "scope"})


class FollowupsTest(unittest.TestCase):
    def test_f1_gap_and_f3_counts(self):
        chat_key = {"P1": {"configuration": "a", "condition": "pdf", "pair": 1},
                    "C1": {"configuration": "a", "condition": "claimset", "pair": 1},
                    "P2": {"configuration": "a", "condition": "pdf", "pair": 2},
                    "C2": {"configuration": "a", "condition": "claimset", "pair": 2}}
        akey, g = {}, {}
        for chat in chat_key:
            for q, sc in (("Q1", 0.5), ("Q2", 1), ("Q3", 1)):
                akey[chat + q] = {"chat": chat, "question": q}
                g[chat + q] = grade(sc)
        f1 = {"chats": {c: {"primary": ["Q1"], "kind": "specific"} for c in chat_key}}
        f3 = {"chats": {"P1": {"code": "can't tell"}, "C1": {"code": "yes"}, "P2": {"code": "possibly"},
                        "C2": {"code": "yes"}}}
        res = analysis.followups(chat_key, akey, [g, g], f1, f3)
        val = {(r["variable"], tuple(sorted(r["conditions"].items()))): r["value"] for r in res}
        self.assertEqual(val[("F3 replies", (("chats", "2"), ("code", "yes"), ("condition", "claimset")))], 2)
        self.assertEqual(val[("F3 pairs, only the claimset chat says yes or possibly", ())], 1)
        self.assertEqual(val[("p of the sign test, F3", ())], 1.0)
        self.assertEqual(val[("F1 named answers' mean score minus the chat's other answers",
                              (("chats", "2"), ("condition", "pdf")))], -0.5)
        self.assertEqual(val[("F1 named minus other answers, claimset minus pdf", ())], 0)

    def test_sign_test(self):
        self.assertAlmostEqual(analysis.sign_test(8, 0), 2 / 256)
        self.assertEqual(analysis.sign_test(0, 0), 1.0)


class ExtrasTest(unittest.TestCase):
    def test_means_and_paired_t_over_questions(self):
        key = {}
        for i, (q, cond, cf) in enumerate([(q, c, f) for q in ("Q1", "Q2", "Q3") for c in ("pdf", "claimset")
                                           for f in ("a-fast", "b-fast")]):
            key[f"A{i}"] = {"chat": "X", "configuration": cf, "condition": cond, "paper": "p", "question": q,
                            "turn": 1}
        qs = {"p": {"Q1": {"type": "lookup"}, "Q2": {"type": "lookup"}, "Q3": {"type": "absent"}}}
        bump = {"Q1": 0.5, "Q2": 0.0, "Q3": 0.0}
        grades = [{c: {"score": 0.5 + (bump[k["question"]] if k["condition"] == "claimset" else 0)}
                   for c, k in key.items()}]
        answers = [{"answer": c, "text": "one two three" if k["condition"] == "claimset" else "one"}
                   for c, k in key.items()]
        cross_key = {"C1": {"configuration": "a-fast", "condition": "pdf", "paper": "cross", "question": "I1"},
                     "C2": {"configuration": "a-fast", "condition": "claimset", "paper": "cross", "question": "I1"},
                     "C3": {"configuration": "a-fast", "condition": "pdf", "paper": "cross", "question": "I4"},
                     "C4": {"configuration": "a-fast", "condition": "claimset", "paper": "cross", "question": "I4"}}
        cross_qs = {"questions": [{"id": "I1", "in_claimset": True}, {"id": "I4", "in_claimset": False}]}
        cross_grades = [{"C1": {"score": 0}, "C2": {"score": 1}, "C3": {"score": 1}, "C4": {"score": 0.5}},
                        {"C1": {"score": 0}, "C2": {"score": 1}, "C3": {"score": 1}, "C4": {"score": 1}}]
        out = analysis.extras(key, qs, grades, answers, cross_key, cross_qs, cross_grades)

        def get(var, **cond):
            return [r for r in out if r["variable"] == var
                    and all(r["conditions"].get(k) == v for k, v in cond.items())]

        lookup = get("score, claimset minus pdf, averaged over questions", **{"question type": "lookup"})[0]
        self.assertAlmostEqual(lookup["value"], 0.25)
        self.assertEqual(lookup["conditions"]["questions"], "2")
        self.assertAlmostEqual(get("mean score", **{"question type": "lookup", "condition": "claimset"})[0]["value"],
                               0.75)
        self.assertEqual(get("t of score, claimset minus pdf", **{"question type": "absent"})[0]["value"], 0.0)
        length = get("answer length, claimset minus pdf, averaged over questions", configurations="all")[0]
        self.assertEqual((length["value"], length["unit"]), (2, "words"))
        self.assertEqual(len(get("mean answer length", condition="pdf")), 3)  # all, and two configurations
        held = get("cross score, claimset minus pdf, averaged over questions",
                   **{"cross questions": "answer in the claimsets"})[0]
        self.assertEqual(held["value"], 1)
        absent = get("mean cross score", **{"cross questions": "answer not in the claimsets", "condition": "claimset"})
        self.assertEqual(absent[0]["value"], 0.75)


class FakeTest(unittest.TestCase):
    def test_fake_grades_cover_every_answer_and_repeat(self):
        k = key()
        with tempfile.TemporaryDirectory() as d:
            kp = os.path.join(d, "key.json")
            qd = os.path.join(d, "q")
            os.makedirs(qd)
            analysis.dump(kp, k)
            analysis.dump(os.path.join(qd, "doi-p.json"),
                          {"questions": [{"id": q, "type": v["type"]} for q, v in QS["p"].items()]})
            k2 = {c: dict(v, paper="doi-p") for c, v in k.items()}
            analysis.dump(kp, k2)
            for run in ("a", "b"):
                analysis.main(["fake", "--key", kp, "--questions", qd, "--seed", "7", "--out", os.path.join(d, run)])
            g = load(os.path.join(d, "a", "grades-fake-1.json"))
            self.assertEqual(set(g), set(k2))
            self.assertEqual(g, load(os.path.join(d, "b", "grades-fake-1.json")))
            data, _ = analysis.rows(k2, {"doi-p": QS["p"]}, [g, load(os.path.join(d, "a", "grades-fake-2.json"))], H)
            self.assertEqual(len(data), 16)  # the scope question is answerable too (H10)


if __name__ == "__main__":
    unittest.main()
