"""Read-only market evidence shared by the workbench and local clients."""

from datetime import timedelta
from hashlib import sha256
import json

from django.db import transaction
from django.db.models import Count, Max, Min
from django.utils import timezone

from scheduledTask.models import CollectionRun, RecentData, RecentSnapshot

RANGES = {"1d": 1, "3d": 3, "1w": 7, "1m": 30}
WARNINGS = {"coverage_regression", "coverage_gap", "market_time_regression"}


def run_summary(run):
    if run is None:
        return None
    return {
        "id": str(run.pk), "status": run.status, "started_at": run.started_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "committed_at": run.committed_at.isoformat() if run.committed_at else None,
        "error_code": run.error_code if run.error_code in {
            "late_batch", "validation_failed", "collection_failed", "collection_incomplete",
        } else "",
    }


def read_evidence(symbol, time_range):
    """Read prices and provenance in one database transaction."""
    with transaction.atomic():
        snapshot = RecentSnapshot.objects.select_related("run").filter(pk=1).first()
        run = snapshot.run if snapshot else None
        result = run.results.filter(symbol=symbol).first() if run else None
        latest = CollectionRun.objects.filter(kind="recent").order_by("-started_at", "-id").first()
        data = RecentData.objects.filter(symbol=symbol)
        end = data.order_by("-date").values_list("date", flat=True).first()
        start = end - timedelta(days=RANGES[time_range]) if end else None
        rows = list(data.filter(date__gte=start, date__lte=end).order_by("date", "id")) if end else []
        coverage = data.aggregate(first=Min("date"), last=Max("date"), count=Count("id"))
        verified = bool(run and run.kind == "recent" and run.status == CollectionRun.Status.SUCCESS
                        and run.committed_at and result and end
                        and result.market_start == coverage["first"]
                        and result.market_end == coverage["last"]
                        and result.written_rows == coverage["count"])
        # Bind the version to the actual read, including legacy rows without a run.
        digest = sha256()
        for row in rows:
            digest.update(json.dumps([row.date.isoformat(), row.open, row.high, row.low, row.close],
                                     separators=(",", ":")).encode())
        version = f"{run.pk if verified else 'unknown'}:{digest.hexdigest()}"
        facts = {
            "schema_version": 1, "symbol": symbol, "range": time_range,
            "timezone": "UTC", "version": version,
            "provenance": "committed" if verified else "unknown",
            "snapshot": run_summary(run) if verified else None,
            "latest_attempt": run_summary(latest),
            "market_end": end.isoformat() if end else None,
            "requested_start": start.isoformat() if start else None,
            "observed_start": rows[0].date.isoformat() if rows else None,
            "stale": bool(end and timezone.now() - end > timedelta(days=3)),
            "interval": run.interval if verified else None,
            "quality": result.quality if verified else "unknown",
            "count": len(rows), "change_pct": None, "change_reason": "insufficient_points",
            "high": max((r.high for r in rows), default=None),
            "low": min((r.low for r in rows), default=None),
        }
        if len(rows) >= 2:
            if rows[0].close:
                facts["change_pct"] = (rows[-1].close / rows[0].close - 1) * 100
                facts["change_reason"] = None
            else:
                facts["change_reason"] = "zero_baseline"
        return facts, rows
