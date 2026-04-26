from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from .models import EventObservation, ManagerChange, SeatObservation
from .utils import parse_pipe_set


def _parse_date(raw: str) -> date:
    year, month, day = [int(part) for part in raw.split("-")]
    return date(year, month, day)


def _parse_int(raw: str | None) -> int:
    if raw is None or raw == "":
        return 0
    return int(float(raw))


def _parse_float(raw: str | None, default: float = 0.0) -> float:
    if raw is None or raw == "":
        return default
    return float(raw)


def load_seat_observations(csv_path: str | Path) -> list[SeatObservation]:
    path = Path(csv_path)
    if not path.exists():
        return []
    observations: list[SeatObservation] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            observations.append(
                SeatObservation(
                    date=_parse_date(row["date"]),
                    store_id=row["store_id"].strip(),
                    seat_no=row["seat_no"].strip(),
                    machine_name=row["machine_name"].strip(),
                    machine_id=row.get("machine_id", "").strip(),
                    machine_type=row.get("machine_type", "hybrid").strip().lower(),
                    floor_id=row.get("floor_id", "").strip(),
                    row_id=row.get("row_id", "").strip(),
                    position_tags=frozenset(parse_pipe_set(row.get("position_tags"))),
                    games=_parse_int(row.get("games")),
                    diff=_parse_int(row.get("diff")),
                    bb=_parse_int(row.get("bb")),
                    rb=_parse_int(row.get("rb")),
                    art=_parse_int(row.get("art")),
                    cz=_parse_int(row.get("cz")),
                    first_hits=_parse_int(row.get("first_hits")),
                    direct_hits=_parse_int(row.get("direct_hits")),
                    notes=row.get("notes", "").strip(),
                )
            )
    return observations


def load_event_observations(csv_path: str | Path) -> list[EventObservation]:
    path = Path(csv_path)
    if not path.exists():
        return []
    observations: list[EventObservation] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            observations.append(
                EventObservation(
                    date=_parse_date(row["date"]),
                    store_id=row["store_id"].strip(),
                    event_type=row["event_type"].strip(),
                    event_name=row["event_name"].strip(),
                    intensity=_parse_float(row.get("intensity"), 0.5),
                    confidence=_parse_float(row.get("confidence"), 0.7),
                    machine_hint=row.get("machine_hint", "").strip(),
                    tail_hint=row.get("tail_hint", "").strip(),
                    block_hint=row.get("block_hint", "").strip(),
                    floor_hint=row.get("floor_hint", "").strip(),
                    source_type=row.get("source_type", "").strip(),
                    source_url=row.get("source_url", "").strip(),
                    text_body=row.get("text_body", "").strip(),
                )
            )
    return observations


def load_manager_changes(csv_path: str | Path) -> list[ManagerChange]:
    path = Path(csv_path)
    if not path.exists():
        return []
    changes: list[ManagerChange] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            changes.append(
                ManagerChange(
                    store_id=row["store_id"].strip(),
                    change_date=_parse_date(row["change_date"]),
                    change_type=row["change_type"].strip(),
                    confidence=_parse_float(row.get("confidence"), 0.8),
                    evidence=row.get("evidence", "").strip(),
                )
            )
    return changes
