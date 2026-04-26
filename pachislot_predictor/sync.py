from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from .calendar_rules import rule_matches
from .config_loader import load_store_configs
from .data_loader import load_event_observations, load_manager_changes, load_seat_observations
from .html_utils import extract_tables, strip_html
from .models import EventObservation, Prediction, SeatObservation, StoreConfig
from .scoring import Predictor
from .storage import append_event_observations, append_seat_observations


@dataclass(frozen=True)
class SyncResult:
    seat_rows_added: int
    event_rows_added: int
    next_prediction_date: date
    predictions: list[Prediction]


@dataclass(frozen=True)
class RangeSyncResult:
    seat_rows_added: int
    event_rows_added: int
    processed_dates: int


class HttpTextClient:
    def fetch(self, url: str, timeout: int = 20) -> str:
        request = Request(url, headers={"User-Agent": "Mozilla/5.0 PachislotPredictor/0.1"})
        with urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="ignore")


class SloNaviSeatCollector:
    def __init__(self, http_client: HttpTextClient | None = None):
        self.http_client = http_client or HttpTextClient()

    def collect(self, store_config: StoreConfig, target_date: date) -> list[SeatObservation]:
        observations: list[SeatObservation] = []
        for source in store_config.seat_sources:
            if source.get("type") != "slo_navi":
                continue
            hall_id = str(source["hall_id"])
            url = f"https://slo-navi.com/data/{target_date.isoformat()}-{hall_id}/"
            try:
                html = self.http_client.fetch(url)
            except (HTTPError, URLError):
                continue
            observations.extend(_parse_slo_navi_detail_page(html, store_config.store_id, target_date, url))
        return observations


class MinRepoSeatCollector:
    def __init__(self, http_client: HttpTextClient | None = None):
        self.http_client = http_client or HttpTextClient()
        self._report_url_cache: dict[str, dict[date, str]] = {}

    def collect(self, store_config: StoreConfig, target_date: date) -> list[SeatObservation]:
        observations: list[SeatObservation] = []
        for source in store_config.seat_sources:
            if source.get("type") != "min_repo":
                continue
            tag_url = str(source["tag_url"])
            max_pages = int(source.get("max_pages", 5))
            report_urls = self._load_report_urls(tag_url, max_pages)
            report_url = report_urls.get(target_date)
            if not report_url:
                continue
            url = f"{report_url.rstrip('/')}/?kishu=all&sort=num"
            try:
                html = self.http_client.fetch(url)
            except (HTTPError, URLError):
                continue
            observations.extend(_parse_min_repo_all_page(html, store_config.store_id, target_date, url))
        return observations

    def _load_report_urls(self, tag_url: str, max_pages: int) -> dict[date, str]:
        cache_key = f"{tag_url}|{max_pages}"
        if cache_key in self._report_url_cache:
            return self._report_url_cache[cache_key]

        try:
            first_html = self.http_client.fetch(tag_url)
        except (HTTPError, URLError):
            self._report_url_cache[cache_key] = {}
            return {}

        html_by_url = {tag_url: first_html}
        page_urls = _extract_min_repo_page_urls(first_html, tag_url, max_pages)
        for page_url in page_urls:
            if page_url in html_by_url:
                continue
            try:
                html_by_url[page_url] = self.http_client.fetch(page_url)
            except (HTTPError, URLError):
                continue

        report_urls: dict[date, str] = {}
        for html in html_by_url.values():
            report_urls.update(_extract_min_repo_report_urls(html))
        self._report_url_cache[cache_key] = report_urls
        return report_urls


class SeatDataCollector:
    def __init__(self, http_client: HttpTextClient | None = None):
        self.slo_navi_collector = SloNaviSeatCollector(http_client)
        self.min_repo_collector = MinRepoSeatCollector(http_client)

    def collect(self, store_config: StoreConfig, target_date: date) -> list[SeatObservation]:
        observations: list[SeatObservation] = []
        observations.extend(self.slo_navi_collector.collect(store_config, target_date))
        observations.extend(self.min_repo_collector.collect(store_config, target_date))
        return observations


