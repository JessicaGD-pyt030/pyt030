"""Accès SQLite : schéma, insertions, purge, SLA."""
from __future__ import annotations

import logging
import os
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import astuple
from typing import Iterable, Iterator, Optional

from .models import (DiskPartition, HostMetrics, Incident, ProcessMetrics,
                     ServiceHealth)

log = logging.getLogger("syswatch.database")

SCHEMA = """
CREATE TABLE IF NOT EXISTS host_metrics (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp INTEGER NOT NULL, hostname TEXT NOT NULL,
  cpu_pct REAL, load_1m REAL, load_5m REAL, load_15m REAL, iowait_pct REAL,
  cpu_per_core TEXT,
  ram_used_mb REAL, ram_available_mb REAL, ram_cache_mb REAL, ram_pct REAL,
  swap_pct REAL, disk_read_mb_s REAL, disk_write_mb_s REAL,
  iops_read REAL, iops_write REAL);
CREATE INDEX IF NOT EXISTS idx_host_ts ON host_metrics(timestamp);

CREATE TABLE IF NOT EXISTS disk_partitions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp INTEGER NOT NULL, mountpoint TEXT NOT NULL,
  total_gb REAL, used_gb REAL, usage_pct REAL);
CREATE INDEX IF NOT EXISTS idx_disk_ts_mp ON disk_partitions(timestamp, mountpoint);

CREATE TABLE IF NOT EXISTS process_metrics (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp INTEGER NOT NULL, pid INTEGER, name TEXT, status TEXT,
  cpu_pct REAL, rss_mb REAL, num_threads INTEGER, open_files INTEGER,
  is_top INTEGER DEFAULT 0, is_monitored INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS idx_proc_ts_name ON process_metrics(timestamp, name);

CREATE TABLE IF NOT EXISTS service_health (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp INTEGER NOT NULL, service_name TEXT NOT NULL, url TEXT,
  status_code INTEGER, response_time_ms REAL, is_healthy INTEGER,
  ssl_days_left INTEGER, error_msg TEXT);
CREATE INDEX IF NOT EXISTS idx_health_ts_svc ON service_health(timestamp, service_name);

CREATE TABLE IF NOT EXISTS system_incidents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  timestamp INTEGER NOT NULL, category TEXT, severity TEXT,
  resource_name TEXT, metric_value REAL, threshold_value REAL,
  description TEXT);
CREATE INDEX IF NOT EXISTS idx_inc_ts ON system_incidents(timestamp);
"""

TABLES = ("host_metrics", "disk_partitions", "process_metrics",
          "service_health", "system_incidents")

_INSERTS = {
    HostMetrics: ("host_metrics",
        "timestamp,hostname,cpu_pct,load_1m,load_5m,load_15m,iowait_pct,cpu_per_core,"
        "ram_used_mb,ram_available_mb,ram_cache_mb,ram_pct,swap_pct,"
        "disk_read_mb_s,disk_write_mb_s,iops_read,iops_write"),
    DiskPartition: ("disk_partitions",
        "timestamp,mountpoint,total_gb,used_gb,usage_pct"),
    ProcessMetrics: ("process_metrics",
        "timestamp,pid,name,status,cpu_pct,rss_mb,num_threads,open_files,"
        "is_top,is_monitored"),
    ServiceHealth: ("service_health",
        "timestamp,service_name,url,status_code,response_time_ms,is_healthy,"
        "ssl_days_left,error_msg"),
    Incident: ("system_incidents",
        "timestamp,category,severity,resource_name,metric_value,"
        "threshold_value,description"),
}


class Database:
    """Wrapper SQLite (mode WAL pour lire depuis Grafana pendant les écritures)."""

    def __init__(self, path: str = "data/syswatch.db") -> None:
        self.path = path
        parent = os.path.dirname(path)
        if parent and path != ":memory:":
            os.makedirs(parent, exist_ok=True)
        self.conn = sqlite3.connect(path, timeout=10)
        self.conn.row_factory = sqlite3.Row
        if path != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def insert_many(self, rows: Iterable[object]) -> int:
        """Insère des dataclasses (même type ou types mixtes) en une transaction."""
        rows = list(rows)
        if not rows:
            return 0
        with self.transaction() as c:
            for row in rows:
                table, cols = _INSERTS[type(row)]
                marks = ",".join("?" * len(cols.split(",")))
                c.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", astuple(row))
        return len(rows)

    def purge(self, retention_days: int, now: Optional[int] = None) -> int:
        limit = int(now if now is not None else time.time()) - retention_days * 86400
        deleted = 0
        with self.transaction() as c:
            for t in TABLES:  # noms issus d'une constante, pas d'entrée utilisateur
                deleted += c.execute(
                    f"DELETE FROM {t} WHERE timestamp < ?", (limit,)).rowcount
        log.info("Purge : %d lignes supprimées", deleted)
        return deleted

    def sla(self, service: str, window_s: int, now: Optional[int] = None) -> Optional[float]:
        """Disponibilité en % sur la fenêtre (None si aucune mesure)."""
        since = int(now if now is not None else time.time()) - window_s
        row = self.conn.execute(
            "SELECT 100.0 * SUM(is_healthy) / COUNT(*) AS sla FROM service_health "
            "WHERE service_name = ? AND timestamp >= ?", (service, since)).fetchone()
        return None if row is None or row["sla"] is None else float(row["sla"])

    def count(self, table: str) -> int:
        if table not in TABLES:
            raise ValueError(f"Table inconnue: {table}")
        return int(self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])

    def close(self) -> None:
        self.conn.close()
