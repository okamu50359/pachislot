from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta
from statistics import mean

from .calendar_rules import rule_matches
from .machine_profiles import (
    answer_heuristics,
    canonical_machine_type,
    machine_setting_profile,
    machine_type_weights,
    position_bias_value,
    required_games,
)
from .models import (
    EventObservation,
    ManagerChange,
    Prediction,
    PreparedSeatFeatures,
    SeatObservation,
    StoreConfig,
)
from .utils import clamp, percent_rank, safe_mean
from .weights import DEFAULT_WEIGHTS, ScoreWeights, profile_by_name


EVENT_TYPE_WEIGHTS = {
    "old_event_day": 0.70,
    "monthly_feature_day": 0.72,
    "anniversary": 0.90,
    "manager_day": 0.82,
    "manager_change": 0.88,
    "guest_visit": 0.60,
    "media_coverage": 0.58,
    "new_machine_intro": 0.68,
    "machine_recommendation": 0.75,
    "tail_hint": 0.74,
    "block_hint": 0.76,
    "floor_hint": 0.72,
    "holiday_related": 0.55,
    "character_birthday_related": 0.72,
}


class Predictor:
    def __init__(self, store_configs: dict[str, StoreConfig], weights: ScoreWeights | None = None):
        self.store_configs = store_configs
        self.weights = weights or DEFAULT_WEIGHTS
        self._has_explicit_weights = weights is not None
        self._historical_answer_cache: dict[tuple[str, int, int, int, date, date], dict[tuple[date, str], float]] = {}

    def history_window_days_for_store(self, store_id: str, requested_days: int) -> int:
        if requested_days > 0:
            return requested_days
        store_config = self.store_configs.get(store_id)
        if store_config and store_config.preferred_history_window_days > 0:
            return store_config.preferred_history_window_days
        return 60

    def predict_day(
        self,
        store_id: str,
        target_date: date,
        seat_observations: list[SeatObservation],
        event_observations: list[EventObservation] | None = None,
        manager_changes: list[ManagerChange] | None = None,
        history_window_days: int = 0,
    ) -> list[Prediction]:
        prepared = self.prepare_day_features(
            store_id=store_id,
            target_date=target_date,
            seat_observations=seat_observations,
            event_observations=event_observations,
            manager_changes=manager_changes,
            history_window_days=history_window_days,
        )
        return self.rank_prepared_features(prepared)

    def prepare_day_features(
        self,
        store_id: str,
        target_date: date,
        seat_observations: list[SeatObservation],
        event_observations: list[EventObservation] | None = None,
        manager_changes: list[ManagerChange] | None = None,
        history_window_days: int = 60,
    ) -> list[PreparedSeatFeatures]:
        if store_id not in self.store_configs:
            raise KeyError(f"Unknown store_id: {store_id}")

        event_observations = event_observations or []
        manager_changes = manager_changes or []

        store_config = self.store_configs[store_id]
        history_window_days = self.history_window_days_for_store(store_id, history_window_days)
        active_weights = self._weights_for_store(store_id)
        historical = [
            observation
            for observation in seat_observations
            if observation.store_id == store_id
            and observation.date < target_date
            and observation.date >= target_date - timedelta(days=history_window_days)
        ]
        if not historical:
            return []

        recent_cutoff = min(30, history_window_days)
        recent = [item for item in historical if target_date - timedelta(days=recent_cutoff) <= item.date]
        support = [item for item in historical if item.date < target_date - timedelta(days=recent_cutoff)]
        candidates = self._latest_assignments(historical)
        events = [
            event for event in event_observations if event.store_id == store_id and event.date == target_date
        ]
        matched_rules = [rule for rule in store_config.calendar_rules if rule_matches(target_date, rule)]
        current_event_types = {event.event_type for event in events}
        current_event_names = {event.event_name for event in events}
        matching_event_dates = {
            event.date
            for event in event_observations
            if event.store_id == store_id
            and event.date < target_date
            and (
                event.event_type in current_event_types
                or event.event_name in current_event_names
            )
        }

        historical_day_scores = self._build_daily_store_scores(recent + support)
        store_components = self._store_score_components(
            store_config=store_config,
            target_date=target_date,
            events=events,
            historical_day_scores=historical_day_scores,
            manager_changes=manager_changes,
            recent_records=recent,
        )

        recent_by_machine: dict[str, list[SeatObservation]] = defaultdict(list)
        support_by_machine: dict[str, list[SeatObservation]] = defaultdict(list)
        recent_by_seat: dict[str, list[SeatObservation]] = defaultdict(list)
        recent_by_row: dict[str, list[SeatObservation]] = defaultdict(list)
        recent_by_tail: dict[str, list[SeatObservation]] = defaultdict(list)
        answer_values_by_machine: dict[str, list[float]] = defaultdict(list)
        answer_values_by_seat: dict[str, list[float]] = defaultdict(list)
        answer_values_by_tail: dict[str, list[float]] = defaultdict(list)
        answer_values_by_block: dict[str, list[float]] = defaultdict(list)
        use_answer_fit_features = self._uses_answer_fit_features(active_weights)
        historical_answer_scores = (
            self._build_historical_answer_scores(store_id, seat_observations, history_window_days)
            if use_answer_fit_features
            else {}
        )
        for record in recent:
            recent_by_machine[record.machine_name].append(record)
            recent_by_seat[record.seat_no].append(record)
            if record.row_id:
                recent_by_row[record.row_id].append(record)
            tail_key = _extract_tail_digit(record.seat_no)
            if tail_key is not None:
                recent_by_tail[tail_key].append(record)
        for record in support:
            support_by_machine[record.machine_name].append(record)
        if use_answer_fit_features:
            for record in historical:
                answer_score = historical_answer_scores.get((record.date, record.seat_no))
                if answer_score is None:
                    continue
                answer_value = clamp(answer_score / 100.0)
                answer_values_by_machine[record.machine_name].append(answer_value)
                answer_values_by_seat[record.seat_no].append(answer_value)
                tail_key = _extract_tail_digit(record.seat_no)
                if tail_key is not None:
                    answer_values_by_tail[tail_key].append(answer_value)
                block_key = _extract_seat_block(record.seat_no)
                if block_key is not None:
                    answer_values_by_block[block_key].append(answer_value)

        recent_diffs = [item.diff for item in recent]
        recent_games = [item.games for item in recent]
        recent_metric_peers = _build_metric_peers(recent)
        machine_component_cache: dict[str, dict[str, float]] = {}
        prepared: list[PreparedSeatFeatures] = []
        for candidate in candidates:
            machine_components = machine_component_cache.get(candidate.machine_name)
            if machine_components is None:
                machine_components = self._machine_score_components(
                    candidate=candidate,
                    target_date=target_date,
                    machine_recent=recent_by_machine.get(candidate.machine_name, []),
                    machine_support=support_by_machine.get(candidate.machine_name, []),
                    matched_rules=matched_rules,
                    matching_event_dates=matching_event_dates,
                    recent_metric_peers=recent_metric_peers,
                    machine_answer_values=answer_values_by_machine.get(candidate.machine_name, []),
                    machine_theory_strength=store_config.machine_theory_strength,
                )
                machine_component_cache[candidate.machine_name] = machine_components

            candidate_tail = _extract_tail_digit(candidate.seat_no)
            candidate_block = _extract_seat_block(candidate.seat_no)
            seat_components, seat_bonus_components = self._seat_score_components(
                candidate=candidate,
                seat_recent=recent_by_seat.get(candidate.seat_no, []),
                row_recent=recent_by_row.get(candidate.row_id, []),
                tail_recent=recent_by_tail.get(candidate_tail, []),
                matching_event_dates=matching_event_dates,
                recent_diffs=recent_metric_peers.get("diff", []),
                events=events,
                store_config=store_config,
                seat_answer_values=answer_values_by_seat.get(candidate.seat_no, []),
                tail_answer_values=answer_values_by_tail.get(candidate_tail, []),
                block_answer_values=answer_values_by_block.get(candidate_block, []),
            )
            prepared.append(
                PreparedSeatFeatures(
                    date=target_date,
                    store_id=store_id,
                    seat_no=candidate.seat_no,
                    machine_name=candidate.machine_name,
                    machine_type=canonical_machine_type(candidate.machine_type),
                    store_components=dict(store_components),
                    machine_components=dict(machine_components),
                    seat_components=seat_components,
                    seat_bonus_components=seat_bonus_components,
                )
            )
        return prepared

    def rank_prepared_features(
        self,
        prepared_features: list[PreparedSeatFeatures],
        weights: ScoreWeights | None = None,
        limit: int | None = None,
    ) -> list[Prediction]:
        if weights is None and prepared_features:
            weights = self._weights_for_store(prepared_features[0].store_id)
        else:
            weights = weights or self.weights
        scored_rows: list[tuple[PreparedSeatFeatures, float, float, float, float]] = []
        for feature in prepared_features:
            store_score = sum(
                weights.store_components.get(name, 0.0) * value for name, value in feature.store_components.items()
            )
            machine_score = sum(
                weights.machine_components.get(name, 0.0) * value for name, value in feature.machine_components.items()
            )
            seat_score = sum(
                weights.seat_components.get(name, 0.0) * value for name, value in feature.seat_components.items()
            )
            seat_score = clamp(seat_score + sum(feature.seat_bonus_components.values()))

            machine_type = canonical_machine_type(feature.machine_type)
            weights_by_type = machine_type_weights(machine_type)
            total_score = 100.0 * (
                weights_by_type["store"] * store_score
                + weights_by_type["machine"] * machine_score
                + weights_by_type["seat"] * seat_score
            )
            scored_rows.append((feature, total_score, store_score, machine_score, seat_score))

        return self._diversified_rank(scored_rows, limit=limit)

    def _weights_for_store(self, store_id: str) -> ScoreWeights:
        if self._has_explicit_weights:
            return self.weights
        store_config = self.store_configs.get(store_id)
        if not store_config or not store_config.preferred_weight_profile:
            return self.weights
        try:
            return profile_by_name(store_config.preferred_weight_profile)
        except KeyError:
            return self.weights

    def compute_answer_scores(
        self,
        day_records: list[SeatObservation],
        historical_records: list[SeatObservation],
    ) -> dict[str, float]:
        if not day_records:
            return {}

        known_diff_records = [record for record in day_records if not _has_missing_diff(record)]
        store_diffs = sorted([record.diff for record in known_diff_records] or [record.diff for record in day_records])
        history_by_machine: dict[str, list[SeatObservation]] = defaultdict(list)
        for historical_record in historical_records:
            history_by_machine[historical_record.machine_name].append(historical_record)
        peer_cache: dict[tuple[str, str], list[float]] = {}
        scores: dict[str, float] = {}
        for record in day_records:
            heuristics = answer_heuristics(record.machine_type)
            machine_history = history_by_machine.get(record.machine_name, [])
            feature_scores: list[float] = []
            feature_weights: list[float] = []

            def peers_for(name: str) -> list[float]:
                cache_key = (record.machine_name, name)
                if cache_key in peer_cache:
                    return peer_cache[cache_key]
                if name == "diff":
                    values = [item.diff for item in machine_history if not _has_missing_diff(item)]
                else:
                    values = [getattr(item, name) for item in machine_history]
                values = sorted(values)
                peer_cache[cache_key] = values
                return values

            def add_feature(name: str, value: float, peers: list[float]) -> None:
                weight = heuristics.get(name, 0.0)
                if weight <= 0:
                    return
                feature_scores.append(_percent_rank_sorted(value, peers))
                feature_weights.append(weight)

            add_feature("games", record.games, peers_for("games"))
            machine_diff_history = peers_for("diff")
            if not _has_missing_diff(record):
                add_feature("diff", record.diff, machine_diff_history)
            add_feature("bb", record.bb, peers_for("bb"))
            add_feature("rb", record.rb, peers_for("rb"))
            add_feature("art", record.art, peers_for("art"))
            add_feature("cz", record.cz, peers_for("cz"))
            add_feature("first_hits", record.first_hits, peers_for("first_hits"))
            add_feature("direct_hits", record.direct_hits, peers_for("direct_hits"))

            if feature_weights:
                machine_close_fit = sum(
                    score * weight for score, weight in zip(feature_scores, feature_weights)
                ) / sum(feature_weights)
            else:
                machine_close_fit = 0.5

            if _has_missing_diff(record):
                normalized_diff_score = 0.35
                store_day_relative_rank = 0.35
                data_quality_confidence = 0.78
            else:
                normalized_diff_score = _percent_rank_sorted(record.diff, machine_diff_history)
                store_day_relative_rank = _percent_rank_sorted(record.diff, store_diffs)
                data_quality_confidence = 1.0
            play_volume_confidence = clamp(record.games / required_games(record.machine_type))
            total = 100.0 * (
                0.45 * machine_close_fit
                + 0.30 * normalized_diff_score
                + 0.15 * play_volume_confidence
                + 0.10 * store_day_relative_rank
            ) * data_quality_confidence
            scores[record.seat_no] = round(total, 2)

        return scores

    def _uses_answer_fit_features(self, weights: ScoreWeights) -> bool:
        return any(
            weights.machine_components.get(name, 0.0) > 0
            for name in ("machine_answer_fit",)
        ) or any(
            weights.seat_components.get(name, 0.0) > 0
            for name in ("seat_answer_fit", "tail_answer_fit", "block_answer_fit")
        )

    def _latest_assignments(self, historical_records: list[SeatObservation]) -> list[SeatObservation]:
        latest_by_seat: dict[str, SeatObservation] = {}
        for record in sorted(historical_records, key=lambda item: (item.date, item.seat_no)):
            latest_by_seat[record.seat_no] = record
        return list(latest_by_seat.values())

    def _build_historical_answer_scores(
        self,
        store_id: str,
        records: list[SeatObservation],
        history_window_days: int,
    ) -> dict[tuple[date, str], float]:
        store_records = [record for record in records if record.store_id == store_id]
        if not store_records:
            return {}

        first_date = min(record.date for record in store_records)
        last_date = max(record.date for record in store_records)
        cache_key = (store_id, history_window_days, id(records), len(records), first_date, last_date)
        if cache_key in self._historical_answer_cache:
            return self._historical_answer_cache[cache_key]

        records_by_date: dict[date, list[SeatObservation]] = defaultdict(list)
        for record in store_records:
            records_by_date[record.date].append(record)

        answer_scores: dict[tuple[date, str], float] = {}
        for target_date in sorted(records_by_date):
            day_history = [
                record
                for record in store_records
                if target_date - timedelta(days=history_window_days) <= record.date < target_date
            ]
            if not day_history:
                continue
            daily_scores = self.compute_answer_scores(records_by_date[target_date], day_history)
            for record in records_by_date[target_date]:
                if record.seat_no in daily_scores:
                    answer_scores[(record.date, record.seat_no)] = daily_scores[record.seat_no]
        self._historical_answer_cache[cache_key] = answer_scores
        return answer_scores

    def _store_score_components(
        self,
        store_config: StoreConfig,
        target_date: date,
        events: list[EventObservation],
        historical_day_scores: dict[date, float],
        manager_changes: list[ManagerChange],
        recent_records: list[SeatObservation],
    ) -> dict[str, float]:
        matched_rules = [rule for rule in store_config.calendar_rules if rule_matches(target_date, rule)]
        calendar_components = []
        for rule in matched_rules:
            matched_history = [
                score for history_date, score in historical_day_scores.items() if rule_matches(history_date, rule)
            ]
            historical_score = safe_mean(matched_history, default=rule.prior_strength)
            calendar_components.append((rule.prior_strength + historical_score) / 2.0)
        calendar_strength = safe_mean(calendar_components, default=0.45)

        announcement_points = []
        for event in events:
            event_weight = EVENT_TYPE_WEIGHTS.get(event.event_type, 0.55)
            announcement_points.append(event.intensity * event.confidence * event_weight)
        announcement_strength = clamp(sum(announcement_points), 0.0, 1.0)

        recent_window_dates = sorted({record.date for record in recent_records})[-7:]
        recent_store_heat = safe_mean(
            (historical_day_scores.get(history_date, 0.5) for history_date in recent_window_dates),
            default=0.5,
        )

        relevant_changes = [
            change
            for change in manager_changes
            if change.store_id == store_config.store_id and change.change_date <= target_date
        ]
        regime_stability = 1.0
        if relevant_changes:
            latest_change = max(relevant_changes, key=lambda item: item.change_date)
            days_since_change = (target_date - latest_change.change_date).days
            if days_since_change < 14:
                regime_stability = clamp(0.30 + 0.05 * days_since_change)
            elif days_since_change < 30:
                regime_stability = clamp(0.65 + 0.01 * (days_since_change - 14))

        return {
            "calendar_strength": calendar_strength,
            "announcement_strength": announcement_strength,
            "recent_store_heat": recent_store_heat,
            "regime_stability": regime_stability,
        }

    def _machine_score_components(
        self,
        candidate: SeatObservation,
        target_date: date,
        machine_recent: list[SeatObservation],
        machine_support: list[SeatObservation],
        matched_rules: list,
        matching_event_dates: set[date],
        recent_metric_peers: dict[str, list[float]],
        machine_answer_values: list[float],
        machine_theory_strength: float,
    ) -> dict[str, float]:
        machine_history = machine_support + machine_recent
        setting_profile = machine_setting_profile(candidate.machine_name, candidate.machine_type)
        recent_positive_rate = safe_mean((1.0 if item.diff > 0 else 0.0 for item in machine_recent), default=0.5)
        machine_signal_prior = safe_mean(
            (
                0.55 * _percent_rank_sorted(item.diff, recent_metric_peers.get("diff", []))
                + 0.45 * _percent_rank_sorted(item.games, recent_metric_peers.get("games", []))
                for item in machine_recent
            ),
            default=0.5,
        )
        recent_game_rank = _percent_rank_sorted(safe_mean((item.games for item in machine_recent), 0.0), recent_metric_peers.get("games", []))
        recent_diff_rank = _percent_rank_sorted(safe_mean((item.diff for item in machine_recent), 0.0), recent_metric_peers.get("diff", []))
        machine_theory_fit = _machine_theory_fit(
            records=machine_recent,
            metric_weights=setting_profile.metric_weights,
            recent_metric_peers=recent_metric_peers,
            volatility=setting_profile.volatility,
        )
        # The public machine setting pages contain useful directionality, but many
        # high-signal items are not visible in scraped hall data. Keep this as a
        # light prior and let store history dominate.
        theory_blend = 0.06 * setting_profile.theory_confidence * clamp(machine_theory_strength)
        machine_setting_prior = clamp(
            (1.0 - theory_blend) * machine_signal_prior
            + theory_blend * machine_theory_fit
        )

        machine_recent_shape = clamp(
            0.60 * recent_diff_rank
            + 0.40 * recent_game_rank
        )
        machine_answer_fit = _answer_history_fit(machine_answer_values, default=machine_setting_prior)

        if matched_rules:
            synergy_days = {item.date for item in machine_recent if any(rule_matches(item.date, rule) for rule in matched_rules)}
            synergy_records = [item for item in machine_recent if item.date in synergy_days]
            machine_store_synergy = safe_mean(
                (1.0 if item.diff > 0 else 0.0 for item in synergy_records),
                default=recent_positive_rate,
            )
        else:
            machine_store_synergy = recent_positive_rate

        event_affinity_records = [
            item for item in machine_history if item.date in matching_event_dates
        ]
        machine_event_affinity = safe_mean(
            (1.0 if item.diff > 0 else 0.0 for item in event_affinity_records),
            default=machine_store_synergy,
        )

        first_seen_date = min((item.date for item in machine_history), default=target_date - timedelta(days=60))
        age_days = (target_date - first_seen_date).days
        if age_days <= 7:
            machine_lifecycle = 0.72
        elif age_days <= 21:
            machine_lifecycle = 0.62
        else:
            machine_lifecycle = 0.50

        return {
            "machine_setting_prior": machine_setting_prior,
            "machine_recent_shape": machine_recent_shape,
            "machine_theory_fit": machine_theory_fit,
            "machine_answer_fit": machine_answer_fit,
            "machine_store_synergy": machine_store_synergy,
            "machine_event_affinity": machine_event_affinity,
            "machine_lifecycle": machine_lifecycle,
        }

    def _seat_score_components(
        self,
        candidate: SeatObservation,
        seat_recent: list[SeatObservation],
        row_recent: list[SeatObservation],
        tail_recent: list[SeatObservation],
        matching_event_dates: set[date],
        recent_diffs: list[int],
        events: list[EventObservation],
        store_config: StoreConfig,
        seat_answer_values: list[float],
        tail_answer_values: list[float],
        block_answer_values: list[float],
    ) -> tuple[dict[str, float], dict[str, float]]:
        seat_history_score = safe_mean(
            (_percent_rank_sorted(item.diff, recent_diffs) for item in seat_recent),
            default=0.5,
        )

        adjacency_candidates = []
        candidate_no = _extract_numeric_tail(candidate.seat_no)
        for item in row_recent:
            item_no = _extract_numeric_tail(item.seat_no)
            if candidate_no is not None and item_no is not None and abs(item_no - candidate_no) == 1:
                adjacency_candidates.append(item)
        adjacency_score = safe_mean(
            (_percent_rank_sorted(item.diff, recent_diffs) for item in adjacency_candidates),
            default=0.5,
        )

        position_values = [
            position_bias_value(tag, store_config.position_biases.get(tag)) for tag in candidate.position_tags
        ]
        floor_position_score = safe_mean(position_values, default=0.5)

        last_three = sorted(seat_recent, key=lambda item: item.date)[-3:]
        last_three_strength = safe_mean((_percent_rank_sorted(item.diff, recent_diffs) for item in last_three), default=0.5)
        if last_three_strength >= 0.75:
            recent_reset_score = 0.35
        elif last_three_strength >= 0.55:
            recent_reset_score = 0.48
        else:
            recent_reset_score = 0.60

        seat_event_affinity = safe_mean(
            (
                1.0 if item.diff > 0 else 0.0
                for item in seat_recent
                if item.date in matching_event_dates
            ),
            default=seat_history_score,
        )

        tail_event_affinity = safe_mean(
            (
                1.0 if item.diff > 0 else 0.0
                for item in tail_recent
                if item.date in matching_event_dates
            ),
            default=adjacency_score,
        )
        seat_answer_fit = _answer_history_fit(seat_answer_values, default=seat_history_score)
        tail_answer_fit = _answer_history_fit(tail_answer_values, default=tail_event_affinity)
        block_answer_fit = _answer_history_fit(block_answer_values, default=adjacency_score)

        tail_bonus = 0.0
        floor_bonus = 0.0
        machine_bonus = 0.0
        for event in events:
            if event.tail_hint and candidate_no is not None and event.tail_hint == str(candidate_no % 10):
                tail_bonus = max(tail_bonus, 0.12 * event.confidence)
            if event.floor_hint and candidate.floor_id and event.floor_hint == candidate.floor_id:
                floor_bonus = max(floor_bonus, 0.08 * event.confidence)
            if event.machine_hint and event.machine_hint.lower() in candidate.machine_name.lower():
                machine_bonus = max(machine_bonus, 0.15 * event.confidence)

        components = {
            "seat_history_score": seat_history_score,
            "adjacency_score": adjacency_score,
            "floor_position_score": floor_position_score,
            "recent_reset_score": recent_reset_score,
            "seat_event_affinity": seat_event_affinity,
            "tail_event_affinity": tail_event_affinity,
            "seat_answer_fit": seat_answer_fit,
            "tail_answer_fit": tail_answer_fit,
            "block_answer_fit": block_answer_fit,
        }
        bonuses = {
            "tail_bonus": tail_bonus,
            "floor_bonus": floor_bonus,
            "machine_bonus": machine_bonus,
        }
        return components, bonuses

    def _build_explanations(self, feature: PreparedSeatFeatures) -> list[str]:
        explanations = [
            f"店日付補正 {feature.store_components['calendar_strength']:.2f}",
            f"告知補正 {feature.store_components['announcement_strength']:.2f}",
            f"直近店熱量 {feature.store_components['recent_store_heat']:.2f}",
            f"体制安定度 {feature.store_components['regime_stability']:.2f}",
            f"機種事前強度 {feature.machine_components['machine_setting_prior']:.2f}",
            f"機種直近形状 {feature.machine_components['machine_recent_shape']:.2f}",
            f"機種理論判別 {feature.machine_components['machine_theory_fit']:.2f}",
            f"機種答え合わせ適合 {feature.machine_components['machine_answer_fit']:.2f}",
            f"店×機種相性 {feature.machine_components['machine_store_synergy']:.2f}",
            f"イベント相性 {feature.machine_components['machine_event_affinity']:.2f}",
            f"導入周期補正 {feature.machine_components['machine_lifecycle']:.2f}",
            f"台履歴 {feature.seat_components['seat_history_score']:.2f}",
            f"並び {feature.seat_components['adjacency_score']:.2f}",
            f"位置補正 {feature.seat_components['floor_position_score']:.2f}",
            f"反動補正 {feature.seat_components['recent_reset_score']:.2f}",
            f"台イベント相性 {feature.seat_components['seat_event_affinity']:.2f}",
            f"末尾イベント相性 {feature.seat_components['tail_event_affinity']:.2f}",
            f"台答え合わせ適合 {feature.seat_components['seat_answer_fit']:.2f}",
            f"末尾答え合わせ適合 {feature.seat_components['tail_answer_fit']:.2f}",
            f"ブロック答え合わせ適合 {feature.seat_components['block_answer_fit']:.2f}",
        ]
        if feature.seat_bonus_components["tail_bonus"]:
            explanations.append(f"末尾示唆 {feature.seat_bonus_components['tail_bonus']:.2f}")
        if feature.seat_bonus_components["floor_bonus"]:
            explanations.append(f"フロア示唆 {feature.seat_bonus_components['floor_bonus']:.2f}")
        if feature.seat_bonus_components["machine_bonus"]:
            explanations.append(f"機種示唆 {feature.seat_bonus_components['machine_bonus']:.2f}")
        return explanations

    def _build_daily_store_scores(self, records: list[SeatObservation]) -> dict[date, float]:
        grouped: dict[date, list[SeatObservation]] = defaultdict(list)
        for record in records:
            grouped[record.date].append(record)

        if not grouped:
            return {}

        mean_diffs = {day: mean(item.diff for item in day_records) for day, day_records in grouped.items()}
        mean_games = {day: mean(item.games for item in day_records) for day, day_records in grouped.items()}
        diff_values = list(mean_diffs.values())
        game_values = list(mean_games.values())
        results: dict[date, float] = {}
        for day, day_records in grouped.items():
            win_rate = sum(1 for item in day_records if item.diff > 0) / len(day_records)
            diff_rank = percent_rank(mean_diffs[day], diff_values)
            game_rank = percent_rank(mean_games[day], game_values)
            results[day] = clamp(0.50 * diff_rank + 0.30 * win_rate + 0.20 * game_rank)
        return results

    def _diversified_rank(
        self,
        scored_rows: list[tuple[PreparedSeatFeatures, float, float, float, float]],
        limit: int | None = None,
    ) -> list[Prediction]:
        remaining = list(scored_rows)
        selected: list[Prediction] = []
        machine_counts: dict[str, int] = defaultdict(int)
        tail_counts: dict[str, int] = defaultdict(int)
        block_counts: dict[str, int] = defaultdict(int)
        store_id = scored_rows[0][0].store_id if scored_rows else ""
        store_config = self.store_configs.get(store_id)
        diversity_penalty_strength = clamp(
            store_config.diversity_penalty_strength if store_config else 1.0,
            0.0,
            3.0,
        )

        while remaining and (limit is None or len(selected) < limit):
            best_index = 0
            best_adjusted_score = float("-inf")
            for index, (feature, base_total, store_score, machine_score, seat_score) in enumerate(remaining):
                adjusted_score = base_total - diversity_penalty_strength * self._diversity_penalty(
                    feature,
                    machine_counts,
                    tail_counts,
                    block_counts,
                )
                if adjusted_score > best_adjusted_score:
                    best_adjusted_score = adjusted_score
                    best_index = index

            feature, base_total, store_score, machine_score, seat_score = remaining.pop(best_index)
            prediction_total = round(best_adjusted_score, 2)
            selected.append(
                Prediction(
                    date=feature.date,
                    store_id=feature.store_id,
                    seat_no=feature.seat_no,
                    machine_name=feature.machine_name,
                    machine_type=canonical_machine_type(feature.machine_type),
                    total_score=prediction_total,
                    store_score=round(store_score * 100.0, 2),
                    machine_score=round(machine_score * 100.0, 2),
                    seat_score=round(seat_score * 100.0, 2),
                    explanation=tuple(self._build_explanations(feature)),
                )
            )
            machine_counts[feature.machine_name] += 1
            tail_key = _extract_tail_digit(feature.seat_no)
            if tail_key is not None:
                tail_counts[tail_key] += 1
            block_key = _extract_seat_block(feature.seat_no)
            if block_key is not None:
                block_counts[block_key] += 1

        return selected

    def _diversity_penalty(
        self,
        feature: PreparedSeatFeatures,
        machine_counts: dict[str, int],
        tail_counts: dict[str, int],
        block_counts: dict[str, int],
    ) -> float:
        machine_affinity = feature.machine_components["machine_event_affinity"]
        machine_synergy = feature.machine_components["machine_store_synergy"]
        allowed_machine_repeats = 2
        if feature.machine_type in {"a", "bt"}:
            allowed_machine_repeats = 3
        if machine_affinity >= 0.72 or machine_synergy >= 0.78:
            allowed_machine_repeats += 1

        machine_count = machine_counts.get(feature.machine_name, 0)
        machine_penalty = max(0, machine_count - allowed_machine_repeats + 1) * (4.0 - 2.0 * machine_affinity)

        tail_key = _extract_tail_digit(feature.seat_no)
        tail_count = tail_counts.get(tail_key, 0) if tail_key is not None else 0
        tail_penalty = max(0, tail_count - 1) * (1.5 - 0.8 * feature.seat_components["tail_event_affinity"])

        block_key = _extract_seat_block(feature.seat_no)
        block_count = block_counts.get(block_key, 0) if block_key is not None else 0
        block_penalty = max(0, block_count - 2) * (1.2 - 0.6 * feature.seat_components["seat_event_affinity"])

        return max(0.0, machine_penalty + tail_penalty + block_penalty)