class CalendarEventCollector:
    def collect(self, store_config: StoreConfig, target_date: date) -> list[EventObservation]:
        observations: list[EventObservation] = []
        for rule in store_config.calendar_rules:
            if not rule.persist_in_events:
                continue
            if not rule_matches(target_date, rule):
                continue
            observations.append(
                EventObservation(
                    date=target_date,
                    store_id=store_config.store_id,
                    event_type=rule.event_type,
                    event_name=rule.name,
                    intensity=rule.prior_strength,
                    confidence=0.85,
                    source_type="calendar_rules",
                    text_body=f"{store_config.display_name} {rule.name}",
                )
            )
        return observations


@dataclass(frozen=True)
class ParsedScheduleEvent:
    event_name: str
    event_type: str
    intensity: float
    match_kind: str
    match_value: object


class PsDataCloudEventCollector:
    def __init__(self, http_client: HttpTextClient | None = None):
        self.http_client = http_client or HttpTextClient()
        self._cache: dict[str, tuple[list[ParsedScheduleEvent], set[tuple[int, int]]]] = {}

    def collect(self, store_config: StoreConfig, target_date: date) -> list[EventObservation]:
        observations: list[EventObservation] = []
        for source in store_config.event_sources:
            if source.get("type") != "ps_datacloud_schedule":
                continue
            url = str(source["url"])
            parsed_events, report_dates = self._load_schedule(url)

            for event in parsed_events:
                if not _schedule_event_matches(event, target_date):
                    continue
                observations.append(
                    EventObservation(
                        date=target_date,
                        store_id=store_config.store_id,
                        event_type=event.event_type,
                        event_name=event.event_name,
                        intensity=event.intensity,
                        confidence=0.78,
                        source_type="ps_datacloud_schedule",
                        source_url=url,
                        text_body=event.event_name,
                    )
                )

            if (target_date.month, target_date.day) in report_dates:
                observations.append(
                    EventObservation(
                        date=target_date,
                        store_id=store_config.store_id,
                        event_type="media_coverage",
                        event_name="ps_datacloud_report",
                        intensity=0.74,
                        confidence=0.85,
                        source_type="ps_datacloud_report",
                        source_url=url,
                        text_body=f"{store_config.display_name} 結果ページ",
                    )
                )
        return observations

    def _load_schedule(self, url: str) -> tuple[list[ParsedScheduleEvent], set[tuple[int, int]]]:
        if url in self._cache:
            return self._cache[url]

        try:
            html = self.http_client.fetch(url)
        except (HTTPError, URLError):
            self._cache[url] = ([], set())
            return self._cache[url]

        event_names = re.findall(r'<span class="event-name">([^<]+)</span>', html)
        report_titles = re.findall(r"<h3>([^<]+)</h3>", html)
        parsed_events = _derive_schedule_events(event_names)
        report_dates = _extract_report_dates(report_titles)
        self._cache[url] = (parsed_events, report_dates)
        return self._cache[url]


