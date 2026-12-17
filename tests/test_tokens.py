import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "claimset-code", "claimset-vs-pdf"))
import tokens  # noqa: E402


def fake(content, model):
    """A usage like the API's: 20 tokens for the message, 1,000 a PDF, one a character of text."""
    if isinstance(content, str):
        return {"prompt_tokens": 20}
    if content[1]["type"] == "document_url":
        assert content[1]["document_url"].startswith("data:application/pdf;base64,")
        return {"prompt_tokens": 1020, "prompt_document_pages": 7}
    return {"prompt_tokens": 20 + len(content[1]["text"])}


class Tokens(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.att = os.path.join(self.dir.name, "attachments")
        self.out = os.path.join(self.dir.name, "out")
        os.makedirs(self.att)
        os.makedirs(self.out)
        for name, text in (("a", "x" * 500), ("b", "y" * 250)):
            with open(os.path.join(self.att, name + ".pdf"), "wb") as f:
                f.write(b"%PDF-1.4 " + name.encode())
            with open(os.path.join(self.att, name + ".claimset.txt"), "w", encoding="utf-8") as f:
                f.write(text)
        with open(os.path.join(self.att, "alone.pdf"), "wb") as f:     # no claimset: left out
            f.write(b"%PDF-1.4")

    def run_main(self):
        os.environ.pop("CLAIMSET_RESULTS", None)
        tokens.main(["--attachments", self.att, "--out", self.out, "--model", "m"], ask=fake)
        with open(os.path.join(self.out, "results.json"), encoding="utf-8") as f:
            return json.load(f)

    def value(self, res, variable, **conditions):
        found = [r["value"] for r in res if r["variable"] == variable
                 and all(r["conditions"].get(k) == v for k, v in conditions.items())]
        self.assertEqual(len(found), 1, (variable, conditions))
        return found[0]

    def test_tokens_are_those_of_the_file(self):
        res = self.run_main()
        v = "input tokens of the attached file"
        self.assertEqual(self.value(res, v, paper="a", condition="pdf"), 1000)
        self.assertEqual(self.value(res, v, paper="a", condition="claimset"), 500)
        self.assertEqual(self.value(res, v, paper="b", condition="claimset"), 250)
        self.assertEqual(self.value(res, "pages of the PDF", paper="a"), 7)

    def test_ratios_and_totals(self):
        res = self.run_main()
        self.assertEqual(self.value(res, "input tokens of the claimset over those of the PDF", paper="b"), 0.25)
        v = "input tokens of the attached files, all papers"
        self.assertEqual(self.value(res, v, condition="pdf"), 2000)
        self.assertEqual(self.value(res, v, condition="claimset"), 750)
        self.assertEqual(self.value(res, "input tokens of the claimsets over those of the PDFs, all papers"), 0.375)

    def test_a_pdf_without_a_claimset_is_left_out(self):
        self.assertFalse(any(r["conditions"].get("paper") == "alone" for r in self.run_main()))

    def test_usage_is_kept(self):
        self.run_main()
        with open(os.path.join(self.out, "tokens.json"), encoding="utf-8") as f:
            kept = json.load(f)
        self.assertEqual(kept["base"], {"prompt_tokens": 20})
        self.assertEqual(sorted(kept["files"]), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
