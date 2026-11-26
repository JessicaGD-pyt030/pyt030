"""Module A : métriques hôte (CPU, mémoire, disques, I/O)."""
from __future__ import annotations

import json
import logging
import os
import socket
import time
from typing import Optional

import psutil

from ..models import DiskPartition, HostMetrics

log = logging.getLogger("syswatch.system")
MB = 1024 * 1024
GB = 1024 ** 3


def compute_rate(prev: float, curr: float, dt: float) -> Optional[float]:
    """Débit par seconde ; None si Δt invalide ou compteur remis à zéro."""
    if dt <= 0 or curr < prev:
        return None
    return (curr - prev) / dt


def load_average() -> tuple[Optional[float], Optional[float], Optional[float]]:
    try:
        a, b, c = psutil.getloadavg()  # émulé sous Windows par psutil
        return a, b, c
    except (AttributeError, OSError):
        pass
    try:
        a, b, c = os.getloadavg()
        return a, b, c
    except (AttributeError, OSError):
        return None, None, None


class SystemCollector:
    def __init__(self) -> None:
        self.hostname = socket.gethostname()
        self._prev_io: Optional[tuple[float, object]] = None
        psutil.cpu_percent(None)  # amorce les compteurs
        psutil.cpu_percent(None, percpu=True)
        self._prev_times = psutil.cpu_times()

    def _io_rates(self) -> tuple[Optional[float], ...]:
        try:
            io = psutil.disk_io_counters()
        except (OSError, RuntimeError):
            io = None
        if io is None:
            return (None,) * 4
        now = time.monotonic()
        prev, self._prev_io = self._prev_io, (now, io)
        if prev is None:
            return (None,) * 4
        dt = now - prev[0]
        p = prev[1]
        def rate(attr: str, div: float = 1.0) -> Optional[float]:
            r = compute_rate(getattr(p, attr), getattr(io, attr), dt)
            return None if r is None else r / div
        return (rate("read_bytes", MB), rate("write_bytes", MB),
                rate("read_count"), rate("write_count"))

    def _iowait_pct(self) -> Optional[float]:
        cur = psutil.cpu_times()
        prev, self._prev_times = self._prev_times, cur
        if not hasattr(cur, "iowait"):  # Linux uniquement
            return None
        total = sum(cur) - sum(prev)
        return None if total <= 0 else 100.0 * (cur.iowait - prev.iowait) / total

    def collect_host(self, ts: int) -> HostMetrics:
        vm = psutil.virtual_memory()
        sw = psutil.swap_memory()
        l1, l5, l15 = load_average()
        cache = None
        if hasattr(vm, "cached"):
            cache = (vm.cached + getattr(vm, "buffers", 0)) / MB
        rd, wr, ir, iw = self._io_rates()
        return HostMetrics(
            timestamp=ts, hostname=self.hostname,
            cpu_pct=psutil.cpu_percent(None),
            load_1m=l1, load_5m=l5, load_15m=l15,
            iowait_pct=self._iowait_pct(),
            cpu_per_core=json.dumps(psutil.cpu_percent(None, percpu=True)),
            ram_used_mb=vm.used / MB, ram_available_mb=vm.available / MB,
            ram_cache_mb=cache, ram_pct=vm.percent, swap_pct=sw.percent,
            disk_read_mb_s=rd, disk_write_mb_s=wr, iops_read=ir, iops_write=iw,
        )

    def collect_partitions(self, ts: int) -> list[DiskPartition]:
        out: list[DiskPartition] = []
        for part in psutil.disk_partitions(all=False):
            try:
                u = psutil.disk_usage(part.mountpoint)
            except (PermissionError, OSError) as exc:
                log.debug("Partition %s ignorée: %s", part.mountpoint, exc)
                continue
            out.append(DiskPartition(ts, part.mountpoint, u.total / GB,
                                     u.used / GB, u.percent))
        return out