class DailyPredictionService:
    def __init__(
        self,
        config_dir: str | Path,
        http_client: HttpTextClient | None = None,
    ):
        self.store_configs = load_store_configs(config_dir)
        self.http_client = http_client or HttpTextClient()
        self.seat_collector = SeatDataCollector(self.http_client)
        self.calendar_collector = CalendarEventCollector()
        self.ps_datacloud_collector = PsDataCloudEventCollector(self.http_client)

    def sync_and_predict(
        self,
        store_id: str,
        source_date: date,
        seat_csv_path: str | Path,
        event_csv_path: str | Path,
        manager_csv_path: str | Path,
        history_window_days: int = 0,
        top: int = 10,
    ) -> SyncResult:
        if store_id not in self.store_configs:
            raise KeyError(f"Unknown store_id: {store_id}")

        store_config = self.store_configs[store_id]
        next_prediction_date = source_date + timedelta(days=1)

        seat_observations = self.seat_collector.collect(store_config, source_date)
        event_observations = []
        event_observations.extend(self.calendar_collector.collect(store_config, next_prediction_date))
        event_observations.extend(self.ps_datacloud_collector.collect(store_config, next_prediction_date))

        seat_rows_added = append_seat_observations(seat_csv_path, seat_observations)
        event_rows_added = append_event_observations(event_csv_path, event_observations)

        loaded_seats = load_seat_observations(seat_csv_path)
        loaded_events = load_event_observations(event_csv_path)
        loaded_manager_changes = load_manager_changes(manager_csv_path)
        predictions = Predictor(self.store_configs).predict_day(
            store_id=store_id,
            target_date=next_prediction_date,
            seat_observations=loaded_seats,
            event_observations=loaded_events,
            manager_changes=loaded_manager_changes,
            history_window_days=history_window_days,
        )[:top]

        return SyncResult(
            seat_rows_added=seat_rows_added,
            event_rows_added=event_rows_added,
            next_prediction_date=next_prediction_date,
            predictions=predictions,
        )

    def sync_range(
        self,
        store_id: str,
        start_date: date,
        end_date: date,
        seat_csv_path: str | Path,
        event_csv_path: str | Path,
    ) -> RangeSyncResult:
        if store_id not in self.store_configs:
            raise KeyError(f"Unknown store_id: {store_id}")

        store_config = self.store_configs[store_id]
        seat_rows_added = 0
        event_rows_added = 0
        processed_dates = 0
        current_date = start_date
        while current_date <= end_date:
            seat_rows_added += append_seat_observations(
                seat_csv_path,
                self.seat_collector.collect(store_config, current_date),
            )
            daily_events: list[EventObservation] = []
            daily_events.extend(self.calendar_collector.collect(store_config, current_date))
            daily_events.extend(self.ps_datacloud_collector.collect(store_config, current_date))
            event_rows_added += append_event_observations(event_csv_path, daily_events)
            processed_dates += 1
            current_date += timedelta(days=1)

        return RangeSyncResult(
            seat_rows_added=seat_rows_added,
            event_rows_added=event_rows_added,
            processed_dates=processed_dates,
        )


def _parse_slo_navi_detail_page(
    html: str,
    store_id: str,
    target_date: date,
    source_url: str,
) -> list[SeatObservation]:
    tables = extract_tables(html)
    observations: list[SeatObservation] = []
    for table in tables:
        header = _header_index(table)
        if not header:
            continue
        for row in table[1:]:
            if len(row) < len(header):
                continue
            machine_name = row[header["機種名"]].strip()
            if not machine_name or machine_name in {"平均", "合計"}:
                continue
            seat_no = row[header["台番号"]].strip()
            if not seat_no:
                continue
            observations.append(
                SeatObservation(
                    date=target_date,
                    store_id=store_id,
                    seat_no=seat_no,
                    machine_name=machine_name,
                    machine_type=_infer_machine_type(machine_name),
                    games=_parse_int(row, header, "G数"),
                    diff=_parse_signed_number(row[header["差枚"]]),
                    bb=_parse_int(row, header, "BB"),
                    rb=_parse_int(row, header, "RB"),
                    art=_parse_optional_metric(row, header, ("ART", "AT")),
                    cz=_parse_optional_metric(row, header, ("CZ",)),
                    first_hits=_parse_optional_metric(row, header, ("初当たり", "初当り")),
                    direct_hits=_parse_optional_metric(row, header, ("直撃", "AT直撃")),
                    notes=f"source={source_url}",
                )
            )
    return observations


