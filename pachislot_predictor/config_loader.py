from __future__ import annotations

import json
from pathlib import Path

from .models import CalendarRule, StoreConfig


def load_store_configs(config_dir: str | Path) -> dict[str, StoreConfig]:
    root = Path(config_dir)
    configs: dict[str, StoreConfig] = {}
    for path in sorted(root.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        rules = tuple(
            CalendarRule(
                name=item["name"],
                event_type=item["event_type"],
                prior_strength=float(item.get("prior_strength", 0.5)),
                condition=dict(item.get("condition", {})),
                persist_in_events=bool(item.get("persist_in_events", True)),
            )
            for item in raw.get("calendar_rules", [])
        )
        config = StoreConfig(
            store_id=raw["store_id"],
            display_name=raw["display_name"],
            calendar_rules=rules,
            manager_keywords=tuple(raw.get("manager_keywords", [])),
            position_biases=dict(raw.get("position_biases", {})),
            seat_sources=tuple(dict(item) for item in raw.get("seat_sources", [])),
            event_sources=tuple(dict(item) for item in raw.get("event_sources", [])),
            preferred_weight_profile=str(raw.get("preferred_weight_profile", "")),
            preferred_history_window_days=int(raw.get("preferred_history_window_days", 0) or 0),
            machine_theory_strength=float(raw.get("machine_theory_strength", 0.0) or 0.0),
            diversity_penalty_strength=float(raw.get("diversity_penalty_strength", 1.0)),
            notes=tuple(raw.get("notes", [])),
        )
        configs[config.store_id] = config
    return configs
