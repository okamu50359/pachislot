import unittest

from pachislot_predictor.machine_profiles import (
    answer_heuristics,
    load_machine_setting_profiles,
    machine_setting_profile,
    required_games,
)


class MachineProfileTest(unittest.TestCase):
    def test_loads_machine_setting_profiles(self) -> None:
        profiles = load_machine_setting_profiles()
        self.assertGreaterEqual(len(profiles), 10)
        profile_ids = {profile.profile_id for profile in profiles}
        self.assertIn("juggler_series", profile_ids)
        self.assertIn("tokyo_ghoul", profile_ids)

    def test_matches_machine_name_by_pattern(self) -> None:
        profile = machine_setting_profile("L東京喰種", "at")
        self.assertEqual(profile.profile_id, "tokyo_ghoul")
        self.assertEqual(profile.machine_type, "at")
        self.assertGreater(profile.metric_weights["first_hits"], profile.metric_weights["diff"])

    def test_default_answer_heuristics_remain_type_based(self) -> None:
        heuristics = answer_heuristics("a")
        self.assertGreater(heuristics["rb"], heuristics["bb"])
        self.assertEqual(required_games("a"), 5000)


if __name__ == "__main__":
    unittest.main()
