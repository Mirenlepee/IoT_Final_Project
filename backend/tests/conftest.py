"""Shared test setup."""

import pytest


@pytest.fixture(autouse=True)
def no_third_party_services(monkeypatch):
    """No test reaches the internet (#37).

    ``EXTERNAL_DATA=0`` turns the forecast and air-quality client off for every app a
    test builds. The tests of that client and of ``/api/external`` pass their own client
    with a mocked transport instead.
    """
    monkeypatch.setenv("EXTERNAL_DATA", "0")
