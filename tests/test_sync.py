from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pachislot_predictor.config_loader import load_store_configs
from pachislot_predictor.models import StoreConfig
from pachislot_predictor.storage import append_event_observations, append_seat_observations
from pachislot_predictor.sync import (
    DailyPredictionService,
    MinRepoSeatCollector,
    PsDataCloudEventCollector,
    _derive_schedule_events,
    _extract_min_repo_report_urls,
    _parse_min_repo_all_page,
    _parse_slo_navi_detail_page,
    _schedule_event_matches,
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

PS_DATA_CLOUD_FIXTURE = """
<html>
  <body>
    <span class="event-name">旧イベント日(6のつく日)</span>
    <span class="event-name">月一特定日(毎月20日)</span>
    <span class="event-name">月一(店長就任日)</span>
    <span class="event-name">月一特定日(毎月21日)</span>
    <div class="report-posts-container">
      <h3>3/16 サンプル店 結果ページ</h3>
      <h3>3/21 サンプル店 結果ページ</h3>
    </div>
  </body>
</html>
"""

MIN_REPO_TAG_FIXTURE = """
<html>
  <body>
    <a href="https://min-repo.com/2269418/">2025/3/31(月)</a>
    <a href="https://min-repo.com/tag/sample/page/2/">2</a>
  </body>
</html>
"""

MIN_REPO_ALL_FIXTURE = """
<html>
  <body>
    <table>
      <tr><th>機種</th><th>台番</th><th>差枚</th><th>G数</th><th>出率</th></tr>
      <tr><td>L東京喰種</td><td>2001</td><td>-</td><td>7,978</td><td>-</td></tr>
      <tr><td>L東京喰種</td><td>2007</td><td>9,470</td><td>8,603</td><td>136.7%</td></tr>
      <tr><th>機種</th><th>台番</th><th>差枚</th><th>G数</th><th>出率</th></tr>
      <tr><td>スマスロ スーパーブラックジャック</td><td>2020</td><td>+4,410</td><td>3,815</td><td>138.5%</td></tr>
    </table>
  </body>
</html>
"""


class FakeHttpClient:
    def __init__(self, html: str) -> None:
        self.html = html

    def fetch(self, url: str, timeout: int = 20) -> str:
        return self.html


class RouteHttpClient:
    def __init__(self, routes: dict[str, str]) -> None:
        self.routes = routes

    def fetch(self, url: str, timeout: int = 20) -> str:
        return self.routes[url]


class SyncTest(unittest.TestCase):
    def test_parse_slo_navi_table(self) -> None:
        observations = _parse_slo_navi_detail_page(
            FIXTURE_HTML,
            store_id="sample_store",
            target_date=date(2026, 4, 10),
            source_url="https://example.com/data",
        )
        self.assertEqual(len(observations), 2)
        self.assertEqual(observations[0].seat_no, "101")
        self.assertEqual(observations[0].machine_type, "a")
        self.assertEqual(observations[1].machine_type, "at")

    def test_sync_and_predict_updates_csv(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            config_dir = root / "configs" / "stores"
            config_dir.mkdir(parents=True, exist_ok=True)
            (config_dir / "sample_store.json").write_text(
                """
{
  "store_id": "sample_store",
  "display_name": "サンプル店",
  "seat_sources": [{"type": "slo_navi", "hall_id": "99999"}],
  "event_sources": [{"type": "calendar_rules"}],
  "calendar_rules": [
    {
      "name": "6のつく日",
      "event_type": "old_event_day",
      "prior_strength": 0.8,
      "condition": { "day_of_month": [11] }
    }
  ]
}
                """.strip(),
                encoding="utf-8",
            )

            seat_csv = root / "seat_history.csv"
            event_csv = root / "event_history.csv"
            manager_csv = root / "manager_changes.csv"
            seat_csv.write_text(
                "date,store_id,seat_no,machine_name,machine_id,machine_type,floor_id,row_id,position_tags,games,diff,bb,rb,art,cz,first_hits,direct_hits,notes\n"
                "2026-04-09,sample_store,101,マイジャグラーV,,a,,,corner,6000,900,25,22,0,0,12,0,\n",
                encoding="utf-8",
            )
            event_csv.write_text(
                "date,store_id,event_type,event_name,intensity,confidence,machine_hint,tail_hint,block_hint,floor_hint,source_type,source_url,text_body\n",
                encoding="utf-8",
            )
            manager_csv.write_text(
                "store_id,change_date,change_type,confidence,evidence\n",
                encoding="utf-8",
            )

            service = DailyPredictionService(config_dir, http_client=FakeHttpClient(FIXTURE_HTML))
            result = service.sync_and_predict(
                store_id="sample_store",
                source_date=date(2026, 4, 10),
                seat_csv_path=seat_csv,
                event_csv_path=event_csv,
                manager_csv_path=manager_csv,
                history_window_days=30,
                top=5,
            )
            self.assertGreaterEqual(result.seat_rows_added, 2)
            self.assertGreaterEqual(result.event_rows_added, 1)
            self.assertEqual(result.next_prediction_date, date(2026, 4, 11))
            self.assertTrue(result.predictions)

    def test_parse_min_repo_all_table(self) -> None:
        observations = _parse_min_repo_all_page(
            MIN_REPO_ALL_FIXTURE,
            store_id="big_apple_akihabara",
            target_date=date(2025, 3, 31),
            source_url="https://min-repo.com/2269418/?kishu=all&sort=num",
        )
        self.assertEqual(len(observations), 3)
        self.assertEqual(observations[0].seat_no, "2001")
        self.assertEqual(observations[0].games, 7978)
        self.assertEqual(observations[0].diff, 0)
        self.assertIn("min_repo_diff_missing", observations[0].notes)
        self.assertEqual(observations[1].diff, 9470)
        self.assertEqual(observations[2].machine_type, "hybrid")

    def test_min_repo_collector_finds_report_by_date(self) -> None:
        routes = {
            "https://min-repo.com/tag/sample/": MIN_REPO_TAG_FIXTURE,
            "https://min-repo.com/tag/sample/page/2/": "<html></html>",
            "https://min-repo.com/2269418/?kishu=all&sort=num": MIN_REPO_ALL_FIXTURE,
        }
        config = StoreConfig(
            store_id="big_apple_akihabara",
            display_name="ビッグアップル秋葉原店",
            calendar_rules=(),
            seat_sources=(
                {
                    "type": "min_repo",
                    "tag_url": "https://min-repo.com/tag/sample/",
                    "max_pages": 2,
                },
            ),
        )
        report_urls = _extract_min_repo_report_urls(MIN_REPO_TAG_FIXTURE)
        self.assertEqual(report_urls[date(2025, 3, 31)], "https://min-repo.com/2269418/")
        observations = MinRepoSeatCollector(RouteHttpClient(routes)).collect(config, date(2025, 3, 31))
        self.assertEqual(len(observations), 3)
        self.assertEqual(observations[1].seat_no, "2007")

    def test_derive_schedule_events(self) -> None:
        events = _derive_schedule_events(
            ["旧イベント日(6のつく日)", "月一特定日(毎月20日)", "月一(店長就任日)", "月一特定日(毎月21日)"]
        )
        names = {event.event_name for event in events}
        self.assertIn("旧イベント日(6のつく日)", names)
        self.assertIn("月一特定日(毎月20日)", names)
        self.assertIn("月一(店長就任日)", names)
        manager_event = next(event for event in events if event.event_name == "月一(店長就任日)")
        self.assertEqual(manager_event.event_type, "manager_day")
        self.assertTrue(_schedule_event_matches(manager_event, date(2026, 3, 21)))

    def test_ps_datacloud_collector_collects_schedule_and_report_events(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            config_dir = root / "configs" / "stores"
            config_dir.mkdir(parents=True, exist_ok=True)
            (config_dir / "sample_store.json").write_text(
                """
{
  "store_id": "sample_store",
  "display_name": "サンプル店",
  "event_sources": [
    {"type": "ps_datacloud_schedule", "url": "https://example.com/sample"}
  ],
  "calendar_rules": []
}
                """.strip(),
                encoding="utf-8",
            )
            store_config = load_store_configs(config_dir)["sample_store"]
            collector = PsDataCloudEventCollector(http_client=FakeHttpClient(PS_DATA_CLOUD_FIXTURE))
            march_16 = collector.collect(store_config, date(2026, 3, 16))
            march_21 = collector.collect(store_config, date(2026, 3, 21))
            march_20 = collector.collect(store_config, date(2026, 3, 20))
            self.assertTrue(any(item.event_type == "old_event_day" for item in march_16))
            self.assertTrue(any(item.event_type == "media_coverage" for item in march_16))
            self.assertTrue(any(item.event_type == "manager_day" for item in march_21))
            self.assertTrue(any(item.event_type == "monthly_feature_day" for item in march_20))

    def test_calendar_rules_can_be_scoring_only(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            config_dir = root / "configs" / "stores"
            config_dir.mkdir(parents=True, exist_ok=True)
            (config_dir / "sample_store.json").write_text(
                """
{
  "store_id": "sample_store",
  "display_name": "sample",
  "event_sources": [{"type": "calendar_rules"}],
  "calendar_rules": [
    {
      "name": "persisted_rule",
      "event_type": "old_event_day",
      "prior_strength": 0.8,
      "condition": { "day_of_month": [11] }
    },
    {
      "name": "scoring_only_rule",
      "event_type": "monthly_feature_day",
      "prior_strength": 0.9,
      "persist_in_events": false,
      "condition": { "day_of_month": [11] }
    }
  ]
}
                """.strip(),
                encoding="utf-8",
            )
            store_config = load_store_configs(config_dir)["sample_store"]
            service = DailyPredictionService(config_dir, http_client=FakeHttpClient(FIXTURE_HTML))
            events = service.calendar_collector.collect(store_config, date(2026, 4, 11))
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0].event_name, "persisted_rule")


if __name__ == "__main__":
    unittest.main()
