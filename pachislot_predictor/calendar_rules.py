from __future__ import annotations

import calendar as month_calendar
from datetime import date

from .models import CalendarRule


WEEKDAY_NAMES = {
    "mon": 0,
    "tue": 1,
    "wed": 2,
    "thu": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
}


def rule_matches(target_date: date, rule: CalendarRule) -> bool:
    condition = rule.condition or {}

    if "day_of_month" in condition:
        days = {int(value) for value in condition["day_of_month"]}
        if target_date.day not in days:
            return False

    if condition.get("last_day_of_month"):
        last_day = month_calendar.monthrange(target_date.year, target_date.month)[1]
        if target_date.day != last_day:
            return False

    if condition.get("month_day_equal") and target_date.month != target_date.day:
        return False

    if "weekdays" in condition:
        weekday_values = set()
        for weekday in condition["weekdays"]:
            if isinstance(weekday, int):
                weekday_values.add(weekday)
            else:
                weekday_values.add(WEEKDAY_NAMES[str(weekday).lower()[:3]])
        if target_date.weekday() not in weekday_values:
            return False

    if "annual_dates" in condition:
        target_key = f"{target_date.month:02d}-{target_date.day:02d}"
        if target_key not in set(condition["annual_dates"]):
            return False

    return bool(condition)
