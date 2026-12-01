import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PARSER = Path(__file__).resolve().parent.parent / "scripts" / "parse_server_log.py"

REQ_A = (
    "[123] slot print_timing: id  0 | task 0 |\n"
    "[123] prompt eval time =    1000.00 ms /   500 tokens (    2.00 ms per token,   500.00 tokens per second)\n"
    "[123]        eval time =    2000.00 ms /    40 tokens (   50.00 ms per token,    20.00 tokens per second)\n"
    "[123]       total time =    3000.00 ms /   540 tokens\n"
)
REQ_B = (
    "[123] prompt eval time =    1000.00 ms /   100 tokens (   10.00 ms per token,   100.00 tokens per second)\n"
    "[123]        eval time =    1000.00 ms /    60 tokens (   16.67 ms per token,    60.00 tokens per second)\n"
)


def run(text, offset=None):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "server.log"
        p.write_text(text)
        cmd = [sys.executable, str(PARSER), str(p)] + ([str(offset)] if offset is not None else [])
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return r.returncode, (json.loads(r.stdout) if r.stdout.strip() else None)


class Parser(unittest.TestCase):
    def test_weighted_rates(self):
        rc, out = run(REQ_A + REQ_B)
        self.assertEqual(rc, 0)
        self.assertEqual(out["requests"], 2)
        self.assertEqual(out["prompt_tokens"], 600)
        self.assertEqual(out["gen_tokens"], 100)
        # weighted: 600 tok / 2.0 s = 300, not mean(500, 100)
        self.assertEqual(out["pp_tps"], 300.0)
        # weighted: 100 tok / 3.0 s = 33.33, not mean(20, 60)
        self.assertEqual(out["tg_tps"], 33.33)

    def test_offset_skips_earlier_requests(self):
        rc, out = run(REQ_A + REQ_B, offset=len(REQ_A.encode()))
        self.assertEqual(rc, 0)
        self.assertEqual(out["requests"], 1)
        self.assertEqual(out["tg_tps"], 60.0)

    def test_no_requests_is_failure(self):
        rc, out = run("[1] srv  log_server_r: request done\n")
        self.assertEqual(rc, 1)
        self.assertEqual(out["requests"], 0)
        self.assertIsNone(out["tg_tps"])


if __name__ == "__main__":
    unittest.main()
