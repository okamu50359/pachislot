from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from .data_loader import load_event_observations, load_manager_changes, load_seat_observations
from .machine_profiles import load_machine_setting_profiles
from .models import StoreConfig
from .scoring import Predictor


APP_PAYLOAD_SCHEMA_VERSION = 1

MULTI_FLOOR_IMAGE_ASSETS: dict[str, list[str]] = {
    "big_apple_akihabara": ["floor_maps/big_apple_akihabara_uniform_blue.png"],
    "espace_akihabara": ["floor_maps/espace_akihabara_uniform_blue.png"],
    "island_akihabara": ["floor_maps/island_akihabara_uniform_blue.png"],
    "maruhan_toho_shinjuku": ["floor_maps/maruhan_toho_shinjuku_uniform_blue.png"],
}


def build_app_payload(
    store_configs: dict[str, StoreConfig],
    seat_data_dir: str | Path = "data/runtime/batch_seats",
    event_data_dir: str | Path = "data/runtime/batch_events",
    manager_data: str | Path = "data/templates/manager_changes.csv",
    top: int = 20,
) -> dict[str, object]:
    seat_root = Path(seat_data_dir)
    event_root = Path(event_data_dir)
    manager_changes = load_manager_changes(manager_data)
    predictor = Predictor(store_configs)

    stores = []
    for store_id, config in sorted(store_configs.items()):
        seat_observations = load_seat_observations(seat_root / f"{store_id}.csv")
        event_observations = load_event_observations(event_root / f"{store_id}.csv")
        store_records = [record for record in seat_observations if record.store_id == store_id]
        stores.append(
            _store_payload(
                config=config,
                predictor=predictor,
                store_records=store_records,
                event_observations=event_observations,
                manager_changes=manager_changes,
                top=top,
            )
        )

    return {
        "schema_version": APP_PAYLOAD_SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "title": "Pachislot Signal",
        "stores": stores,
        "machine_profiles": [_machine_profile_payload(profile) for profile in load_machine_setting_profiles()],
    }


def export_app_payload(
    output_path: str | Path,
    store_configs: dict[str, StoreConfig],
    seat_data_dir: str | Path = "data/runtime/batch_seats",
    event_data_dir: str | Path = "data/runtime/batch_events",
    manager_data: str | Path = "data/templates/manager_changes.csv",
    top: int = 20,
) -> dict[str, object]:
    payload = build_app_payload(
        store_configs=store_configs,
        seat_data_dir=seat_data_dir,
        event_data_dir=event_data_dir,
        manager_data=manager_data,
        top=top,
    )
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def _store_payload(
    config: StoreConfig,
    predictor: Predictor,
    store_records,
    event_observations,
    manager_changes,
    top: int,
) -> dict[str, object]:
    if not store_records:
        return {
            "store_id": config.store_id,
            "display_name": config.display_name,
            "status": "no_seat_data",
            "message": "Seat-level data is not available yet.",
            "predictions": [],
            "latest_data_date": "",
            "target_date": "",
            "seat_row_count": 0,
            "machine_count": 0,
            "settings": _store_settings_payload(config),
            "top_machines": [],
            "floor_map": _floor_map_payload(config.store_id, {}, []),
        }

    latest_data_date = max(record.date for record in store_records)
    target_date = latest_data_date + timedelta(days=1)
    predictions = predictor.predict_day(
        store_id=config.store_id,
        target_date=target_date,
        seat_observations=store_records,
        event_observations=event_observations,
        manager_changes=manager_changes,
        history_window_days=0,
    )
    latest_assignments = {
        record.seat_no: record
        for record in sorted(store_records, key=lambda item: (item.date, item.seat_no))
    }
    machine_counts = Counter(record.machine_name for record in latest_assignments.values())
    prediction_payload = [
        {
            "rank": index,
            "seat_no": prediction.seat_no,
            "machine_name": prediction.machine_name,
            "machine_type": prediction.machine_type,
            "total_score": prediction.total_score,
            "store_score": prediction.store_score,
            "machine_score": prediction.machine_score,
            "seat_score": prediction.seat_score,
            "explanation": list(prediction.explanation[:8]),
        }
        for index, prediction in enumerate(predictions[:top], start=1)
    ]

    return {
        "store_id": config.store_id,
        "display_name": config.display_name,
        "status": "ready",
        "latest_data_date": latest_data_date.isoformat(),
        "target_date": target_date.isoformat(),
        "seat_row_count": len(store_records),
        "machine_count": len(machine_counts),
        "settings": _store_settings_payload(config),
        "top_machines": [
            {"machine_name": machine_name, "seat_count": count}
            for machine_name, count in machine_counts.most_common(8)
        ],
        "floor_map": _floor_map_payload(config.store_id, latest_assignments, prediction_payload),
        "predictions": prediction_payload,
    }


