"""OpenRouter는 전부 모의 응답. 실제 호출/크레딧 사용 없음(conftest가 httpx.post 차단)."""
import json

import httpx
import pytest

from app import config, explain
from tests.conftest import ids

URL = explain.OPENROUTER_URL


def resp(status=200, body=None, text=None):
    req = httpx.Request("POST", URL)
    return httpx.Response(status, text=text, request=req) if text is not None else httpx.Response(status, json=body, request=req)


def chat(content, finish="stop"):
    return resp(200, {"choices": [{"message": {"content": content}, "finish_reason": finish}]})


@pytest.fixture
def ai(monkeypatch):
    """키를 설정하고 httpx.post를 호출 기록용 가짜로 교체. ai.set(...)으로 응답/예외 지정."""
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", "sk-SECRET-123")
    state = {"calls": [], "out": None}

    def fake_post(url, **kw):
        state["calls"].append((url, kw))
        if isinstance(state["out"], Exception):
            raise state["out"]
        return state["out"]

    monkeypatch.setattr(httpx, "post", fake_post)

    class H:
        calls = state["calls"]
        def set(self, out): state["out"] = out
    return H()


def run(match):
    r = match(explain=True)
    assert r.status_code == 200, r.text
    return r.json()


def assert_fallback(j):
    assert j["explain_status"] == "failed" and j["explain_error"] and j["total"] > 0
    assert all(i["reason_source"] == "template" and i["reason"] for i in j["items"])
    assert "SECRET" not in json.dumps(j)


def test_no_key_unavailable(match):
    j = run(match)
    assert j["explain_status"] == "unavailable" and j["total"] == 4


def test_explain_false_skips_call(match, ai):
    ai.set(chat("x"))
    assert match(explain=False).json()["explain_status"] == "disabled" and ai.calls == []


def test_success_with_code_fence(match, ai):
    first = ids(match())[0]
    ai.set(chat("```json\n" + json.dumps({first: "조건에 맞는 정책입니다."}, ensure_ascii=False) + "\n```"))
    j = run(match)
    assert j["explain_status"] == "ok" and j["explain_error"] is None
    by = {i["policy"]["id"]: i for i in j["items"]}
    assert by[first]["reason_source"] == "ai"
    assert sum(i["reason_source"] == "ai" for i in j["items"]) == 1  # 나머지는 template
    url, kw = ai.calls[0]
    assert url == URL and kw["headers"]["Authorization"] == "Bearer sk-SECRET-123" and kw["timeout"] == config.OPENROUTER_TIMEOUT
    assert len(ai.calls) == 1  # 요청 1번에 묶어서 호출


@pytest.mark.parametrize("exc,expect", [
    (httpx.ReadTimeout("t"), "시간 초과"),
    (httpx.ConnectTimeout("t"), "시간 초과"),
    (httpx.ConnectError("x"), "연결 실패"),
    (httpx.RemoteProtocolError("x"), "연결 실패"),
    (RuntimeError("boom"), "오류"),
])
def test_network_failures(match, ai, exc, expect):
    ai.set(exc)
    j = run(match)
    assert_fallback(j)
    assert expect in j["explain_error"]


@pytest.mark.parametrize("code", [400, 401, 402, 403, 429, 500, 502, 503])
def test_http_errors(match, ai, code):
    ai.set(resp(code, {"error": {"message": "x"}}))
    j = run(match)
    assert_fallback(j)
    assert str(code) in j["explain_error"]


@pytest.mark.parametrize("out", [
    resp(200, text="not json"),
    resp(200, {"choices": []}),
    resp(200, {"error": {"message": "rate"}}),
    chat(None, "length"),          # 실제 발생했던 버그: content=null
    chat(""),
    chat("[1, 2]"),
    chat("그냥 문장"),
    chat(json.dumps({"test-001": 123})),   # 문자열 아닌 값
])
def test_malformed_responses(match, ai, out):
    ai.set(out)
    assert_fallback(run(match))


def test_hallucinated_numbers_rejected(match, ai):
    first = ids(match())[0]
    ai.set(chat(json.dumps({first: "월 999만원을 받을 수 있습니다."}, ensure_ascii=False)))
    j = run(match)
    assert_fallback(j)
    assert "검증" in j["explain_error"]


def test_unknown_policy_ids_ignored(match, ai):
    ai.set(chat(json.dumps({"test-999": "없는 정책"}, ensure_ascii=False)))
    assert_fallback(run(match))


def test_grounded_numbers_helper():
    facts = {"benefit_amount_won": 200000, "user_age": 25}
    assert explain._is_grounded("25세 200000원", facts, None)
    assert not explain._is_grounded("30세", facts, None)
