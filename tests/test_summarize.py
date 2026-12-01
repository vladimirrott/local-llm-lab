import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import summarize  # noqa: E402

FIX = HERE / "fixtures"


class Render(unittest.TestCase):
    def results(self, bench=("mellum.fit.json", "mellum.depth.json"), pi=True):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        (d / "bench").mkdir()
        for name in bench:
            shutil.copy(FIX / "bench-sample.json", d / "bench" / name)
        if pi:
            (d / "pi" / "mellum").mkdir(parents=True)
            shutil.copy(FIX / "pi-json-extract.json", d / "pi" / "mellum" / "json-extract.json")
            shutil.copy(FIX / "pi-fix-bug.json", d / "pi" / "mellum" / "fix-bug.json")
        return d

    def test_bench_table_has_pp_and_tg(self):
        out = summarize.render(self.results())
        self.assertIn("mellum", out)
        self.assertIn("35.7", out)   # pp16 row of the fixture
        self.assertIn("10.3", out)   # tg8 row of the fixture

    def test_depth_columns_come_from_data(self):
        out = summarize.render(self.results())
        self.assertIn("d=0", out)
        self.assertIn("d=32", out)
        depth = out[out.index("Speed against context depth"):out.index("Tasks through pi")]
        self.assertIn("| pp d=0 | tg d=0 | pp d=32 | tg d=32 |", depth)
        self.assertIn("| mellum | 35.7 ± 0.0 | 10.3 ± 0.0 | 29.8 ± 0.0 | 9.4 ± 0.0 |", depth)

    def test_pi_rows(self):
        out = summarize.render(self.results())
        self.assertIn("json-extract", out)
        self.assertIn("fix-bug", out)
        self.assertIn("24.8", out)   # tg of the real json-extract run
        self.assertIn("PASS", out)

    def test_missing_kinds_show_na_not_crash(self):
        out = summarize.render(self.results(bench=("gptoss.fit.json",), pi=False))
        self.assertIn("gptoss", out)
        self.assertIn("n/a", out)

    def test_empty_dir_reports_nothing(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        self.assertIn("no results", summarize.render(d))

    def test_aggregate_tg_is_weighted(self):
        a, b = (json.loads((FIX / n).read_text()) for n in ("pi-json-extract.json", "pi-fix-bug.json"))
        tok = a["speed"]["gen_tokens"] + b["speed"]["gen_tokens"]
        secs = (a["speed"]["gen_ms"] + b["speed"]["gen_ms"]) / 1000
        weighted, mean = f"{tok / secs:.1f}", f"{(a['speed']['tg_tps'] + b['speed']['tg_tps']) / 2:.1f}"
        self.assertNotEqual(weighted, mean, "fixtures cannot tell a weighted aggregate from a mean")
        out = summarize.render(self.results())
        overall = out[out.index("Overall through pi"):]
        self.assertIn(f"| mellum | 2 | {weighted} |", overall)
        self.assertIn("| 2/2 |", overall)

    def test_best_thread_count_wins_and_pp_matches_it(self):
        rows = json.loads((FIX / "bench-sample.json").read_text())
        pp0 = next(r for r in rows if r["n_prompt"] > 0 and r["n_depth"] == 0)
        tg0 = next(r for r in rows if r["n_gen"] > 0 and r["n_depth"] == 0)
        fit = []
        for threads, pp, tg in ((4, 10.0, 5.0), (8, 20.0, 9.0), (6, 15.0, 7.0)):
            fit.append({**pp0, "n_threads": threads, "avg_ts": pp, "stddev_ts": 0.0})
            fit.append({**tg0, "n_threads": threads, "avg_ts": tg, "stddev_ts": 0.0})
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        (d / "bench").mkdir()
        (d / "bench" / "mellum.fit.json").write_text(json.dumps(fit))
        out = summarize.render(d)
        self.assertIn("| 8 | 20.0 ± 0.0 | 9.0 ± 0.0 | 4: 5.0 · 6: 7.0 · 8: 9.0 |", out)

    def test_failed_task_is_reported_as_fail(self):
        d = self.results()
        path = d / "pi" / "mellum" / "fix-bug.json"
        r = json.loads(path.read_text())
        r["score"]["pass"] = False
        r["score"]["tests_pass"] = False
        path.write_text(json.dumps(r))
        out = summarize.render(d)
        self.assertIn("| FAIL | tests fail", out)
        self.assertIn("| 1/2 |", out)


if __name__ == "__main__":
    unittest.main()
