import importlib.util
import re
import unittest
from pathlib import Path
from unittest import mock

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def load(prefix):
    path = next(VERSIONS.glob(f"{prefix}_*.py"))
    spec = importlib.util.spec_from_file_location(f"mig_{prefix}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


M = load("f6a2c8e4b071")


class Chain(unittest.TestCase):
    def test_it_follows_the_last_spot_migration(self):
        self.assertEqual((M.revision, M.down_revision), ("f6a2c8e4b071", "b4f9d7e1a650"))


class PrototypeTables(unittest.TestCase):
    def test_empty_prototype_tables_may_be_replaced(self):
        self.assertTrue(M.plan_prototype_drop({"checkins": 0, "session_members": 0, "activity_sessions": 0}))

    def test_a_single_row_anywhere_stops_everything(self):
        for t in M.PROTOTYPE_TABLES:
            counts = {x: 0 for x in M.PROTOTYPE_TABLES}
            counts[t] = 1
            with self.assertRaises(RuntimeError) as e:
                M.plan_prototype_drop(counts)
            self.assertIn("Nothing was changed", str(e.exception))
            self.assertIn(t, str(e.exception))

    def test_child_tables_are_dropped_before_their_parent(self):
        order = list(M.PROTOTYPE_TABLES)
        self.assertLess(order.index("session_members"), order.index("activity_sessions"))
        self.assertLess(order.index("checkins"), order.index("activity_sessions"))


class Gender(unittest.TestCase):
    def test_only_female_and_male_remain(self):
        self.assertEqual(M.GENDERS, ("woman", "man"))
        self.assertEqual(M.GENDER_CHECK, "gender IS NULL OR gender IN ('woman', 'man')")
        self.assertEqual(M.CLEAR_OTHER_GENDERS_SQL,
                         "UPDATE users SET gender = NULL WHERE gender IS NOT NULL AND NOT (gender IN ('woman', 'man'))")

    def test_the_app_uses_the_same_two(self):
        import services.profile as profile
        self.assertEqual(profile.GENDERS, M.GENDERS)
        self.assertEqual(profile.GENDER_LABELS, {"woman": "Female", "man": "Male"})
        self.assertIsNone(profile.normalise_gender("prefer not to say"))
        self.assertIsNone(profile.normalise_gender("Non-binary"))
        self.assertEqual(profile.normalise_gender("Female"), "woman")


class Codes(unittest.TestCase):
    def test_well_formed_codes(self):
        for code in ("KAYAK-0110-0800-K7P", "SUP-1231-2359-222", "SAIL-0229-0000-ZZZ"):
            self.assertTrue(M.code_ok(code), code)

    def test_malformed_codes(self):
        for code in ("kayak-0110-0800-K7P", "KAYAK-1310-0800-K7P", "KAYAK-0110-2400-K7P", "KAYAK-0110-0860-K7P",
                     "KAYAK-0110-0800-K0P", "KAYAK-0110-0800-KOP", "KAYAK-0110-0800-K1P", "KAYAK-0110-0800-KIP",
                     "KAYAK-0110-0800-KLP", "KAYAK-0110-0800-K7", "KAYAK-0110-0800-K7PQ", "", None):
            self.assertFalse(M.code_ok(code), code)

    def test_the_alphabet_has_no_lookalikes(self):
        self.assertEqual(len(M.CODE_ALPHABET), 31)
        for c in "01OIL":
            self.assertNotIn(c, M.CODE_ALPHABET)
        self.assertEqual(len(set(M.CODE_ALPHABET)), len(M.CODE_ALPHABET))

    def test_the_database_check_uses_the_same_pattern(self):
        self.assertNotIn("'", M.CODE_PATTERN, "the pattern sits inside a quoted SQL string")


class Choices(unittest.TestCase):
    def test_the_agreed_states(self):
        self.assertEqual(M.SESSION_KINDS, ("recreational", "expedition"))
        self.assertEqual(M.VISIBILITIES, ("public", "invite_only"))
        self.assertEqual(M.STAGES, ("open", "didnt_form", "cancelled", "completed"))
        self.assertEqual(M.MEMBER_STATES, ("joined", "going", "out", "left", "removed", "dropped"))
        self.assertEqual(M.CODE_STATUSES, ("current", "rescheduled"))
        self.assertEqual(M.WSK_MINIMUM, 2)

    def test_check_in(self):
        self.assertEqual(M.check_in("kind", ("a", "b")), "kind IN ('a', 'b')")


class Seed(unittest.TestCase):
    def test_passion_wave_recreational_kayak_at_the_four_spots(self):
        self.assertEqual(M.OPERATOR_NAME, "PAssion Wave")
        self.assertEqual(M.RECREATIONAL_RULE, {"min_size": 2, "max_size": 5})
        self.assertEqual(set(M.RECREATIONAL_SPOTS), {"pasir-ris-beach-carpark-e", "bedok-reservoir-car-park-a",
                                                     "jurong-lake-gardens-north-car-park",
                                                     "marina-reservoir-bay-east-car-park"})


class RowLevelSecurity(unittest.TestCase):
    def test_every_table_it_makes_is_locked_down(self):
        stmts = M.rls_statements(M.PROTOTYPE_TABLES + M.NEW_TABLES)
        self.assertEqual(len(stmts), 10)
        for t in ("activity_sessions", "session_members", "checkins", "session_codes", "session_events",
                  "session_invitations", "kaki_removals", "user_blocks", "email_outbox", "operator_rules"):
            self.assertIn(f'ALTER TABLE public."{t}" ENABLE ROW LEVEL SECURITY', stmts)


class Upgrade(unittest.TestCase):
    """Runs upgrade() against a fake op and bind, to check the order and the stops."""

    def run_upgrade(self, counts=None, kayak="k1", spots=None, operator=None):
        counts = counts or {}
        spots = spots if spots is not None else {s: f"id-{s}" for s in M.RECREATIONAL_SPOTS}
        calls = []
        fake_op = mock.MagicMock()
        fake_op.execute.side_effect = lambda sql: calls.append(("exec", sql))
        fake_op.create_table.side_effect = lambda name, *a, **k: calls.append(("table", name))
        fake_op.drop_constraint.side_effect = lambda *a, **k: calls.append(("drop_constraint", a[0]))
        fake_op.create_check_constraint.side_effect = lambda *a, **k: calls.append(("check", a[0], a[2]))

        def execute(sql, params=None):
            text = str(sql)
            r = mock.MagicMock()
            if text.startswith("SELECT to_regclass"):
                r.scalar.return_value = "x"
            elif text.startswith("SELECT count(*)"):
                table = re.search(r'FROM "(\w+)"', text).group(1)
                r.scalar.return_value = counts.get(table, 0)
            elif "FROM activities" in text:
                r.scalar.return_value = kayak
            elif "FROM spots" in text:
                r.fetchall.return_value = list(spots.items())
            elif text.startswith("SELECT id FROM operators"):
                r.scalar.return_value = operator
            elif text.startswith("INSERT INTO operators"):
                r.scalar.return_value = "op-new"
            calls.append(("sql", text, params))
            return r

        fake_op.get_bind.return_value.execute.side_effect = execute
        fake_sa = mock.MagicMock()
        fake_sa.text = lambda sql: sql
        with mock.patch.object(M, "op", new=fake_op), mock.patch.object(M, "sa", new=fake_sa), \
                mock.patch.object(M, "UUID", new=mock.MagicMock()), mock.patch.object(M, "JSONB", new=mock.MagicMock()):
            M.upgrade()
        return calls

    def test_a_full_run(self):
        calls = self.run_upgrade()
        tables = [c[1] for c in calls if c[0] == "table"]
        self.assertEqual(tables, ["activity_sessions", "session_members", "checkins", "session_codes", "session_events",
                                  "session_invitations", "kaki_removals", "user_blocks", "email_outbox",
                                  "operator_rules"])
        drops = [c[1] for c in calls if c[0] == "exec" and c[1].startswith("DROP TABLE")]
        self.assertEqual(drops, ['DROP TABLE IF EXISTS "checkins"', 'DROP TABLE IF EXISTS "session_members"',
                                 'DROP TABLE IF EXISTS "activity_sessions"'])
        self.assertIn(("check", "ck_users_gender", M.GENDER_CHECK), calls)
        rules = [c for c in calls if c[0] == "sql" and c[1].startswith("INSERT INTO operator_rules")]
        self.assertEqual(len(rules), 4)
        self.assertTrue(all(c[2]["mn"] == 2 and c[2]["mx"] == 5 and c[2]["o"] == "op-new" for c in rules))
        self.assertTrue(any(c[0] == "sql" and c[1].startswith("INSERT INTO operators") for c in calls))

    def test_an_existing_operator_is_reused(self):
        calls = self.run_upgrade(operator="op-old")
        self.assertFalse(any(c[0] == "sql" and c[1].startswith("INSERT INTO operators") for c in calls))
        rules = [c for c in calls if c[0] == "sql" and c[1].startswith("INSERT INTO operator_rules")]
        self.assertTrue(all(c[2]["o"] == "op-old" for c in rules))

    def test_rows_in_a_prototype_table_stop_it_before_anything_changes(self):
        seen = []
        real = M.plan_prototype_drop

        def spy(counts):
            seen.append(dict(counts))
            return real(counts)

        with mock.patch.object(M, "plan_prototype_drop", new=spy), self.assertRaises(RuntimeError):
            self.run_upgrade(counts={"session_members": 3})
        self.assertEqual(seen, [{"checkins": 0, "session_members": 3, "activity_sessions": 0}])

    def test_a_missing_spot_or_kayak_stops_it(self):
        with self.assertRaises(RuntimeError) as e:
            self.run_upgrade(kayak=None)
        self.assertIn("kayak", str(e.exception))
        spots = {s: "x" for s in M.RECREATIONAL_SPOTS[:3]}
        with self.assertRaises(RuntimeError) as e:
            self.run_upgrade(spots=spots)
        self.assertIn("marina-reservoir-bay-east-car-park", str(e.exception))


if __name__ == "__main__":
    unittest.main()
