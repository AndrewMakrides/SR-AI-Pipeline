"""Offline suite: synthetic fixtures and injected clients; network access is blocked."""
import socket

import pytest


@pytest.fixture(autouse=True)
def no_hosted_network(monkeypatch):
    """All tests use local fixtures or injected clients, never real model calls."""
    def forbidden(*args, **kwargs):
        raise AssertionError("Network access is disabled in the offline test suite")
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
