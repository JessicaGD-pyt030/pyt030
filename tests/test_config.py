"""Tests du chargement de configuration."""
import pytest

from syswatch.config import ConfigError, load_config


def write(tmp_path, text):
    p = tmp_path / "c.yaml"
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_defaults_on_empty_file(tmp_path):
    cfg = load_config(write(tmp_path, ""))
    assert cfg.interval_seconds == 5.0
    assert cfg.thresholds.disk_pct == 85.0


def test_services_parsed(tmp_path):
    cfg = load_config(write(tmp_path, "services:\n  - name: a\n    url: http://x\n"))
    assert cfg.services[0].expected_status == 200


def test_invalid_interval(tmp_path):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, "interval_seconds: 0\n"))


def test_missing_file():
    with pytest.raises(ConfigError):
        load_config("/nonexistent/config.yaml")


def test_bad_leak_samples(tmp_path):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, "thresholds:\n  leak_samples: 1\n"))
