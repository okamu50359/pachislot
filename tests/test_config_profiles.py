import unittest

from pachislot_predictor.config_loader import load_store_configs
from pachislot_predictor.weights import profile_by_name


class ConfigProfileTest(unittest.TestCase):
    def test_tuned_store_profiles_are_available(self) -> None:
        configs = load_store_configs("configs/stores")

        for store_id in ("island_akihabara", "espace_akihabara", "maruhan_toho_shinjuku"):
            profile = profile_by_name(configs[store_id].preferred_weight_profile)
            self.assertEqual(profile.name, configs[store_id].preferred_weight_profile)
            self.assertGreater(configs[store_id].preferred_history_window_days, 0)

    def test_diversity_penalty_strength_is_loaded(self) -> None:
        configs = load_store_configs("configs/stores")

        self.assertEqual(configs["island_akihabara"].diversity_penalty_strength, 0.0)
        self.assertEqual(configs["espace_akihabara"].diversity_penalty_strength, 1.0)
        self.assertEqual(configs["maruhan_toho_shinjuku"].diversity_penalty_strength, 1.25)


if __name__ == "__main__":
    unittest.main()
