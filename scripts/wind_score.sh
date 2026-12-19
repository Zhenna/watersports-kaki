#!/usr/bin/env bash
# The forecast wind against the measured wind. Run from anywhere: bash scripts/wind_score.sh (read-only).
set -euo pipefail
cd "$(dirname "$0")/../backend"
PYTHONPATH=. python3 ../scripts/thunder_report.py wind
