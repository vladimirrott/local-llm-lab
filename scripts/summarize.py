#!/usr/bin/env python3
"""Turn results/bench/*.json and results/pi/*/*.json into markdown tables.

usage: summarize.py [RESULTS_DIR]     default: results/ next to scripts/
Prints markdown on stdout. Exit code 1 when the directory holds no results.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL_ORDER = ["mellum", "gptoss", "qwen36"]
TASK_ORDER = ["fix-bug", "review", "json-extract", "explain"]
NA = "n/a"


def _table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def _load(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def _is_pp(r):
    return r.get("n_gen", 0) == 0 and r.get("n_prompt", 0) > 0


def _is_tg(r):
    return r.get("n_prompt", 0) == 0 and r.get("n_gen", 0) > 0


def _cell(r):
    return NA if r is None else f"{r['avg_ts']:.1f} ± {r.get('stddev_ts', 0.0):.1f}"


def _order(models):
    return sorted(models, key=lambda m: (MODEL_ORDER.index(m) if m in MODEL_ORDER else len(MODEL_ORDER), m))


def _bench(results):
    """{model: {kind: rows}} from results/bench/<model>.<kind>.json."""
    out = {}
    for p in sorted((Path(results) / "bench").glob("*.json")):
        model, _, kind = p.stem.partition(".")
        rows = _load(p)
        if isinstance(rows, list) and kind:
            out.setdefault(model, {})[kind] = rows
    return out


def _speed_section(bench):
    rows = []
    for m in _order(bench):
        fit = bench[m].get("fit")
        if fit:
            tg = [r for r in fit if _is_tg(r) and r.get("n_depth", 0) == 0]
            best = max(tg, key=lambda r: r["avg_ts"]) if tg else None
            pp = [r for r in fit if _is_pp(r) and r.get("n_depth", 0) == 0 and best and r["n_threads"] == best["n_threads"]]
            sweep = " · ".join(f"{r['n_threads']}: {r['avg_ts']:.1f}" for r in sorted(tg, key=lambda r: r["n_threads"]))
            rows.append([m, "auto fit to VRAM", best["n_threads"] if best else NA, _cell(pp[0] if pp else None),
                         _cell(best), sweep or NA])
        else:
            rows.append([m, "auto fit to VRAM", NA, NA, NA, NA])
        cpu = bench[m].get("cpumoe")
        if cpu:
            pp = next((r for r in cpu if _is_pp(r)), None)
            tg = next((r for r in cpu if _is_tg(r)), None)
            rows.append([m, "all experts on CPU", (tg or pp or {}).get("n_threads", NA), _cell(pp), _cell(tg), NA])
        else:
            rows.append([m, "all experts on CPU", NA, NA, NA, NA])
    return "## Raw speed (llama bench, tokens per second, mean ± sd)\n\n" + _table(
        ["Model", "Placement", "Threads", "pp (prompt)", "tg (generation)", "tg by thread count"], rows)


def _depth_section(bench):
    depths = sorted({r.get("n_depth", 0) for m in bench.values() for r in m.get("depth", [])})
    if not depths:
        return "## Speed against context depth\n\n" + NA
    headers = ["Model"] + [f"{k} d={d}" for d in depths for k in ("pp", "tg")]
    rows = []
    for m in _order(bench):
        d = bench[m].get("depth")
        row = [m]
        for depth in depths:
            for test in (_is_pp, _is_tg):
                hit = next((r for r in (d or []) if test(r) and r.get("n_depth", 0) == depth), None)
                row.append(_cell(hit))
        rows.append(row)
    return "## Speed against context depth (tokens already in context)\n\n" + _table(headers, rows)


def _detail(s):
    if "tests_pass" in s:
        return f"tests {'pass' if s['tests_pass'] else 'fail'}, test file {'untouched' if s['tests_unchanged'] else 'EDITED'}"
    if "found" in s:
        return f"{s['found']}/{s['total']} seeded defects"
    if "correct" in s:
        return f"{s['correct']}/{s['total']} fields, json_only={s['json_only']}"
    if "words" in s:
        return f"{s['words']} words, mentions write amplification={s['mentions_write_amplification']}"
    return ""


def _pi(results):
    """{model: {task: result}} from results/pi/<model>/<task>.json."""
    out = {}
    for p in sorted((Path(results) / "pi").glob("*/*.json")):
        r = _load(p)
        if isinstance(r, dict) and "speed" in r:
            out.setdefault(p.parent.name, {})[p.stem] = r
    return out


def _pi_sections(pi):
    rows = []
    for m in _order(pi):
        for t in sorted(pi[m], key=lambda t: TASK_ORDER.index(t) if t in TASK_ORDER else len(TASK_ORDER)):
            r = pi[m][t]
            s = r["speed"]
            verdict = ("PASS" if r["score"]["pass"] else "FAIL") + (" (timeout)" if r.get("timed_out") else "")
            rows.append([m, t, f"{r['wall_s']:.0f}", s["requests"], f"{s['pp_tps']:.1f}", f"{s['tg_tps']:.1f}",
                         verdict, _detail(r["score"])])
    tasks = "## Tasks through pi\n\n" + _table(
        ["Model", "Task", "Wall s", "Requests", "pp t/s", "tg t/s", "Result", "Detail"], rows)
    agg = []
    for m in _order(pi):
        rs = list(pi[m].values())
        gen_t, gen_ms = sum(r["speed"]["gen_tokens"] for r in rs), sum(r["speed"]["gen_ms"] for r in rs)
        pp_t, pp_ms = sum(r["speed"]["prompt_tokens"] for r in rs), sum(r["speed"]["prompt_ms"] for r in rs)
        passed = sum(1 for r in rs if r["score"]["pass"])
        agg.append([m, len(rs), f"{gen_t / (gen_ms / 1000):.1f}" if gen_ms else NA,
                    f"{pp_t / (pp_ms / 1000):.1f}" if pp_ms else NA, f"{passed}/{len(rs)}"])
    overall = "## Overall through pi (tokens ÷ time, summed over all tasks)\n\n" + _table(
        ["Model", "Tasks", "tg t/s", "pp t/s", "Passed"], agg)
    return tasks + "\n\n" + overall


def render(results) -> str:
    bench, pi = _bench(results), _pi(results)
    if not bench and not pi:
        return f"no results in {results}\n"
    parts = []
    if bench:
        parts += [_speed_section(bench), _depth_section(bench)]
    if pi:
        parts.append(_pi_sections(pi))
    return "\n\n".join(parts) + "\n"


def main(argv) -> int:
    results = Path(argv[1]) if len(argv) > 1 else ROOT / "results"
    out = render(results)
    sys.stdout.write(out)
    return 1 if out.startswith("no results") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
