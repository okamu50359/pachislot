from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path

from .app_export import export_app_payload
from .backtest import BacktestEngine
from .config_loader import load_store_configs
from .data_loader import load_event_observations, load_manager_changes, load_seat_observations
from .free_ops import daily_refresh_summary_payload, run_daily_refresh
from .machine_profiles import load_machine_setting_profiles, machine_setting_profile
from .publish import (
    SupabaseStorageClient,
    SupabaseStorageError,
    download_result_payload,
    load_supabase_config,
    publish_result_payload,
)
from .runtime_bundle import create_runtime_bundle, restore_runtime_bundle
from .scoring import Predictor
from .sync import DailyPredictionService
from .walk_forward import WalkForwardOptimizer


def main() -> int:
    parser = argparse.ArgumentParser(description="Pachislot prediction toolkit")
    parser.add_argument("--config-dir", default="configs/stores", help="Store config directory")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list-stores", help="List registered stores")

    machine_profiles_parser = subparsers.add_parser(
        "list-machine-profiles",
        help="List machine-specific setting profiles",
    )
    machine_profiles_parser.add_argument("--machine-name", default="")

    predict_parser = subparsers.add_parser("predict", help="Predict promising seats for a target date")
    _add_data_arguments(predict_parser)
    predict_parser.add_argument("--store-id", required=True)
    predict_parser.add_argument("--target-date", required=True, help="YYYY-MM-DD")
    predict_parser.add_argument("--top", type=int, default=10)
    predict_parser.add_argument("--history-window-days", type=int, default=0)

    backtest_parser = subparsers.add_parser("backtest", help="Run rolling backtest")
    _add_data_arguments(backtest_parser)
    backtest_parser.add_argument("--store-id", required=True)
    backtest_parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    backtest_parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    backtest_parser.add_argument("--positive-threshold", type=float, default=65.0)
    backtest_parser.add_argument("--history-window-days", type=int, default=0)

    walk_forward_parser = subparsers.add_parser("walk-forward", help="Run rolling 30-day tuning and prediction")
    _add_data_arguments(walk_forward_parser)
    walk_forward_parser.add_argument("--store-id", required=True)
    walk_forward_parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    walk_forward_parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    walk_forward_parser.add_argument("--history-window-days", type=int, default=30)
    walk_forward_parser.add_argument("--min-training-days", type=int, default=7)
    walk_forward_parser.add_argument("--positive-threshold", type=float, default=65.0)
    walk_forward_parser.add_argument("--save-json", default="")

    sync_parser = subparsers.add_parser(
        "sync-and-predict",
        help="Fetch latest seat data for a store and output next-day predictions",
    )
    sync_parser.add_argument("--store-id", required=True)
    sync_parser.add_argument("--source-date", required=True, help="YYYY-MM-DD")
    sync_parser.add_argument("--seat-data", default="data/templates/seat_history.csv")
    sync_parser.add_argument("--event-data", default="data/templates/event_history.csv")
    sync_parser.add_argument("--manager-data", default="data/templates/manager_changes.csv")
    sync_parser.add_argument("--history-window-days", type=int, default=0)
    sync_parser.add_argument("--top", type=int, default=10)

    sync_range_parser = subparsers.add_parser(
        "sync-range",
        help="Fetch seat data and calendar events for a date range",
    )
    sync_range_parser.add_argument("--store-id", required=True)
    sync_range_parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    sync_range_parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    sync_range_parser.add_argument("--seat-data", default="data/templates/seat_history.csv")
    sync_range_parser.add_argument("--event-data", default="data/templates/event_history.csv")

    sync_range_all_parser = subparsers.add_parser(
        "sync-range-all",
        help="Fetch seat data and events for every configured store in a date range",
    )
    sync_range_all_parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    sync_range_all_parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    sync_range_all_parser.add_argument("--seat-data-dir", default="data/runtime/batch_seats")
    sync_range_all_parser.add_argument("--event-data-dir", default="data/runtime/batch_events")

    walk_forward_all_parser = subparsers.add_parser(
        "walk-forward-all",
        help="Run walk-forward evaluation for every configured store",
    )
    walk_forward_all_parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    walk_forward_all_parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    walk_forward_all_parser.add_argument("--history-window-days", type=int, default=30)
    walk_forward_all_parser.add_argument("--min-training-days", type=int, default=7)
    walk_forward_all_parser.add_argument("--positive-threshold", type=float, default=65.0)
    walk_forward_all_parser.add_argument("--seat-data-dir", default="data/runtime/batch_seats")
    walk_forward_all_parser.add_argument("--event-data-dir", default="data/runtime/batch_events")
    walk_forward_all_parser.add_argument("--manager-data", default="data/templates/manager_changes.csv")
    walk_forward_all_parser.add_argument("--output-dir", default="output/walk_forward_all")

    compare_profiles_parser = subparsers.add_parser(
        "compare-profiles",
        help="Compare every weight profile on one store with shared feature preparation",
    )
    _add_data_arguments(compare_profiles_parser)
    compare_profiles_parser.add_argument("--store-id", required=True)
    compare_profiles_parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    compare_profiles_parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    compare_profiles_parser.add_argument("--history-window-days", type=int, default=30)
    compare_profiles_parser.add_argument("--positive-threshold", type=float, default=65.0)
    compare_profiles_parser.add_argument("--save-json", default="")

    compare_profiles_all_parser = subparsers.add_parser(
        "compare-profiles-all",
        help="Compare every weight profile for every configured store",
    )
    compare_profiles_all_parser.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    compare_profiles_all_parser.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    compare_profiles_all_parser.add_argument("--history-window-days", type=int, default=30)
    compare_profiles_all_parser.add_argument("--positive-threshold", type=float, default=65.0)
    compare_profiles_all_parser.add_argument("--seat-data-dir", default="data/runtime/batch_seats")
    compare_profiles_all_parser.add_argument("--event-data-dir", default="data/runtime/batch_events")
    compare_profiles_all_parser.add_argument("--manager-data", default="data/templates/manager_changes.csv")
    compare_profiles_all_parser.add_argument("--output-dir", default="output/profile_comparison")

    export_app_parser = subparsers.add_parser(
        "export-app-payload",
        help="Export compact JSON consumed by the Android app",
    )
    export_app_parser.add_argument("--seat-data-dir", default="data/runtime/batch_seats")
    export_app_parser.add_argument("--event-data-dir", default="data/runtime/batch_events")
    export_app_parser.add_argument("--manager-data", default="data/templates/manager_changes.csv")
    export_app_parser.add_argument(
        "--output",
        default="android_app/app/src/main/assets/pachislot_payload.json",
    )
    export_app_parser.add_argument("--top", type=int, default=20)

    refresh_app_parser = subparsers.add_parser(
        "refresh-app-payload",
        help="Sync a trailing date window for every store and export app payload",
    )
    refresh_app_parser.add_argument("--as-of-date", default="", help="YYYY-MM-DD, defaults to today")
    refresh_app_parser.add_argument("--source-lag-days", type=int, default=1)
    refresh_app_parser.add_argument("--sync-window-days", type=int, default=3)
    refresh_app_parser.add_argument("--seat-data-dir", default="data/runtime/batch_seats")
    refresh_app_parser.add_argument("--event-data-dir", default="data/runtime/batch_events")
    refresh_app_parser.add_argument("--manager-data", default="data/templates/manager_changes.csv")
    refresh_app_parser.add_argument("--output", default="output/pachislot_payload.json")
    refresh_app_parser.add_argument("--top", type=int, default=20)
    refresh_app_parser.add_argument("--summary-json", default="")

    bundle_state_parser = subparsers.add_parser(
        "bundle-runtime-state",
        help="Zip runtime seat and event CSV state for off-machine persistence",
    )
    bundle_state_parser.add_argument("--output", required=True)
    bundle_state_parser.add_argument("--seat-data-dir", default="data/runtime/batch_seats")
    bundle_state_parser.add_argument("--event-data-dir", default="data/runtime/batch_events")

    restore_state_parser = subparsers.add_parser(
        "restore-runtime-state",
        help="Restore runtime seat and event CSV state from a zip bundle",
    )
    restore_state_parser.add_argument("--input", required=True)
    restore_state_parser.add_argument("--seat-data-dir", default="data/runtime/batch_seats")
    restore_state_parser.add_argument("--event-data-dir", default="data/runtime/batch_events")

    upload_parser = subparsers.add_parser(
        "upload-supabase",
        help="Upload a file to Supabase Storage",
    )
    upload_parser.add_argument("--file", required=True)
    upload_parser.add_argument("--object-path", required=True)
    upload_parser.add_argument("--project-url", default="")
    upload_parser.add_argument("--service-role-key", default="")
    upload_parser.add_argument("--bucket", default="")
    upload_parser.add_argument("--content-type", default="application/json; charset=utf-8")
    upload_parser.add_argument("--cache-control", default="public, max-age=300")
    upload_parser.add_argument("--timeout", type=int, default=60)
    upload_parser.add_argument("--no-upsert", action="store_true")
    upload_parser.add_argument("--summary-json", default="")

    download_parser = subparsers.add_parser(
        "download-supabase",
        help="Download a file from Supabase Storage",
    )
    download_parser.add_argument("--file", required=True)
    download_parser.add_argument("--object-path", required=True)
    download_parser.add_argument("--project-url", default="")
    download_parser.add_argument("--service-role-key", default="")
    download_parser.add_argument("--bucket", default="")
    download_parser.add_argument("--timeout", type=int, default=60)
    download_parser.add_argument("--if-missing", choices=("error", "skip"), default="error")
    download_parser.add_argument("--summary-json", default="")

    args = parser.parse_args()
    store_configs = load_store_configs(args.config_dir)

    if args.command == "list-stores":
        for store_id, config in sorted(store_configs.items()):
            print(f"{store_id}\t{config.display_name}")
        return 0

    if args.command == "list-machine-profiles":
        if args.machine_name:
            profile = machine_setting_profile(args.machine_name)
            print(f"{profile.profile_id}\t{profile.display_name}")
            print(f"machine_type={profile.machine_type}")
            print(f"required_games={profile.required_games}")
            print(f"volatility={profile.volatility:.2f}")
            print(f"theory_confidence={profile.theory_confidence:.2f}")
            print(f"metric_weights={json.dumps(profile.metric_weights, ensure_ascii=False, sort_keys=True)}")
            if profile.notes:
                print(f"notes={profile.notes}")
            return 0
        for profile in load_machine_setting_profiles():
            print(
                f"{profile.profile_id}\t{profile.display_name}\t"
                f"type={profile.machine_type}\tconfidence={profile.theory_confidence:.2f}"
            )
        return 0

    if args.command == "predict":
        seat_observations = load_seat_observations(args.seat_data)
        event_observations = load_event_observations(args.event_data)
        manager_changes = load_manager_changes(args.manager_data)
        predictor = Predictor(store_configs)
        predictions = predictor.predict_day(
            store_id=args.store_id,
            target_date=_parse_date(args.target_date),
            seat_observations=seat_observations,
            event_observations=event_observations,
            manager_changes=manager_changes,
            history_window_days=args.history_window_days,
        )
        for index, prediction in enumerate(predictions[: args.top], start=1):
            print(
                f"{index:02d}. seat={prediction.seat_no} machine={prediction.machine_name} "
                f"score={prediction.total_score:.2f} "
                f"(store={prediction.store_score:.2f} machine={prediction.machine_score:.2f} seat={prediction.seat_score:.2f})"
            )
            print(f"    reasons: {' | '.join(prediction.explanation[:6])}")
        return 0

    if args.command == "backtest":
        seat_observations = load_seat_observations(args.seat_data)
        event_observations = load_event_observations(args.event_data)
        manager_changes = load_manager_changes(args.manager_data)
        predictor = Predictor(store_configs)
        engine = BacktestEngine(predictor)
        summary, _ = engine.run(
            store_id=args.store_id,
            start_date=_parse_date(args.start_date),
            end_date=_parse_date(args.end_date),
            seat_observations=seat_observations,
            event_observations=event_observations,
            manager_changes=manager_changes,
            positive_threshold=args.positive_threshold,
            history_window_days=args.history_window_days,
        )
        print(f"evaluated_days={summary.evaluated_days}")
        print(f"precision_at_10={summary.precision_at_10:.4f}")
        print(f"precision_at_20={summary.precision_at_20:.4f}")
        print(f"ndcg_at_20={summary.ndcg_at_20:.4f}")
        print(f"top10_average_diff={summary.top10_average_diff:.2f}")
        print(f"top10_average_answer_score={summary.top10_average_answer_score:.2f}")
        return 0

    if args.command == "walk-forward":
        seat_observations = load_seat_observations(args.seat_data)
        event_observations = load_event_observations(args.event_data)
        manager_changes = load_manager_changes(args.manager_data)
        optimizer = WalkForwardOptimizer(store_configs)
        summary, day_results, _ = optimizer.run(
            store_id=args.store_id,
            evaluation_start=_parse_date(args.start_date),
            evaluation_end=_parse_date(args.end_date),
            seat_observations=seat_observations,
            event_observations=event_observations,
            manager_changes=manager_changes,
            history_window_days=args.history_window_days,
            min_training_days=args.min_training_days,
            positive_threshold=args.positive_threshold,
        )
        print(f"evaluated_days={summary.evaluated_days}")
        print(f"average_selection_score={summary.average_selection_score:.4f}")
        print(f"precision_at_10={summary.precision_at_10:.4f}")
        print(f"precision_at_20={summary.precision_at_20:.4f}")
        print(f"ndcg_at_20={summary.ndcg_at_20:.4f}")
        print(f"top10_average_diff={summary.top10_average_diff:.2f}")
        print(f"top10_average_answer_score={summary.top10_average_answer_score:.2f}")
        print(f"profile_win_counts={summary.profile_win_counts}")
        for day_result in day_results[:10]:
            print(
                f"{day_result.target_date.isoformat()} "
                f"profile={day_result.selected_profile} "
                f"seat={day_result.top_prediction_seat} "
                f"precision_at_10={day_result.precision_at_10:.4f}"
            )
        if args.save_json:
            payload = {
                "summary": {
                    "evaluated_days": summary.evaluated_days,
                    "average_selection_score": summary.average_selection_score,
                    "precision_at_10": summary.precision_at_10,
                    "precision_at_20": summary.precision_at_20,
                    "ndcg_at_20": summary.ndcg_at_20,
                    "top10_average_diff": summary.top10_average_diff,
                    "top10_average_answer_score": summary.top10_average_answer_score,
                    "profile_win_counts": summary.profile_win_counts,
                },
                "days": [
                    {
                        "target_date": item.target_date.isoformat(),
                        "selected_profile": item.selected_profile,
                        "selection_score": item.selection_score,
                        "top_prediction_seat": item.top_prediction_seat,
                        "top_prediction_score": item.top_prediction_score,
                        "precision_at_10": item.precision_at_10,
                        "top10_average_answer_score": item.top10_average_answer_score,
                    }
                    for item in day_results
                ],
            }
            _write_json(args.save_json, payload)
        return 0

    if args.command == "sync-and-predict":
        service = DailyPredictionService(args.config_dir)
        result = service.sync_and_predict(
            store_id=args.store_id,
            source_date=_parse_date(args.source_date),
            seat_csv_path=args.seat_data,
            event_csv_path=args.event_data,
            manager_csv_path=args.manager_data,
            history_window_days=args.history_window_days,
            top=args.top,
        )
        print(f"seat_rows_added={result.seat_rows_added}")
        print(f"event_rows_added={result.event_rows_added}")
        print(f"next_prediction_date={result.next_prediction_date.isoformat()}")
        for index, prediction in enumerate(result.predictions, start=1):
            print(
                f"{index:02d}. seat={prediction.seat_no} machine={prediction.machine_name} "
                f"score={prediction.total_score:.2f} "
                f"(store={prediction.store_score:.2f} machine={prediction.machine_score:.2f} seat={prediction.seat_score:.2f})"
            )
            print(f"    reasons: {' | '.join(prediction.explanation[:6])}")
        return 0

    if args.command == "sync-range":
        service = DailyPredictionService(args.config_dir)
        result = service.sync_range(
            store_id=args.store_id,
            start_date=_parse_date(args.start_date),
            end_date=_parse_date(args.end_date),
            seat_csv_path=args.seat_data,
            event_csv_path=args.event_data,
        )
        print(f"processed_dates={result.processed_dates}")
        print(f"seat_rows_added={result.seat_rows_added}")
        print(f"event_rows_added={result.event_rows_added}")
        return 0

    if args.command == "sync-range-all":
        service = DailyPredictionService(args.config_dir)
        start_date = _parse_date(args.start_date)
        end_date = _parse_date(args.end_date)
        seat_dir = Path(args.seat_data_dir)
        event_dir = Path(args.event_data_dir)
        seat_dir.mkdir(parents=True, exist_ok=True)
        event_dir.mkdir(parents=True, exist_ok=True)
        for store_id in sorted(store_configs):
            result = service.sync_range(
                store_id=store_id,
                start_date=start_date,
                end_date=end_date,
                seat_csv_path=seat_dir / f"{store_id}.csv",
                event_csv_path=event_dir / f"{store_id}.csv",
            )
            print(
                f"{store_id}: processed_dates={result.processed_dates} "
                f"seat_rows_added={result.seat_rows_added} event_rows_added={result.event_rows_added}"
            )
        return 0

    if args.command == "walk-forward-all":
        output_dir = Path(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        summary_rows = []
        seat_data_dir = Path(args.seat_data_dir)
        event_data_dir = Path(args.event_data_dir)
        manager_changes = load_manager_changes(args.manager_data)
        for store_id in sorted(store_configs):
            seat_path = seat_data_dir / f"{store_id}.csv"
            event_path = event_data_dir / f"{store_id}.csv"
            seat_observations = load_seat_observations(seat_path)
            event_observations = load_event_observations(event_path)
            if seat_observations and any(item.store_id == store_id for item in seat_observations):
                optimizer = WalkForwardOptimizer(store_configs)
                summary, day_results, _ = optimizer.run(
                    store_id=store_id,
                    evaluation_start=_parse_date(args.start_date),
                    evaluation_end=_parse_date(args.end_date),
                    seat_observations=seat_observations,
                    event_observations=event_observations,
                    manager_changes=manager_changes,
                    history_window_days=args.history_window_days,
                    min_training_days=args.min_training_days,
                    positive_threshold=args.positive_threshold,
                )
                payload = {
                    "store_id": store_id,
                    "summary": {
                        "evaluated_days": summary.evaluated_days,
                        "average_selection_score": summary.average_selection_score,
                        "precision_at_10": summary.precision_at_10,
                        "precision_at_20": summary.precision_at_20,
                        "ndcg_at_20": summary.ndcg_at_20,
                        "top10_average_diff": summary.top10_average_diff,
                        "top10_average_answer_score": summary.top10_average_answer_score,
                        "profile_win_counts": summary.profile_win_counts,
                    },
                    "days": [
                        {
                            "target_date": item.target_date.isoformat(),
                            "selected_profile": item.selected_profile,
                            "selection_score": item.selection_score,
                            "top_prediction_seat": item.top_prediction_seat,
                            "top_prediction_score": item.top_prediction_score,
                            "precision_at_10": item.precision_at_10,
                            "top10_average_answer_score": item.top10_average_answer_score,
                        }
                        for item in day_results
                    ],
                }
                _write_json(output_dir / f"{store_id}.json", payload)
                summary_rows.append(
                    {
                        "store_id": store_id,
                        "evaluated_days": summary.evaluated_days,
                        "precision_at_10": summary.precision_at_10,
                        "top10_average_diff": summary.top10_average_diff,
                        "top10_average_answer_score": summary.top10_average_answer_score,
                    }
                )
                print(
                    f"{store_id}: days={summary.evaluated_days} "
                    f"precision_at_10={summary.precision_at_10:.4f} "
                    f"top10_average_diff={summary.top10_average_diff:.2f} "
                    f"top10_average_answer_score={summary.top10_average_answer_score:.2f}"
                )
            else:
                print(f"{store_id}: no seat data")
        if summary_rows:
            _write_json(output_dir / "summary.json", summary_rows)
        return 0

    if args.command == "compare-profiles":
        seat_observations = load_seat_observations(args.seat_data)
        event_observations = load_event_observations(args.event_data)
        manager_changes = load_manager_changes(args.manager_data)
        optimizer = WalkForwardOptimizer(store_configs)
        results = optimizer.compare_profiles(
            store_id=args.store_id,
            evaluation_start=_parse_date(args.start_date),
            evaluation_end=_parse_date(args.end_date),
            seat_observations=seat_observations,
            event_observations=event_observations,
            manager_changes=manager_changes,
            history_window_days=args.history_window_days,
            positive_threshold=args.positive_threshold,
        )
        payload = _profile_comparison_payload(results)
        for row in payload:
            print(
                f"{row['profile']}: days={row['evaluated_days']} "
                f"precision_at_10={row['precision_at_10']:.4f} "
                f"precision_at_20={row['precision_at_20']:.4f} "
                f"top10_average_answer_score={row['top10_average_answer_score']:.2f} "
                f"top10_average_diff={row['top10_average_diff']:.2f}"
            )
        if args.save_json:
            _write_json(args.save_json, payload)
        return 0

    if args.command == "compare-profiles-all":
        output_dir = Path(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        seat_data_dir = Path(args.seat_data_dir)
        event_data_dir = Path(args.event_data_dir)
        manager_changes = load_manager_changes(args.manager_data)
        all_payload = {}
        for store_id in sorted(store_configs):
            seat_observations = load_seat_observations(seat_data_dir / f"{store_id}.csv")
            event_observations = load_event_observations(event_data_dir / f"{store_id}.csv")
            optimizer = WalkForwardOptimizer(store_configs)
            results = optimizer.compare_profiles(
                store_id=store_id,
                evaluation_start=_parse_date(args.start_date),
                evaluation_end=_parse_date(args.end_date),
                seat_observations=seat_observations,
                event_observations=event_observations,
                manager_changes=manager_changes,
                history_window_days=args.history_window_days,
                positive_threshold=args.positive_threshold,
            )
            payload = _profile_comparison_payload(results)
            all_payload[store_id] = payload
            _write_json(output_dir / f"{store_id}.json", payload)
            if payload:
                best = payload[0]
                print(
                    f"{store_id}: best={best['profile']} days={best['evaluated_days']} "
                    f"precision_at_10={best['precision_at_10']:.4f} "
                    f"top10_average_answer_score={best['top10_average_answer_score']:.2f}"
                )
            else:
                print(f"{store_id}: no seat data")
        _write_json(output_dir / "summary.json", all_payload)
        return 0

    if args.command == "export-app-payload":
        payload = export_app_payload(
            output_path=args.output,
            store_configs=store_configs,
            seat_data_dir=args.seat_data_dir,
            event_data_dir=args.event_data_dir,
            manager_data=args.manager_data,
            top=args.top,
        )
        ready_stores = [
            store["store_id"]
            for store in payload["stores"]
            if store.get("status") == "ready"
        ]
        print(f"exported={args.output}")
        print(f"ready_stores={','.join(ready_stores)}")
        return 0

    if args.command == "refresh-app-payload":
        as_of_date = _parse_date(args.as_of_date) if args.as_of_date else date.today()
        result = run_daily_refresh(
            config_dir=args.config_dir,
            output_path=args.output,
            as_of_date=as_of_date,
            source_lag_days=args.source_lag_days,
            sync_window_days=args.sync_window_days,
            seat_data_dir=args.seat_data_dir,
            event_data_dir=args.event_data_dir,
            manager_data=args.manager_data,
            top=args.top,
        )
        summary_payload = daily_refresh_summary_payload(result)
        if args.summary_json:
            _write_json(args.summary_json, summary_payload)
        print(f"sync_window={result.plan.sync_start_date.isoformat()}..{result.plan.sync_end_date.isoformat()}")
        print(f"ready_store_count={len(result.ready_store_ids)}/{result.total_store_count}")
        print(f"ready_stores={','.join(result.ready_store_ids)}")
        print(f"payload={result.output_path}")
        for store_result in result.store_results:
            print(
                f"{store_result.store_id}: processed_dates={store_result.processed_dates} "
                f"seat_rows_added={store_result.seat_rows_added} "
                f"event_rows_added={store_result.event_rows_added}"
            )
        return 0

    if args.command == "bundle-runtime-state":
        result = create_runtime_bundle(
            output_path=args.output,
            seat_data_dir=args.seat_data_dir,
            event_data_dir=args.event_data_dir,
        )
        print(f"archive={result.archive_path}")
        print(f"member_count={len(result.member_names)}")
        return 0

    if args.command == "restore-runtime-state":
        result = restore_runtime_bundle(
            input_path=args.input,
            seat_data_dir=args.seat_data_dir,
            event_data_dir=args.event_data_dir,
        )
        print(f"archive={result.archive_path}")
        print(f"restored_count={len(result.restored_files)}")
        return 0

    if args.command == "upload-supabase":
        config = load_supabase_config(
            project_url=args.project_url,
            service_role_key=args.service_role_key,
            bucket=args.bucket,
        )
        client = SupabaseStorageClient(config)
        result = client.upload_file(
            file_path=args.file,
            object_path=args.object_path,
            content_type=args.content_type,
            cache_control=args.cache_control,
            upsert=not args.no_upsert,
            timeout=args.timeout,
        )
        payload = publish_result_payload(result)
        if args.summary_json:
            _write_json(args.summary_json, payload)
        print(f"object_path={result.object_path}")
        print(f"public_url={result.public_url}")
        print(f"bytes_uploaded={result.bytes_uploaded}")
        return 0

    if args.command == "download-supabase":
        config = load_supabase_config(
            project_url=args.project_url,
            service_role_key=args.service_role_key,
            bucket=args.bucket,
        )
        client = SupabaseStorageClient(config)
        try:
            result = client.download_file(
                object_path=args.object_path,
                output_path=args.file,
                timeout=args.timeout,
            )
        except SupabaseStorageError as exc:
            if args.if_missing == "skip" and exc.status_code == 404:
                print(f"skipped_missing={args.object_path}")
                return 0
            raise
        payload = download_result_payload(result)
        if args.summary_json:
            _write_json(args.summary_json, payload)
        print(f"object_path={result.object_path}")
        print(f"file={result.file_path}")
        print(f"bytes_downloaded={result.bytes_downloaded}")
        return 0

    return 1


def _add_data_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--seat-data", default="data/templates/seat_history.csv")
    parser.add_argument("--event-data", default="data/templates/event_history.csv")
    parser.add_argument("--manager-data", default="data/templates/manager_changes.csv")


def _parse_date(raw: str) -> date:
    year, month, day = [int(part) for part in raw.split("-")]
    return date(year, month, day)


def _profile_comparison_payload(results) -> list[dict[str, object]]:
    rows = [
        {
            "profile": profile_name,
            "evaluated_days": summary.evaluated_days,
            "precision_at_10": summary.precision_at_10,
            "precision_at_20": summary.precision_at_20,
            "ndcg_at_20": summary.ndcg_at_20,
            "top10_average_diff": summary.top10_average_diff,
            "top10_average_answer_score": summary.top10_average_answer_score,
        }
        for profile_name, summary in results.items()
    ]
    return sorted(
        rows,
        key=lambda row: (
            row["precision_at_10"],
            row["top10_average_answer_score"],
            row["precision_at_20"],
        ),
        reverse=True,
    )


def _write_json(path: str | Path, payload: object) -> None:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
