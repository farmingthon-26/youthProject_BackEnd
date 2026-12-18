import datetime as dt

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config
from main import app

FROZEN_TODAY = dt.date(2026, 6, 15)


class _FrozenDate(dt.date):
    @classmethod
    def today(cls):
        return cls(2026, 6, 15)


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    """모든 테스트: 오늘 날짜 고정, 키 제거, 외부 HTTP 호출 차단 (크레딧/네트워크 사용 방지)."""
    monkeypatch.setattr("app.routers.match.date", _FrozenDate)
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(config, "POLICY_DATA_SOURCE", "test")

    def _blocked(*a, **k):
        raise AssertionError("테스트 중 실제 외부 HTTP 호출이 발생했습니다")

    monkeypatch.setattr(httpx, "post", _blocked)
    monkeypatch.setattr(httpx, "get", _blocked)


@pytest.fixture
def client():
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def match(client):
    def _match(**over):
        body = {"age": 25, "region": "서울", "status": "취업준비", "interests": [], "explain": False}
        body.update(over)
        return client.post("/api/match", json=body)
    return _match


def ids(resp):
    return [i["policy"]["id"] for i in resp.json()["items"]]
