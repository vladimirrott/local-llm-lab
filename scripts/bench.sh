#!/usr/bin/env bash
# Raw speed with llama bench: prompt processing (pp) and token generation (tg), tokens per second.
#   scripts/bench.sh [model-id ...]      default: every model in env.sh
# Per model, three runs, each saved as JSON in results/bench/:
#   <id>.fit.json      automatic fit to the 6 GB GPU, thread sweep 4/6/8, pp512 and tg128
#   <id>.cpumoe.json   all expert weights on the CPU (-ncmoe 99), attention and dense layers on the GPU
#   <id>.depth.json    the best thread count from the first run, with 0 and 4096 tokens already in context
# Run it with the machine plugged in and idle; close the downloads first.
set -u
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
OUT="$LAB/results/bench"; mkdir -p "$OUT"
[ "$#" -gt 0 ] && MODELS=("$@")

for m in "${MODELS[@]}"; do
  f="${MODEL_FILE[$m]:-}"; [ -f "$f" ] || { echo "skip $m: no file"; continue; }
  echo "== $m: fit, threads 4,6,8"
  "$LLAMA" bench -m "$f" -fitt 512 -p 512 -n 128 -t 4,6,8 -r 3 -o json > "$OUT/$m.fit.json" 2> "$OUT/$m.fit.err" \
    || { echo "FAILED $m fit (see $OUT/$m.fit.err)"; continue; }
  echo "== $m: all experts on CPU"
  "$LLAMA" bench -m "$f" -ngl 99 -ncmoe 99 -p 512 -n 128 -t 6 -r 3 -o json > "$OUT/$m.cpumoe.json" 2> "$OUT/$m.cpumoe.err" \
    || echo "FAILED $m cpumoe (see $OUT/$m.cpumoe.err)"
  best="$(python3 -I - "$OUT/$m.fit.json" <<'PY'
import json, sys
rows = json.load(open(sys.argv[1]))
tg = [r for r in rows if r.get("n_gen", 0) > 0]
print(max(tg, key=lambda r: r["avg_ts"])["n_threads"] if tg else 6)
PY
)" || best=6
  echo "== $m: context depth 0 and 4096, threads $best"
  "$LLAMA" bench -m "$f" -fitt 512 -p 512 -n 64 -d 0,4096 -t "$best" -r 2 -o json > "$OUT/$m.depth.json" 2> "$OUT/$m.depth.err" \
    || echo "FAILED $m depth (see $OUT/$m.depth.err)"
  # the JSON records the GGUF path; keep the home directory out of committed results
  for j in "$OUT/$m".*.json; do [ -f "$j" ] && sed -i "s#$HOME#~#g" "$j"; done
done
