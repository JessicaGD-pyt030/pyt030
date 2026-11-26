"""Tests de l'analyseur : seuils, fuite mémoire, cooldown."""
from syswatch.analyzer import Analyzer, is_strictly_increasing
from syswatch.config import Thresholds
from syswatch.models import DiskPartition, ProcessMetrics, ServiceHealth


def make_proc(ts: int, rss: float, pid: int = 1) -> ProcessMetrics:
    return ProcessMetrics(ts, pid, "python", "running", 1.0, rss, 1, None)


def test_strictly_increasing():
    assert is_strictly_increasing([1, 2, 3])
    assert not is_strictly_increasing([1, 3, 2])
    assert not is_strictly_increasing([1, 1, 2])
    assert not is_strictly_increasing([5])


def test_memory_leak_detected_once():
    a = Analyzer(Thresholds(leak_samples=10, cooldown_seconds=300))
    found = []
    for i in range(10):
        found += a.check_memory_leaks([make_proc(i, 100 + i)])
    assert len(found) == 1
    assert found[0].category == "memory_leak"


def test_no_leak_when_memory_drops():
    a = Analyzer(Thresholds(leak_samples=10))
    found = []
    for i, v in enumerate([100, 101, 102, 103, 99, 104, 105, 106, 107, 108]):
        found += a.check_memory_leaks([make_proc(i, v)])
    assert found == []


def test_disk_threshold_and_cooldown():
    a = Analyzer(Thresholds(disk_pct=85, cooldown_seconds=300))
    part = DiskPartition(0, "/", 100.0, 90.0, 90.0)
    assert len(a.check_disks([part])) == 1
    part.timestamp = 10
    assert a.check_disks([part]) == []          # dans le cooldown
    part.timestamp = 400
    assert len(a.check_disks([part])) == 1      # cooldown écoulé


def test_disk_below_threshold():
    a = Analyzer(Thresholds(disk_pct=85))
    assert a.check_disks([DiskPartition(0, "/", 100.0, 50.0, 50.0)]) == []


def test_ssl_expiring_soon():
    a = Analyzer(Thresholds(ssl_days=15))
    svc = ServiceHealth(0, "api", "https://x", 200, 5.0, 1, 10, None)
    ok = ServiceHealth(0, "other", "https://y", 200, 5.0, 1, 90, None)
    http = ServiceHealth(0, "plain", "http://z", 200, 5.0, 1, None, None)
    res = a.check_ssl([svc, ok, http])
    assert len(res) == 1 and res[0].resource_name == "api"


def test_vanished_process_forgotten():
    a = Analyzer(Thresholds(leak_samples=3))
    a.check_memory_leaks([make_proc(0, 1.0, pid=7)])
    a.check_memory_leaks([make_proc(1, 1.0, pid=8)])
    assert (7, "python") not in a._rss
