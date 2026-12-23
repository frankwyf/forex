from datetime import datetime, timedelta, timezone

from django.test import TestCase

from scheduledTask.models import CollectionResult, CollectionRun, RecentData, RecentSnapshot
from .aggregation import aggregate_ohlc
from .evidence import read_evidence
from .quality import observed_gaps


class EvidenceTests(TestCase):
    def setUp(self):
        self.now = datetime(2025, 1, 20, tzinfo=timezone.utc)
        self.run_record = CollectionRun.objects.create(
            started_at=self.now, committed_at=self.now, requested_start=self.now.date(),
            requested_end=self.now.date(), status="success",
        )
        RecentSnapshot.objects.create(run=self.run_record)

    def add_rows(self, symbol, dates):
        rows = [RecentData(symbol=symbol, date=d, open=1, high=3, low=1, close=2) for d in dates]
        RecentData.objects.bulk_create(rows)
        CollectionResult.objects.create(run=self.run_record, symbol=symbol,
            market_start=min(dates), market_end=max(dates), candidate_rows=len(rows), written_rows=len(rows))
        return rows

    def test_symbol_freshness_and_legacy_provenance(self):
        from unittest.mock import patch
        self.add_rows("EUR/USD", [self.now - timedelta(days=7)])
        self.add_rows("bitcoin", [self.now])
        with patch("visualData.evidence.timezone.now", return_value=self.now):
            eur, _ = read_evidence("EUR/USD", "1w")
            btc, _ = read_evidence("bitcoin", "1w")
        self.assertTrue(eur["stale"])
        self.assertFalse(btc["stale"])
        self.assertNotEqual(eur["version"], btc["version"])
        self.run_record.results.all().delete()
        legacy, _ = read_evidence("EUR/USD", "1w")
        self.assertEqual(legacy["provenance"], "unknown")

    def test_gap_and_aggregation(self):
        dates = [self.now + timedelta(minutes=2*i) for i in range(20) if i not in range(8, 12)]
        rows = self.add_rows("EUR/USD", dates)
        gaps = observed_gaps(rows, "2m")
        self.assertEqual(gaps["gaps"][0]["missing_intervals_estimate"], 4)
        self.assertEqual(observed_gaps(rows, None)["status"], "unknown_interval")
        buckets = aggregate_ohlc(rows, limit=3)
        self.assertLessEqual(len(buckets), 3)
        self.assertTrue(all(b["high"] == 3 and b["low"] == 1 for b in buckets))

    def test_endpoints_and_change(self):
        self.add_rows("EUR/USD", [self.now, self.now + timedelta(minutes=2)])
        response = self.client.get("/visual/get_recent_evidence/", {"symbol": "EUR/USD"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["evidence"]["change_pct"], 0)
        self.assertEqual(self.client.get(f"/visual/collection/{self.run_record.pk}/").status_code, 200)
        self.assertEqual(self.client.post("/visual/get_recent_evidence/").status_code, 405)
        self.assertEqual(self.client.get("/visual/get_recent_evidence/").status_code, 400)

    def test_zero_baseline_and_version_changes(self):
        rows = self.add_rows("EUR/USD", [self.now, self.now + timedelta(minutes=2)])
        RecentData.objects.filter(pk=rows[0].pk).update(close=0)
        facts, _ = read_evidence("EUR/USD", "1d")
        self.assertEqual(facts["change_reason"], "zero_baseline")
        RecentData.objects.filter(pk=rows[0].pk).update(close=1)
        updated, _ = read_evidence("EUR/USD", "1d")
        self.assertNotEqual(facts["version"], updated["version"])

    def test_changed_coverage_is_not_reported_as_committed(self):
        rows = self.add_rows("EUR/USD", [self.now, self.now + timedelta(minutes=2)])
        RecentData.objects.filter(pk=rows[0].pk).delete()
        facts, _ = read_evidence("EUR/USD", "1d")
        self.assertEqual(facts["provenance"], "unknown")
        self.assertIsNone(facts["snapshot"])
