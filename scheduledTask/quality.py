"""Observe changes against the last committed rolling snapshot."""

from datetime import datetime, time, timezone

from django.db.models.functions import TruncDate

from .models import CollectionResult, RecentData


def recent_quality(results, previous_run, requested_start, candidate_rows=()):
    """Return regression codes by symbol for observation."""
    if previous_run is None:
        return {}
    previous = {item.symbol: item for item in CollectionResult.objects.filter(run=previous_run)}
    candidate_days = {}
    for row in candidate_rows:
        candidate_days.setdefault(row.symbol, set()).add(row.date.date())
    observations = {}
    for symbol, candidate in results.items():
        baseline = previous.get(symbol)
        if not baseline or not baseline.market_end:
            continue
        observations[symbol] = "observed"
        if candidate["market_end"] < baseline.market_end:
            observations[symbol] = "market_time_regression"
            continue
        # Compare counts only when the previous window has not rolled out.
        if baseline.market_start and baseline.market_start.date() >= requested_start:
            if candidate["candidate_rows"] < baseline.candidate_rows * 0.8:
                observations[symbol] = "coverage_regression"
                continue
        if candidate_days.get(symbol):
            old_days = {
                day for day in RecentData.objects.filter(
                    symbol=symbol,
                    date__gte=datetime.combine(requested_start, time.min, tzinfo=timezone.utc),
                    date__lte=candidate["market_end"],
                ).annotate(day=TruncDate("date")).values_list("day", flat=True).distinct()
            }
            if old_days - candidate_days[symbol]:
                observations[symbol] = "coverage_gap"
    return observations
