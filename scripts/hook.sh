#!/usr/bin/env bash
# Claude Code hook wrapper. Configure as a PostToolUse hook with matcher "Skill".
# It reads the hook JSON payload on stdin and records the skill invocation.
# Fails open: never blocks or errors the tool call.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$(command -v python3 || command -v python)"
[ -z "$PY" ] && exit 0
"$PY" "$DIR/counter.py" record 2>/dev/null || true
exit 0
