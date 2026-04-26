from datetime import date
import unittest

from pachislot_predictor.backtest import BacktestEngine
from pachislot_predictor.models import EventObservation, ManagerChange, SeatObservation, StoreConfig, CalendarRule
from pachislot_predictor.scoring import Predictor


class PredictorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.store_configs = {
            "sample_store": StoreConfig(
                store_id="sample_store",
                display_name="サンプル店",
                calendar_rules=(
                    CalendarRule(
                        name="6のつく日",
                        event_type="old_event_day",
                        prior_strength=0.75,
                        condition={"day_of_month": [6, 16, 26]},
                    ),
                ),
                position_biases={"corner": 0.62},
            )
        }
        self.predictor = Predictor(self.store_configs)
        self.seat_observations = [
            SeatObservation(date=date(2026, 4, 1), store_id="sample_store", seat_no="101", machine_name="A機", machine_type="a", row_id="R1", position_tags=frozenset({"corner"}), games=6500, diff=1200, bb=28, rb=24, first_hits=12),
            SeatObservation(date=date(2026, 4, 1), store_id="sample_store", seat_no="102", machine_name="A機", machine_type="a", row_id="R1", games=6100, diff=900, bb=24, rb=20, first_hits=10),
            SeatObservation(date=date(2026, 4, 2), store_id="sample_store", seat_no="101", machine_name="A機", machine_type="a", row_id="R1", position_tags=frozenset({"corner"}), games=7000, diff=1500, bb=30, rb=28, first_hits=13),
            SeatObservation(date=date(2026, 4, 2), store_id="sample_store", seat_no="102", machine_name="A機", machine_type="a", row_id="R1", games=5800, diff=-300, bb=18, rb=17, first_hits=9),
            SeatObservation(date=date(2026, 4, 3), store_id="sample_store", seat_no="101", machine_name="A機", machine_type="a", row_id="R1", position_tags=frozenset({"corner"}), games=6400, diff=1100, bb=26, rb=23, first_hits=11),
            SeatObservation(date=date(2026, 4, 3), store_id="sample_store", seat_no="102", machine_name="A機", machine_type="a", row_id="R1", games=6000, diff=300, bb=21, rb=20, first_hits=10),
            SeatObservation(date=date(2026, 4, 4), store_id="sample_store", seat_no="101", machine_name="A機", machine_type="a", row_id="R1", position_tags=frozenset({"corner"}), games=6800, diff=1000, bb=25, rb=25, first_hits=12),
            SeatObservation(date=date(2026, 4, 4), store_id="sample_store", seat_no="102", machine_name="A機", machine_type="a", row_id="R1", games=6200, diff=500, bb=22, rb=21, first_hits=10),
            SeatObservation(date=date(2026, 4, 6), store_id="sample_store", seat_no="101", machine_name="A機", machine_type="a", row_id="R1", position_tags=frozenset({"corner"}), games=7100, diff=1800, bb=32, rb=29, first_hits=14),
            SeatObservation(date=date(2026, 4, 6), store_id="sample_store", seat_no="102", machine_name="A機", machine_type="a", row_id="R1", games=6300, diff=400, bb=22, rb=20, first_hits=9),
        ]
        self.event_observations = [
            EventObservation(
                date=date(2026, 4, 6),
                store_id="sample_store",
                event_type="old_event_day",
                event_name="6のつく日",
                intensity=0.8,
                confidence=0.9,
                machine_hint="A機",
            )
        ]
        self.manager_changes = [
            ManagerChange(
                store_id="sample_store",
                change_date=date(2026, 3, 1),
                change_type="店長就任",
                confidence=0.95,
            )
        ]

    def test_predict_day_returns_ranked_results(self) -> None:
        predictions = self.predictor.predict_day(
            store_id="sample_store",
            target_date=date(2026, 4, 6),
            seat_observations=self.seat_observations[:-2],
            event_observations=self.event_observations,
            manager_changes=self.manager_changes,
        )
        self.assertGreaterEqual(len(predictions), 2)
        self.assertGreaterEqual(predictions[0].total_score, predictions[1].total_score)

    def test_backtest_runs(self) -> None:
        engine = BacktestEngine(self.predictor)
        summary, details = engine.run(
            store_id="sample_store",
            start_date=date(2026, 4, 6),
            end_date=date(2026, 4, 6),
            seat_observations=self.seat_observations,
            event_observations=self.event_observations,
            manager_changes=self.manager_changes,
        )
        self.assertEqual(summary.evaluated_days, 1)
        self.assertIn(date(2026, 4, 6), details)


if __name__ == "__main__":
    unittest.main()
