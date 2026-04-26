from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from .models import EventObservation, SeatObservation


SEAT_HEADERS = [
    "date",
    "store_id",
    "seat_no",
    "machine_name",
    "machine_id",
    "machine_type",
    "floor_id",
    "row_id",
    "position_tags",
    "games",
    "diff",
    "bb",
    "rb",
    "art",
    "cz",
    "first_hits",
    "direct_hits",
    "notes",
]

EVENT_HEADERS = [
    "date",
    "store_id",
    "event_type",
    "event_name",
    "intensity",
    "confidence",
    "machine_hint",
    "tail_hint",
    "block_hint",
    "floor_hint",
    "source_type",
    "source_url",
    "text_body",
]


def append_seat_observations(csv_path: str | Path, observations: list[SeatObservation]) -> int:
    path = Path(csv_path)
    rows = _read_existing_rows(path, SEAT_HEADERS)
    existing_keys = {
        (row["date"], row["store_id"], row["seat_no"], row["machine_name"]) for row in rows
    }
    appended = 0
    for observation in observations:
        key = (observation.date.isoformat(), observation.store_id, observation.seat_no, observation.machine_name)
        if key in existing_keys:
            continue
        rows.append(_seat_to_row(observation))
        existing_keys.add(key)
        appended += 1
    _write_rows(path, SEAT_HEADERS, rows)
    return appended


def append_event_observations(csv_path: str | Path, observations: list[EventObservation]) -> int:
    path = Path(csv_path)
    rows = _read_existing_rows(path, EVENT_HEADERS)
    existing_keys = {
        (row["date"], row["store_id"], row["event_type"], row["event_name"], row["source_type"])
        for row in rows
    }
    appended = 0
    for observation in observations:
        key = (
            observation.date.isoformat(),
            observation.store_id,
            observation.event_type,
            observation.event_name,
            observation.source_type,
        )
        if key in existing_keys:
            continue
        rows.append(_event_to_row(observation))
        existing_keys.add(key)
        appended += 1
    _write_rows(path, EVENT_HEADERS, rows)
    return appended


def _read_existing_rows(path: Path, headers: list[str]) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def _write_rows(path: Path, headers: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def _seat_to_row(observation: SeatObservation) -> dict[str, object]:
    return {
        "date": observation.date.isoformat(),
        "store_id": observation.store_id,
        "seat_no": observation.seat_no,
        "machine_name": observation.machine_name,
        "machine_id": observation.machine_id,
        "machine_type": observation.machine_type,
        "floor_id": observation.floor_id,
        "row_id": observation.row_id,
        "position_tags": "|".join(sorted(observation.position_tags)),
        "games": observation.games,
        "diff": observation.diff,
        "bb": observation.bb,
        "rb": observation.rb,
        "art": observation.art,
        "cz": observation.cz,
        "first_hits": observation.first_hits,
        "direct_hits": observation.direct_hits,
        "notes": observation.notes,
    }


def _event_to_row(observation: EventObservation) -> dict[str, object]:
    return {
        "date": observation.date.isoformat(),
        "store_id": observation.store_id,
        "event_type": observation.event_type,
        "event_name": observation.event_name,
        "intensity": observation.intensity,
        "confidence": observation.confidence,
        "machine_hint": observation.machine_hint,
        "tail_hint": observation.tail_hint,
        "block_hint": observation.block_hint,
        "floor_hint": observation.floor_hint,
        "source_type": observation.source_type,
        "source_url": observation.source_url,
        "text_body": observation.text_body,
    }
