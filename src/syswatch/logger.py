"""Journalisation : console + fichier rotatif."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from .config import Config

_FMT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def setup_logging(cfg: Config) -> None:
    root = logging.getLogger("syswatch")
    root.setLevel(getattr(logging, cfg.log_level.upper(), logging.INFO))
    if root.handlers:  # évite les doublons si appelé plusieurs fois
        return
    fmt = logging.Formatter(_FMT)
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    root.addHandler(console)
    try:
        fileh = RotatingFileHandler(
            cfg.log_file, maxBytes=cfg.log_max_bytes,
            backupCount=cfg.log_backups, encoding="utf-8",
        )
        fileh.setFormatter(fmt)
        root.addHandler(fileh)
    except OSError as exc:
        root.warning("Fichier de log indisponible (%s) : console seule", exc)
