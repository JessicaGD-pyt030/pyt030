"""Orchestration : boucle de collecte, analyse, purge, arrêt propre."""
from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys
import threading
import time

from .analyzer import Analyzer
from .collectors.health import check_all
from .collectors.process import ProcessCollector
from .collectors.system import SystemCollector
from .config import ConfigError, load_config
from .database import Database
from .logger import setup_logging

log = logging.getLogger("syswatch.main")
PURGE_EVERY_S = 3600


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SysWatch-API")
    ap.add_argument("-c", "--config", default="config.yaml")
    ap.add_argument("--once", action="store_true", help="un seul cycle puis quitte")
    args = ap.parse_args(argv)

    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 2
    setup_logging(cfg)

    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())

    sysc = SystemCollector()
    proc = ProcessCollector(cfg.processes, cfg.top_n)
    analyzer = Analyzer(cfg.thresholds)
    last_purge = 0.0
    log.info("SysWatch démarré (intervalle %ss, base %s)", cfg.interval_seconds, cfg.db_path)

    db = Database(cfg.db_path)
    try:
        while not stop.is_set():
            started = time.monotonic()
            ts = int(time.time())
            try:
                host = sysc.collect_host(ts)
                parts = sysc.collect_partitions(ts)
                procs = proc.collect(ts)
                health = (asyncio.run(check_all(cfg.services, cfg.http_timeout))
                          if cfg.services else [])
                incidents = analyzer.analyze(parts, procs, health)
                n = db.insert_many([host, *parts, *procs, *health, *incidents])
                for inc in incidents:
                    log.warning("INCIDENT [%s] %s", inc.category, inc.description)
                for s in cfg.services:
                    sla = db.sla(s.name, int(cfg.sla_window_hours * 3600))
                    if sla is not None:
                        log.debug("SLA %s = %.2f%%", s.name, sla)
                log.info("Cycle OK : %d lignes, CPU %.1f%%, RAM %.1f%%",
                         n, host.cpu_pct, host.ram_pct)
                if time.monotonic() - last_purge > PURGE_EVERY_S:
                    db.purge(cfg.retention_days)
                    last_purge = time.monotonic()
            except Exception:  # un cycle raté ne doit pas tuer l'agent
                log.exception("Erreur pendant le cycle de collecte")
            if args.once:
                break
            elapsed = time.monotonic() - started
            stop.wait(max(0.0, cfg.interval_seconds - elapsed))  # attente interruptible
    finally:
        db.close()
        log.info("SysWatch arrêté proprement")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
