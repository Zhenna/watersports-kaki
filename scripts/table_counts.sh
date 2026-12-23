#!/usr/bin/env bash
# Row counts for every table (read-only). Run from anywhere: bash scripts/table_counts.sh
set -euo pipefail
cd "$(dirname "$0")/../backend"
PYTHONPATH=. python3 ../scripts/table_counts.py
