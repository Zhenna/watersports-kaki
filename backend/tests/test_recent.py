import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace

from services import recent as R

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def base(**kw):
    c = {"activity": "kayak", "spot": "pasir-ris-beach", "level": "1_star", "trip": "rec", "route": None,
         "craft": "single", "label": "Kayaking · Pasir Ris Beach"}
    c.update(kw)
    return c


class Clean(unittest.TestCase):
    def test_recreational(self):
        c = R.clean_choice(base(route="round-ubin"))         # a route on a recreational trip is dropped
        self.assertEqual(c["route"], "")
        self.assertEqual(c["craft"], "single")
        self.assertEqual(c["trip"], "rec")

    def test_expedition_needs_route(self):
        with self.assertRaises(R.ChoiceError):
            R.clean_choice(base(trip="exp"))
        c = R.clean_choice(base(trip="exp", route="round-pulau-ubin"))
        self.assertEqual(c["route"], "round-pulau-ubin")

    def test_refused(self):
        for bad in (base(activity=None), base(spot="Pasir Ris"), base(level="<b>"), base(trip="boat"),
                    base(craft="x" * 31), base(label="   "), base(label=None), "not a dict"):
            with self.subTest(bad=bad), self.assertRaises(R.ChoiceError):
                R.clean_choice(bad)

    def test_label_tidied(self):
        c = R.clean_choice(base(label="  Kayaking\u200b ·\n Pasir Ris  " + "x" * 80))
        self.assertTrue(c["label"].startswith("Kayaking · Pasir Ris"))
        self.assertEqual(len(c["label"]), R.LABEL_MAX)
        self.assertNotIn("\u200b", c["label"])


class Keys(unittest.TestCase):
    def test_level_not_in_key(self):
        a = R.clean_choice(base(level="1_star"))
        b = R.clean_choice(base(level="2_star", label="Kayaking · Pasir Ris"))
        self.assertEqual(R.same_key(a), R.same_key(b))
        self.assertNotEqual(R.same_key(a), R.same_key(R.clean_choice(base(craft="double"))))
        self.assertNotEqual(R.same_key(a), R.same_key(R.clean_choice(base(trip="exp", route="round-pulau-ubin"))))

    def test_limit_and_view(self):
        self.assertEqual(R.beyond_limit(list(range(7))), [5, 6])
        self.assertEqual(R.beyond_limit([1, 2]), [])
        row = SimpleNamespace(activity="kayak", spot="s", level="l", trip="rec", route="", craft="", label="K · S")
        v = R.choice_view(row)
        self.assertIsNone(v["route"])
        self.assertIsNone(v["craft"])


class Migration(unittest.TestCase):
    def test_chain_and_rls(self):
        path = next(VERSIONS.glob("a7c4e9b2d613_*.py"))
        spec = importlib.util.spec_from_file_location("mig_recent", path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertEqual(m.down_revision, "e5f2a8c1d934")
        self.assertIn("ENABLE ROW LEVEL SECURITY", m.RLS_SQL)
        self.assertIn('"saved_activities"', m.RLS_SQL)


if __name__ == "__main__":
    unittest.main()
