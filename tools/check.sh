#!/usr/bin/env bash
# Check, lint, test, build the release program, finish it and try its help.  Run from the repository root.
set -euo pipefail

blood check --all-errors

lint_log=$(mktemp)
trap 'rm -f "$lint_log"' EXIT
set +e
blood lint >"$lint_log" 2>&1
lint_code=$?
set -e
own=$(grep -E '^(media|app|win|program|gallery)(\.|/|:)' "$lint_log" || true)
if [ -n "$own" ]; then
    printf '%s\n' "$own"
fi
rest_count=$(grep -vE '^(media|app|win|program|gallery)(\.|/|:)|^ok([ :]|$)' "$lint_log" | grep -c . || true)
printf 'blood lint: %s finding(s) in fetched packages (not shown)\n' "$rest_count"
if [ "$lint_code" -ne 0 ]; then
    cat "$lint_log" >&2
    exit "$lint_code"
fi

blood test

blood build program.main -o out/mkvtoolkit.exe --release

python_bin="${MKVTOOLKIT_PYTHON:-python}"
if ! "$python_bin" -c 'import sys' >/dev/null 2>&1; then
    python_bin="$LOCALAPPDATA/Python/pythoncore-3.14-64/python.exe"
fi
version=$(sed -n 's/^pub const APP_VERSION: str = "\([^"]*\)"$/\1/p' app/update.blood | head -n 1)
"$python_bin" tools/finish.py out/mkvtoolkit.exe "MKV Toolkit" "$version"
"$python_bin" tools/release_tests.py
"$python_bin" tools/finish_tests.py

help_text=$(./out/mkvtoolkit.exe --help)
printf '%s\n' "$help_text" | grep -q '^usage: mkvtoolkit \[-h\] {audio,crop} \.\.\.$'
