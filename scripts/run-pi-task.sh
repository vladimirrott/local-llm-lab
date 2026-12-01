#!/usr/bin/env bash
# Run one task on one model through pi, then record speed and a pass/fail score.
#   scripts/run-pi-task.sh MODEL TASK        MODEL: mellum | gptoss | qwen36
#                                            TASK:  fix-bug | review | json-extract | explain
# Needs the router up (scripts/serve.sh start). Environment: TASK_TIMEOUT seconds (default 900).
# Writes results/pi/MODEL/TASK.txt (answer), TASK.json (speed + score), and for fix-bug also TASK.patch.
# Exit 0 = result stored, 2 = bad usage, 3 = nothing stored because the run never reached the model.
set -u
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"

model="${1:-}"; task="${2:-}"
if [ -z "$model" ] || [ -z "$task" ]; then echo "usage: $0 MODEL TASK" >&2; exit 2; fi
[ -n "${MODEL_FILE[$model]+x}" ] || { echo "unknown model '$model' (have: ${MODELS[*]})" >&2; exit 2; }
case "$task" in fix-bug | review | json-extract | explain) ;; *) echo "unknown task '$task'" >&2; exit 2 ;; esac
[ -f "${MODEL_FILE[$model]}" ] || { echo "no GGUF for $model at ${MODEL_FILE[$model]}" >&2; exit 2; }
curl -fsS "http://127.0.0.1:$PORT/health" > /dev/null 2>&1 || { echo "router is not up; run scripts/serve.sh start" >&2; exit 2; }

# An isolated agent dir: only the lab provider, no user AGENTS.md, no extensions, no skills.
export PI_CODING_AGENT_DIR="$RUN/pi-agent"
mkdir -p "$PI_CODING_AGENT_DIR"
cp "$LAB/config/pi-models.json" "$PI_CODING_AGENT_DIR/models.json"
[ -f "$PI_CODING_AGENT_DIR/settings.json" ] \
  || printf '{"defaultProvider":"lab","defaultModel":"mellum","quietStartup":true}\n' > "$PI_CODING_AGENT_DIR/settings.json"
PI=(pi -p --no-session -nc -ne -ns -np --no-mcp --provider lab --model "$model")

outdir="$LAB/results/pi/$model"
mkdir -p "$outdir"
ans="$outdir/$task.txt"
limit="${TASK_TIMEOUT:-900}"

# Warm-up: loads the model into VRAM so load time stays out of the task's wall time.
timeout 900 "${PI[@]}" -nt "Reply with exactly: ok" < /dev/null > "$RUN/warm-$model.txt" 2> "$RUN/warm-$model.err"
rc=$?
[ "$rc" -eq 0 ] || { echo "!! warm-up failed for $model (rc=$rc); see $RUN/warm-$model.err" >&2; exit 3; }

sleep 2   # let the warm-up's timing lines reach the log before taking the offset
offset="$(stat -c %s "$RUN/server.log")"
t0="$(date +%s.%N)"

kind="$task"; target="$ans"
case "$task" in
  fix-bug)
    work="$LAB/tasks/fix-bug/work/$model"
    rm -rf "$work"; mkdir -p "$work"; cp "$LAB"/tasks/fix-bug/src/*.py "$work/"
    msg="$(cat "$LAB/tasks/fix-bug/prompt.md")"
    ( cd "$work" && timeout "$limit" "${PI[@]}" "$msg" < /dev/null > "$ans" 2> "$outdir/$task.err" )
    rc=$?
    kind="fixbug"; target="$work"
    ;;
  review)
    msg="$(cat "$LAB/tasks/review/prompt.md"; printf '\n\n```diff\n'; cat "$LAB/tasks/review/change.diff"; printf '```\n')"
    timeout "$limit" "${PI[@]}" -nt "$msg" < /dev/null > "$ans" 2> "$outdir/$task.err"
    rc=$?
    ;;
  json-extract | explain)
    msg="$(cat "$LAB/tasks/general/$task.md")"
    timeout "$limit" "${PI[@]}" -nt "$msg" < /dev/null > "$ans" 2> "$outdir/$task.err"
    rc=$?
    [ "$task" = "json-extract" ] && kind="json"
    ;;
esac

t1="$(date +%s.%N)"
wall="$(awk -v a="$t0" -v b="$t1" 'BEGIN { printf "%.1f", b - a }')"
[ "$rc" -eq 124 ] && sleep 5   # a timed-out request may still be generating; let the server notice the disconnect
sleep 2

speed="$(python3 -I "$LAB/scripts/parse_server_log.py" "$RUN/server.log" "$offset")"
prc=$?
if [ "$prc" -ne 0 ]; then
  echo "!! $model/$task: no request reached the model (pi rc=$rc); nothing stored" >&2
  exit 3
fi

score="$(python3 -I "$LAB/scripts/score.py" "$kind" "$target")"
src=$?
if [ "$src" -gt 1 ]; then echo "!! scorer failed for $model/$task (rc=$src)" >&2; exit 3; fi

[ "$task" = "fix-bug" ] && { diff -u --label a/stats.py --label b/stats.py "$LAB/tasks/fix-bug/src/stats.py" "$work/stats.py" > "$outdir/$task.patch"; true; }
sed -i "s#$HOME#~#g" "$ans"   # keep the home directory out of committed answers

python3 -I - "$model" "$task" "$wall" "$rc" "$speed" "$score" "$(wc -c < "$ans")" > "$outdir/$task.json" << 'EOF'
import json
import sys
import time

model, task, wall, rc, speed, score, chars = sys.argv[1:8]
print(json.dumps({
    "model": model, "task": task, "wall_s": float(wall), "pi_rc": int(rc), "timed_out": int(rc) == 124,
    "answer_chars": int(chars), "speed": json.loads(speed), "score": json.loads(score),
    "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
}, indent=2))
EOF
[ -s "$outdir/$task.json" ] || { echo "!! could not write $outdir/$task.json" >&2; exit 3; }

python3 -I - "$outdir/$task.json" << 'EOF'
import json
import sys

r = json.load(open(sys.argv[1]))
s = r["speed"]
print(f'{r["model"]:7} {r["task"]:12} wall {r["wall_s"]:6.1f}s  pp {s["pp_tps"]} t/s  tg {s["tg_tps"]} t/s  '
      f'reqs {s["requests"]}  pass={r["score"]["pass"]}{"  TIMEOUT" if r["timed_out"] else ""}')
EOF
