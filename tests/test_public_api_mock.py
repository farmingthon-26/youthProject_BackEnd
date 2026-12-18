"""공공 API는 모의로만 테스트 (실제 호출 없음). 실패 시 테스트 데이터로 대체되어야 한다."""
import httpx
import pytest

from app import config
from app.data.public_api import PublicApiError, fetch_public_policies
from app.data.test_policies import TEST_POLICIES
from app.schemas import Policy, PolicySource


@pytest.fixture
def public_mode(monkeypatch):
    monkeypatch.setattr(config, "POLICY_DATA_SOURCE", "public_api")
    monkeypatch.setattr(config, "YOUTH_POLICY_API_KEY", "SECRET-PUBKEY")


def patch_fetch(monkeypatch, fn):
    monkeypatch.setattr("app.routers.policies.fetch_public_policies", fn)


def raiser(exc):
    def f(key):
        raise exc
    return f


@pytest.mark.parametrize("exc", [
    httpx.ConnectError("down"), httpx.ReadTimeout("slow"),
    httpx.HTTPStatusError("500", request=httpx.Request("GET", "http://x"), response=httpx.Response(500)),
    PublicApiError("bad"), ValueError("bad json"), KeyError("field"), RuntimeError("?"),
])
def test_failure_falls_back_to_test_data(client, match, monkeypatch, public_mode, exc, caplog):
    patch_fetch(monkeypatch, raiser(exc))
    r = client.get("/api/policies")
    assert r.status_code == 200 and r.json()["total"] == len(TEST_POLICIES)
    assert "SECRET-PUBKEY" not in r.text and "SECRET-PUBKEY" not in caplog.text
    m = match()
    assert m.status_code == 200 and m.json()["total"] == 4
    assert client.get("/api/policies/test-001").status_code == 200


def test_empty_result_falls_back(client, monkeypatch, public_mode):
    patch_fetch(monkeypatch, lambda key: [])
    assert client.get("/api/policies").json()["total"] == len(TEST_POLICIES)


def test_success_uses_public_data(client, match, monkeypatch, public_mode):
    p = TEST_POLICIES[0].model_copy(update={"id": "pub-1", "source": PolicySource.PUBLIC_API, "name": "공공 정책"})
    patch_fetch(monkeypatch, lambda key: [p])
    assert client.get("/api/policies").json()["total"] == 1
    assert client.get("/api/policies/pub-1").json()["name"] == "공공 정책"
    assert [i["policy"]["id"] for i in match().json()["items"]] == ["pub-1"]


def test_api_key_passed_to_fetch(client, monkeypatch, public_mode):
    seen = []
    patch_fetch(monkeypatch, lambda key: seen.append(key) or [])
    client.get("/api/policies")
    assert seen == ["SECRET-PUBKEY"]


def test_test_mode_never_calls_fetch(client, monkeypatch):
    patch_fetch(monkeypatch, raiser(AssertionError("호출되면 안 됨")))
    assert client.get("/api/policies").json()["total"] == len(TEST_POLICIES)


def test_fetch_raises_without_key():
    with pytest.raises(PublicApiError):
        fetch_public_policies("")


def test_fetch_wraps_network_errors(monkeypatch):
    """키가 있어도 연결에 실패하면 PublicApiError (키가 담긴 URL은 메시지에 남기지 않는다)."""
    def boom(url, **kw):
        raise httpx.ConnectError("down " + str(kw.get("params")))
    monkeypatch.setattr(httpx, "get", boom)
    with pytest.raises(PublicApiError) as e:
        fetch_public_policies("SECRET-PUBKEY")
    assert "SECRET-PUBKEY" not in str(e.value)
