#!/usr/bin/env bash
# Format a Python file right after an edit, so commits never fail on formatting.
# Sorts imports but leaves unused ones: the next edit may be about to use them.
file=$(jq -r '.tool_input.file_path // empty')
case "$file" in *.py) ;; *) exit 0 ;; esac
root=$(git -C "$(dirname "$file")" rev-parse --show-toplevel 2>/dev/null) || exit 0
ruff="$root/backend/.venv/bin/ruff"
[ -x "$ruff" ] || exit 0
"$ruff" check --quiet --select I --fix --force-exclude "$file" >/dev/null 2>&1
"$ruff" format --quiet --force-exclude "$file" >/dev/null 2>&1
exit 0
