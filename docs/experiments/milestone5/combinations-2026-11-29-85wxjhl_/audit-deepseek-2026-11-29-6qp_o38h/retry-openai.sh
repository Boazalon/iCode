#!/bin/sh
# Prepared only. Run from the repository root; never pipe or alter request.txt.
(
  set -e
  ICODE_M5_RUN="$PWD/docs/experiments/milestone5/combinations-2026-11-29-85wxjhl_"
  PYTHON_DOTENV_DISABLED=1 .venv/bin/python -B "$ICODE_M5_RUN/check_ready.py"
  ICODE_M5_LOG="$(mktemp "$ICODE_M5_RUN/logs/gpt41mini-terminal-XXXXXX")"
  chmod 600 "$ICODE_M5_LOG"
  printf 'Log: %s\nRequest to paste at You >:\n' "$ICODE_M5_LOG"
  cat "$ICODE_M5_RUN/request.txt"
  umask 022
  /usr/bin/script -q "$ICODE_M5_LOG" /bin/sh -c '
    stty -icanon min 1 time 0
    exec "$@"
  ' sh "$PWD/.venv/bin/python" -B -m harness.cli \
    --mode tools \
    --model openai/gpt-4.1-mini \
    --workspace "$ICODE_M5_RUN/workspace" \
    --max-model-calls 12
)
