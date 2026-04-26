from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScoreWeights:
    name: str
    store_components: dict[str, float]
    machine_components: dict[str, float]
    seat_components: dict[str, float]


DEFAULT_WEIGHTS = ScoreWeights(
    name="balanced",
    store_components={
        "calendar_strength": 0.32,
        "announcement_strength": 0.28,
        "recent_store_heat": 0.20,
        "regime_stability": 0.20,
    },
    machine_components={
        "machine_setting_prior": 0.42,
        "machine_recent_shape": 0.18,
        "machine_theory_fit": 0.0,
        "machine_answer_fit": 0.0,
        "machine_store_synergy": 0.18,
        "machine_event_affinity": 0.12,
        "machine_lifecycle": 0.10,
    },
    seat_components={
        "seat_history_score": 0.24,
        "adjacency_score": 0.18,
        "floor_position_score": 0.14,
        "recent_reset_score": 0.14,
        "seat_event_affinity": 0.18,
        "tail_event_affinity": 0.12,
        "seat_answer_fit": 0.0,
        "tail_answer_fit": 0.0,
        "block_answer_fit": 0.0,
    },
)


WALK_FORWARD_PROFILES = (
    DEFAULT_WEIGHTS,
    ScoreWeights(
        name="store_heavy",
        store_components={
            "calendar_strength": 0.38,
            "announcement_strength": 0.28,
            "recent_store_heat": 0.20,
            "regime_stability": 0.14,
        },
        machine_components={
            "machine_setting_prior": 0.38,
            "machine_recent_shape": 0.16,
            "machine_theory_fit": 0.0,
            "machine_answer_fit": 0.0,
            "machine_store_synergy": 0.22,
            "machine_event_affinity": 0.16,
            "machine_lifecycle": 0.10,
        },
        seat_components={
            "seat_history_score": 0.20,
            "adjacency_score": 0.22,
            "floor_position_score": 0.18,
            "recent_reset_score": 0.12,
            "seat_event_affinity": 0.16,
            "tail_event_affinity": 0.12,
            "seat_answer_fit": 0.0,
            "tail_answer_fit": 0.0,
            "block_answer_fit": 0.0,
        },
    ),
    ScoreWeights(
        name="machine_heavy",
        store_components={
            "calendar_strength": 0.28,
            "announcement_strength": 0.22,
            "recent_store_heat": 0.28,
            "regime_stability": 0.22,
        },
        machine_components={
            "machine_setting_prior": 0.46,
            "machine_recent_shape": 0.20,
            "machine_theory_fit": 0.0,
            "machine_answer_fit": 0.0,
            "machine_store_synergy": 0.12,
            "machine_event_affinity": 0.16,
            "machine_lifecycle": 0.06,
        },
        seat_components={
            "seat_history_score": 0.26,
            "adjacency_score": 0.16,
            "floor_position_score": 0.10,
            "recent_reset_score": 0.18,
            "seat_event_affinity": 0.18,
            "tail_event_affinity": 0.12,
            "seat_answer_fit": 0.0,
            "tail_answer_fit": 0.0,
            "block_answer_fit": 0.0,
        },
    ),
    ScoreWeights(
        name="seat_heavy",
        store_components={
            "calendar_strength": 0.30,
            "announcement_strength": 0.25,
            "recent_store_heat": 0.18,
            "regime_stability": 0.27,
        },
        machine_components={
            "machine_setting_prior": 0.40,
            "machine_recent_shape": 0.16,
            "machine_theory_fit": 0.0,
            "machine_answer_fit": 0.0,
            "machine_store_synergy": 0.16,
            "machine_event_affinity": 0.10,
            "machine_lifecycle": 0.18,
        },
        seat_components={
            "seat_history_score": 0.24,
            "adjacency_score": 0.22,
            "floor_position_score": 0.12,
            "recent_reset_score": 0.10,
            "seat_event_affinity": 0.20,
            "tail_event_affinity": 0.12,
            "seat_answer_fit": 0.0,
            "tail_answer_fit": 0.0,
            "block_answer_fit": 0.0,
        },
    ),
    ScoreWeights(
        name="event_heavy",
        store_components={
            "calendar_strength": 0.30,
            "announcement_strength": 0.40,
            "recent_store_heat": 0.14,
            "regime_stability": 0.16,
        },
        machine_components={
            "machine_setting_prior": 0.37,
            "machine_recent_shape": 0.16,
            "machine_theory_fit": 0.0,
            "machine_answer_fit": 0.0,
            "machine_store_synergy": 0.22,
            "machine_event_affinity": 0.15,
            "machine_lifecycle": 0.10,
        },
        seat_components={
            "seat_history_score": 0.18,
            "adjacency_score": 0.18,
            "floor_position_score": 0.10,
            "recent_reset_score": 0.20,
            "seat_event_affinity": 0.22,
            "tail_event_affinity": 0.12,
            "seat_answer_fit": 0.0,
            "tail_answer_fit": 0.0,
            "block_answer_fit": 0.0,
        },
    ),
    ScoreWeights(
        name="machine_answer_combo",
        store_components={
            "calendar_strength": 0.28,
            "announcement_strength": 0.22,
            "recent_store_heat": 0.28,
            "regime_stability": 0.22,
        },
        machine_components={
            "machine_setting_prior": 0.4340,
            "machine_recent_shape": 0.1887,
            "machine_theory_fit": 0.0,
            "machine_answer_fit": 0.0566,
            "machine_store_synergy": 0.1132,
            "machine_event_affinity": 0.1509,
            "machine_lifecycle": 0.0566,
        },
        seat_components={
            "seat_history_score": 0.2203,
            "adjacency_score": 0.1356,
            "floor_position_score": 0.0847,
            "recent_reset_score": 0.1525,
            "seat_event_affinity": 0.1525,
            "tail_event_affinity": 0.1017,
            "seat_answer_fit": 0.0508,
            "tail_answer_fit": 0.0508,
            "block_answer_fit": 0.0508,
        },
    ),
    ScoreWeights(
        name="espace_block_answer",
        store_components={
            "calendar_strength": 0.30,
            "announcement_strength": 0.40,
            "recent_store_heat": 0.14,
            "regime_stability": 0.16,
        },
        machine_components={
            "machine_setting_prior": 0.37,
            "machine_recent_shape": 0.16,
            "machine_theory_fit": 0.0,
            "machine_answer_fit": 0.0,
            "machine_store_synergy": 0.22,
            "machine_event_affinity": 0.15,
            "machine_lifecycle": 0.10,
        },
        seat_components={
            "seat_history_score": 0.1698,
            "adjacency_score": 0.1698,
            "floor_position_score": 0.0943,
            "recent_reset_score": 0.1887,
            "seat_event_affinity": 0.2075,
            "tail_event_affinity": 0.1132,
            "seat_answer_fit": 0.0,
            "tail_answer_fit": 0.0,
            "block_answer_fit": 0.0566,
        },
    ),
    ScoreWeights(
        name="maruhan_tail_answer",
        store_components={
            "calendar_strength": 0.30,
            "announcement_strength": 0.40,
            "recent_store_heat": 0.14,
            "regime_stability": 0.16,
        },
        machine_components={
            "machine_setting_prior": 0.37,
            "machine_recent_shape": 0.16,
            "machine_theory_fit": 0.0,
            "machine_answer_fit": 0.0,
            "machine_store_synergy": 0.22,
            "machine_event_affinity": 0.15,
            "machine_lifecycle": 0.10,
        },
        seat_components={
            "seat_history_score": 0.1698,
            "adjacency_score": 0.1698,
            "floor_position_score": 0.0943,
            "recent_reset_score": 0.1887,
            "seat_event_affinity": 0.2075,
            "tail_event_affinity": 0.1132,
            "seat_answer_fit": 0.0,
            "tail_answer_fit": 0.0566,
            "block_answer_fit": 0.0,
        },
    ),
)


def profile_by_name(name: str) -> ScoreWeights:
    for profile in WALK_FORWARD_PROFILES:
        if profile.name == name:
            return profile
    if name == DEFAULT_WEIGHTS.name:
        return DEFAULT_WEIGHTS
    raise KeyError(f"Unknown weight profile: {name}")
