import unittest

from services.spot_config import catalog_item, public_config


class ShowTide(unittest.TestCase):
    def test_a_real_boolean_is_passed_on(self):
        self.assertEqual(public_config({"show_tide": False}), {"show_tide": False})
        self.assertEqual(public_config({"show_tide": True}), {"show_tide": True})

    def test_anything_that_is_not_a_boolean_is_dropped(self):
        for bad in ("no", "false", 0, 1, None, [], {}):
            self.assertEqual(public_config({"show_tide": bad}), {}, repr(bad))

    def test_missing_means_nothing_is_said_and_so_the_tide_is_shown(self):
        self.assertNotIn("show_tide", public_config({"equipment_rental": True}))
        self.assertEqual(public_config(None), {})

    def test_it_sits_beside_the_other_settings_without_changing_them(self):
        raw = {"equipment_rental": True, "show_tide": False, "review_status": "unreviewed", "conditions_levels": ["star_1"], "stray": 1}
        got = public_config(raw, ["no_cert", "star_1"])
        self.assertEqual(got, {"equipment_rental": True, "show_tide": False, "conditions_levels": ["star_1"], "review_status": "unreviewed"})

    def test_it_reaches_the_catalog(self):
        self.assertEqual(catalog_item("x", "X", {"show_tide": False})["config"], {"show_tide": False})


if __name__ == "__main__":
    unittest.main()
