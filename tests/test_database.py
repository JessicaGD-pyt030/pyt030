"""Tests SQLite en base :memory: : CRUD, purge, SLA."""
import time

import pytest

from syswatch.database import Database
from syswatch.models import DiskPartition, Incident, ServiceHealth


def make_service(ts: int, healthy: int, name: str = "api") -> ServiceHealth:
    return ServiceHealth(ts, name, "http://x", 200, 5.0, healthy, None, None)


def test_insert_and_count():
    db = Database(":memory:")
    now = int(time.time())
    n = db.insert_many([Incident(now, "disk", "critical", "/", 90.0, 85.0, "t"),
                        DiskPartition(now, "/", 100.0, 90.0, 90.0)])
    assert n == 2
    assert db.count("system_incidents") == 1
    assert db.count("disk_partitions") == 1


def test_insert_empty():
    assert Database(":memory:").insert_many([]) == 0


def test_purge_removes_old_rows_only():
    db = Database(":memory:")
    now = int(time.time())
    db.insert_many([Incident(now - 10 * 86400, "x", "w", "r", 1.0, 2.0, "old"),
                    Incident(now, "x", "w", "r", 1.0, 2.0, "new")])
    assert db.purge(7, now=now) == 1
    assert db.count("system_incidents") == 1


def test_sla():
    db = Database(":memory:")
    now = int(time.time())
    db.insert_many([make_service(now, ok) for ok in (1, 1, 1, 0)])
    assert db.sla("api", 3600, now=now) == 75.0
    assert db.sla("unknown", 3600, now=now) is None


def test_sla_window_excludes_old_checks():
    db = Database(":memory:")
    now = int(time.time())
    db.insert_many([make_service(now - 7200, 0), make_service(now, 1)])
    assert db.sla("api", 3600, now=now) == 100.0


def test_count_rejects_unknown_table():
    with pytest.raises(ValueError):
        Database(":memory:").count("users; DROP TABLE x")


def test_wal_enabled_and_dir_created(tmp_path):
    path = tmp_path / "sub" / "t.db"
    db = Database(str(path))
    mode = db.conn.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode.lower() == "wal"
    db.close()
