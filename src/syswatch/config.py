"""Chargement de config.yaml vers des dataclasses typées."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml


@dataclass
class ServiceConfig:
    name: str
    url: str
    expected_status: int = 200
    json_key: Optional[str] = None


@dataclass
class Thresholds:
    disk_pct: float = 85.0
    ssl_days: int = 15
    leak_samples: int = 10
    cooldown_seconds: int = 300


@dataclass
class Config:
    interval_seconds: float = 5.0
    db_path: str = "data/syswatch.db"
    retention_days: int = 7
    log_file: str = "app.log"
    log_max_bytes: int = 1_000_000
    log_backups: int = 3
    log_level: str = "INFO"
    processes: list[str] = field(default_factory=list)
    top_n: int = 5
    thresholds: Thresholds = field(default_factory=Thresholds)
    sla_window_hours: float = 24.0
    http_timeout: float = 3.0
    services: list[ServiceConfig] = field(default_factory=list)


class ConfigError(Exception):
    """Configuration invalide ou illisible."""


def load_config(path: str | Path = "config.yaml") -> Config:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw: dict[str, Any] = yaml.safe_load(fh) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"Impossible de lire {path}: {exc}") from exc

    db = raw.get("database", {})
    lg = raw.get("logging", {})
    th = raw.get("thresholds", {})
    try:
        cfg = Config(
            interval_seconds=float(raw.get("interval_seconds", 5)),
            db_path=str(db.get("path", "data/syswatch.db")),
            retention_days=int(db.get("retention_days", 7)),
            log_file=str(lg.get("file", "app.log")),
            log_max_bytes=int(lg.get("max_bytes", 1_000_000)),
            log_backups=int(lg.get("backups", 3)),
            log_level=str(lg.get("level", "INFO")),
            processes=[str(p) for p in raw.get("processes", [])],
            top_n=int(raw.get("top_n", 5)),
            thresholds=Thresholds(
                disk_pct=float(th.get("disk_pct", 85)),
                ssl_days=int(th.get("ssl_days", 15)),
                leak_samples=int(th.get("leak_samples", 10)),
                cooldown_seconds=int(th.get("cooldown_seconds", 300)),
            ),
            sla_window_hours=float(raw.get("sla_window_hours", 24)),
            http_timeout=float(raw.get("http_timeout_seconds", 3)),
            services=[ServiceConfig(**s) for s in raw.get("services", [])],
        )
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"Configuration invalide: {exc}") from exc
    if cfg.interval_seconds <= 0:
        raise ConfigError("interval_seconds doit être > 0")
    if cfg.thresholds.leak_samples < 2:
        raise ConfigError("thresholds.leak_samples doit être >= 2")
    return cfg
