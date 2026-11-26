"""Module C : healthchecks HTTP asynchrones (code, TTFB, clé JSON, SSL)."""
from __future__ import annotations

import asyncio
import logging
import socket
import ssl
import time
from typing import Optional
from urllib.parse import urlparse

import httpx

from ..config import ServiceConfig
from ..models import ServiceHealth

log = logging.getLogger("syswatch.health")


def _ssl_days_left_sync(host: str, port: int, timeout: float) -> int:
    ctx = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=timeout) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            cert = tls.getpeercert()
    expires = ssl.cert_time_to_seconds(cert["notAfter"])
    return int((expires - time.time()) // 86400)


SSL_CACHE_TTL_S = 3600
_ssl_cache: dict[tuple[str, int], tuple[float, Optional[int]]] = {}


def clear_ssl_cache() -> None:
    """Vide le cache des certificats (utile pour les tests)."""
    _ssl_cache.clear()


async def ssl_days_left(url: str, timeout: float) -> Optional[int]:
    """Jours restants avant expiration du certificat (None si non HTTPS/erreur).

    Le résultat est mis en cache 1 h : un certificat change rarement et un
    handshake TLS à chaque cycle de 5 s serait inutilement coûteux.
    """
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        return None
    key = (parsed.hostname, parsed.port or 443)
    cached = _ssl_cache.get(key)
    if cached and time.monotonic() - cached[0] < SSL_CACHE_TTL_S:
        return cached[1]
    try:
        days: Optional[int] = await asyncio.to_thread(
            _ssl_days_left_sync, key[0], key[1], timeout)
    except (OSError, ssl.SSLError, KeyError, ValueError) as exc:
        log.warning("SSL %s: %s", parsed.hostname, exc)
        return None  # pas de cache en cas d'échec : on réessaiera
    _ssl_cache[key] = (time.monotonic(), days)
    return days


async def _http_check(client: httpx.AsyncClient, svc: ServiceConfig, timeout: float
                      ) -> tuple[Optional[int], Optional[float], int, Optional[str]]:
    """Requête HTTP : (code, TTFB en ms, sain 0/1, message d'erreur)."""
    status: Optional[int] = None
    rt: Optional[float] = None
    error: Optional[str] = None
    healthy = False
    start = time.perf_counter()
    try:
        async with client.stream("GET", svc.url) as resp:
            rt = (time.perf_counter() - start) * 1000  # TTFB : en-têtes reçus
            status = resp.status_code
            body = await resp.aread()
        healthy = status == svc.expected_status
        if not healthy:
            error = f"HTTP {status} (attendu {svc.expected_status})"
        elif svc.json_key:
            try:
                data = httpx.Response(200, content=body).json()
                if not (isinstance(data, dict) and svc.json_key in data):
                    healthy, error = False, f"Clé JSON '{svc.json_key}' absente"
            except ValueError:
                healthy, error = False, "Réponse non JSON"
    except httpx.TimeoutException:
        error = f"Timeout > {timeout}s"
    except httpx.HTTPError as exc:
        error = f"{type(exc).__name__}: {exc}"
    return status, rt, int(healthy), error


async def check_service(client: httpx.AsyncClient, svc: ServiceConfig,
                        timeout: float) -> ServiceHealth:
    """Teste un service (HTTP et SSL en parallèle)."""
    ts = int(time.time())
    (status, rt, healthy, error), days = await asyncio.gather(
        _http_check(client, svc, timeout), ssl_days_left(svc.url, timeout))
    return ServiceHealth(ts, svc.name, svc.url, status, rt, healthy, days, error)


async def check_all(services: list[ServiceConfig], timeout: float,
                    transport: Optional[httpx.AsyncBaseTransport] = None
                    ) -> list[ServiceHealth]:
    async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
        return list(await asyncio.gather(
            *(check_service(client, s, timeout) for s in services)))
