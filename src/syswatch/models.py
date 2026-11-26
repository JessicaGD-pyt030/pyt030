"""Dataclasses typées des mesures collectées."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class HostMetrics:
    timestamp: int
    hostname: str
    cpu_pct: float
    load_1m: Optional[float]
    load_5m: Optional[float]
    load_15m: Optional[float]
    iowait_pct: Optional[float]
    cpu_per_core: str  # JSON
    ram_used_mb: float
    ram_available_mb: float
    ram_cache_mb: Optional[float]
    ram_pct: float
    swap_pct: float
    disk_read_mb_s: Optional[float]
    disk_write_mb_s: Optional[float]
    iops_read: Optional[float]
    iops_write: Optional[float]


@dataclass
class DiskPartition:
    timestamp: int
    mountpoint: str
    total_gb: float
    used_gb: float
    usage_pct: float


@dataclass
class ProcessMetrics:
    timestamp: int
    pid: int
    name: str
    status: str
    cpu_pct: float
    rss_mb: float
    num_threads: int
    open_files: Optional[int]
    is_top: int = 0  # 1 si dans le Top N
    is_monitored: int = 0  # 1 si dans la liste configurée


@dataclass
class ServiceHealth:
    timestamp: int
    service_name: str
    url: str
    status_code: Optional[int]
    response_time_ms: Optional[float]
    is_healthy: int
    ssl_days_left: Optional[int]
    error_msg: Optional[str]


@dataclass
class Incident:
    timestamp: int
    category: str
    severity: str
    resource_name: str
    metric_value: float
    threshold_value: float
    description: str
