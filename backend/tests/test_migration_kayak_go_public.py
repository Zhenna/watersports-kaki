import glob
import importlib.util
import os
import re
import types
import unittest

from services.spot_config import activity_listed

HERE = os.path.dirname(os.path.abspath(__file__))
VERSIONS = os.path.join(HERE, "..", "alembic", "versions")


def load(prefix, name):
    path = glob.glob(os.path.join(VERSIONS, f"{prefix}_*.py"))
    assert len(path) == 1, f"the {name} migration file was not found"
    spec = importlib.util.spec_from_file_location(name, path[0])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = load("b3e7a1d9c452", "go_public_migration")
RENAME = load("e7f3a1c5d286", "rename_migration")
SET_UP = {"levels": [{"key": "star_1", "label": "1 Star"}], "conditions_preview": True, "wind_dependent": True}


def up(**over):
    args = dict(activity_found=True, config=dict(SET_UP), spot_found=True, is_public=False, linked=True)
    args.update(over)
    return M.plan_upgrade(args["activity_found"], args["config"], args["spot_found"], args["is_public"], args["linked"])


class Names(unittest.TestCase):
    def test_it_publishes_the_kayak_activity_at_the_spot_the_earlier_migrations_made(self):
        self.assertEqual(M.ACTIVITY_SLUG, "kayak")
        self.assertEqual(M.SPOT_SLUG, RENAME.NEW_SLUG)          # the current Pasir Ris slug, after the rename
        self.assertEqual(M.PATCH, {"conditions_enabled": True})


class Upgrade(unittest.TestCase):
    def test_both_off_means_both_are_switched_on(self):
        self.assertEqual(up(), {"activity": "update", "spot": "update"})

    def test_a_switch_that_is_already_on_is_left_alone(self):
        self.assertEqual(up(config={**SET_UP, "conditions_enabled": True}), {"activity": "skip", "spot": "update"})
        self.assertEqual(up(is_public=True), {"activity": "update", "spot": "skip"})
        self.assertEqual(up(config={**SET_UP, "conditions_enabled": True}, is_public=True), {"activity": "skip", "spot": "skip"})

    def test_off_in_either_spelling_is_switched_on(self):
        for off in (False, None):
            cfg = {**SET_UP, "conditions_enabled": off}
            self.assertEqual(up(config=cfg)["activity"], "update", repr(off))
        self.assertEqual(up(is_public=None)["spot"], "update")

    def test_anything_missing_stops_everything_and_names_what(self):
        for over, text in ((dict(activity_found=False), "activity was not found"), (dict(spot_found=False), "was not found"), (dict(linked=False), "not linked")):
            with self.assertRaises(RuntimeError) as cm:
                up(**over)
            self.assertIn(text, str(cm.exception))
            self.assertIn("Nothing was changed", str(cm.exception))

    def test_an_activity_with_no_levels_is_not_published(self):
        for cfg in (None, {}, {"levels": []}, {"levels": "x"}, {"conditions_preview": True}, "text", [], 5):
            with self.assertRaises(RuntimeError, msg=repr(cfg)):
                up(config=cfg)

    def test_a_strange_enabled_value_is_refused_not_guessed(self):
        for bad in ("true", "yes", 1, 0, [True], {}):
            with self.assertRaises(RuntimeError, msg=repr(bad)):
                up(config={**SET_UP, "conditions_enabled": bad})

    def test_after_it_the_public_catalog_lists_kayaking_and_before_it_does_not(self):
        before = dict(SET_UP)
        after = {**SET_UP, **M.PATCH}
        self.assertFalse(activity_listed(before, include_private=False))
        self.assertTrue(activity_listed(before, include_private=True))      # preview, as today
        self.assertTrue(activity_listed(after, include_private=False))
        self.assertEqual({k: v for k, v in after.items() if k != "conditions_enabled"}, before)    # nothing else moved


class Downgrade(unittest.TestCase):
    def test_it_puts_back_exactly_what_was_switched_on(self):
        self.assertEqual(M.plan_downgrade(True, {**SET_UP, "conditions_enabled": True}, True, True), {"activity": "update", "spot": "update"})

    def test_it_leaves_alone_what_is_already_off(self):
        self.assertEqual(M.plan_downgrade(True, dict(SET_UP), True, False), {"activity": "skip", "spot": "skip"})
        self.assertEqual(M.plan_downgrade(True, {**SET_UP, "conditions_enabled": False}, True, None), {"activity": "skip", "spot": "skip"})

    def test_a_missing_row_is_skipped_and_never_an_error(self):
        self.assertEqual(M.plan_downgrade(False, None, False, None), {"activity": "skip", "spot": "skip"})
        self.assertEqual(M.plan_downgrade(True, {**SET_UP, "conditions_enabled": True}, False, None), {"activity": "update", "spot": "skip"})


