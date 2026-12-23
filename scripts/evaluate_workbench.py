"""Evaluate frozen synthetic workbench tasks against isolated SQLite."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Frozen cases use independently specified expected values.
TASKS = [
    ("fresh", "EUR/USD", "1d", "provenance", "committed"),
    ("legacy", "GBP/USD", "1d", "provenance", "unknown"),
    ("stale", "EUR/USD", "1d", "stale", True),
    ("fresh_btc", "bitcoin", "1d", "stale", False),
    ("failed", "EUR/USD", "1d", "latest_attempt.status", "failed"),
    ("change", "EUR/USD", "1d", "change_pct", 100.0),
    ("high", "EUR/USD", "1d", "high", 3.0),
    ("low", "EUR/USD", "1d", "low", 1.0),
    ("count", "EUR/USD", "1d", "count", 2),
    ("zone", "EUR/USD", "1d", "timezone", "UTC"),
    ("gap", "EUR/USD", "1d", "observed_quality.gap_count", 1),
    ("unknown", "GBP/USD", "1d", "observed_quality.status", "unknown_interval"),
    ("single", "bitcoin", "1d", "change_reason", "insufficient_points"),
    ("range", "EUR/USD", "1m", "range", "1m"),
    ("window", "EUR/USD", "1w", "sampling.source_points", 2),
    ("btc_count", "bitcoin", "1w", "count", 1),
    ("btc_change", "bitcoin", "1m", "change_pct", None),
    ("btc_gap", "bitcoin", "1d", "observed_quality.gap_count", 0),
    ("btc_quality", "bitcoin", "1d", "observed_quality.status", "no_observed_gaps"),
    ("legacy_quality", "GBP/USD", "1w", "quality", "unknown"),
    ("legacy_snapshot", "GBP/USD", "1w", "snapshot", None),
    ("legacy_reason", "GBP/USD", "1d", "change_reason", "insufficient_points"),
    ("eur_interval", "EUR/USD", "1d", "interval", "2m"),
    ("eur_sampling", "EUR/USD", "1d", "sampling.chart_points", 2),
    ("eur_gap_status", "EUR/USD", "1d", "observed_quality.status", "calendar_unknown"),
    ("eur_quality", "EUR/USD", "1d", "quality", "unknown"),
    ("eur_run", "EUR/USD", "1d", "snapshot.status", "success"),
    ("btc_run", "bitcoin", "1d", "snapshot.status", "success"),
    ("legacy_end", "GBP/USD", "1d", "market_end", "present"),
    ("failure_reason", "EUR/USD", "1d", "latest_attempt.error_code", ""),

]


def main():
    with TemporaryDirectory(prefix="forex-workbench-eval-") as directory:
        os.environ.update(DJANGO_SETTINGS_MODULE="forex.test_settings", DJANGO_LOAD_ENV_FILE="0",
                          FOREX_VERIFY_DIR=directory, DJANGO_DEBUG="True", DJANGO_DEMO_MODE="0",
                          DJANGO_SECRET_KEY="synthetic-evaluation", DJANGO_ALLOWED_HOSTS="testserver")
        import django
        django.setup()
        from django.core.management import call_command
        from django.test import Client
        from django.utils import timezone
        from datetime import timedelta
        from scheduledTask.models import CollectionRun, CollectionResult, RecentData, RecentSnapshot
        call_command("migrate", verbosity=0, interactive=False)
        now = timezone.now()
        run = CollectionRun.objects.create(started_at=now, committed_at=now,
            requested_start=now.date(), requested_end=now.date(), status="success")
        RecentSnapshot.objects.create(run=run)
        old = now - timedelta(days=7)
        for symbol, dates in {"EUR/USD": [old, old + timedelta(minutes=10)],
                              "bitcoin": [now]}.items():
            RecentData.objects.bulk_create([
                RecentData(symbol=symbol, date=d, open=1, high=3, low=1, close=1 if i == 0 else 2)
                for i, d in enumerate(dates)
            ])
            CollectionResult.objects.create(run=run, symbol=symbol, market_start=dates[0],
                market_end=dates[-1], candidate_rows=len(dates), written_rows=len(dates))
        RecentData.objects.create(symbol="GBP/USD", date=now, open=1, high=2, low=1, close=1)
        CollectionRun.objects.create(started_at=now + timedelta(seconds=1),
            requested_start=now.date(), requested_end=now.date(), status="failed")
        client = Client()
        outcomes = []
        for name, symbol, window, field, expected in TASKS:
            start = perf_counter()
            response = client.get("/visual/get_recent_evidence/", {"symbol": symbol, "time_range": window})
            value = response.json()["evidence"]
            for part in field.split("."):
                value = value[part]
            if expected == "present":
                value = "present" if value else None
            elapsed = (perf_counter() - start) * 1000
            # The legacy chart exposes only axis and OHLC series. Score facts
            # directly available from that payload, with no hidden database reads.
            legacy_start = perf_counter()
            legacy = client.get("/visual/get_recent_chart/", {"symbol": symbol, "time_range": window})
            chart = legacy.json()
            legacy_value = None
            available = False
            if legacy.status_code == 200:
                series = {item["name"]: [point[-1] if isinstance(point, list) else point
                          for point in item["data"]] for item in chart["series"]}
                close = series["Close"]
                if field == "count":
                    legacy_value, available = len(close), True
                elif field == "high" and close:
                    legacy_value, available = max(series["High"]), True
                elif field == "low" and close:
                    legacy_value, available = min(series["Low"]), True
                elif field == "change_pct" and len(close) >= 2 and close[0]:
                    legacy_value, available = (close[-1] / close[0] - 1) * 100, True
                elif field == "change_reason" and len(close) < 2:
                    legacy_value, available = "insufficient_points", True
            outcomes.append({"task": name, "correct": value == expected,
                             "milliseconds": round(elapsed, 3),
                             "legacy_available": available,
                             "legacy_correct": available and legacy_value == expected,
                             "legacy_ms": round((perf_counter() - legacy_start) * 1000, 3)})
        print(json.dumps({"tasks": outcomes, "passed": sum(x["correct"] for x in outcomes),
                          "total": len(outcomes),
                          "legacy_directly_available": sum(x["legacy_available"] for x in outcomes),
                          "legacy_correct": sum(x["legacy_correct"] for x in outcomes)}, indent=2))
        from django.db import connections
        connections.close_all()
        return int(not all(x["correct"] for x in outcomes))


if __name__ == "__main__":
    raise SystemExit(main())
