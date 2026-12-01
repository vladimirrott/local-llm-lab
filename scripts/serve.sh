#!/usr/bin/env bash
# Start or stop the llama.cpp router that pi talks to.
#   scripts/serve.sh start   writes .run/models.ini, starts `llama serve`, waits for /health
#   scripts/serve.sh stop    stops the server it started
# Settings through the environment: CTX (default 32768), THREADS (6), REASONING_BUDGET (4096), PORT (9931).
set -u
. "$(dirname "${BASH_SOURCE[0]}")/env.sh"
PIDFILE="$RUN/server.pid"

write_preset() {
  {
    echo "version = 1"
    for m in "${MODELS[@]}"; do
      [ -f "${MODEL_FILE[$m]}" ] || { echo "skipping $m: no file at ${MODEL_FILE[$m]}" >&2; continue; }
      printf '\n[%s]\nmodel = %s\nctx-size = %s\nparallel = 1\njinja = true\nthreads = %s\nreasoning-budget = %s\n' \
        "$m" "${MODEL_FILE[$m]}" "${CTX:-32768}" "${THREADS:-6}" "${REASONING_BUDGET:-4096}"
    done
  } > "$RUN/models.ini"
}

case "${1:-}" in
  start)
    [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null && { echo "already running (pid $(cat "$PIDFILE"))"; exit 0; }
    write_preset || exit 1
    setsid "$LLAMA" serve --models-preset "$RUN/models.ini" --models-max 1 --host 127.0.0.1 --port "$PORT" \
      > "$RUN/server.log" 2>&1 < /dev/null &
    pid=$!
    # prove the pid is the llama binary, not a wrapper shell
    exe="$(readlink "/proc/$pid/exe" 2>/dev/null)"
    case "$exe" in *llama*) ;; *) echo "pid $pid is '$exe', not llama" >&2; kill "$pid" 2>/dev/null; exit 1;; esac
    echo "$pid" > "$PIDFILE"
    for _ in $(seq 1 60); do
      curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && { echo "router up on :$PORT (pid $pid)"; exit 0; }
      kill -0 "$pid" 2>/dev/null || { echo "server died; see $RUN/server.log" >&2; exit 1; }
      sleep 1
    done
    echo "router did not become healthy in 60 s; see $RUN/server.log" >&2; exit 1
    ;;
  stop)
    [ -f "$PIDFILE" ] || { echo "not running"; exit 0; }
    pid="$(cat "$PIDFILE")"
    if kill -0 "$pid" 2>/dev/null && case "$(readlink "/proc/$pid/exe")" in *llama*) true;; *) false;; esac; then
      kill -TERM "$pid"; for _ in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
      kill -0 "$pid" 2>/dev/null && kill -KILL "$pid"
      echo "stopped $pid"
    else
      echo "pid $pid is not a running llama process; nothing killed"
    fi
    rm -f "$PIDFILE"
    ;;
  *) echo "usage: $0 start|stop" >&2; exit 2;;
esac
