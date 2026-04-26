from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import mean

from .backtest import _discount
from .models import (
    BacktestEntry,
    BacktestSummary,
    EventObservation,
    ManagerChange,
    SeatObservation,
)
from .scoring import Predictor
from .weights import DEFAULT_WEIGHTS, ScoreWeights, WALK_FORWARD_PROFILES


@dataclass(frozen=True)
class WalkForwardDayResult:
    target_date: date
    selected_profile: str
    selection_score: float
    top_prediction_seat: str
    top_prediction_score: float
    precision_at_10: float
    top10_average_answer_score: float


@dataclass(frozen=True)
class WalkForwardSummary:
    evaluated_days: int
    average_selection_score: float
    precision_at_10: float
    precision_at_20: float
    ndcg_at_20: float
    top10_average_diff: float
    top10_average_answer_score: float
    profile_win_counts: dict[str, int]


class WalkForwardOptimizer:
    def __init__(self, store_configs: dict[str, object], profiles: tuple[ScoreWeights, ...] = WALK_FORWARD_PROFILES):
        self.store_configs = store_configs
        self.profiles = profiles or (DEFAULT_WEIGHTS,)

    def run(
        self,
        store_id: str,
        evaluation_start: date,
        evaluation_end: date,
        seat_observations: list[SeatObservation],
        event_observations: list[EventObservation] | None = None,
        manager_changes: list[ManagerChange] | None = None,
        history_window_days: int = 30,
        min_training_days: int = 7,
        positive_threshold: float = 65.0,
    ) -> tuple[WalkForwardSummary, list[WalkForwardDayResult], dict[date, list[BacktestEntry]]]:
        event_observations = event_observations or []
        manager_changes = manager_changes or []
        store_records = [item for item in seat_observations if item.store_id == store_id]
        if not store_records:
            return (
                WalkForwardSummary(0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, {}),
                [],
                {},
            )

        records_by_date: dict[date, list[SeatObservation]] = defaultdict(list)
        for record in store_records:
            records_by_date[record.date].append(record)

        predictor = Predictor(
            self.store_configs,
            weights=_feature_preparation_weights(self.profiles),
        )
        all_relevant_dates = sorted(
            day
            for day in records_by_date
            if evaluation_start - timedelta(days=history_window_days) <= day <= evaluation_end
        )
        prepared_cache: dict[date, list] = {}
        answer_cache: dict[date, tuple[dict[str, float], dict[str, int]]] = {}
        for target_date in all_relevant_dates:
            history = [
                item
                for item in store_records
                if target_date - timedelta(days=history_window_days) <= item.date < target_date
            ]
            prepared = predictor.prepare_day_features(
                store_id=store_id,
                target_date=target_date,
                seat_observations=store_records,
                event_observations=event_observations,
                manager_changes=manager_changes,
                history_window_days=history_window_days,
            )
            if not prepared:
                continue
            actual_records = records_by_date.get(target_date, [])
            answer_scores = predictor.compute_answer_scores(actual_records, history)
            diff_by_seat = {item.seat_no: item.diff for item in actual_records}
            prepared_cache[target_date] = prepared
            answer_cache[target_date] = (answer_scores, diff_by_seat)

        scored_entries_cache: dict[tuple[date, str], list[BacktestEntry]] = {}
        for target_date, prepared in prepared_cache.items():
            answer_scores, diff_by_seat = answer_cache[target_date]
            for profile in self.profiles:
                predictions = predictor.rank_prepared_features(prepared, weights=profile, limit=20)
                scored_entries_cache[(target_date, profile.name)] = [
                    BacktestEntry(
                        prediction=prediction,
                        answer_score=answer_scores.get(prediction.seat_no, 0.0),
                        diff=diff_by_seat.get(prediction.seat_no, 0),
                    )
                    for prediction in predictions
                    if prediction.seat_no in diff_by_seat
                ]

        evaluation_dates = sorted(
            day for day in prepared_cache if evaluation_start <= day <= evaluation_end and day in records_by_date
        )
        prepared_dates = sorted(prepared_cache)

        selected_profiles = Counter()
        selection_scores = []
        day_results: list[WalkForwardDayResult] = []
        combined_entries: dict[date, list[BacktestEntry]] = {}
        precision10_values = []
        precision20_values = []
        ndcg20_values = []
        top10_diffs = []
        top10_answers = []

        for target_date in evaluation_dates:
            training_start = target_date - timedelta(days=history_window_days)
            training_dates = [
                day
                for day in prepared_dates
                if training_start <= day < target_date and (day, self.profiles[0].name) in scored_entries_cache
            ]
            if len(training_dates) < min_training_days:
                continue

            best_profile, selection_score = self._select_profile(
                training_dates=training_dates,
                scored_entries_cache=scored_entries_cache,
                positive_threshold=positive_threshold,
            )
            entries = scored_entries_cache.get((target_date, best_profile.name), [])
            if not entries:
                continue

            day_summary = _aggregate_entries([entries], positive_threshold)
            precision10_values.append(day_summary.precision_at_10)
            precision20_values.append(day_summary.precision_at_20)
            ndcg20_values.append(day_summary.ndcg_at_20)
            top10_answers.append(day_summary.top10_average_answer_score)
            top10_diffs.append(day_summary.top10_average_diff)
            selected_profiles[best_profile.name] += 1
            selection_scores.append(selection_score)
            combined_entries[target_date] = entries
            day_results.append(
                WalkForwardDayResult(
                    target_date=target_date,
                    selected_profile=best_profile.name,
                    selection_score=round(selection_score, 4),
                    top_prediction_seat=entries[0].prediction.seat_no,
                    top_prediction_score=entries[0].prediction.total_score,
                    precision_at_10=round(day_summary.precision_at_10, 4),
                    top10_average_answer_score=round(day_summary.top10_average_answer_score, 2),
                )
            )

        summary = WalkForwardSummary(
            evaluated_days=len(day_results),
            average_selection_score=round(mean(selection_scores), 4) if selection_scores else 0.0,
            precision_at_10=round(mean(precision10_values), 4) if precision10_values else 0.0,
            precision_at_20=round(mean(precision20_values), 4) if precision20_values else 0.0,
            ndcg_at_20=round(mean(ndcg20_values), 4) if ndcg20_values else 0.0,
            top10_average_diff=round(mean(top10_diffs), 2) if top10_diffs else 0.0,
            top10_average_answer_score=round(mean(top10_answers), 2) if top10_answers else 0.0,
            profile_win_counts=dict(selected_profiles),
        )
        return summary, day_results, combined_entries

    def compare_profiles(
        self,
        store_id: str,
        evaluation_start: date,
        evaluation_end: date,
        seat_observations: list[SeatObservation],
        event_observations: list[EventObservation] | None = None,
        manager_changes: list[ManagerChange] | None = None,
        history_window_days: int = 30,
        positive_threshold: float = 65.0,
    ) -> dict[str, BacktestSummary]:
        event_observations = event_observations or []
        manager_changes = manager_changes or []
        store_records = [item for item in seat_observations if item.store_id == store_id]
        if not store_records:
            return {}

        records_by_date: dict[date, list[SeatObservation]] = defaultdict(list)
        for record in store_records:
            records_by_date[record.date].append(record)

        predictor = Predictor(
            self.store_configs,
            weights=_feature_preparation_weights(self.profiles),
        )
        evaluation_dates = sorted(
            day for day in records_by_date if evaluation_start <= day <= evaluation_end
        )
        entries_by_profile: dict[str, list[list[BacktestEntry]]] = {profile.name: [] for profile in self.profiles}

        for target_date in evaluation_dates:
            history = [
                item
                for item in store_records
                if target_date - timedelta(days=history_window_days) <= item.date < target_date
            ]
            if not history:
                continue
            prepared = predictor.prepare_day_features(
                store_id=store_id,
                target_date=target_date,
                seat_observations=store_records,
                event_observations=event_observations,
                manager_changes=manager_changes,
                history_window_days=history_window_days,
            )
            if not prepared:
                continue

            actual_records = records_by_date.get(target_date, [])
            answer_scores = predictor.compute_answer_scores(actual_records, history)
            diff_by_seat = {item.seat_no: item.diff for item in actual_records}
            for profile in self.profiles:
                predictions = predictor.rank_prepared_features(prepared, weights=profile, limit=20)
                entries = [
                    BacktestEntry(
                        prediction=prediction,
                        answer_score=answer_scores.get(prediction.seat_no, 0.0),
                        diff=diff_by_seat.get(prediction.seat_no, 0),
                    )
                    for prediction in predictions
                    if prediction.seat_no in diff_by_seat
                ]
                if entries:
                    entries_by_profile[profile.name].append(entries)

        return {
            profile_name: _aggregate_entries(entries_by_day, positive_threshold)
            for profile_name, entries_by_day in entries_by_profile.items()
            if entries_by_day
        }

    def _select_profile(
        self,
        training_dates: list[date],
        scored_entries_cache: dict[tuple[date, str], list[BacktestEntry]],
        positive_threshold: float,
    ) -> tuple[ScoreWeights, float]:
        best_profile = DEFAULT_WEIGHTS
        best_score = float("-inf")
        for profile in self.profiles:
            entries_by_day = [
                scored_entries_cache[(training_date, profile.name)]
                for training_date in training_dates
                if (training_date, profile.name) in scored_entries_cache
            ]
            summary = _aggregate_entries(entries_by_day, positive_threshold)
            score = _selection_metric(summary)
            if score > best_score:
                best_score = score
                best_profile = profile
        return best_profile, best_score


