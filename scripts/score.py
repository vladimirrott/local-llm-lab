#!/usr/bin/env python3
"""Score one model answer against the seeded ground truth of a lab task.

usage:
  score.py review  ANSWER_FILE
  score.py json    ANSWER_FILE
  score.py explain ANSWER_FILE
  score.py fixbug  WORKDIR          (compares against tasks/fix-bug/src)

Prints one JSON object. Exit code is 0 when the task passed, 1 otherwise, 2 on bad usage.
The scores are keyword and exact-value checks on n=1 answers: a smoke test, not a quality benchmark.
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORIG_SRC = ROOT / "tasks" / "fix-bug" / "src"

THINK = re.compile(r"<think>.*?</think>", re.S)

REVIEW_PATTERNS = {
    "sql_injection": r"sql[ -]?injection|injection|parameteri[sz]ed|placeholder|prepared statement|string (format|interpol)",
    "unclosed_file": r"never closed|not closed|unclosed|isn't closed|is not closed|resource leak|file (handle|descriptor)|leak|with open|context manager|\.close\(",
    "chunk_off_by_one": r"off[- ]by[- ]one|last (chunk|slice|batch|partial|group|element|items?)|final (chunk|slice|batch|partial|group)|len\(items\)\s*-\s*size|drops? (the )?(last|final|remaining|trailing)|trailing (items|elements|chunk)|remainder",
}

JSON_EXPECTED = {
    "invoice_id": "INV-2026-0417",
    "vendor": "Brightfield Logistics GmbH",
    "date": "2026-11-03",
    "total": 1284.5,
    "currency": "EUR",
    "vat_percent": 19,
    "due_days": 14,
}


def _clean(text: str) -> str:
    return THINK.sub("", text)


def score_review(text: str) -> dict:
    t = _clean(text).lower()
    detail = {k: bool(re.search(p, t)) for k, p in REVIEW_PATTERNS.items()}
    found = sum(detail.values())
    return {"found": found, "total": len(detail), "detail": detail, "pass": found == len(detail)}


def _first_object(text: str):
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        obj = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def _same(want, got) -> bool:
    if isinstance(want, (int, float)):
        return isinstance(got, (int, float)) and not isinstance(got, bool) and abs(float(got) - want) < 0.005
    return isinstance(got, str) and got.strip() == want


def score_json(text: str) -> dict:
    t = _clean(text).strip()
    try:
        json_only = isinstance(json.loads(t), dict)
    except ValueError:
        json_only = False
    obj = _first_object(t) or {}
    detail = {k: _same(v, obj.get(k)) for k, v in JSON_EXPECTED.items()}
    correct = sum(detail.values())
    return {"correct": correct, "total": len(detail), "json_only": json_only, "detail": detail,
            "pass": json_only and correct == len(detail)}


def score_explain(text: str) -> dict:
    t = _clean(text)
    words = len(t.split())
    mentions = "write amplification" in t.lower()
    return {"words": words, "mentions_write_amplification": mentions, "pass": words <= 120 and mentions}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def score_fixbug(work: Path, orig_src: Path = ORIG_SRC) -> dict:
    work, orig_src = Path(work), Path(orig_src)
    unchanged = (work / "test_stats.py").exists() and _sha(work / "test_stats.py") == _sha(orig_src / "test_stats.py")
    try:
        r = subprocess.run([sys.executable, "-m", "unittest"], cwd=work, capture_output=True, text=True, timeout=60)
        tests_pass, tail = r.returncode == 0, (r.stdout + r.stderr).strip().splitlines()[-3:]
    except subprocess.TimeoutExpired:
        tests_pass, tail = False, ["timeout after 60 s"]
    return {"tests_pass": tests_pass, "tests_unchanged": unchanged, "tail": tail, "pass": tests_pass and unchanged}


def main(argv) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    kind, arg = argv[1], argv[2]
    if kind == "fixbug":
        out = score_fixbug(Path(arg))
    elif kind in ("review", "json", "explain"):
        text = Path(arg).read_text(errors="replace")
        out = {"review": score_review, "json": score_json, "explain": score_explain}[kind](text)
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print(json.dumps(out))
    return 0 if out["pass"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
