from datetime import date
import unittest

from pachislot_predictor.models import CalendarRule, EventObservation, ManagerChange, SeatObservation, StoreConfig
from pachislot_predictor.walk_forward import WalkForwardOptimizer


class WalkForwardTest(unittest.TestCase):
    def test_walk_forward_runs_with_rolling_window(self) -> None:
        store_configs = {
            "sample_store": StoreConfig(
                store_id="sample_store",
                display_name="サンプル店",
                calendar_rules=(
                    CalendarRule(
                        name="6のつく日",
                        event_type="old_event_day",
                        prior_strength=0.8,
                        condition={"day_of_month": [6, 16, 26]},
                    ),
                ),
            )
        }
        seat_observations = []
        diffs_by_day = {
            1: (500, 100),
            2: (700, -50),
            3: (400, 50),
            4: (300, -150),
            5: (900, 0),
            6: (1400, 200),
            7: (450, -100),
            8: (650, 100),
            9: (500, -200),
            10: (350, 50),
            11: (600, -150),
            12: (300, 50),
        }
        for day, (diff_101, diff_102) in diffs_by_day.items():
            seat_observations.extend(
                [
                    SeatObservation(
                        date=date(2026, 4, day),
                        store_id="sample_store",
                        seat_no="101",
                        machine_name="マイジャグラーV",
                        machine_type="a",
                        row_id="R1",
                        position_tags=frozenset({"corner"}),
                        games=6000 + day * 10,
                        diff=diff_101,
                        bb=25,
                        rb=22,
                        first_hits=12,
                    ),
                    SeatObservation(
                        date=date(2026, 4, day),
                        store_id="sample_store",
                        seat_no="102",
                        machine_name="マイジャグラーV",
                        machine_type="a",
                        row_id="R1",
                        games=5800 + day * 10,
                        diff=diff_102,
                        bb=22,
                        rb=18,
                        first_hits=10,
                    ),
                ]
            )

        optimizer = WalkForwardOptimizer(store_configs)
        summary, day_results, _ = optimizer.run(
            store_id="sample_store",
            evaluation_start=date(2026, 4, 8),
            evaluation_end=date(2026, 4, 12),
            seat_observations=seat_observations,
            event_observations=[],
            manager_changes=[],
            history_window_days=5,
            min_training_days=3,
        )
        self.assertGreater(summary.evaluated_days, 0)
        self.assertTrue(day_results)
        self.assertTrue(summary.profile_win_counts)


if __name__ == "__main__":
    unittest.main()
