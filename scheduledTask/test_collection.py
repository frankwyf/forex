from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import sqlite3
from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase, TransactionTestCase
from django.db import close_old_connections, connection as django_connection
from django.utils import timezone

from .collection import collect_recent_snapshot
from .models import CollectionResult, CollectionRun, RecentData, RecentSnapshot
from .quality import recent_quality
from .importers import replace_recent_data_from_csv


class CollectionTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.rows = [
            RecentData(symbol="EUR/USD", date=self.now - timedelta(minutes=i), open=1, high=2, low=1, close=2)
            for i in range(10)
        ]

    def publish(self, rows):
        with (
            patch("scheduledTask.collection.validated_recent_batch", return_value=rows),
            patch("scheduledTask.collection.shutil.rmtree"),
        ):
            return collect_recent_snapshot(lambda: "synthetic-batch")

    def test_success_and_failed_insert_preserve_snapshot(self):
        self.assertEqual(self.publish(self.rows), 10)
        snapshot = RecentSnapshot.objects.get(pk=1)
        original = snapshot.run_id
        with patch("scheduledTask.collection.RecentData.objects.bulk_create", side_effect=DatabaseError):
            self.assertEqual(self.publish(self.rows), 0)
        snapshot.refresh_from_db()
        self.assertEqual(snapshot.run_id, original)
        self.assertEqual(RecentData.objects.count(), 10)
        self.assertEqual(CollectionRun.objects.filter(status="failed").count(), 1)
        self.assertEqual(CollectionResult.objects.get(run_id=original).written_rows, 10)

    def test_failed_provider_records_rejection(self):
        self.assertEqual(collect_recent_snapshot(lambda: None), 0)
        self.assertEqual(CollectionRun.objects.get().status, "rejected")
        self.assertFalse(RecentSnapshot.objects.exists())

    def test_regressions_are_recorded_in_observation_mode(self):
        self.publish(self.rows)
        self.assertEqual(self.publish(self.rows[:2]), 2)
        self.assertEqual(RecentData.objects.count(), 2)
        self.assertEqual(RecentSnapshot.objects.get(pk=1).run.results.get().quality, "coverage_regression")

    def test_old_market_end_is_recorded(self):
        self.publish(self.rows)
        older = [RecentData(symbol="EUR/USD", date=self.now - timedelta(days=1), open=1, high=2, low=1, close=2)]
        self.assertEqual(self.publish(older), 1)
        self.assertEqual(RecentSnapshot.objects.get(pk=1).run.results.get().quality, "market_time_regression")

    def test_rolling_window_allows_lower_count(self):
        self.publish(self.rows)
        run = RecentSnapshot.objects.get(pk=1).run
        candidate = {"EUR/USD": {"market_end": self.now, "candidate_rows": 2}}
        self.assertEqual(recent_quality(candidate, run, self.now.date() + timedelta(days=1)),
                         {"EUR/USD": "observed"})

    def test_missing_observed_day_is_flagged_without_calendar_assumptions(self):
        anchor = self.now.replace(hour=12, minute=0, second=0, microsecond=0)
        rows = [
            RecentData(symbol="EUR/USD", date=anchor - timedelta(days=day, minutes=i),
                       open=1, high=2, low=1, close=2)
            for day in range(6) for i in range(10)
        ]
        self.publish(rows)
        self.publish(rows[:20] + rows[30:])
        self.assertEqual(RecentSnapshot.objects.get(pk=1).run.results.get().quality, "coverage_gap")

    def test_missing_leading_day_is_flagged_when_still_in_requested_window(self):
        now = self.now
        rows = [
            RecentData(symbol="EUR/USD", date=now - timedelta(days=day), open=1, high=2, low=1, close=2)
            for day in range(5)
        ]
        self.publish(rows)
        # The candidate omits the earliest observed day but retains the latest.
        self.publish(rows[:4])
        self.assertEqual(RecentSnapshot.objects.get(pk=1).run.results.get().quality, "coverage_gap")

    def test_recent_page_shows_failure_and_success(self):
        # Windows clocks can return the same timestamp for consecutive runs.
        with patch("scheduledTask.collection.timezone.now", return_value=self.now):
            self.publish(self.rows)
        with patch("scheduledTask.collection.timezone.now", return_value=self.now + timedelta(seconds=1)):
            collect_recent_snapshot(lambda: None)
        response = self.client.get("/visual/recent/")
        self.assertContains(response, "Market evidence")
        evidence = self.client.get("/visual/get_recent_evidence/", {"symbol": "EUR/USD"}).json()["evidence"]
        self.assertEqual(evidence["provenance"], "committed")
        self.assertEqual(evidence["latest_attempt"]["status"], "rejected")

    def test_provider_outcomes_are_recorded_without_raw_errors(self):
        def collector(report, today):
            self.assertEqual(today, self.now.date())
            report("EURUSD_recent.csv", "collected")
            report("USDJPY_recent.csv", "provider_failed")
            return None

        self.assertEqual(collect_recent_snapshot(collector, with_report=True), 0)
        results = dict(CollectionResult.objects.values_list("symbol", "error_code"))
        self.assertEqual(results, {"EUR/USD": "not_published", "USD/JPY": "provider_failed"})

    def test_direct_import_clears_stale_provenance(self):
        self.publish(self.rows)
        with patch("scheduledTask.importers.validated_recent_batch", return_value=self.rows):
            replace_recent_data_from_csv("synthetic")
        self.assertIsNone(RecentSnapshot.objects.get(pk=1).run_id)


