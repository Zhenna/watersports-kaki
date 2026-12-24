"""Write every scenario's transcript to tests/scenarios/. Run through scripts/update_session_scenarios.sh."""
from pathlib import Path

from tests.session_scenarios import SCENARIOS

SAVED = Path(__file__).resolve().parent / "scenarios"
SAVED.mkdir(exist_ok=True)
for old in SAVED.glob("*.txt"):
    if old.stem not in SCENARIOS:
        old.unlink()
        print(f"removed {old.name}")
for name, run in SCENARIOS.items():
    (SAVED / f"{name}.txt").write_text(run(), encoding="utf-8")
print(f"wrote {len(SCENARIOS)} transcripts to {SAVED}")