def _aggregate_entries(
    entries_by_day: list[list[BacktestEntry]],
    positive_threshold: float,
) -> BacktestSummary:
    precision10_values = []
    precision20_values = []
    ndcg20_values = []
    top10_diffs = []
    top10_answers = []

    for entries in entries_by_day:
        if not entries:
            continue
        ranked10 = entries[:10]
        ranked20 = entries[:20]
        precision10_values.append(_precision_at(ranked10, positive_threshold))
        precision20_values.append(_precision_at(ranked20, positive_threshold))
        ndcg20_values.append(_ndcg_at(ranked20))
        top10_diffs.append(mean(item.diff for item in ranked10))
        top10_answers.append(mean(item.answer_score for item in ranked10))

    return BacktestSummary(
        evaluated_days=len(entries_by_day),
        precision_at_10=round(mean(precision10_values), 4) if precision10_values else 0.0,
        precision_at_20=round(mean(precision20_values), 4) if precision20_values else 0.0,
        ndcg_at_20=round(mean(ndcg20_values), 4) if ndcg20_values else 0.0,
        top10_average_diff=round(mean(top10_diffs), 2) if top10_diffs else 0.0,
        top10_average_answer_score=round(mean(top10_answers), 2) if top10_answers else 0.0,
    )


def _selection_metric(summary: BacktestSummary) -> float:
    return (
        0.62 * summary.precision_at_10
        + 0.10 * summary.precision_at_20
        + 0.08 * summary.ndcg_at_20
        + 0.20 * (summary.top10_average_answer_score / 100.0)
    )


