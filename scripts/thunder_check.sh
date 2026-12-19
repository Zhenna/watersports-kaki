#!/usr/bin/env bash
# The thunder record's check report. Run from anywhere: bash scripts/thunder_check.sh (read-only).
set -euo pipefail
cd "$(dirname "$0")/../backend"
PYTHONPATH=. python3 ../scripts/thunder_report.py check
