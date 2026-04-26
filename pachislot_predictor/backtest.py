from __future__ import annotations

from datetime import date, timedelta
from math import log2
from statistics import mean

from .models import BacktestEntry, BacktestSummary, EventObservation, ManagerChange, Prediction, SeatObservation
from .scoring import Predictor
from .utils import clamp


class BacktestEngine:
    def __init__(self, predictor: Predictor):
        self.predictor = predictor

    def run(
        self,
        store_id: str,
        start_date: date,
        end_date: date,
        seat_observations: list[SeatObservation],
        event_observations: list[EventObservation] | None = None,
        manager_changes: list[ManagerChange] | None = None,
        positive_threshold: float = 65.0,
        history_window_days: int = 60,
    ) -> tuple[BacktestSummary, dict[date, list[BacktestEntry]]]:
        event_observations = event_observations or []
        manager_changes = manager_changes or []
        store_records = [item for item in seat_observations if item.store_id == store_id]
        effective_history_window_days = self.predictor.history_window_days_for_store(
            store_id,
            history_window_days,
        )
        available_dates = sorted(
            day for day in {item.date for item in store_records} if start_date <= day <= end_date
        )

        day_entries: dict[date, list[BacktestEntry]] = {}
        precision10_values = []
        precision20_values = []
        ndcg20_values = []
        top10_diffs = []
        top10_answers = []

        for target_date in available_dates:
            history = [
                item
                for item in store_records
                if target_date - timedelta(days=effective_history_window_days) <= item.date < target_date
            ]
            if not history:
                continue

            prepared = self.predictor.prepare_day_features(
                store_id=store_id,
                target_date=target_date,
                seat_observations=store_records,
                event_observations=event_observations,
                manager_changes=manager_changes,
                history_window_days=effective_history_window_days,
            )
            if not prepared:
                continue
            predictions = self.predictor.rank_prepared_features(prepared, limit=20)

            actual_records = [item for item in store_records if item.date == target_date]
            answer_scores = self.predictor.compute_answer_scores(actual_records, history)
            diff_by_seat = {item.seat_no: item.diff for item in actual_records}

            entries = [
                BacktestEntry(
                    prediction=prediction,
                    answer_score=answer_scores.get(prediction.seat_no, 0.0),
                    diff=diff_by_seat.get(prediction.seat_no, 0),
                )
                for prediction in predictions
                if prediction.seat_no in diff_by_seat
            ]
            if not entries:
                continue

            ranked10 = entries[:10]
            ranked20 = entries[:20]
            precision10_values.append(self._precision_at(ranked10, positive_threshold))
            precision20_values.append(self._precision_at(ranked20, positive_threshold))
            ndcg20_values.append(self._ndcg_at(ranked20))
            top10_diffs.append(mean(item.diff for item in ranked10))
            top10_answers.append(mean(item.answer_score for item in ranked10))
            day_entries[target_date] = entries

        summary = BacktestSummary(
            evaluated_days=len(day_entries),
            precision_at_10=round(mean(precision10_values), 4) if precision10_values else 0.0,
            precision_at_20=round(mean(precision20_values), 4) if precision20_values else 0.0,
            ndcg_at_20=round(mean(ndcg20_values), 4) if ndcg20_values else 0.0,
            top10_average_diff=round(mean(top10_diffs), 2) if top10_diffs else 0.0,
            top10_average_answer_score=round(mean(top10_answers), 2) if top10_answers else 0.0,
        )
        return summary, day_entries

    def _precision_at(self, ranked: list[BacktestEntry], positive_threshold: float) -> float:
        if not ranked:
            return 0.0
        positives = sum(1 for item in ranked if item.answer_score >= positive_threshold)
        return positives / len(ranked)

    def _ndcg_at(self, ranked: list[BacktestEntry]) -> float:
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
        return clamp(dcg / idcg)


def _discount(index: int) -> float:
    if index <= 1:
        return 1.0
    return log2(index + 1)
