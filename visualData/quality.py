"""Describe observed timestamp gaps without assuming a market calendar."""

from datetime import timedelta


def observed_gaps(rows, interval):
    """Report interior gaps in UTC for a known fixed sampling interval."""
    if interval != "2m":
        return {"status": "unknown_interval", "gaps": []}
    expected = timedelta(minutes=2)
    gaps = []
    previous = None
    for row in rows:
        if previous is not None and row.date - previous > expected:
            gaps.append({
                "after": previous.isoformat(), "before": row.date.isoformat(),
                "missing_intervals_estimate": max(0, int((row.date - previous) / expected) - 1),
            })
        previous = row.date
    return {"status": "calendar_unknown" if gaps else "no_observed_gaps", "gaps": gaps}
