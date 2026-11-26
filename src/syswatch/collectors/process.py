"""Module B : processus surveillés + Top N."""
from __future__ import annotations

import logging
import re
from typing import Iterable

import psutil

from ..models import ProcessMetrics

log = logging.getLogger("syswatch.process")
MB = 1024 * 1024


def _open_files(proc: psutil.Process) -> int | None:
    try:
        if hasattr(proc, "num_fds"):
            return proc.num_fds()
        return proc.num_handles()  # Windows
    except (psutil.Error, OSError, AttributeError):
        return None


class ProcessCollector:
    def __init__(self, patterns: Iterable[str], top_n: int = 5) -> None:
        self.regexes = [re.compile(p, re.IGNORECASE) for p in patterns]
        self.top_n = top_n

    def _monitored(self, name: str) -> bool:
        return any(r.search(name) for r in self.regexes)

    def collect(self, ts: int) -> list[ProcessMetrics]:
        # process_iter réutilise les objets Process : cpu_percent est
        # significatif dès le 2e cycle (le 1er renvoie 0.0).
        rows: dict[int, ProcessMetrics] = {}
        attrs = ["pid", "name", "status", "cpu_percent", "memory_info", "num_threads"]
        for proc in psutil.process_iter(attrs):
            try:
                info = proc.info
                name = info["name"] or ""
                mem = info["memory_info"]
                rows[info["pid"]] = ProcessMetrics(
                    timestamp=ts, pid=info["pid"], name=name,
                    status=info["status"] or "unknown",
                    cpu_pct=float(info["cpu_percent"] or 0.0),
                    rss_mb=(mem.rss / MB) if mem else 0.0,
                    num_threads=int(info["num_threads"] or 0),
                    open_files=None,
                    is_monitored=int(self._monitored(name)),
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        top_cpu = sorted(rows.values(), key=lambda r: r.cpu_pct, reverse=True)[: self.top_n]
        top_ram = sorted(rows.values(), key=lambda r: r.rss_mb, reverse=True)[: self.top_n]
        for r in top_cpu + top_ram:
            r.is_top = 1
        selected = [r for r in rows.values() if r.is_monitored or r.is_top]
        for r in selected:
            try:
                r.open_files = _open_files(psutil.Process(r.pid))
            except psutil.Error:
                r.open_files = None
        return selected