class CollectionOrderingTests(TransactionTestCase):
    def test_locked_database_preserves_previous_snapshot(self):
        now = timezone.now()
        rows = [RecentData(symbol="EUR/USD", date=now, open=1, high=1, low=1, close=1)]
        with (patch("scheduledTask.collection.validated_recent_batch", return_value=rows),
              patch("scheduledTask.collection.shutil.rmtree")):
            self.assertEqual(collect_recent_snapshot(lambda: "synthetic"), 1)
            snapshot_id = RecentSnapshot.objects.get(pk=1).run_id
            lock = sqlite3.connect(django_connection.settings_dict["NAME"], timeout=0.05)
            try:
                def locked_collection():
                    lock.execute("BEGIN IMMEDIATE")
                    with django_connection.cursor() as cursor:
                        cursor.execute("PRAGMA busy_timeout=50")
                    return "synthetic"

                self.assertEqual(collect_recent_snapshot(locked_collection), 0)
            finally:
                lock.rollback()
                lock.close()
                with django_connection.cursor() as cursor:
                    cursor.execute("PRAGMA busy_timeout=5000")
        self.assertEqual(RecentSnapshot.objects.get(pk=1).run_id, snapshot_id)
        self.assertEqual(RecentData.objects.count(), 1)

    def test_late_older_run_cannot_replace_newer_snapshot(self):
        older_started, newer_done = Event(), Event()
        now = timezone.now()

        def row(price):
            return [RecentData(symbol="EUR/USD", date=now, open=price, high=price,
                               low=price, close=price)]

        def older():
            close_old_connections()
            try:
                def collect():
                    older_started.set()
                    if not newer_done.wait(10):
                        raise TimeoutError
                    return "older"
                return collect_recent_snapshot(collect)
            finally:
                close_old_connections()

        def newer():
            close_old_connections()
            try:
                return collect_recent_snapshot(lambda: "newer")
            finally:
                newer_done.set()
                close_old_connections()

        def validate(directory):
            return row(1 if directory == "older" else 2)

        with (
            patch("scheduledTask.collection.validated_recent_batch", side_effect=validate),
            patch("scheduledTask.collection.shutil.rmtree"),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            old = pool.submit(older)
            self.assertTrue(older_started.wait(10))
            new = pool.submit(newer)
            self.assertEqual(new.result(timeout=15), 1)
            self.assertEqual(old.result(timeout=15), 0)
        self.assertEqual(RecentData.objects.get().close, 2)
        self.assertEqual(CollectionRun.objects.get(error_code="late_batch").status, "rejected")
