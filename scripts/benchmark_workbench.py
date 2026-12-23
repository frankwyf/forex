"""Measure legacy and evidence views on an isolated synthetic 30-day dataset."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    with TemporaryDirectory(prefix="forex-workbench-benchmark-") as directory:
        os.environ.update(DJANGO_SETTINGS_MODULE="forex.test_settings", DJANGO_LOAD_ENV_FILE="0",
                          FOREX_VERIFY_DIR=directory, DJANGO_DEBUG="True", DJANGO_DEMO_MODE="0",
                          DJANGO_SECRET_KEY="synthetic-benchmark", DJANGO_ALLOWED_HOSTS="testserver")
        import django
        django.setup()
        from datetime import timedelta
        from django.core.management import call_command
        from django.test import Client
        from django.utils import timezone
        from scheduledTask.models import CollectionRun, CollectionResult, RecentData, RecentSnapshot
        from django.db import connections

        call_command("migrate", verbosity=0, interactive=False)
        start = timezone.now().replace(second=0, microsecond=0) - timedelta(days=30)
        rows = []
        for i in range(21601):
            price = 1 + (i % 97) / 1000
            rows.append(RecentData(symbol="EUR/USD", date=start + timedelta(minutes=2*i),
                                   open=price, high=price + .01, low=price - .01, close=price))
        RecentData.objects.bulk_create(rows, batch_size=500)
        end = rows[-1].date
        run = CollectionRun.objects.create(started_at=end, committed_at=end, status="success",
                                            requested_start=start.date(), requested_end=end.date())
        CollectionResult.objects.create(run=run, symbol="EUR/USD", market_start=start,
                                         market_end=end, candidate_rows=len(rows), written_rows=len(rows))
        RecentSnapshot.objects.create(run=run)
        query = RecentData.objects.filter(symbol="EUR/USD", date__gte=start, date__lte=end).order_by("date")
        plan = query.explain()
        client = Client()
        results = {}
        for label, path in (("legacy", "/visual/get_recent_chart/"),
                            ("evidence", "/visual/get_recent_evidence/")):
            timings = []
            for i in range(6):
                before = perf_counter()
                response = client.get(path, {"symbol": "EUR/USD", "time_range": "1m"})
                elapsed = (perf_counter() - before) * 1000
                if response.status_code != 200:
                    raise RuntimeError(f"{label}: HTTP {response.status_code}")
                if i:
                    timings.append(elapsed)
            results[label] = {"response_bytes": len(response.content),
                              "median_ms": round(median(timings), 3),
                              "samples_ms": [round(t, 3) for t in timings]}
            if label == "evidence":
                payload = response.json()
                results[label]["chart_points"] = len(payload["points"])
                assert payload["evidence"]["count"] == len(rows)
                assert len(payload["points"]) <= 2000
        print(json.dumps({"fixture": "synthetic 2-minute UTC observations", "source_points": len(rows),
                          "warm_requests": 5, "sqlite_query_plan": plan, "results": results}, indent=2))
        connections.close_all()


if __name__ == "__main__":
    main()