def _feature_preparation_weights(profiles: tuple[ScoreWeights, ...]) -> ScoreWeights | None:
    if not any(_profile_uses_answer_fit(profile) for profile in profiles):
        return None
    return ScoreWeights(
        name="feature_preparation_answer_fit",
        store_components={"calendar_strength": 1.0},
        machine_components={"machine_answer_fit": 1.0},
        seat_components={
            "seat_answer_fit": 1.0,
            "tail_answer_fit": 1.0,
            "block_answer_fit": 1.0,
        },
    )


def _profile_uses_answer_fit(profile: ScoreWeights) -> bool:
    return profile.machine_components.get("machine_answer_fit", 0.0) > 0 or any(
        profile.seat_components.get(name, 0.0) > 0
        for name in ("seat_answer_fit", "tail_answer_fit", "block_answer_fit")
    )


def _precision_at(ranked: list[BacktestEntry], positive_threshold: float) -> float:
    if not ranked:
        return 0.0
    positives = sum(1 for item in ranked if item.answer_score >= positive_threshold)
    return positives / len(ranked)


def _ndcg_at(ranked: list[BacktestEntry]) -> float:
    if not ranked:
        return 0.0
    dcg = 0.0
    idcg = 0.0
    ideal = sorted((item.answer_score for item in ranked), reverse=True)
    for index, item in enumerate(ranked, start=1):
        dcg += item.answer_score / _discount(index)
    for index, value in enumerate(ideal, start=1):
        idcg += value / _discount(index)
    if idcg == 0:
        return 0.0
    return dcg / idcg
