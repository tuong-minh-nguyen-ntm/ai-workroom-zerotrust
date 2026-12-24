"""Shared pytest setup.

The app's `identity_guard` middleware only accepts loopback / Tailnet / private-LAN clients and
known Host headers. Starlette's TestClient defaults to client "testclient" and host "testserver",
which the guard correctly rejects with 403. Present the test client as a genuine loopback caller
instead of weakening the guard.
"""
from __future__ import annotations

import pytest
from starlette import testclient


@pytest.fixture(autouse=True)
def _loopback_test_client(monkeypatch):
    original_init = testclient.TestClient.__init__

    def patched_init(self, app, *args, **kwargs):
        kwargs.setdefault("base_url", "http://127.0.0.1")
        kwargs.setdefault("client", ("127.0.0.1", 50000))
        original_init(self, app, *args, **kwargs)

    monkeypatch.setattr(testclient.TestClient, "__init__", patched_init)
    yield
