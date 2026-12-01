#!/usr/bin/env python3
"""Sum the per-request timings that llama.cpp prints into its log.

usage: parse_server_log.py LOGFILE [BYTE_OFFSET]

Reads LOGFILE from BYTE_OFFSET (default 0) and prints one JSON object:
  requests, prompt_tokens, prompt_ms, gen_tokens, gen_ms, pp_tps, tg_tps
Tokens per second are weighted (total tokens / total time), so a long request counts more than a short one.
Only tokens the server really evaluated are counted: tokens served from the prompt cache never appear in the log.
"""
import json
import re
import sys

PP = re.compile(r"prompt eval time =\s*([\d.]+) ms /\s*(\d+) tokens")
EV = re.compile(r"\seval time =\s*([\d.]+) ms /\s*(\d+) tokens")


def main() -> int:
    path = sys.argv[1]
    offset = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    with open(path, "rb") as fh:
        fh.seek(offset)
        text = fh.read().decode("utf-8", "replace")
    n = pp_ms = gen_ms = 0.0
    pp_tok = gen_tok = 0
    for line in text.splitlines():
        m = PP.search(line)
        if m:
            n += 1
            pp_ms += float(m.group(1))
            pp_tok += int(m.group(2))
            continue
        m = EV.search(line)
        if m and "prompt eval" not in line:
            gen_ms += float(m.group(1))
            gen_tok += int(m.group(2))
    out = {
        "requests": int(n),
        "prompt_tokens": pp_tok,
        "prompt_ms": round(pp_ms, 1),
        "gen_tokens": gen_tok,
        "gen_ms": round(gen_ms, 1),
        "pp_tps": round(pp_tok / (pp_ms / 1000), 2) if pp_ms else None,
        "tg_tps": round(gen_tok / (gen_ms / 1000), 2) if gen_ms else None,
    }
    print(json.dumps(out))
    return 0 if n else 1


if __name__ == "__main__":
    sys.exit(main())
