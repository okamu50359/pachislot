from datetime import date
import unittest

from pachislot_predictor.calendar_rules import rule_matches
from pachislot_predictor.models import CalendarRule


class CalendarRuleTest(unittest.TestCase):
    def test_day_of_month_rule_matches(self) -> None:
        rule = CalendarRule(
            name="6のつく日",
            event_type="old_event_day",
            prior_strength=0.7,
            condition={"day_of_month": [6, 16, 26]},
        )
        self.assertTrue(rule_matches(date(2026, 4, 16), rule))
        self.assertFalse(rule_matches(date(2026, 4, 15), rule))

    def test_last_day_of_month_rule_matches(self) -> None:
        rule = CalendarRule(
            name="月末",
            event_type="monthly_feature_day",
            prior_strength=0.7,
            condition={"last_day_of_month": True},
        )
        self.assertTrue(rule_matches(date(2026, 2, 28), rule))
        self.assertFalse(rule_matches(date(2026, 2, 27), rule))


if __name__ == "__main__":
    unittest.main()
