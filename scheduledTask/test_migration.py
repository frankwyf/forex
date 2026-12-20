from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class CollectionMigrationTests(TransactionTestCase):
    def test_synthetic_sqlite_backup_restores_to_separate_path(self):
        from .models import RecentData
        RecentData.objects.create(symbol="EUR/USD", date=datetime(2024, 1, 1, tzinfo=timezone.utc),
                                  open=1, high=2, low=1, close=2)
        # The isolated test runner supplies the database path.
        self.assertIn("forex-verify-", str(connection.settings_dict["NAME"]))
        with TemporaryDirectory() as temp:
            backup = Path(temp) / "backup.sqlite3"
            restored = Path(temp) / "restored.sqlite3"
            with closing(sqlite3.connect(connection.settings_dict["NAME"])) as source, closing(sqlite3.connect(backup)) as target:
                source.backup(target)
            with closing(sqlite3.connect(f"{backup.as_uri()}?mode=ro", uri=True)) as source, closing(sqlite3.connect(restored)) as target:
                source.backup(target)
            with closing(sqlite3.connect(f"{restored.as_uri()}?mode=ro", uri=True)) as check:
                self.assertEqual(check.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                self.assertEqual(check.execute(
                    "SELECT symbol, close FROM scheduledTask_recentdata"
                ).fetchall(), [("EUR/USD", 2)])

    def test_upgrade_preserves_synthetic_legacy_rows(self):
        old = [("scheduledTask", "0001_initial")]
        new = [("scheduledTask", "0002_collectionrun_recentsnapshot_collectionresult")]
        executor = MigrationExecutor(connection)
        try:
            executor.migrate(old)
            apps = executor.loader.project_state(old).apps
            recent = apps.get_model("scheduledTask", "RecentData")
            recent.objects.create(symbol="EUR/USD", date=datetime(2024, 1, 1, tzinfo=timezone.utc),
                                  open=1, high=2, low=1, close=2)
            executor = MigrationExecutor(connection)
            executor.migrate(new)
            from .models import RecentData, RecentSnapshot
            self.assertEqual(RecentData.objects.get(symbol="EUR/USD").close, 2)
            self.assertFalse(RecentSnapshot.objects.exists())
        finally:
            MigrationExecutor(connection).migrate(new)
