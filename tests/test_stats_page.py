"""The /stats page: open when no token is set, private when one is, and readable
by visitors who don't know the internal event names.
"""
from __future__ import annotations

import datetime

import pytest
from fastapi.testclient import TestClient

from colorplate.web import analytics, server

NOW = datetime.datetime(2026, 3, 20, 15, 42, 7, tzinfo=datetime.timezone.utc)


class _Req:
    def __init__(self, host):
        self.headers = {}
        self.client = type("C", (), {"host": host})()


@pytest.fixture()
def clock(monkeypatch):
    """Settable time for recorded events."""
    state = {"now": NOW}
    monkeypatch.setattr(analytics, "_utcnow", lambda: state["now"])
    return state


@pytest.fixture()
def api(tmp_path, monkeypatch, clock):
    monkeypatch.setattr(analytics, "_DB_PATH", str(tmp_path / "stats.db"))
    monkeypatch.setattr(server, "_stats_cache", None)
    monkeypatch.delenv("COLORPLATE_STATS_TOKEN", raising=False)
    analytics.init()
    return TestClient(server.app)


def test_stats_open_without_a_token(api):
    assert api.get("/stats").status_code == 200
    assert "data-public-stats" in api.get("/").text


def test_stats_private_with_a_token(api, monkeypatch):
    monkeypatch.setenv("COLORPLATE_STATS_TOKEN", "s3cret")
    assert api.get("/stats").status_code == 401
    assert api.get("/stats?format=json").status_code == 401
    assert api.get("/stats?token=wrong").status_code == 401
    assert "data-public-stats" not in api.get("/").text

    assert api.get("/stats?token=s3cret").status_code == 200
    assert api.get("/stats").status_code == 200          # remembered by the cookie


def test_stats_page_uses_plain_labels_and_dates_only(api):
    for kind in ("detect", "redetect", "generate", "download"):
        analytics.record(kind, _Req("203.0.113.7"))
    page = api.get("/stats").text
    for label in ("Designs uploaded", "Colors detected again", "Plates exported", "Files downloaded"):
        assert label in page
    for raw in ("redetect", "Generates", "15:42", "203.0.113.7", analytics._visitor_hash("203.0.113.7")):
        assert raw not in page
    data = api.get("/stats?format=json")
    assert data.json()["last_event"] == "2026-03-20"
    assert "15:42" not in data.text


def test_stats_are_reused_for_an_hour(api, monkeypatch):
    def total():
        return api.get("/stats?format=json").json()["total_events"]

    analytics.record("detect", _Req("203.0.113.7"))
    assert total() == 1
    analytics.record("detect", _Req("203.0.113.7"))
    counted_at, data = server._stats_cache
    monkeypatch.setattr(server, "_stats_cache", (counted_at - 3500, data))
    assert total() == 1
    monkeypatch.setattr(server, "_stats_cache", (counted_at - 3600, data))
    assert total() == 2


def test_stats_windows_cover_exactly_7_and_14_days(api, clock):
    for age in (0, 6, 7, 13, 14):
        clock["now"] = NOW - datetime.timedelta(days=age)
        analytics.record("detect", _Req(f"203.0.113.{age}"))
    clock["now"] = NOW
    data = analytics.stats()
    assert data["last7_by_type"] == {"detect": 2}        # today and 6 days ago
    assert data["unique_visitors_7d"] == 2
    assert [d["day"] for d in data["daily"]] == ["2026-03-20", "2026-03-14", "2026-03-13", "2026-03-07"]