def _parse_min_repo_all_page(
    html: str,
    store_id: str,
    target_date: date,
    source_url: str,
) -> list[SeatObservation]:
    observations: list[SeatObservation] = []
    for table in extract_tables(html):
        header: dict[str, int] = {}
        for row in table:
            if {"機種", "台番", "差枚", "G数"}.issubset(set(row)):
                header = {name: row.index(name) for name in row}
                continue
            if not header or len(row) <= max(header.values()):
                continue
            machine_name = row[header["機種"]].strip()
            seat_no = row[header["台番"]].strip()
            if not machine_name or machine_name == "機種" or not seat_no:
                continue

            raw_diff = row[header["差枚"]].strip()
            notes = f"source={source_url}"
            if raw_diff in {"", "-", "---"}:
                notes += ";min_repo_diff_missing"

            observations.append(
                SeatObservation(
                    date=target_date,
                    store_id=store_id,
                    seat_no=seat_no,
                    machine_name=machine_name,
                    machine_type=_infer_machine_type(machine_name),
                    games=_parse_min_repo_number(row[header["G数"]]),
                    diff=_parse_min_repo_number(raw_diff),
                    notes=notes,
                )
            )
    return observations


def _extract_min_repo_page_urls(html: str, tag_url: str, max_pages: int) -> list[str]:
    page_urls: set[str] = set()
    for match in re.finditer(r'href="([^"]+/page/(\d+)/)"', html):
        page_number = int(match.group(2))
        if page_number <= max_pages:
            page_urls.add(urljoin(tag_url, match.group(1)))
    return sorted(page_urls)


def _extract_min_repo_report_urls(html: str) -> dict[date, str]:
    report_urls: dict[date, str] = {}
    pattern = re.compile(
        r'<a[^>]+href="(https://min-repo\.com/\d+/)"[^>]*>\s*'
        r'(\d{4})/(\d{1,2})/(\d{1,2})',
        re.IGNORECASE,
    )
    for match in pattern.finditer(html):
        report_date = date(int(match.group(2)), int(match.group(3)), int(match.group(4)))
        report_urls.setdefault(report_date, match.group(1))
    return report_urls


def _parse_min_repo_number(raw: str) -> int:
    cleaned = raw.replace(",", "").replace("+", "").strip()
    if cleaned in {"", "-", "---"}:
        return 0
    cleaned = re.sub(r"[^\d-]", "", cleaned)
    if cleaned in {"", "-"}:
        return 0
    return int(cleaned)


def _header_index(table: list[list[str]]) -> dict[str, int]:
    for row in table:
        if {"機種名", "台番号", "G数", "差枚"}.issubset(set(row)):
            return {name: row.index(name) for name in row}
    return {}


def _parse_int(row: list[str], header: dict[str, int], key: str) -> int:
    value = row[header[key]]
    return int(re.sub(r"[^\d]", "", value) or "0")


def _parse_signed_number(raw: str) -> int:
    cleaned = raw.replace(",", "").strip()
    if not cleaned or cleaned == "-":
        return 0
    return int(cleaned.replace("+", ""))


def _parse_optional_metric(row: list[str], header: dict[str, int], names: tuple[str, ...]) -> int:
    for name in names:
        if name in header:
            return _parse_int(row, header, name)
    return 0


def _infer_machine_type(machine_name: str) -> str:
    lowered = machine_name.lower()
    if any(token in machine_name for token in ("ジャグラー", "ハナビ", "バーサス", "クランキー", "ディスクアップ")):
        return "a"
    if "bt" in lowered or "ボーナストリガー" in machine_name:
        return "bt"
    if any(token in machine_name for token in ("モンキーターン", "北斗", "ヴァルヴレイヴ", "からくり", "喰種", "炎炎", "乙女")):
        return "at"
    return "hybrid"


