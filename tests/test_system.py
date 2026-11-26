"""Tests des calculs de métriques et de la collecte système."""
from syswatch.collectors.system import SystemCollector, compute_rate, load_average


def test_compute_rate():
    assert compute_rate(100, 300, 2) == 100.0


def test_compute_rate_counter_reset():
    assert compute_rate(300, 100, 2) is None


def test_compute_rate_invalid_dt():
    assert compute_rate(0, 10, 0) is None
    assert compute_rate(0, 10, -1) is None


def test_load_average_shape():
    assert len(load_average()) == 3


def test_collect_host_and_partitions():
    c = SystemCollector()
    host = c.collect_host(1)
    assert 0 <= host.cpu_pct <= 100
    assert 0 <= host.ram_pct <= 100
    assert host.disk_read_mb_s is None      # 1er cycle : pas de débit
    host2 = c.collect_host(2)
    assert host2.disk_read_mb_s is None or host2.disk_read_mb_s >= 0
    for p in c.collect_partitions(1):
        assert 0 <= p.usage_pct <= 100