def _store_settings_payload(config: StoreConfig) -> dict[str, object]:
    return {
        "preferred_weight_profile": config.preferred_weight_profile,
        "preferred_history_window_days": config.preferred_history_window_days,
        "machine_theory_strength": config.machine_theory_strength,
        "diversity_penalty_strength": config.diversity_penalty_strength,
    }


def _machine_profile_payload(profile) -> dict[str, object]:
    return {
        "profile_id": profile.profile_id,
        "display_name": profile.display_name,
        "name_patterns": list(profile.name_patterns),
        "machine_type": profile.machine_type,
        "required_games": profile.required_games,
        "volatility": profile.volatility,
        "theory_confidence": profile.theory_confidence,
        "metric_weights": profile.metric_weights,
        "source_refs": list(profile.source_refs),
        "notes": profile.notes,
    }


def _floor_map_payload(
    store_id: str,
    latest_assignments: dict[str, object],
    predictions: list[dict[str, object]],
) -> dict[str, object]:
    ordered_records = sorted(
        latest_assignments.values(),
        key=lambda record: (_seat_number(record.seat_no), record.seat_no),
    )
    if not ordered_records:
        return {
            "layout_type": "image_overlay",
            "image_asset": _floor_image_assets(store_id)[0],
            "image_assets": _floor_image_assets(store_id),
            "coordinates_asset": f"floor_maps/{store_id}_seats.json",
            "columns": 0,
            "rows": [],
        }

    columns = _column_count(len(ordered_records))
    predictions_by_seat = {str(item["seat_no"]): item for item in predictions}
    rows = []
    for row_index, start in enumerate(range(0, len(ordered_records), columns), start=1):
        row_records = ordered_records[start : start + columns]
        rows.append(
            {
                "row_label": f"R{row_index}",
                "seats": [
                    _floor_seat_payload(record, predictions_by_seat.get(record.seat_no))
                    for record in row_records
                ],
            }
        )
    if store_id == "espace_ueno_shinkan":
        return {
            "layout_type": "store_schematic",
            "image_asset": "",
            "image_assets": [],
            "coordinates_asset": "",
            "columns": columns,
            "rows": rows,
        }
    return {
        "layout_type": "image_overlay",
        "image_asset": _floor_image_assets(store_id)[0],
        "image_assets": _floor_image_assets(store_id),
        "coordinates_asset": f"floor_maps/{store_id}_seats.json",
        "columns": columns,
        "rows": rows,
    }


def _floor_image_assets(store_id: str) -> list[str]:
    return MULTI_FLOOR_IMAGE_ASSETS.get(store_id, [f"floor_maps/{store_id}.png"])


def _floor_seat_payload(record, prediction: dict[str, object] | None) -> dict[str, object]:
    if not prediction:
        return {
            "seat_no": record.seat_no,
            "machine_name": record.machine_name,
            "rank": 0,
            "total_score": 0,
            "highlight": "none",
        }

    rank = int(prediction["rank"])
    if rank <= 3:
        highlight = "strong"
    elif rank <= 10:
        highlight = "medium"
    else:
        highlight = "light"
    return {
        "seat_no": record.seat_no,
        "machine_name": record.machine_name,
        "rank": rank,
        "total_score": prediction["total_score"],
        "highlight": highlight,
    }


def _column_count(seat_count: int) -> int:
    if seat_count >= 600:
        return 24
    if seat_count >= 450:
        return 22
    if seat_count >= 300:
        return 18
    return 14


def _seat_number(seat_no: str) -> int:
    digits = "".join(character for character in seat_no if character.isdigit())
    return int(digits) if digits else 0
