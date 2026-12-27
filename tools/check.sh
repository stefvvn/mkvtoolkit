#!/usr/bin/env bash
# Check, lint, test and build the project.  Run from the repository root.
set -euo pipefail

blood check --all-errors

lint_log=$(mktemp)
trap 'rm -f "$lint_log"' EXIT
set +e
blood lint >"$lint_log" 2>&1
lint_code=$?
set -e
own=$(grep -E '^(media|app|win)(\.|/|:)' "$lint_log" || true)
if [ -n "$own" ]; then
    printf '%s\n' "$own"
fi
rest_count=$(grep -vE '^(media|app|win)(\.|/|:)|^ok([ :]|$)' "$lint_log" | grep -c . || true)
printf 'blood lint: %s finding(s) in fetched packages (not shown)\n' "$rest_count"
if [ "$lint_code" -ne 0 ]; then
    printf '%s\n' "$lint_log" >&2
    exit "$lint_code"
fi

blood test
blood build app.main -o out/mkvtoolkit.exe
