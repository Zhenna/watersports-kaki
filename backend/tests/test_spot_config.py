import json
import unittest

from services.spot_config import LEVELS, MAX_NOTE, catalog_item, public_config

CHANGI = {
    "lessons_here": False, "equipment_rental": False, "self_launch": True, "conditions_levels": ["advanced"],
    "note": "Self-launch: no lessons, equipment rental or staff here. For windsurfers with their own equipment and transport. "
            "They should not need a rescue service.",
    "review_status": "unreviewed",
}


class PublicConfig(unittest.TestCase):
    def test_the_changi_config_passes_through_unchanged(self):
        self.assertEqual(public_config(CHANGI), CHANGI)

    def test_nothing_or_junk_gives_an_empty_config(self):
        for raw in (None, {}, [], "x", 5, True):
            self.assertEqual(public_config(raw), {}, repr(raw))

    def test_unknown_keys_are_dropped(self):
        out = public_config({"lessons_here": True, "secret": "x", "operator": "Somebody", "price": 90})
        self.assertEqual(out, {"lessons_here": True})

    def test_flags_must_be_real_booleans(self):
        out = public_config({"lessons_here": "yes", "equipment_rental": 1, "self_launch": None})
        self.assertEqual(out, {})

    def test_levels_keep_their_order_and_lose_duplicates(self):
        self.assertEqual(public_config({"conditions_levels": ["advanced", "intermediate", "advanced"]})["conditions_levels"],
                         ["advanced", "intermediate"])

    def test_a_bad_levels_value_fails_closed_to_nobody(self):
        for bad in ("advanced", 5, None, {}, ["expert"], ["advanced", "expert"], ["advanced", 7]):
            out = public_config({"conditions_levels": bad})
            self.assertEqual(out["conditions_levels"], [], repr(bad))

    def test_a_missing_levels_key_stays_missing_so_there_is_no_limit(self):
        self.assertNotIn("conditions_levels", public_config({"lessons_here": True}))

    def test_every_known_level_is_accepted(self):
        self.assertEqual(public_config({"conditions_levels": list(LEVELS)})["conditions_levels"], list(LEVELS))

    def test_notes_are_trimmed_and_must_be_plain_and_short(self):
        self.assertEqual(public_config({"note": "  one   line  "})["note"], "one line")
        for bad in ("", "   ", "x" * (MAX_NOTE + 1), "a\u0007b", 7, None, ["x"]):
            self.assertNotIn("note", public_config({"note": bad}), repr(bad))
        self.assertEqual(len(public_config({"note": "x" * MAX_NOTE})["note"]), MAX_NOTE)

    def test_review_status_is_reviewed_only_when_it_says_so(self):
        self.assertEqual(public_config({"review_status": "reviewed"})["review_status"], "reviewed")
        self.assertEqual(public_config({"review_status": "unreviewed"})["review_status"], "unreviewed")
        for odd in ("done", "", None, 3):
            self.assertEqual(public_config({"review_status": odd})["review_status"], "unreviewed", repr(odd))
        self.assertNotIn("review_status", public_config({"lessons_here": True}))

    def test_the_result_is_json_and_does_not_change_the_input(self):
        raw = dict(CHANGI)
        before = json.dumps(raw, sort_keys=True)
        json.dumps(public_config(raw))
        self.assertEqual(json.dumps(raw, sort_keys=True), before)


class CatalogItem(unittest.TestCase):
    def test_an_item_has_slug_name_and_config(self):
        item = catalog_item("changi-beach-carpark-2", "Changi Beach (Carpark 2)", CHANGI)
        self.assertEqual(set(item), {"slug", "name", "config"})
        self.assertEqual(item["config"]["conditions_levels"], ["advanced"])

    def test_a_spot_with_no_stored_config_still_has_an_empty_one(self):
        self.assertEqual(catalog_item("a", "A", None)["config"], {})
        self.assertEqual(catalog_item("a", "A", {})["config"], {})


if __name__ == "__main__":
    unittest.main()
