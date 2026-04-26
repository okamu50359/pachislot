from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path

from .utils import clamp


MACHINE_TYPE_WEIGHTS = {
    "a": {"store": 0.45, "machine": 0.35, "seat": 0.20},
    "bt": {"store": 0.50, "machine": 0.30, "seat": 0.20},
    "hybrid": {"store": 0.55, "machine": 0.25, "seat": 0.20},
    "art": {"store": 0.60, "machine": 0.25, "seat": 0.15},
    "at": {"store": 0.65, "machine": 0.20, "seat": 0.15},
}

ANSWER_HEURISTICS = {
    "a": {"games": 0.22, "diff": 0.22, "bb": 0.18, "rb": 0.28, "first_hits": 0.10},
    "bt": {"games": 0.24, "diff": 0.22, "bb": 0.16, "rb": 0.18, "first_hits": 0.20},
    "hybrid": {"games": 0.24, "diff": 0.26, "bb": 0.12, "rb": 0.12, "first_hits": 0.18, "art": 0.08},
    "art": {"games": 0.24, "diff": 0.28, "art": 0.16, "cz": 0.10, "first_hits": 0.14, "direct_hits": 0.08},
    "at": {"games": 0.20, "diff": 0.30, "art": 0.12, "cz": 0.10, "first_hits": 0.18, "direct_hits": 0.10},
}

REQUIRED_GAMES = {
    "a": 5000,
    "bt": 4500,
    "hybrid": 4000,
    "art": 3500,
    "at": 3000,
}


def canonical_machine_type(machine_type: str) -> str:
    normalized = (machine_type or "hybrid").strip().lower()
    if normalized not in MACHINE_TYPE_WEIGHTS:
        return "hybrid"
    return normalized


def machine_type_weights(machine_type: str) -> dict[str, float]:
    return MACHINE_TYPE_WEIGHTS[canonical_machine_type(machine_type)]


@dataclass(frozen=True)
class MachineSettingProfile:
    profile_id: str
    display_name: str
    name_patterns: tuple[str, ...]
    machine_type: str
    required_games: int
    volatility: float
    theory_confidence: float
    metric_weights: dict[str, float]
    source_refs: tuple[str, ...] = ()
    notes: str = ""


def answer_heuristics(machine_type: str, machine_name: str = "") -> dict[str, float]:
    profile = machine_setting_profile(machine_name, machine_type)
    if profile.metric_weights:
        return _normalized_weights(profile.metric_weights)
    return ANSWER_HEURISTICS[canonical_machine_type(machine_type)]


def required_games(machine_type: str, machine_name: str = "") -> int:
    profile = machine_setting_profile(machine_name, machine_type)
    if profile.required_games > 0:
        return profile.required_games
    return REQUIRED_GAMES[canonical_machine_type(machine_type)]


def machine_setting_profile(machine_name: str, machine_type: str = "hybrid") -> MachineSettingProfile:
    normalized_name = _normalize_machine_name(machine_name)
    for profile in load_machine_setting_profiles():
        if any(
            normalized_pattern and normalized_pattern in normalized_name
            for normalized_pattern in (_normalize_machine_name(pattern) for pattern in profile.name_patterns)
        ):
            return profile
    return _default_setting_profile(machine_type)


@lru_cache(maxsize=1)
def load_machine_setting_profiles(
    path: str | Path = "configs/machine_setting_profiles.json",
) -> tuple[MachineSettingProfile, ...]:
    profile_path = Path(path)
    if not profile_path.exists():
        return ()
    raw_profiles = json.loads(profile_path.read_text(encoding="utf-8"))
    return tuple(_profile_from_raw(raw) for raw in raw_profiles)


def position_bias_value(tag: str, configured_value: float | None) -> float:
    if configured_value is not None:
        return clamp(configured_value)
    defaults = {
        "corner": 0.60,
        "walkway": 0.55,
        "escalator": 0.56,
        "round_table": 0.54,
        "main_island": 0.50,
    }
    return defaults.get(tag, 0.50)


def _profile_from_raw(raw: dict[str, object]) -> MachineSettingProfile:
    return MachineSettingProfile(
        profile_id=str(raw["profile_id"]),
        display_name=str(raw.get("display_name", raw["profile_id"])),
        name_patterns=tuple(str(item) for item in raw.get("name_patterns", [])),
        machine_type=canonical_machine_type(str(raw.get("machine_type", "hybrid"))),
        required_games=int(raw.get("required_games", 0) or 0),
        volatility=clamp(float(raw.get("volatility", 0.5) or 0.5)),
        theory_confidence=clamp(float(raw.get("theory_confidence", 0.5) or 0.5)),
        metric_weights=_normalized_weights(
            {str(key): float(value) for key, value in dict(raw.get("metric_weights", {})).items()}
        ),
        source_refs=tuple(str(item) for item in raw.get("source_refs", [])),
        notes=str(raw.get("notes", "")),
    )


def _default_setting_profile(machine_type: str) -> MachineSettingProfile:
    canonical_type = canonical_machine_type(machine_type)
    return MachineSettingProfile(
        profile_id=f"default_{canonical_type}",
        display_name=f"default_{canonical_type}",
        name_patterns=(),
        machine_type=canonical_type,
        required_games=REQUIRED_GAMES[canonical_type],
        volatility=0.5,
        theory_confidence=0.35,
        metric_weights=dict(ANSWER_HEURISTICS[canonical_type]),
    )


def _normalized_weights(raw_weights: dict[str, float]) -> dict[str, float]:
    cleaned = {key: max(0.0, value) for key, value in raw_weights.items() if value > 0}
    total = sum(cleaned.values())
    if total <= 0:
        return {}
    return {key: value / total for key, value in cleaned.items()}


def _normalize_machine_name(raw: str) -> str:
    return (
        raw.lower()
        .replace(" ", "")
        .replace("　", "")
        .replace("ｌ", "l")
        .replace("Ｌ", "l")
        .replace("スマスロ", "")
        .replace("パチスロ", "")
        .replace("l ", "l")
    )
