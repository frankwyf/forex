"""Evaluate observe-v1 on local ECB-format daily rates in an isolated SQLite DB.

Input is a Frankfurter provider/ecb CSV with date, base, quote, rate columns.
This is a daily coverage proxy and cannot validate intraday 2m data.
"""
import argparse
import csv
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def load_rates(path):
    rates = defaultdict(dict)
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            day = date.fromisoformat(row["date"])
            if row["base"] != "EUR" or row["quote"] not in {"USD", "JPY", "GBP", "CHF"}:
                raise ValueError("Unexpected base or quote")
            value = float(row["rate"])
            if not 0 < value < float("inf") or row["quote"] in rates[day]:
                raise ValueError("Invalid or duplicate rate")
            rates[day][row["quote"]] = value
    if not rates or any(set(values) != {"USD", "JPY", "GBP", "CHF"} for values in rates.values()):
        raise ValueError("Incomplete currency observations")
    return rates


def evaluate(rates):
    from django.conf import settings
    from scheduledTask.models import CollectionResult, CollectionRun, RecentData
    from scheduledTask.quality import recent_quality

    from django.db import connection
    expected = Path(os.environ["FOREX_VERIFY_DIR"]).resolve() / "checks.sqlite3"
    if (settings.SETTINGS_MODULE != "forex.test_settings"
            or Path(connection.settings_dict["NAME"]).resolve() != expected):
        raise RuntimeError("Evaluation requires its isolated SQLite database")
    series = defaultdict(dict)
    for day, values in sorted(rates.items()):
        if day.year != 2025:
            continue
        for symbol, value in {
            "EUR/USD": values["USD"], "EUR/GBP": values["GBP"],
            "EUR/JPY": values["JPY"], "USD/JPY": values["JPY"] / values["USD"],
        }.items():
            series[symbol][day] = value
    all_days = sorted(series["EUR/USD"])
    if len(all_days) < 120:
        raise ValueError("At least 120 daily observations required")
    counts = defaultdict(Counter)
    for end in all_days[60:]:
        start = end - timedelta(days=59)
        previous_start = start - timedelta(days=1)
        previous_end = end - timedelta(days=1)
        RecentData.objects.all().delete()
        CollectionRun.objects.all().delete()
        run = CollectionRun.objects.create(
            requested_start=previous_start, requested_end=previous_end,
            started_at=datetime.combine(previous_end, time.min, timezone.utc), status="success",
        )
        candidates = {}
        old_rows = []
        for symbol, values in series.items():
            def row(day):
                value = values[day]
                return RecentData(symbol=symbol, date=datetime.combine(day, time.min, timezone.utc),
                                  open=value, high=value, low=value, close=value)
            old = [row(day) for day in values if previous_start <= day <= previous_end]
            new = [row(day) for day in values if start <= day <= end]
            if not old or not new:
                continue
            old_rows.extend(old)
            CollectionResult.objects.create(run=run, symbol=symbol, candidate_rows=len(old),
                written_rows=len(old), market_start=old[0].date, market_end=old[-1].date)
            candidates[symbol] = new
        RecentData.objects.bulk_create(old_rows)
        for symbol, rows in candidates.items():
            scenarios = {
                "normal_roll": rows,
                "drop_middle_day": [r for r in rows if r.date.date() != rows[len(rows)//2].date.date()],
                "truncate_old_half": rows[len(rows)//2:],
                "stale_end": [r for r in rows if r.date.date() < previous_end - timedelta(days=4)],
            }
            for name, sample in scenarios.items():
                candidate = {symbol: {"candidate_rows": len(sample), "market_end": sample[-1].date}}
                code = recent_quality(candidate, run, start, sample).get(symbol, "unknown")
                counts[name][code] += 1
    return {"days": len(all_days), "symbols": sorted(series), "observations": dict(counts)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    rates = load_rates(args.csv)
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    with TemporaryDirectory(prefix="forex-quality-") as tmp:
        os.environ.update(DJANGO_SETTINGS_MODULE="forex.test_settings", DJANGO_LOAD_ENV_FILE="0",
                          FOREX_VERIFY_DIR=tmp, DJANGO_DEBUG="True",
                          DJANGO_SECRET_KEY="synthetic-evaluation-only")
        import django
        django.setup()
        from django.core.management import call_command
        call_command("migrate", verbosity=0, interactive=False)
        print(json.dumps(evaluate(rates), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
