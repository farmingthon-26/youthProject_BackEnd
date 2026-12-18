"""추천 이유(AI): 모의 응답만 사용 (conftest 가 httpx.post/get 차단, 여기서는 가짜 post 로 교체). 실제 유료 호출 없음."""
import json

import httpx
import pytest

from app import config, explain
from app.schemas import HousingType, SupportTag, UserStatus
from tests.helpers import by_id, mk, order

URL = explain.OPENROUTER_URL
SECRET = "sk-SECRET-123"


def _resp(body, status=200):
    return httpx.Response(status, json=body, request=httpx.Request("POST", URL))


def chat(mapping):
    return _resp({"choices": [{"message": {"content": json.dumps(mapping, ensure_ascii=False)}, "finish_reason": "stop"}]})


@pytest.fixture
def ai(monkeypatch):
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", SECRET)
    state = {"calls": [], "out": None}

    def fake_post(url, **kw):
        state["calls"].append(kw)
        if isinstance(state["out"], Exception):
            raise state["out"]
        out = state["out"]
        return out(kw) if callable(out) else out

    monkeypatch.setattr(httpx, "post", fake_post)

    class H:
        calls = state["calls"]

        def set(self, out):
            state["out"] = out

        def user_payload(self, i=0):
            return self.calls[i]["json"]["messages"][1]["content"]
    return H()


P = [mk("a", name="정책 가"), mk("b", name="정책 나", income_condition="소득 조건 있음")]


def test_no_key_uses_template(reco):
    j = reco(P, explain=True).json()
    assert j["explain_status"] == "unavailable" and j["explain_error"]
    assert all(i["reason_source"] == "template" and i["reason"] for i in j["items"])


def test_explain_false_makes_no_call(reco, ai):
    ai.set(chat({"a": "x"}))
    j = reco(P, explain=False).json()
    assert j["explain_status"] == "disabled" and ai.calls == []
    assert all(i["reason_source"] == "template" for i in j["items"])


def test_no_results_makes_no_call(reco, ai):
    assert reco([mk("old", min_age=60)], explain=True).json()["explain_status"] == "disabled" and ai.calls == []


def test_success_replaces_reason_only_for_validated_items(reco, ai):
    ai.set(chat({"a": "나이와 지역 조건이 맞는 정책이에요.", "b": "신청 가능합니다."}))  # b: needs_check인데 단정 → 버림
    j = reco(P, explain=True).json()
    got = {i["policy"]["id"]: i for i in j["items"]}
    assert j["explain_status"] == "ok" and j["explain_error"] is None
    assert got["a"]["reason_source"] == "ai" and got["a"]["reason"] == "나이와 지역 조건이 맞는 정책이에요."
    assert got["b"]["reason_source"] == "template" and "신청 가능합니다" not in got["b"]["reason"]
    assert got["b"]["match_status"] == "needs_check" and got["b"]["reason"]


@pytest.mark.parametrize("text", [
    "이 정책은 신청 가능합니다.", "지원금을 받을 수 있어요.", "자격이 됩니다.", "대상입니다.", "해당돼요.", "수령 가능합니다.",
])
def test_assertive_text_rejected_for_needs_check(reco, ai, text):
    ai.set(chat({"b": text}))
    j = reco([P[1]], explain=True).json()
    assert j["items"][0]["reason_source"] == "template" and j["explain_status"] == "failed"
    assert "검증" in j["explain_error"]


@pytest.mark.parametrize("text", [
    "신청 가능 여부는 공고에서 확인해야 해요.", "받을 수 있는지 공고를 확인해 보세요.", "소득 조건을 확인해야 하는 정책이에요.",
])
def test_cautious_text_allowed_for_needs_check(reco, ai, text):
    ai.set(chat({"b": text}))
    j = reco([P[1]], explain=True).json()
    assert j["items"][0]["reason_source"] == "ai" and j["items"][0]["reason"] == text


def test_overclaiming_rejected_even_when_eligible(reco, ai):
    ai.set(chat({"a": "반드시 받을 수 있어요."}))
    j = reco([P[0]], explain=True).json()
    assert j["items"][0]["match_status"] == "eligible" and j["items"][0]["reason_source"] == "template"
    ai.set(chat({"a": "조건에 맞는 정책이에요."}))
    explain.clear_explain_cache()
    assert reco([P[0]], explain=True).json()["items"][0]["reason_source"] == "ai"


def test_invented_numbers_rejected(reco, ai):
    ai.set(chat({"a": "월 999만원을 지원해요."}))
    j = reco([P[0]], explain=True).json()
    assert j["items"][0]["reason_source"] == "template" and j["explain_status"] == "failed"


