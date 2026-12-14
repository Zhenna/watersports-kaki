import unittest

from services.levels import (DEFAULT_KEYS, DEFAULT_LEVELS, EXTRA_KEYS, KNOWN_KEYS, MAX_HINT, SAILING_KEYS, default_level, is_custom,
                             level_hint_for, level_keys, levels_for)

KAYAK = [
    {"key": "no_cert", "label": "No certificate", "learner": True},
    {"key": "star_1", "label": "1 Star"},
    {"key": "star_2", "label": "2 Star"},
    {"key": "star_3_plus", "label": "3 Star and above"},
]


class Defaults(unittest.TestCase):
    def test_no_levels_in_the_config_means_the_four_it_always_had(self):
        for cfg in ({}, {"wind_dependent": True}, None, "x", 5, []):
            self.assertEqual(level_keys(cfg), ["never_tried", "beginner", "intermediate", "advanced"], cfg)

    def test_only_never_tried_is_the_learner_level_by_default(self):
        self.assertEqual([l["key"] for l in levels_for({}) if l["learner"]], ["never_tried"])

    def test_the_default_first_choice_is_beginner_as_before(self):
        self.assertEqual(default_level(levels_for({})), "beginner")

    def test_a_returned_list_is_a_copy(self):
        levels_for({})[0]["label"] = "changed"
        self.assertEqual(levels_for({})[0]["label"], "Never tried")
        self.assertEqual(DEFAULT_LEVELS[0]["label"], "Never tried")


class Custom(unittest.TestCase):
    def test_kayak_levels_are_read_in_order(self):
        got = levels_for({"wind_dependent": True, "levels": KAYAK})
        self.assertEqual([l["key"] for l in got], ["no_cert", "star_1", "star_2", "star_3_plus"])
        self.assertEqual([l["learner"] for l in got], [True, False, False, False])
        self.assertEqual(got[3]["label"], "3 Star and above")

    def test_the_default_for_kayak_is_one_star_not_the_learner_level(self):
        self.assertEqual(default_level(levels_for({"levels": KAYAK})), "star_1")

    def test_a_custom_list_does_not_include_the_old_four(self):
        self.assertNotIn("beginner", level_keys({"levels": KAYAK}))

    def test_is_custom(self):
        self.assertTrue(is_custom({"levels": KAYAK}))
        self.assertTrue(is_custom({"levels": "x"}))
        self.assertFalse(is_custom({}))
        self.assertFalse(is_custom(None))

    def test_labels_are_tidied(self):
        got = levels_for({"levels": [{"key": "a1", "label": "  Two   words "}]})
        self.assertEqual(got[0]["label"], "Two words")


class FailClosed(unittest.TestCase):
    def check_none(self, levels):
        self.assertEqual(levels_for({"levels": levels}), [], levels)

    def test_a_present_but_bad_list_means_no_levels_not_the_old_four(self):
        for bad in ("x", 5, None, {}, [], [None], ["star_1"], [5], [{"label": "x"}], [{"key": "x"}]):
            self.check_none(bad)

    def test_bad_keys(self):
        for key in ("Star_1", "1star", "star-1", "star 1", "", "x" * 21, "../x", None, 5, "a b"):
            self.check_none([{"key": key, "label": "L"}])

    def test_bad_labels(self):
        for label in ("", "   ", "x" * 41, "a\x00b", None, 5):
            self.check_none([{"key": "ok", "label": label}])

    def test_duplicate_keys(self):
        self.check_none([{"key": "a", "label": "A"}, {"key": "a", "label": "B"}])

    def test_learner_must_be_a_true_or_false(self):
        for v in ("yes", 1, None, "true"):
            self.check_none([{"key": "a", "label": "A", "learner": v}])

    def test_too_many_levels(self):
        self.check_none([{"key": f"l{i}", "label": "L"} for i in range(9)])

    def test_one_bad_item_spoils_the_whole_list(self):
        self.check_none(KAYAK + [{"key": "Bad Key", "label": "x"}])

    def test_default_level_of_nothing_is_none(self):
        self.assertIsNone(default_level([]))


class Hint(unittest.TestCase):
    def test_a_short_plain_line_is_kept_and_tidied(self):
        self.assertEqual(level_hint_for({"level_hint": "  No certification   means open-deck. "}), "No certification means open-deck.")
        self.assertEqual(level_hint_for({"level_hint": "one\nline"}), "one line")      # a line break becomes a space, as in a label

    def test_anything_else_is_dropped_never_shown(self):
        for bad in (None, 5, [], {}, "", "   ", "x" * (MAX_HINT + 1), "a\x00b"):
            self.assertIsNone(level_hint_for({"level_hint": bad}), repr(bad))
        for cfg in (None, "x", 5, [], {}, {"levels": []}):
            self.assertIsNone(level_hint_for(cfg), repr(cfg))

    def test_the_longest_allowed_line_is_kept(self):
        self.assertEqual(level_hint_for({"level_hint": "x" * MAX_HINT}), "x" * MAX_HINT)


class KnownKeys(unittest.TestCase):
    def test_known_keys_cover_the_old_four_and_the_kayak_keys(self):
        self.assertEqual(set(KNOWN_KEYS), set(DEFAULT_KEYS) | set(EXTRA_KEYS) | set(SAILING_KEYS))
        self.assertEqual(EXTRA_KEYS, tuple(l["key"] for l in KAYAK))
        self.assertEqual(len(set(KNOWN_KEYS)), len(KNOWN_KEYS))


if __name__ == "__main__":
    unittest.main()


class LevelPhrase(unittest.TestCase):
    def test_a_dinghy_grade_reads_level_first_and_other_levels_name_the_sport(self):
        from services.levels import level_phrase
        sailing = {"levels": [{"key": "no_cert", "label": "No certification", "learner": True},
                              {"key": "dinghy_1", "label": "Dinghy Level 1"}, {"key": "dinghy_2", "label": "Dinghy Level 2"}]}
        self.assertEqual(level_phrase(sailing, "dinghy_1", "Sailing"), "Level 1 dinghy")
        self.assertEqual(level_phrase(sailing, "dinghy_2", "Sailing"), "Level 2 dinghy")
        self.assertEqual(level_phrase(sailing, "no_cert", "Sailing"), "No certification sailing")
        self.assertEqual(level_phrase({"levels": KAYAK}, "star_2", "Kayaking"), "2 Star kayaking")

    def test_the_original_four_and_unknown_levels_keep_the_old_sentences(self):
        from services.levels import level_phrase
        self.assertIsNone(level_phrase({}, "beginner", "Windsurfing"))
        self.assertIsNone(level_phrase(None, "beginner", "Windsurfing"))
        self.assertIsNone(level_phrase({"levels": KAYAK}, "star_9", "Kayaking"))