def _derive_schedule_events(event_names: list[str]) -> list[ParsedScheduleEvent]:
    unique_names = []
    seen = set()
    for name in event_names:
        name = name.strip()
        if not name or name in seen:
            continue
        unique_names.append(name)
        seen.add(name)

    explicit_day_values: list[int] = []
    explicit_day_by_index: dict[int, int] = {}
    for index, name in enumerate(unique_names):
        match = re.search(r"毎月(\d{1,2})日", name)
        if match:
            day_value = int(match.group(1))
            explicit_day_values.append(day_value)
            explicit_day_by_index[index] = day_value

    parsed: list[ParsedScheduleEvent] = []
    for index, name in enumerate(unique_names):
        lower_name = name.lower()
        if match := re.search(r"毎月(\d{1,2})日", name):
            day_value = int(match.group(1))
            event_type = "monthly_feature_day"
            intensity = 0.72
            if "店長就任" in name:
                event_type = "manager_day"
                intensity = 0.84
            parsed.append(
                ParsedScheduleEvent(
                    event_name=name,
                    event_type=event_type,
                    intensity=intensity,
                    match_kind="day_of_month",
                    match_value=day_value,
                )
            )
            continue

        if match := re.search(r"(\d)のつく日", name):
            tail = int(match.group(1))
            parsed.append(
                ParsedScheduleEvent(
                    event_name=name,
                    event_type="old_event_day",
                    intensity=0.76,
                    match_kind="day_suffix",
                    match_value=tail,
                )
            )
            continue

        if match := re.search(r"(\d{1,2})日", name):
            day_value = int(match.group(1))
            parsed.append(
                ParsedScheduleEvent(
                    event_name=name,
                    event_type="old_event_day" if "旧イベント" in name else "monthly_feature_day",
                    intensity=0.68 if "旧イベント" in name else 0.70,
                    match_kind="day_of_month",
                    match_value=day_value,
                )
            )
            continue

        if "月末" in name:
            parsed.append(
                ParsedScheduleEvent(
                    event_name=name,
                    event_type="monthly_feature_day",
                    intensity=0.74,
                    match_kind="last_day_of_month",
                    match_value=True,
                )
            )
            continue

        if "ゾロ目" in name:
            parsed.append(
                ParsedScheduleEvent(
                    event_name=name,
                    event_type="old_event_day",
                    intensity=0.70,
                    match_kind="month_day_equal",
                    match_value=True,
                )
            )
            continue

        if "店長就任" in name and explicit_day_values:
            resolved_day = _nearest_explicit_day(index, explicit_day_by_index, explicit_day_values[0])
            parsed.append(
                ParsedScheduleEvent(
                    event_name=name,
                    event_type="manager_day",
                    intensity=0.84,
                    match_kind="day_of_month",
                    match_value=resolved_day,
                )
            )
            continue

        if "周年" in name and (match := re.search(r"(\d{1,2})/(\d{1,2})", name)):
            parsed.append(
                ParsedScheduleEvent(
                    event_name=name,
                    event_type="anniversary",
                    intensity=0.90,
                    match_kind="month_day",
                    match_value=(int(match.group(1)), int(match.group(2))),
                )
            )

    return parsed


def _extract_report_dates(report_titles: list[str]) -> set[tuple[int, int]]:
    results: set[tuple[int, int]] = set()
    for title in report_titles:
        match = re.search(r"(\d{1,2})/(\d{1,2})", title)
        if not match:
            continue
        month_value = int(match.group(1))
        day_value = int(match.group(2))
        results.add((month_value, day_value))
    return results


def _schedule_event_matches(event: ParsedScheduleEvent, target_date: date) -> bool:
    if event.match_kind == "day_of_month":
        return target_date.day == int(event.match_value)
    if event.match_kind == "day_suffix":
        return target_date.day % 10 == int(event.match_value)
    if event.match_kind == "last_day_of_month":
        return (target_date + timedelta(days=1)).day == 1
    if event.match_kind == "month_day_equal":
        return target_date.month == target_date.day
    if event.match_kind == "month_day":
        month_value, day_value = event.match_value
        return target_date.month == month_value and target_date.day == day_value
    return False


def _nearest_explicit_day(index: int, explicit_day_by_index: dict[int, int], fallback: int) -> int:
    candidates = sorted(
        (
            abs(candidate_index - index),
            0 if candidate_index >= index else 1,
            candidate_index,
            day_value,
        )
        for candidate_index, day_value in explicit_day_by_index.items()
    )
    if not candidates:
        return fallback
    return candidates[0][3]
