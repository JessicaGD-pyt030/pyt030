"""Module D : seuils et détection d'incidents (sans dépendance psutil)."""
from __future__ import annotations

from collections import deque
from typing import Iterable

from .config import Thresholds
from .models import (DiskPartition, Incident, ProcessMetrics, ServiceHealth)


def is_strictly_increasing(values: Iterable[float]) -> bool:
    v = list(values)
    return len(v) >= 2 and all(b > a for a, b in zip(v, v[1:]))


class Analyzer:
    def __init__(self, thresholds: Thresholds) -> None:
        self.th = thresholds
        self._rss: dict[tuple[int, str], deque[float]] = {}
        self._last_alert: dict[tuple[str, str], int] = {}

    def _cooldown_ok(self, category: str, resource: str, ts: int) -> bool:
        last = self._last_alert.get((category, resource))
        if last is not None and ts - last < self.th.cooldown_seconds:
            return False
        self._last_alert[(category, resource)] = ts
        return True

    def check_disks(self, parts: list[DiskPartition]) -> list[Incident]:
        out = []
        for p in parts:
            if p.usage_pct > self.th.disk_pct and self._cooldown_ok(
                    "disk", p.mountpoint, p.timestamp):
                out.append(Incident(
                    p.timestamp, "disk", "critical", p.mountpoint, p.usage_pct,
                    self.th.disk_pct,
                    f"Disque {p.mountpoint} à {p.usage_pct:.1f}% (> {self.th.disk_pct}%)"))
        return out

    def check_ssl(self, services: list[ServiceHealth]) -> list[Incident]:
        out = []
        for s in services:
            if (s.ssl_days_left is not None and s.ssl_days_left < self.th.ssl_days
                    and self._cooldown_ok("ssl", s.service_name, s.timestamp)):
                out.append(Incident(
                    s.timestamp, "ssl", "warning", s.service_name, s.ssl_days_left,
                    self.th.ssl_days,
                    f"Certificat de {s.service_name} expire dans {s.ssl_days_left} j"))
        return out

    def check_memory_leaks(self, procs: list[ProcessMetrics]) -> list[Incident]:
        out = []
        n = self.th.leak_samples
        seen = set()
        for p in procs:
            key = (p.pid, p.name)
            seen.add(key)
            hist = self._rss.setdefault(key, deque(maxlen=n))
            hist.append(p.rss_mb)
            if len(hist) == n and is_strictly_increasing(hist):
                if self._cooldown_ok("memory_leak", f"{p.name}:{p.pid}", p.timestamp):
                    out.append(Incident(
                        p.timestamp, "memory_leak", "warning", f"{p.name}:{p.pid}",
                        p.rss_mb, hist[0],
                        f"RSS de {p.name} (PID {p.pid}) en hausse sur {n} relevés : "
                        f"{hist[0]:.1f} → {p.rss_mb:.1f} Mo"))
        for key in list(self._rss):  # oublie les processus disparus
            if key not in seen:
                del self._rss[key]
        return out

    def analyze(self, parts: list[DiskPartition], procs: list[ProcessMetrics],
                services: list[ServiceHealth]) -> list[Incident]:
        return (self.check_disks(parts) + self.check_ssl(services)
                + self.check_memory_leaks(procs))
