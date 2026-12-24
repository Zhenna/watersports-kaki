#!/usr/bin/env bash
# Regenerate the grouping scenario transcripts after a deliberate change to the session rules.
# Then read `git diff backend/tests/scenarios/`: every changed line is a changed behaviour.
set -euo pipefail
cd "$(dirname "$0")/../backend"
PYTHONPATH=. python3 -m tests.update_session_scenarios
