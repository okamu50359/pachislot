from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pachislot_predictor.runtime_bundle import create_runtime_bundle, restore_runtime_bundle


class RuntimeBundleTest(unittest.TestCase):
    def test_bundle_round_trip_preserves_csvs(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            seat_dir = root / "seats"
            event_dir = root / "events"
            seat_dir.mkdir(parents=True, exist_ok=True)
            event_dir.mkdir(parents=True, exist_ok=True)
            (seat_dir / "island_akihabara.csv").write_text("seat-data", encoding="utf-8")
            (event_dir / "island_akihabara.csv").write_text("event-data", encoding="utf-8")

            archive_path = root / "runtime_state.zip"
            bundle = create_runtime_bundle(
                output_path=archive_path,
                seat_data_dir=seat_dir,
                event_data_dir=event_dir,
            )
            self.assertEqual(len(bundle.member_names), 2)

            restored_seat_dir = root / "restored_seats"
            restored_event_dir = root / "restored_events"
            restore = restore_runtime_bundle(
                input_path=archive_path,
                seat_data_dir=restored_seat_dir,
                event_data_dir=restored_event_dir,
            )

            self.assertEqual(len(restore.restored_files), 2)
            self.assertEqual(
                (restored_seat_dir / "island_akihabara.csv").read_text(encoding="utf-8"),
                "seat-data",
            )
            self.assertEqual(
                (restored_event_dir / "island_akihabara.csv").read_text(encoding="utf-8"),
                "event-data",
            )


if __name__ == "__main__":
    unittest.main()