class FakeBind:
    """Answers the three reads and records every write, so the real upgrade and downgrade can be run end to end."""

    def __init__(self, config, is_public, linked=True, activity=True, spot=True):
        self.config, self.is_public, self.linked, self.activity, self.spot = config, is_public, linked, activity, spot
        self.writes = []

    def execute(self, statement, params=None):
        sql = str(statement)
        first = None
        if sql == M.SELECT_ACTIVITY_SQL:
            first = (self.config,) if self.activity else None
        elif sql == M.SELECT_SPOT_SQL:
            first = (self.is_public,) if self.spot else None
        elif sql == M.SELECT_LINK_SQL:
            first = (1,) if self.linked else None
        else:
            self.writes.append((sql, params))
        return types.SimpleNamespace(first=lambda: first)


def run(fn, bind):
    saved = M.op
    M.op = types.SimpleNamespace(get_bind=lambda: bind)
    try:
        fn()
    finally:
        M.op = saved


class EndToEnd(unittest.TestCase):
    def test_the_upgrade_writes_exactly_the_two_switches(self):
        b = FakeBind(dict(SET_UP), False)
        run(M.upgrade, b)
        self.assertEqual([w[0] for w in b.writes], [M.ENABLE_SQL, M.PUBLISH_SQL])
        self.assertEqual(b.writes[0][1], {"patch": '{"conditions_enabled": true}', "slug": "kayak"})
        self.assertEqual(b.writes[1][1], {"slug": "pasir-ris-beach-carpark-e"})

    def test_run_twice_the_second_time_writes_nothing(self):
        b = FakeBind({**SET_UP, "conditions_enabled": True}, True)
        run(M.upgrade, b)
        self.assertEqual(b.writes, [])

    def test_when_something_is_wrong_it_writes_nothing_at_all(self):
        for b in (FakeBind(dict(SET_UP), False, activity=False), FakeBind(dict(SET_UP), False, spot=False), FakeBind(dict(SET_UP), False, linked=False), FakeBind({}, False)):
            with self.assertRaises(RuntimeError):
                run(M.upgrade, b)
            self.assertEqual(b.writes, [])

    def test_the_config_may_arrive_as_text_and_is_still_read(self):
        b = FakeBind('{"levels": [{"key": "star_1"}], "conditions_preview": true}', False)
        run(M.upgrade, b)
        self.assertEqual(len(b.writes), 2)

    def test_the_downgrade_hides_the_spot_first_and_then_the_activity(self):
        b = FakeBind({**SET_UP, "conditions_enabled": True}, True)
        run(M.downgrade, b)
        self.assertEqual([w[0] for w in b.writes], [M.HIDE_SQL, M.DISABLE_SQL])
        self.assertEqual(b.writes[0][1], {"slug": "pasir-ris-beach-carpark-e"})
        self.assertEqual(b.writes[1][1], {"slug": "kayak"})

    def test_the_downgrade_of_a_private_kayak_writes_nothing_and_does_not_fail(self):
        b = FakeBind(dict(SET_UP), False)
        run(M.downgrade, b)
        self.assertEqual(b.writes, [])
        b = FakeBind(None, None, activity=False, spot=False)
        run(M.downgrade, b)
        self.assertEqual(b.writes, [])


class Statements(unittest.TestCase):
    def test_each_write_touches_one_row_by_slug_and_only_what_it_says(self):
        for sql in (M.ENABLE_SQL, M.DISABLE_SQL, M.PUBLISH_SQL, M.HIDE_SQL):
            self.assertRegex(sql, r"WHERE slug = :slug$")
        self.assertIn("conditions_enabled", M.DISABLE_SQL)
        self.assertEqual(re.findall(r"SET (\w+)", M.PUBLISH_SQL + M.HIDE_SQL), ["is_public", "is_public"])

    def test_it_never_touches_the_spot_settings_or_other_activities(self):
        text = open(glob.glob(os.path.join(VERSIONS, "b3e7a1d9c452_*.py"))[0], encoding="utf-8").read()
        self.assertNotIn("UPDATE spot_activities", text)
        self.assertNotIn("DELETE", text)
        self.assertNotIn("DROP", text)
        self.assertEqual(len(re.findall(r"UPDATE (\w+)", text)), 4)
        self.assertEqual(set(re.findall(r"UPDATE (\w+)", text)), {"activities", "spots"})


class Chain(unittest.TestCase):
    def test_it_follows_the_route_turned_migration_and_nothing_else_does(self):
        self.assertEqual(M.down_revision, "e8b4a0d6f713")
        followers = 0
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                if re.search(r'^down_revision\s*=\s*"e8b4a0d6f713"', fh.read(), re.M):
                    followers += 1
        self.assertEqual(followers, 1, "two migrations follow e8b4a0d6f713")

    def test_it_is_the_only_migration_that_switches_conditions_enabled_on_for_kayak(self):
        for path in glob.glob(os.path.join(VERSIONS, "*.py")):
            if os.path.basename(path).startswith("b3e7a1d9c452"):
                continue
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            if "kayak" in os.path.basename(path):
                self.assertNotRegex(text, r"conditions_enabled\"?\s*[:=]\s*True", os.path.basename(path))


if __name__ == "__main__":
    unittest.main()
