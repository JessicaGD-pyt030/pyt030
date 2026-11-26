"""Tests du collecteur de processus."""
import os

from syswatch.collectors.process import ProcessCollector


def test_regex_matching_case_insensitive():
    c = ProcessCollector(["python", r"^nginx.*"])
    assert c._monitored("Python3")
    assert c._monitored("nginx: worker")
    assert not c._monitored("bash")


def test_collect_includes_current_process_and_top():
    c = ProcessCollector(["python"], top_n=3)
    rows = c.collect(123)
    assert rows
    assert all(r.timestamp == 123 for r in rows)
    assert any(r.is_top for r in rows)
    assert os.getpid() in {r.pid for r in rows} or any(r.is_monitored for r in rows)
