"""
The data migration that maps the East Coast spot to wind station S910.
It is loaded with stand-ins for alembic and sqlalchemy and a fake connection, so nothing touches a database.
"""
import importlib.util
import re
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

FILE = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "c8a1d4e7f203_map_east_coast_spot_to_s910.py"


class FakeResult:
    def __init__(self, row):
        self._row = row

    def first(self):
        return self._row


class FakeBind:
    """Pretends to be the connection. `rows` is what the SELECT finds: None for no spot, or (station,)."""
    def __init__(self, row):
        self.row, self.calls = row, []

    def execute(self, sql, params=None):
        self.calls.append((str(sql), dict(params or {})))
        return FakeResult(self.row if str(sql).lstrip().upper().startswith("SELECT") else None)

    def writes(self):
        return [c for c in self.calls if not c[0].lstrip().upper().startswith("SELECT")]


def load(bind):
    op = types.SimpleNamespace(get_bind=lambda: bind)
    stubs = {
        "alembic": types.SimpleNamespace(op=op),
        "sqlalchemy": types.SimpleNamespace(text=lambda s: s),
    }
    with mock.patch.dict(sys.modules, stubs):
        spec = importlib.util.spec_from_file_location("migration_s910_under_test", FILE)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
    return mod


class Upgrade(unittest.TestCase):
    def run_upgrade(self, row):
        bind = FakeBind(row)
        load(bind).upgrade()
        return bind

    def test_a_spot_mapped_to_the_old_station_is_moved_to_s910(self):
        b = self.run_upgrade(("S107",))
        self.assertEqual(len(b.writes()), 1)
        sql, params = b.writes()[0]
        self.assertIn("UPDATE spots SET nea_station_id", sql)
        self.assertEqual(params, {"station": "S910", "slug": "east-coast-parkway-carpark-e5"})

    def test_a_spot_with_no_station_is_mapped_to_s910(self):
        self.assertEqual(len(self.run_upgrade((None,)).writes()), 1)

    def test_a_spot_already_on_s910_is_left_alone(self):
        self.assertEqual(self.run_upgrade(("S910",)).writes(), [])

    def test_a_spot_that_is_not_in_this_database_is_left_alone(self):
        b = self.run_upgrade(None)
        self.assertEqual(b.writes(), [])
        self.assertEqual(len(b.calls), 1)                        # it only looked

    def test_a_spot_mapped_to_something_else_stops_with_an_error_and_changes_nothing(self):
        bind = FakeBind(("S43",))
        mod = load(bind)
        with self.assertRaises(RuntimeError) as c:
            mod.upgrade()
        self.assertIn("S43", str(c.exception))
        self.assertIn("Nothing was changed", str(c.exception))
        self.assertEqual(bind.writes(), [])


class Downgrade(unittest.TestCase):
    def run_downgrade(self, row):
        bind = FakeBind(row)
        load(bind).downgrade()
        return bind

    def test_s910_is_put_back_to_the_old_station(self):
        b = self.run_downgrade(("S910",))
        self.assertEqual(len(b.writes()), 1)
        self.assertEqual(b.writes()[0][1], {"station": "S107", "slug": "east-coast-parkway-carpark-e5"})

    def test_any_other_station_is_left_alone_so_a_later_choice_is_not_undone(self):
        for row in (("S43",), ("S107",), (None,)):
            with self.subTest(row=row):
                self.assertEqual(self.run_downgrade(row).writes(), [])

    def test_a_missing_spot_is_left_alone(self):
        self.assertEqual(self.run_downgrade(None).writes(), [])


class Shape(unittest.TestCase):
    def setUp(self):
        self.text = FILE.read_text(encoding="utf-8")
        self.mod = load(FakeBind(None))

    def test_it_chains_onto_the_launch_point_migration(self):
        self.assertEqual(self.mod.revision, "c8a1d4e7f203")
        self.assertEqual(self.mod.down_revision, "b3e7f90a2d54")
        self.assertIn("Revision ID: c8a1d4e7f203", self.text)
        self.assertIn("Revises: b3e7f90a2d54", self.text)

    def test_the_file_name_starts_with_its_revision_id(self):
        self.assertTrue(FILE.name.startswith(self.mod.revision))

    def test_it_touches_only_the_station_of_the_one_spot_and_uses_bound_values(self):
        for bind_row in (("S107",), ("S910",)):
            b = FakeBind(bind_row)
            mod = load(b)
            mod.upgrade()
            mod.downgrade()
            for sql, params in b.calls:
                self.assertIn("FROM spots" if sql.startswith("SELECT") else "UPDATE spots", sql)
                self.assertIn("WHERE slug = :slug", sql)             # always one spot, never every spot
                self.assertNotIn("S910", sql)                        # values are passed in, not written into the SQL
                self.assertNotIn("S107", sql)
                self.assertEqual(params["slug"], "east-coast-parkway-carpark-e5")
        self.assertEqual(len(re.findall(r"\bUPDATE\b", re.sub(r'""".*?"""', "", self.text, flags=re.S))), 2)

    def test_no_dashes_in_the_file(self):
        self.assertNotIn("\u2014", self.text)

    def test_the_decisions_are_plain_functions(self):
        m = self.mod
        self.assertEqual(m.decide_upgrade(True, "S107"), "update")
        self.assertEqual(m.decide_upgrade(True, None), "update")
        self.assertEqual(m.decide_upgrade(True, "S910"), "skip")
        self.assertEqual(m.decide_upgrade(False, None), "skip")
        with self.assertRaises(RuntimeError):
            m.decide_upgrade(True, "S43")
        self.assertEqual(m.decide_downgrade(True, "S910"), "update")
        self.assertEqual(m.decide_downgrade(True, "S107"), "skip")
        self.assertEqual(m.decide_downgrade(False, "S910"), "skip")


if __name__ == "__main__":
    unittest.main()
