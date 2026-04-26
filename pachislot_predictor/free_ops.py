from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .app_export import export_app_payload
from .config_loader import load_store_configs
from .sync import DailyPredictionService, HttpTextClient


@dataclass(frozen=True)
class DailyRefreshPlan:
    as_of_date: date
    sync_start_date: date
    sync_end_date: date


@dataclass(frozen=True)
class StoreRefreshResult:
    store_id: str
    processed_dates: int
    seat_rows_added: int
    event_rows_added: int


@dataclass(frozen=True)
class DailyRefreshResult:
    plan: DailyRefreshPlan
    output_path: Path
    total_store_count: int
    ready_store_ids: tuple[str, ...]
    store_results: tuple[StoreRefreshResult, ...]


def build_daily_refresh_plan(
    as_of_date: date,
    source_lag_days: int = 1,
    sync_window_days: int = 3,
) -> DailyRefreshPlan:
    if source_lag_days < 0:
        raise ValueError("source_lag_days must be >= 0")
    if sync_window_days < 1:
        raise ValueError("sync_window_days must be >= 1")

    sync_end_date = as_of_date - timedelta(days=source_lag_days)
    sync_start_date = sync_end_date - timedelta(days=sync_window_days - 1)
    return DailyRefreshPlan(
        as_of_date=as_of_date,
        sync_start_date=sync_start_date,
        sync_end_date=sync_end_date,
    )


def run_daily_refresh(
    config_dir: str | Path,
    output_path: str | Path,
    as_of_date: date,
    source_lag_days: int = 1,
    sync_window_days: int = 3,
    seat_data_dir: str | Path = "data/runtime/batch_seats",
    event_data_dir: str | Path = "data/runtime/batch_events",
    manager_data: str | Path = "data/templates/manager_changes.csv",
    top: int = 20,
    http_client: HttpTextClient | None = None,
) -> DailyRefreshResult:
    plan = build_daily_refresh_plan(
        as_of_date=as_of_date,
        source_lag_days=source_lag_days,
        sync_window_days=sync_window_days,
    )
    store_configs = load_store_configs(config_dir)
    service = DailyPredictionService(config_dir, http_client=http_client)

    seat_root = Path(seat_data_dir)
    event_root = Path(event_data_dir)
    seat_root.mkdir(parents=True, exist_ok=True)
    event_root.mkdir(parents=True, exist_ok=True)

    store_results: list[StoreRefreshResult] = []
    for store_id in sorted(store_configs):
        result = service.sync_range(
            store_id=store_id,
            start_date=plan.sync_start_date,
            end_date=plan.sync_end_date,
            seat_csv_path=seat_root / f"{store_id}.csv",
            event_csv_path=event_root / f"{store_id}.csv",
        )
        store_results.append(
            StoreRefreshResult(
                store_id=store_id,
                processed_dates=result.processed_dates,
                seat_rows_added=result.seat_rows_added,
                event_rows_added=result.event_rows_added,
            )
        )

    payload = export_app_payload(
        output_path=output_path,
        store_configs=store_configs,
        seat_data_dir=seat_root,
        event_data_dir=event_root,
        manager_data=manager_data,
        top=top,
    )
    ready_store_ids = tuple(
        store["store_id"]
        for store in payload["stores"]
        if store.get("status") == "ready"
    )
    return DailyRefreshResult(
        plan=plan,
        output_path=Path(output_path),
        total_store_count=len(store_configs),
        ready_store_ids=ready_store_ids,
        store_results=tuple(store_results),
    )


def daily_refresh_summary_payload(result: DailyRefreshResult) -> dict[str, object]:
    return {
        "as_of_date": result.plan.as_of_date.isoformat(),
        "sync_start_date": result.plan.sync_start_date.isoformat(),
        "sync_end_date": result.plan.sync_end_date.isoformat(),
        "output_path": str(result.output_path),
        "total_store_count": result.total_store_count,
        "ready_store_ids": list(result.ready_store_ids),
        "store_results": [
            {
                "store_id": item.store_id,
                "processed_dates": item.processed_dates,
                "seat_rows_added": item.seat_rows_added,
                "event_rows_added": item.event_rows_added,
            }
            for item in result.store_results
        ],
    }
