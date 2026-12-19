#!/usr/bin/env bash
# The thunder record's score report. Run from anywhere: bash scripts/thunder_score.sh (read-only).
set -euo pipefail
cd "$(dirname "$0")/../backend"
PYTHONPATH=. python3 ../scripts/thunder_report.py score
