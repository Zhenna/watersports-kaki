"""Every grouping scenario must still tell exactly the same story.

The saved transcripts are in tests/scenarios/. When a change alters a rule on purpose, regenerate them with
    bash scripts/update_session_scenarios.sh
and read the diff before committing: every changed line is a changed behaviour.
"""
import difflib
import unittest
from pathlib import Path

from tests.session_scenarios import SCENARIOS

SAVED = Path(__file__).resolve().parent / "scenarios"


class Scenarios(unittest.TestCase):
    def test_every_scenario_has_a_saved_transcript(self):
        saved = {p.stem for p in SAVED.glob("*.txt")}
        self.assertEqual(saved, set(SCENARIOS), "add or remove transcripts with scripts/update_session_scenarios.sh")

    def test_every_transcript_is_unchanged(self):
        for name, run in SCENARIOS.items():
            with self.subTest(name):
                want = (SAVED / f"{name}.txt").read_text(encoding="utf-8")
                got = run()
                if got != want:
                    diff = "".join(difflib.unified_diff(want.splitlines(True), got.splitlines(True),
                                                        f"saved/{name}.txt", f"now/{name}.txt"))
                    self.fail(f"Scenario {name} changed:\n{diff}")

    def test_the_stories_are_deterministic(self):
        for name, run in SCENARIOS.items():
            self.assertEqual(run(), run(), name)


if __name__ == "__main__":
    unittest.main()