def _extract_numeric_tail(seat_no: str) -> int | None:
    digits = "".join(character for character in seat_no if character.isdigit())
    if not digits:
        return None
    return int(digits)


def _has_missing_diff(record: SeatObservation) -> bool:
    return "min_repo_diff_missing" in record.notes


def _answer_history_fit(values: list[float], default: float) -> float:
    if not values:
        return default
    hit_rate = sum(1 for value in values if value >= 0.65) / len(values)
    return clamp(0.70 * mean(values) + 0.30 * hit_rate)


def _build_metric_peers(records: list[SeatObservation]) -> dict[str, list[float]]:
    metrics = ("games", "diff", "bb", "rb", "art", "cz", "first_hits", "direct_hits")
    peers: dict[str, list[float]] = {}
    for metric in metrics:
        values = [float(getattr(record, metric)) for record in records]
        meaningful_values = _meaningful_peer_values(values)
        peers[metric] = sorted(meaningful_values)
    return peers


def _machine_theory_fit(
    records: list[SeatObservation],
    metric_weights: dict[str, float],
    recent_metric_peers: dict[str, list[float]],
    volatility: float,
) -> float:
    if not records or not metric_weights:
        return 0.5

    weighted_scores = []
    weights = []
    total_declared_weight = sum(metric_weights.values()) or 1.0
    for metric, weight in metric_weights.items():
        peers = recent_metric_peers.get(metric, [])
        if not peers:
            continue
        average_value = safe_mean((float(getattr(record, metric, 0.0)) for record in records), default=0.0)
        weighted_scores.append(_percent_rank_sorted(average_value, peers))
        weights.append(weight)

    if not weights:
        return 0.5

    visible_delta = sum((score - 0.5) * weight for score, weight in zip(weighted_scores, weights))
    raw_fit = 0.5 + visible_delta / total_declared_weight
    volatility_discount = 1.0 - 0.20 * clamp(volatility)
    return clamp(0.5 + (raw_fit - 0.5) * volatility_discount)


def _meaningful_peer_values(values: list[float]) -> list[float]:
    if not values:
        return []
    unique_values = set(values)
    if len(unique_values) <= 1:
        return []
    if unique_values == {0.0}:
        return []
    return values


def _percent_rank_sorted(value: float, sorted_peers: list[int] | list[float]) -> float:
    if not sorted_peers:
        return 0.5
    return clamp(bisect_right(sorted_peers, value) / len(sorted_peers))


def _extract_tail_digit(seat_no: str) -> str | None:
    number = _extract_numeric_tail(seat_no)
    if number is None:
        return None
    return str(number % 10)


def _extract_seat_block(seat_no: str) -> str | None:
    number = _extract_numeric_tail(seat_no)
    if number is None:
        return None
    return str(number // 10)
