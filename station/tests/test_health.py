"""Tests for Raspberry Pi health collection."""

from station.health import read_pi_health


def test_read_pi_health_has_documented_shape():
    health = read_pi_health()

    assert set(health) == {
        "cpu_temp_c",
        "load_1m",
        "mem_used_pct",
        "disk_used_pct",
    }
    for value in health.values():
        assert value is None or isinstance(value, (int, float))
