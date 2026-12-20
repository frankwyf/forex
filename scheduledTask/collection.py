"""Record recent collection attempts and publish validated snapshots atomically."""

import logging
import shutil
from datetime import timedelta

from django.db import DatabaseError, transaction
from django.utils import timezone

from .importers import RECENT_DATA_FILE_SYMBOLS, validated_recent_batch
from .models import CollectionResult, CollectionRun, RecentData, RecentSnapshot
from .quality import recent_quality

logger = logging.getLogger(__name__)


def collect_recent_snapshot(collector, *, with_report=False):
    started = timezone.now()
    end = started.date()
    try:
        run = CollectionRun.objects.create(
            requested_start=end - timedelta(days=59), requested_end=end, started_at=started,
        )
    except DatabaseError:
        logger.error("Could not create recent collection run")
        return 0
    directory = None
    outcomes = {}

    def report(filename, outcome):
        if filename in RECENT_DATA_FILE_SYMBOLS:
            outcomes[RECENT_DATA_FILE_SYMBOLS[filename]] = outcome

    try:
        directory = collector(report=report, today=end) if with_report else collector()
        if not directory:
            raise ValueError("collection_incomplete")
        rows = validated_recent_batch(directory)
        results = {}
        for row in rows:
            result = results.setdefault(row.symbol, {
                "candidate_rows": 0, "market_start": row.date, "market_end": row.date,
            })
            result["candidate_rows"] += 1
            result["market_start"] = min(result["market_start"], row.date)
            result["market_end"] = max(result["market_end"], row.date)
        with transaction.atomic():
            snapshot, _ = RecentSnapshot.objects.get_or_create(pk=1, defaults={"run": run})
            if previous_id := snapshot.run_id:
                if previous_id != run.pk and snapshot.run.started_at >= run.started_at:
                    raise ValueError("late_batch")
            previous_run = snapshot.run if snapshot.run_id != run.pk else None
            quality_error = recent_quality(results, previous_run, run.requested_start, rows)
            # Record quality regressions in observation mode until policy is calibrated.
            RecentData.objects.all().delete()
            RecentData.objects.bulk_create(rows)
            CollectionResult.objects.bulk_create([
                CollectionResult(
                    run=run, symbol=symbol, written_rows=values["candidate_rows"],
                    quality=quality_error.get(symbol, "observed" if previous_run else "unknown"), **values
                )
                for symbol, values in results.items()
            ])
            now = timezone.now()
            run.status = CollectionRun.Status.SUCCESS
            run.finished_at = run.committed_at = now
            run.save(update_fields=["status", "finished_at", "committed_at"])
            snapshot.run = run
            snapshot.save(update_fields=["run"])
        return len(rows)
    except Exception as exc:
        code = "collection_failed"
        status = CollectionRun.Status.FAILED
        if isinstance(exc, ValueError):
            code = str(exc) if str(exc) in {
                "late_batch", "market_time_regression", "coverage_regression",
            } else "validation_failed"
            if str(exc) == "collection_incomplete":
                code = "collection_incomplete"
            status = CollectionRun.Status.REJECTED
        try:
            with transaction.atomic():
                CollectionRun.objects.filter(pk=run.pk).update(
                    status=status, error_code=code, finished_at=timezone.now(), committed_at=None,
                )
                CollectionResult.objects.bulk_create([
                    CollectionResult(run=run, symbol=symbol, error_code=(
                        "not_published" if outcome == "collected" else outcome
                    )) for symbol, outcome in outcomes.items()
                ])
        except DatabaseError:
            logger.error("Could not record failure for recent run %s", run.pk)
        logger.error("Recent run %s ended with %s", run.pk, code)
        return 0
    finally:
        if directory:
            shutil.rmtree(directory, ignore_errors=True)
