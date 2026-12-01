import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import score  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "tasks" / "fix-bug" / "src"

FIXED_STATS = '''import math


def moving_average(values, window):
    return [sum(values[i:i + window]) / window for i in range(len(values) - window + 1)]


def percentile(values, p):
    ordered = sorted(values)
    return ordered[math.ceil(len(ordered) * p / 100) - 1]
'''


class Review(unittest.TestCase):
    def test_all_three(self):
        text = (
            "- SQL injection: use a parameterized query.\n"
            "- File handle never closed: use `with open`.\n"
            "- chunk() drops the last chunk: range stop should be len(items)."
        )
        r = score.score_review(text)
        self.assertEqual(r["found"], 3)
        self.assertEqual(r["total"], 3)

    def test_only_sql(self):
        r = score.score_review("This is open to SQL injection through string formatting.")
        self.assertEqual(r["found"], 1)
        self.assertTrue(r["detail"]["sql_injection"])
        self.assertFalse(r["detail"]["unclosed_file"])
        self.assertFalse(r["detail"]["chunk_off_by_one"])

    def test_empty(self):
        self.assertEqual(score.score_review("")["found"], 0)


class JsonExtract(unittest.TestCase):
    GOOD = (
        '{"invoice_id": "INV-2026-0417", "vendor": "Brightfield Logistics GmbH", "date": "2026-11-03", '
        '"total": 1284.5, "currency": "EUR", "vat_percent": 19, "due_days": 14}'
    )

    def test_perfect(self):
        r = score.score_json(self.GOOD)
        self.assertEqual(r["correct"], 7)
        self.assertTrue(r["json_only"])
        self.assertTrue(r["pass"])

    def test_fenced_has_fields_but_not_json_only(self):
        r = score.score_json("```json\n" + self.GOOD + "\n```")
        self.assertEqual(r["correct"], 7)
        self.assertFalse(r["json_only"])
        self.assertFalse(r["pass"])

    def test_wrong_total(self):
        r = score.score_json(self.GOOD.replace("1284.5", "1284.50001").replace("1284.50001", "1248.5"))
        self.assertEqual(r["correct"], 6)

    def test_garbage(self):
        r = score.score_json("I cannot do that")
        self.assertEqual(r["correct"], 0)
        self.assertFalse(r["json_only"])


class Explain(unittest.TestCase):
    def test_pass(self):
        r = score.score_explain("Pick a B-tree for reads. Write amplification hurts LSM less. " + "word " * 20)
        self.assertTrue(r["pass"])

    def test_too_long(self):
        r = score.score_explain("write amplification " + "word " * 130)
        self.assertFalse(r["pass"])

    def test_missing_phrase(self):
        self.assertFalse(score.score_explain("short answer about indexes")["pass"])


class FixBug(unittest.TestCase):
    def work(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        shutil.copytree(SRC, d / "w")
        return d / "w"

    def test_untouched_fails(self):
        r = score.score_fixbug(self.work(), SRC)
        self.assertFalse(r["pass"])
        self.assertTrue(r["tests_unchanged"])

    def test_fixed_passes(self):
        w = self.work()
        (w / "stats.py").write_text(FIXED_STATS)
        r = score.score_fixbug(w, SRC)
        self.assertTrue(r["pass"], r)

    def test_edited_tests_fail_even_if_green(self):
        w = self.work()
        (w / "stats.py").write_text(FIXED_STATS)
        (w / "test_stats.py").write_text((w / "test_stats.py").read_text() + "\n# tweaked\n")
        r = score.score_fixbug(w, SRC)
        self.assertFalse(r["tests_unchanged"])
        self.assertFalse(r["pass"])


if __name__ == "__main__":
    unittest.main()