def test_numbers_present_in_facts_are_allowed(reco, ai):
    p = mk("m", benefit_type="monthly", benefit_value=200000, benefit_months=6, exclusive_with=[])
    ai.set(chat({"m": "월 200000원을 지원하는 정책이에요."}))
    assert reco([p], explain=True).json()["items"][0]["reason_source"] == "ai"


@pytest.mark.parametrize("out", [
    httpx.ReadTimeout("slow"), httpx.ConnectError("down"),
    _resp({}, 500), _resp({}, 429),
    _resp({"choices": []}), _resp({"choices": [{"message": {"content": "not json"}}]}),
])
def test_failures_fall_back_to_template_with_200(reco, ai, out):
    ai.set(out)
    r = reco(P, explain=True)
    j = r.json()
    assert r.status_code == 200 and j["explain_status"] == "failed" and j["explain_error"] and j["total"] == 2
    assert all(i["reason_source"] == "template" and i["reason"] for i in j["items"])
    assert SECRET not in r.text


def test_only_requested_page_is_sent_to_ai(reco, ai):
    ps = [mk(f"p{i}", name=f"정책{i}") for i in range(6)]
    ai.set(chat({}))
    reco(ps, explain=True, limit=3, offset=0)
    sent = json.loads(ai.user_payload())["facts"]
    assert set(sent) == {"p0", "p1", "p2"} and len(ai.calls) == 1


def test_identical_requests_use_cache(reco, ai):
    ai.set(chat({"a": "조건에 맞는 정책이에요."}))
    reco([P[0]], explain=True)
    reco([P[0]], explain=True)
    j = reco([P[0]], explain=True).json()
    assert len(ai.calls) == 1 and j["explain_status"] == "ok" and j["items"][0]["reason_source"] == "ai"


def test_status_none_does_not_crash_reason_generation(reco):
    p = mk("s", eligible_statuses=[UserStatus.STUDENT])
    j = reco([p], explain=True).json()  # status 생략 + AI 키 없음
    assert j["items"][0]["reason"]


# ---------------- 개인정보: 외부 AI에 보내는 내용 ----------------
def test_sensitive_inputs_never_reach_the_external_ai(reco, ai):
    ps = [
        mk("a", name="정책 가", housing_required=[HousingType.MONTHLY_RENT], homeless_required=True,
           cohabiting_with_family=False, support_tags=[SupportTag.COUNSELING], income_condition="소득 기준 있음"),
        mk("b", name="정책 나", eligible_statuses=[UserStatus.STUDENT], min_age=19, max_age=39),
    ]
    ai.set(chat({}))
    reco(ps, explain=True, age=37, region="서울", interests=["주거", "복지문화"],
         education_level="4년제 대학교", enrollment_status="재학",
         answers={"housing_type": ["monthly_rent"], "family_cohabitation": ["independent"],
                  "housing_extra": ["homeless", "other"], "income_status": ["has_income"],
                  "wants": ["counseling", "other"]},
         others={"housing_extra": "민감한직접입력XYZ", "wants": "우울증상담XYZ"})
    assert len(ai.calls) == 1
    payload = ai.user_payload()
    for forbidden in ("민감한직접입력XYZ", "우울증상담XYZ", "심리상담", "counseling", "monthly_rent", "월세", "has_income",
                      "소득 있음", "homeless", "무주택", "가족", "independent", "4년제", "재학", "37", "서울", "주거", "복지문화"):
        assert forbidden not in payload, forbidden
    facts = json.loads(payload)["facts"]
    assert set(facts) == {"a", "b"}
    allowed_keys = {"policy_name", "category", "benefit_text", "match_status", "application_state", "fit_points",
                    "needs_check_points", "apply_end", "benefit_type", "benefit_amount_won", "benefit_is_maximum"}
    for f in facts.values():
        assert set(f) <= allowed_keys
    assert SECRET not in json.dumps(ai.calls[0]["json"], ensure_ascii=False)  # 키는 헤더로만 전달
    assert ai.calls[0]["headers"]["Authorization"] == f"Bearer {SECRET}"


def test_system_prompt_forbids_assertions_and_personal_info():
    assert "단정하지" in explain.SYSTEM_PROMPT_V2 and "개인 정보" in explain.SYSTEM_PROMPT_V2
    assert "만들거나 추측하지" in explain.SYSTEM_PROMPT_V2


def test_template_reason_is_honest_about_needs_check(reco):
    it = by_id(reco(P, explain=False))["b"]
    assert "확정이 아니" in it["reason"] and "소득" in it["reason"]
    assert order(reco(P)) == ["a", "b"]  # eligible 이 needs_check 보다 앞
