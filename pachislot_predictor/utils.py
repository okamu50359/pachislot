from __future__ import annotations

from statistics import mean
from typing import Iterable, Sequence


def clamp(value: float, lower: float = 0.0, upper: float = 1.0) -> float:
    return max(lower, min(upper, value))


def safe_mean(values: Iterable[float], default: float = 0.0) -> float:
    values = list(values)
    if not values:
        return default
    return mean(values)


def sigmoid(value: float) -> float:
    # Lightweight approximation that keeps the implementation dependency free.
    if value >= 0:
        return 1.0 / (1.0 + 2.718281828459045 ** (-value))
    positive = 2.718281828459045 ** value
    return positive / (1.0 + positive)


def percent_rank(value: float, peers: Sequence[float]) -> float:
    if not peers:
        return 0.5
    lower_or_equal = sum(1 for peer in peers if peer <= value)
    return clamp(lower_or_equal / len(peers))


def normalize_by_baseline(value: float, baseline: float, scale: float) -> float:
    if scale <= 0:
        return 0.5
    return sigmoid((value - baseline) / scale)


def parse_pipe_set(raw: str | None) -> set[str]:
    if not raw:
        return set()
    return {item.strip() for item in raw.split("|") if item.strip()}
