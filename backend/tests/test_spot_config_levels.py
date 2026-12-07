import unittest

from services.spot_config import activity_listed, catalog_item, public_config

KAYAK_KEYS = ["no_cert", "star_1", "star_2", "star_3_plus"]


class LevelsInConfig(unittest.TestCase):
    def test_without_levels_the_original_four_are_known_as_before(self):
        self.assertEqual(public_config({"conditions_levels": ["advanced"]}), {"conditions_levels": ["advanced"]})
        self.assertEqual(public_config({"conditions_levels": ["star_1"]}), {"conditions_levels": []})

    def test_with_the_activitys_own_levels_those_are_known(self):
        got = public_config({"conditions_levels": ["star_1", "star_2", "star_1"]}, KAYAK_KEYS)
        self.assertEqual(got["conditions_levels"], ["star_1", "star_2"])

    def test_the_old_names_are_unknown_to_an_activity_with_its_own_levels(self):
        self.assertEqual(public_config({"conditions_levels": ["beginner"]}, KAYAK_KEYS)["conditions_levels"], [])
        self.assertEqual(public_config({"conditions_levels": ["star_1", "beginner"]}, KAYAK_KEYS)["conditions_levels"], [])

    def test_an_empty_list_of_known_levels_shows_conditions_to_nobody(self):
        self.assertEqual(public_config({"conditions_levels": ["star_1"]}, [])["conditions_levels"], [])

    def test_missing_conditions_levels_is_still_no_limit(self):
        self.assertNotIn("conditions_levels", public_config({"note": "x"}, KAYAK_KEYS))

    def test_catalog_item_passes_the_levels_through(self):
        item = catalog_item("s", "S", {"conditions_levels": ["star_2"]}, KAYAK_KEYS)
        self.assertEqual(item["config"]["conditions_levels"], ["star_2"])
        self.assertEqual(catalog_item("s", "S", {"conditions_levels": ["star_2"]})["config"]["conditions_levels"], [])


class WhichActivitiesAreListed(unittest.TestCase):
    def test_enabled_is_public(self):
        self.assertTrue(activity_listed({"conditions_enabled": True}))
        self.assertTrue(activity_listed({"conditions_enabled": True}, True))

    def test_preview_lists_only_in_preview_mode(self):
        cfg = {"conditions_preview": True}
        self.assertFalse(activity_listed(cfg))
        self.assertFalse(activity_listed(cfg, False))
        self.assertTrue(activity_listed(cfg, True))

    def test_nothing_set_is_never_listed(self):
        for cfg in ({}, None, "x", 5, {"wind_dependent": True}):
            self.assertFalse(activity_listed(cfg, True), cfg)

    def test_only_a_real_true_counts(self):
        for v in ("true", 1, "yes", None, False, [], {}):
            self.assertFalse(activity_listed({"conditions_enabled": v}, True), v)
            self.assertFalse(activity_listed({"conditions_preview": v}, True), v)

    def test_a_preview_flag_does_not_make_it_public(self):
        self.assertFalse(activity_listed({"conditions_enabled": False, "conditions_preview": True}))


if __name__ == "__main__":
    unittest.main()
