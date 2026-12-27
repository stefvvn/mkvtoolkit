#!/usr/bin/env bash
# Check, lint, test and build the project.  Run from the repository root.
set -euo pipefail
blood check --all-errors
blood lint
blood test
blood build app.main -o out/mkvtoolkit.exe
