"""Tests des healthchecks avec un transport HTTP simulé (aucun réseau)."""
import asyncio

import pytest

httpx = pytest.importorskip("httpx")

from syswatch.collectors.health import check_all  # noqa: E402
from syswatch.config import ServiceConfig  # noqa: E402


def run(services, handler):
    return asyncio.run(check_all(services, 2.0, transport=httpx.MockTransport(handler)))


def test_healthy_with_json_key():
    svc = ServiceConfig("api", "http://x/health", 200, "status")
    res = run([svc], lambda r: httpx.Response(200, json={"status": "healthy"}))[0]
    assert res.is_healthy == 1 and res.error_msg is None
    assert res.response_time_ms is not None and res.ssl_days_left is None


def test_unexpected_status():
    svc = ServiceConfig("api", "http://x", 200)
    res = run([svc], lambda r: httpx.Response(503))[0]
    assert res.is_healthy == 0 and res.status_code == 503


def test_missing_json_key():
    svc = ServiceConfig("api", "http://x", 200, "status")
    res = run([svc], lambda r: httpx.Response(200, json={"other": 1}))[0]
    assert res.is_healthy == 0 and "absente" in res.error_msg


def test_non_json_body():
    svc = ServiceConfig("api", "http://x", 200, "status")
    res = run([svc], lambda r: httpx.Response(200, text="<html>"))[0]
    assert res.is_healthy == 0


def test_timeout_is_reported():
    def boom(request):
        raise httpx.ReadTimeout("slow")
    res = run([ServiceConfig("api", "http://x")], boom)[0]
    assert res.is_healthy == 0 and "Timeout" in res.error_msg
