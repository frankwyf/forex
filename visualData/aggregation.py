"""Bound chart payloads while preserving OHLC extrema in UTC time buckets."""


def aggregate_ohlc(rows, limit=2000):
    """Aggregate ordered rows into at most limit equal-duration buckets."""
    if limit < 1:
        raise ValueError("limit must be positive")
    if len(rows) <= limit:
        return [{"date": r.date.isoformat(), "open": r.open, "high": r.high,
                 "low": r.low, "close": r.close} for r in rows]
    start = rows[0].date
    span = (rows[-1].date - start).total_seconds()
    buckets = {}
    for row in rows:
        index = min(limit - 1, int((row.date - start).total_seconds() / span * limit)) if span else 0
        if index not in buckets:
            buckets[index] = {"date": row.date.isoformat(), "open": row.open,
                              "high": row.high, "low": row.low, "close": row.close}
        else:
            bucket = buckets[index]
            bucket["high"] = max(bucket["high"], row.high)
            bucket["low"] = min(bucket["low"], row.low)
            bucket["close"] = row.close
    return list(buckets.values())
