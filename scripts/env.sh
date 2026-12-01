#!/usr/bin/env bash
# Shared settings. Source this file; it does not run anything.
# shellcheck shell=bash disable=SC2034
LAB="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LLAMA="${LLAMA:-$HOME/.local/bin/llama}"
PORT="${PORT:-9931}"
RUN="$LAB/.run"
mkdir -p "$RUN"

# Model id (also the router section name and the id pi shows) -> GGUF file.
declare -A MODEL_FILE=(
  [mellum]="$HOME/models/mellum2.1/Mellum2.1-12B-A2.5B-Thinking-Q4_K_M.gguf"
  [gptoss]="$HOME/models/gpt-oss-20b/gpt-oss-20b-MXFP4.gguf"
  [qwen36]="$HOME/models/qwen3.6-35b-a3b/Qwen3.6-35B-A3B-UD-Q3_K_XL.gguf"
)
MODELS=(mellum gptoss qwen36)
