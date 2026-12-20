import uuid

from django.db import models


class CollectionRun(models.Model):
    class Status(models.TextChoices):
        RUNNING = "running"
        SUCCESS = "success"
        FAILED = "failed"
        REJECTED = "rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=20, default="recent")
    provider = models.CharField(max_length=30, default="yfinance")
    interval = models.CharField(max_length=10, default="2m")
    policy_version = models.CharField(max_length=20, default="observe-v1")
    requested_start = models.DateField()
    requested_end = models.DateField()
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True)
    committed_at = models.DateTimeField(null=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RUNNING)
    error_code = models.CharField(max_length=40, blank=True)


class CollectionResult(models.Model):
    run = models.ForeignKey(CollectionRun, on_delete=models.CASCADE, related_name="results")
    symbol = models.CharField(max_length=10)
    candidate_rows = models.PositiveIntegerField(default=0)
    written_rows = models.PositiveIntegerField(default=0)
    market_start = models.DateTimeField(null=True)
    market_end = models.DateTimeField(null=True)
    quality = models.CharField(max_length=40, default="unknown")
    error_code = models.CharField(max_length=40, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["run", "symbol"], name="unique_run_symbol")]


class RecentSnapshot(models.Model):
    """Single row identifying the most recently committed recent batch."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    run = models.ForeignKey(CollectionRun, on_delete=models.PROTECT, null=True)

# Create model for historical data from yahoo finance
class HistoricalData(models.Model):
    symbol = models.CharField(max_length=10)
    date = models.DateTimeField()
    open = models.FloatField()
    high = models.FloatField()
    low = models.FloatField()
    close = models.FloatField()
    
    def __str__(self):
        return self.symbol
    
class RecentData(models.Model):
    symbol = models.CharField(max_length=10)
    date = models.DateTimeField()
    open = models.FloatField()
    high = models.FloatField()
    low = models.FloatField()
    close = models.FloatField()
    
    def __str__(self):
        return self.symbol
