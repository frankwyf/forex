"""Synthetic observations for the rolling quality policy. No provider is called."""

from datetime import date, datetime, timedelta, timezone

from django.test import TestCase

from .models import CollectionResult, CollectionRun, RecentData
from .quality import recent_quality


class QualityCalibrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.start = date(2026, 1, 1)
        cls.rows = [
            RecentData(symbol="EUR/USD", date=datetime(2026, 1, day, 12, minute, tzinfo=timezone.utc),
                       open=1, high=2, low=1, close=2)
            for day in range(1, 6) for minute in range(10)
        ]
        RecentData.objects.bulk_create(cls.rows)
        cls.baseline_run = CollectionRun.objects.create(
            requested_start=cls.start, requested_end=date(2026, 1, 6),
            started_at=datetime(2026, 1, 6, tzinfo=timezone.utc), status="success",
        )
        CollectionResult.objects.create(
            run=cls.baseline_run, symbol="EUR/USD", candidate_rows=50, written_rows=50,
            market_start=cls.rows[0].date, market_end=cls.rows[-1].date,
        )

    def test_observation_scenarios(self):
        # The 80% boundary is evaluated before observed-day gaps.
        evenly_spaced = [row for index, row in enumerate(self.rows) if index % 5 != 0]
        fewer = evenly_spaced[:-1] + [self.rows[-1]]
        fewer = list({row.date: row for row in fewer}.values())
        # Remove one more point while retaining every day and the latest timestamp.
        fewer = [row for row in fewer if row.date != self.rows[1].date]
        scenarios = [
            ("unchanged", self.rows, self.start, "observed"),
            ("exactly_80_percent", evenly_spaced, self.start, "observed"),
            ("below_80_percent", fewer, self.start, "coverage_regression"),
            ("missing_middle_day", self.rows[:20] + self.rows[30:], self.start, "coverage_gap"),
            ("missing_leading_day", self.rows[10:], self.start, "coverage_gap"),
            ("older_market_end", self.rows[:-10], self.start, "market_time_regression"),
            ("rolled_window", self.rows[20:], self.start + timedelta(days=2), "observed"),
        ]
        for name, rows, requested_start, expected in scenarios:
            with self.subTest(scenario=name):
                candidate = {"EUR/USD": {
                    "candidate_rows": len(rows), "market_end": max(row.date for row in rows),
                }}
                self.assertEqual(recent_quality(candidate, self.baseline_run, requested_start, rows),
                                 {"EUR/USD": expected})

    def test_without_baseline_quality_is_unknown(self):
        self.assertEqual(recent_quality({}, None, self.start), {})
