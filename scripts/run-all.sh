#!/usr/bin/env bash
# The whole experiment, in order. Run it on a plugged-in, idle machine.
#   scripts/run-all.sh [model-id ...]      default: every model in env.sh that has a GGUF file
# 1. stop the router so the GPU is free, 2. llama bench per model, 3. start the router,
# 4. every task on every model through pi, 5. stop the router, 6. write results/SUMMARY.md.
set -u
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
[ "$#" -gt 0 ] && MODELS=("$@")
have=(); for m in "${MODELS[@]}"; do [ -f "${MODEL_FILE[$m]:-}" ] && have+=("$m") || echo "skip $m: no GGUF"; done
[ "${#have[@]}" -gt 0 ] || { echo "no model files found" >&2; exit 1; }

"$LAB/scripts/serve.sh" stop
"$LAB/scripts/bench.sh" "${have[@]}"

"$LAB/scripts/serve.sh" start || exit 1
trap '"$LAB/scripts/serve.sh" stop' EXIT
failed=0
for m in "${have[@]}"; do
  for t in fix-bug review json-extract explain; do
    "$LAB/scripts/run-pi-task.sh" "$m" "$t" || { echo "!! $m/$t stored nothing" >&2; failed=$((failed + 1)); }
  done
done

python3 -I "$LAB/scripts/summarize.py" > "$LAB/results/SUMMARY.md"
echo "summary: $LAB/results/SUMMARY.md ($failed task(s) stored nothing)"
[ "$failed" -eq 0 ]
