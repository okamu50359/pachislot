from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class CalendarRule:
    name: str
    event_type: str
    prior_strength: float
    condition: dict[str, object]
    persist_in_events: bool = True


@dataclass(frozen=True)
class StoreConfig:
    store_id: str
    display_name: str
    calendar_rules: tuple[CalendarRule, ...]
    manager_keywords: tuple[str, ...] = ()
    position_biases: dict[str, float] = field(default_factory=dict)
    seat_sources: tuple[dict[str, object], ...] = ()
    event_sources: tuple[dict[str, object], ...] = ()
    preferred_weight_profile: str = ""
    preferred_history_window_days: int = 0
    machine_theory_strength: float = 0.0
    diversity_penalty_strength: float = 1.0
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class SeatObservation:
    date: date
    store_id: str
    seat_no: str
    machine_name: str
    machine_id: str = ""
    machine_type: str = "hybrid"
    floor_id: str = ""
    row_id: str = ""
    position_tags: frozenset[str] = frozenset()
    games: int = 0
    diff: int = 0
    bb: int = 0
    rb: int = 0
    art: int = 0
    cz: int = 0
    first_hits: int = 0
    direct_hits: int = 0
    notes: str = ""


@dataclass(frozen=True)
class EventObservation:
    date: date
    store_id: str
    event_type: str
    event_name: str
    intensity: float = 0.5
    confidence: float = 0.7
    machine_hint: str = ""
    tail_hint: str = ""
    block_hint: str = ""
    floor_hint: str = ""
    source_type: str = ""
    source_url: str = ""
    text_body: str = ""


@dataclass(frozen=True)
class ManagerChange:
    store_id: str
    change_date: date
    change_type: str
    confidence: float
    evidence: str = ""


@dataclass(frozen=True)
class Prediction:
    date: date
    store_id: str
    seat_no: str
    machine_name: str
    machine_type: str
    total_score: float
    store_score: float
    machine_score: float
    seat_score: float
    explanation: tuple[str, ...]


@dataclass(frozen=True)
class PreparedSeatFeatures:
    date: date
    store_id: str
    seat_no: str
    machine_name: str
    machine_type: str
    store_components: dict[str, float]
    machine_components: dict[str, float]
    seat_components: dict[str, float]
    seat_bonus_components: dict[str, float]


@dataclass(frozen=True)
class BacktestEntry:
    prediction: Prediction
    answer_score: float
    diff: int


@dataclass(frozen=True)
class BacktestSummary:
    evaluated_days: int
    precision_at_10: float
    precision_at_20: float
    ndcg_at_20: float
    top10_average_diff: float
    top10_average_answer_score: float
