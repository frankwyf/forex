"""Create deterministic synthetic market data in an empty database."""

from datetime import datetime, timedelta, timezone
import math

from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from django.db import transaction

from scheduledTask.importers import HISTORICAL_FILE_SYMBOLS
from scheduledTask.models import (
    CollectionResult, CollectionRun, HistoricalData, RecentData, RecentSnapshot,
)


class Command(BaseCommand):
    help = "Seed synthetic demo rows. Refuses any database with existing market data."

    def add_arguments(self, parser):
        parser.add_argument("--evidence-scenario", action="store_true",
                            help="Include synthetic successful and failed collection evidence.")

    def handle(self, *args, **options):
        if not settings.DEMO_MODE:
            raise CommandError("Set DJANGO_DEMO_MODE=1 and select a new dedicated database before seeding synthetic data.")
        anchor = datetime(2024, 1, 1, tzinfo=timezone.utc)
        symbols = list(HISTORICAL_FILE_SYMBOLS.values())
        historical, recent = [], []
        for index, symbol in enumerate(symbols):
            for model, destination, count, step in (
                (HistoricalData, historical, 90, timedelta(days=1)),
                (RecentData, recent, 96, timedelta(minutes=30)),
            ):
                for offset in range(count):
                    price = 1 + index + offset * 0.01 + math.sin(offset / 5) * 0.02
                    destination.append(model(
                        symbol=symbol, date=anchor + offset * step,
                        open=price, high=price + 0.05,
                        low=price - 0.05, close=price + 0.01,
                    ))
        with transaction.atomic():
            if (HistoricalData.objects.exists() or RecentData.objects.exists()
                    or RecentSnapshot.objects.exists() or CollectionRun.objects.exists()):
                raise CommandError(
                    "Refusing to mix demo rows with existing market data. Use a new, dedicated demo database."
                )
            HistoricalData.objects.bulk_create(historical)
            RecentData.objects.bulk_create(recent)
            if options["evidence_scenario"]:
                end = max(row.date for row in recent)
                run = CollectionRun.objects.create(
                    provider="synthetic", interval="30m", requested_start=anchor.date(),
                    requested_end=end.date(), started_at=end, finished_at=end,
                    committed_at=end, status=CollectionRun.Status.SUCCESS,
                )
                for symbol in symbols:
                    CollectionResult.objects.create(
                        run=run, symbol=symbol, candidate_rows=96, written_rows=96,
                        market_start=anchor, market_end=end, quality="unknown",
                    )
                RecentSnapshot.objects.update_or_create(pk=1, defaults={"run": run})
                CollectionRun.objects.create(
                    provider="synthetic", interval="30m", requested_start=anchor.date(),
                    requested_end=end.date(), started_at=end + timedelta(minutes=30),
                    finished_at=end + timedelta(minutes=31), status=CollectionRun.Status.FAILED,
                    error_code="collection_failed",
                )
        self.stdout.write(self.style.SUCCESS(
            f"SYNTHETIC DEMO ONLY: {len(historical)} historical and {len(recent)} recent rows. "
            "These are not observed market prices."
        ))
