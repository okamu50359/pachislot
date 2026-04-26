from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pachislot_predictor.free_ops import (
    build_daily_refresh_plan,
    daily_refresh_summary_payload,
    run_daily_refresh,
)


FIXTURE_HTML = """
<html>
  <body>
    <table>
      <tr><th>機種名</th><th>台番号</th><th>G数</th><th>差枚</th><th>BB</th><th>RB</th><th>ART</th></tr>
      <tr><td>マイジャグラーV</td><td>101</td><td>6500</td><td>+1200</td><td>28</td><td>24</td><td>0</td></tr>
      <tr><td>L東京喰種</td><td>102</td><td>4200</td><td>-300</td><td>0</td><td>8</td><td>21</td></tr>
      <tr><td>平均</td><td></td><td>5350</td><td>+450</td><td>14</td><td>16</td><td>10</td></tr>
    </table>
  </body>
</html>
"""


class FakeHttpClient:
    def fetch(self, url: str, timeout: int = 20) -> str:
        return FIXTURE_HTML


class FreeOpsTest(unittest.TestCase):
    def test_build_daily_refresh_plan_uses_lagged_trailing_window(self) -> None:
        plan = build_daily_refresh_plan(
            as_of_date=date(2026, 4, 26),
            source_lag_days=1,
            sync_window_days=3,
        )
        self.assertEqual(plan.sync_start_date, date(2026, 4, 23))
        self.assertEqual(plan.sync_end_date, date(2026, 4, 25))

    def test_run_daily_refresh_exports_payload(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            config_dir = root / "configs" / "stores"
            config_dir.mkdir(parents=True, exist_ok=True)
            (config_dir / "sample_store.json").write_text(
                """
{
  "store_id": "sample_store",
  "display_name": "Sample Store",
  "seat_sources": [{"type": "slo_navi", "hall_id": "99999"}],
  "calendar_rules": [
    {
      "name": "old event",
      "event_type": "old_event_day",
      "prior_strength": 0.8,
      "condition": { "day_of_month": [11] }
    }
  ]
}
                """.strip(),
                encoding="utf-8",
            )
            manager_csv = root / "manager_changes.csv"
            manager_csv.write_text(
                "store_id,change_date,change_type,confidence,evidence\n",
                encoding="utf-8",
            )

            result = run_daily_refresh(
                config_dir=config_dir,
                output_path=root / "payload.json",
                as_of_date=date(2026, 4, 11),
                source_lag_days=1,
                sync_window_days=2,
                seat_data_dir=root / "batch_seats",
                event_data_dir=root / "batch_events",
                manager_data=manager_csv,
                top=5,
                http_client=FakeHttpClient(),
            )

            self.assertEqual(result.ready_store_ids, ("sample_store",))
            self.assertTrue((root / "payload.json").exists())
            self.assertTrue((root / "batch_seats" / "sample_store.csv").exists())
            summary = daily_refresh_summary_payload(result)
            self.assertEqual(summary["sync_end_date"], "2026-04-10")
            self.assertEqual(summary["ready_store_ids"], ["sample_store"])


if __name__ == "__main__":
    unittest.main()
