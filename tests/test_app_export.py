from datetime import date
import unittest

from pachislot_predictor.app_export import build_app_payload
from pachislot_predictor.models import CalendarRule, SeatObservation, StoreConfig


class AppExportTest(unittest.TestCase):
    def test_build_app_payload_includes_ready_store_predictions(self) -> None:
        config = StoreConfig(
            store_id="sample_store",
            display_name="サンプル店",
            calendar_rules=(
                CalendarRule(
                    name="6の日",
                    event_type="old_event_day",
                    prior_strength=0.75,
                    condition={"day_of_month": [6, 16, 26]},
                ),
            ),
            preferred_weight_profile="machine_heavy",
            preferred_history_window_days=30,
        )
        records = [
            SeatObservation(date=date(2026, 4, 1), store_id="sample_store", seat_no="101", machine_name="A機種", machine_type="a", games=6200, diff=800, bb=25, rb=24),
            SeatObservation(date=date(2026, 4, 1), store_id="sample_store", seat_no="102", machine_name="A機種", machine_type="a", games=5700, diff=-200, bb=18, rb=17),
            SeatObservation(date=date(2026, 4, 2), store_id="sample_store", seat_no="101", machine_name="A機種", machine_type="a", games=6500, diff=1000, bb=27, rb=26),
            SeatObservation(date=date(2026, 4, 2), store_id="sample_store", seat_no="102", machine_name="A機種", machine_type="a", games=5900, diff=300, bb=21, rb=20),
        ]

        payload = build_app_payload(
            store_configs={"sample_store": config},
            seat_data_dir="missing",
            event_data_dir="missing",
            manager_data="missing.csv",
            top=5,
        )
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["stores"][0]["status"], "no_seat_data")

        from pachislot_predictor import app_export

        store_payload = app_export._store_payload(
            config=config,
            predictor=app_export.Predictor({"sample_store": config}),
            store_records=records,
            event_observations=[],
            manager_changes=[],
            top=5,
        )
        self.assertEqual(store_payload["status"], "ready")
        self.assertEqual(store_payload["target_date"], "2026-04-03")
        self.assertGreaterEqual(len(store_payload["predictions"]), 1)


if __name__ == "__main__":
    unittest.main()
