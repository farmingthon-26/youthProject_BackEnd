"""화면 확정안 반영: education_basic 집합 판정, status 호환, 시군구, preview, 월세 시뮬레이션, 상세 FAQ/질의응답."""
import httpx
import pytest

from app import config, policy_qa
from app.data.public_api import normalize_public_policy, split_documents, apply_overrides
from app.schemas import (
    EducationLevel as E, EnrollmentStatus as S, HousingCostRule, PolicyCategory, PolicyDocuments, UserStatus,
)
from tests.helpers import by_id, mk, order

BASE = {"age": 25, "region": "서울", "explain": False}


@pytest.fixture
def use(monkeypatch):
    def _use(policies):
        for mod in ("recommend", "preview", "policy_detail"):
            monkeypatch.setattr(f"app.routers.{mod}.load_policies", lambda: policies)
    return _use


def rec(client, **over):
    return client.post("/api/recommend", json={**BASE, **over})


# ---------- 5번 기본 학력: 집합 판정 + 학업 상태 통합 ----------
def test_basic_education_is_set_based_and_never_auto_rejects_unverified(client, use):
    enrolled_only = mk("a", education_levels=[E.COLLEGE, E.UNIVERSITY], enrollment_statuses=[S.ENROLLED])
    grad_only = mk("g", graduated_levels=[E.COLLEGE, E.UNIVERSITY])
    use([enrolled_only, grad_only])
    r = by_id(rec(client, education_basic="univ_enrolled"))
    assert r["a"]["match_status"] == "needs_check"  # 재학/휴학/졸업예정 중 무엇인지 아직 모름 -> 확인 필요
    assert r["g"]["match_status"] == "needs_check"
    r = by_id(rec(client, education_basic="univ_enrolled", enrollment_status="재학"))
    assert r["a"]["match_status"] == "eligible"  # 7번에서 재학으로 좁히면 통과
    r = by_id(rec(client, education_basic="univ_graduated"))
    assert r["g"]["match_status"] == "eligible"  # 대학교 졸업 = 졸업 학력 확정
    # 졸업자에게 재학생 전용 정책(검증된 정책)은 제외
    assert "a" not in by_id(rec(client, education_basic="univ_graduated"))
    # 미응답은 탈락이 아니라 확인 필요
    assert by_id(rec(client))["a"]["match_status"] == "needs_check"


def test_unverified_public_policy_mismatch_is_not_excluded(client, use):
    p = mk("pub", education_levels=[E.COLLEGE, E.UNIVERSITY], enrollment_statuses=[S.ENROLLED], conditions_verified=False)
    use([p])
    r = by_id(rec(client, education_basic="univ_graduated"))
    assert r["pub"]["match_status"] == "needs_check"


def test_work_state_top_level_and_alias_and_conflict(client, use):
    p = mk("emp", eligible_statuses=[UserStatus.EMPLOYED])
    use([p])
    assert by_id(rec(client, work_state="employed"))["emp"]["match_status"] == "eligible"
    assert by_id(rec(client, answers={"work_state": ["employed"]}))["emp"]["match_status"] == "eligible"
    assert rec(client, work_state="employed", answers={"work_state": ["parttime"]}).status_code == 422
    assert rec(client, work_state="사장").status_code == 422


def test_education_validation_422(client):
    assert rec(client, education_basic="univ_graduated", enrollment_status="재학").status_code == 422
    assert rec(client, education_basic="univ_enrolled", enrollment_status="졸업").status_code == 422
    assert rec(client, education_basic="univ_enrolled", education_level="고등학교").status_code == 422
    assert rec(client, education_basic="high_or_below", education_level="4년제 대학교").status_code == 422
    assert rec(client, education_basic="univ_enrolled", education_level="4년제 대학교", enrollment_status="휴학").status_code == 200
    assert rec(client, education_basic="대학원").status_code == 422
    assert rec(client, education_basic="univ_enrolled", others={"education_basic": "x"}).status_code == 422


def test_other_education_text_exact_only(client, use):
    use([mk("a", graduated_levels=[E.UNIVERSITY])])
    r = rec(client, education_basic="other", others={"education_basic": "대학원 재학"})
    assert r.status_code == 200
    assert r.json()["unresolved_inputs"][0]["question_id"] == "education_basic"
    assert r.json()["items"][0]["match_status"] == "needs_check"
    assert r.json()["profile_resolved"]["education_basic"] == "other"
    r = rec(client, education_basic="other", others={"education_basic": "대학교 졸업"})
    assert r.json()["unresolved_inputs"] == [] and r.json()["profile_resolved"]["enrollment_candidates"] == ["졸업"]


def test_legacy_status_still_strict_and_ignored_when_new_fields_present(client, use):
    p = mk("st", eligible_statuses=[UserStatus.STUDENT])
    use([p])
    assert order(rec(client, status="재직")) == []  # status만 오면 기존처럼 엄격 적용
    assert order(rec(client, status="재직", education_basic="univ_enrolled")) == ["st"]  # 새 필드가 있으면 status 무시
    assert by_id(rec(client, education_basic="univ_enrolled", enrollment_status="재학"))["st"]["match_status"] == "eligible"


def test_old_request_shape_unchanged(client, use):
    use([mk("a", education_levels=[E.UNIVERSITY], enrollment_statuses=[S.ENROLLED])])
    r = by_id(rec(client, education_level="4년제 대학교", enrollment_status="재학"))
    assert r["a"]["match_status"] == "eligible"


def test_resolved_profile_and_remaining_unknown(client, use):
    use([mk("a", education_levels=[E.UNIVERSITY], enrollment_statuses=[S.ENROLLED])])
    j = rec(client, education_basic="univ_enrolled").json()
    assert j["profile_resolved"]["enrollment_candidates"] == ["재학", "휴학", "졸업예정"]
    assert j["remaining_unknown"].get("education") == 1
    j = rec(client, education_basic="univ_enrolled", education_level="4년제 대학교", enrollment_status="재학").json()
    assert "education" not in j["remaining_unknown"]


# ---------- 시군구 ----------
def test_district_code_validation_and_matching(client, use):
    p = mk("sg", region="경기", sigungu_codes=["41110"], sub_region="시군구 단위 지역 조건이 있을 수 있어요")
    use([p])
    assert rec(client, region="경기", district_code="abc").status_code == 422
    assert rec(client, region="경기", district_code="4111").status_code == 422
    # 시군구 미선택 / 일치하지 않는 코드 -> 세부 지역 확인 필요 (탈락·자격 확정 모두 하지 않음)
    for over in ({}, {"district_code": "41130"}, {"district": "수원시"}):
        item = by_id(rec(client, region="경기", **over))["sg"]
        assert item["match_status"] == "needs_check"
        assert any(c["item"] == "sub_region" and c["result"] == "unknown" for c in item["checks"])
    item = by_id(rec(client, region="경기", district_code="41110"))["sg"]
    assert not any(c["item"] == "sub_region" and c["result"] == "unknown" for c in item["checks"])


# ---------- preview ----------
def test_preview_uses_same_engine_without_ai_and_has_follow_ups(client, use, monkeypatch):
    a = mk("a", education_levels=[E.UNIVERSITY], enrollment_statuses=[S.ENROLLED], benefit_type="one_time",
           benefit_value=300000, exclusive_with=[], required_attributes=["sme"])
    b = mk("b", benefit_amount="공고 확인")
    use([a, b])
    r = client.post("/api/preview", json={**BASE, "education_basic": "univ_enrolled", "explain": True})
    assert r.status_code == 200
    j = r.json()
    cov = j["benefit_preview"]["coverage"]
    assert j["total_candidates"] == 2 and (cov["amount_known"], cov["amount_unknown"], cov["status"]) == (1, 1, "partial")
    assert j["benefit_preview"]["scope"]["type"] == "top_n"
    ids = {(f["kind"], f["id"]) for f in j["follow_ups"]}
    assert ("question", "enrollment_status") in ids and ("attribute", "sme") in ids
    r2 = client.post("/api/preview", json={**BASE, "education_basic": "univ_enrolled", "enrollment_status": "재학",
                                           "attributes": {"sme": "no"}})
    assert ("question", "enrollment_status") not in {(f["kind"], f["id"]) for f in r2.json()["follow_ups"]}
    assert ("attribute", "sme") not in {(f["kind"], f["id"]) for f in r2.json()["follow_ups"]}


def test_preview_works_with_minimal_input(client):
    assert client.post("/api/preview", json={"age": 25, "region": "서울"}).status_code == 200


def test_attribute_yes_only_adds_reason_and_never_excludes(client, use):
    use([mk("s", required_attributes=["sme"])])
    for v in ("yes", "no", "unknown"):
        assert order(rec(client, attributes={"sme": v})) == ["s"]
    assert any("중소기업" in x for x in by_id(rec(client, attributes={"sme": "yes"}))["s"]["fit_reasons"])
    assert rec(client, attributes={"unknown_code": "yes"}).status_code == 422


# ---------- 월세 시뮬레이션 ----------
def _rule(**kw):
    return HousingCostRule(type="converted", converted_rent_max=600_000, conversion_rate_pct=6.0, verified=True,
                           notice_url="https://example.com/n", **kw)


def test_simulate_housing_exceeds_ok_and_never_confirms(client, use):
    p = mk("h", category=PolicyCategory.HOUSING, housing_cost_rule=_rule(), extra_conditions=["별도 조건"])
    q = mk("nr", category=PolicyCategory.HOUSING)
    use([p, q])
    body = {"profile": BASE, "policy_ids": ["h", "nr", "zzz"]}
    j = client.post("/api/simulate/housing", json={**body, "deposit": 10_000_000, "rent": 550_001}).json()
    item = j["results"][0]
    assert item["verdict"] == "cost_exceeds" and item["cost_check"]["over_by"] == 1
    assert item["cost_check"]["hint"] == {"reduce_rent_by": 1, "reduce_deposit_by": 200}
    assert {n["policy_id"] for n in j["no_rule_policies"]} == {"nr", "zzz"}
    j = client.post("/api/simulate/housing", json={**body, "deposit": 10_000_000, "rent": 550_000}).json()
    item = j["results"][0]
    assert item["cost_check"]["meets"] is True and item["verdict"] == "cost_ok_other_unconfirmed"  # 다른 조건 미확인 -> 확정 아님
    assert item["eligibility"]["match_status"] == "needs_check"
    assert "확정" not in {"cost_exceeds", "cost_ok_other_unconfirmed", "cost_ok_pending_notice", "cost_unknown"}


def test_simulate_housing_even_fully_verified_stays_pending_notice(client, use):
    use([mk("h", category=PolicyCategory.HOUSING, housing_cost_rule=_rule())])
    j = client.post("/api/simulate/housing", json={"profile": {**BASE, "age": 25}, "deposit": 0, "rent": 100_000,
                                                   "policy_ids": ["h"]}).json()
    assert j["results"][0]["verdict"] == "cost_ok_pending_notice" and "공고" in j["notice"]


def test_simulate_missing_amounts_and_default_candidates_and_excluded(client, use):
    p = mk("h", category=PolicyCategory.HOUSING, housing_cost_rule=_rule())
    old = mk("old", age_dummy=None, min_age=30, housing_cost_rule=_rule())
    use([p, old])
    j = client.post("/api/simulate/housing", json={"profile": BASE}).json()
    assert [r["policy_id"] for r in j["results"]] == ["h"] and j["results"][0]["verdict"] == "cost_unknown"
    assert j["results"][0]["cost_check"]["missing"] == ["housing_deposit", "housing_rent"]
    j = client.post("/api/simulate/housing", json={"profile": BASE, "policy_ids": ["old"], "rent": 1, "deposit": 1}).json()
    assert j["excluded"] == [{"policy_id": "old", "reason": "ineligible"}]


def test_amounts_exceeding_rule_is_not_excluded_in_recommend(client, use):
    use([mk("h", category=PolicyCategory.HOUSING, housing_cost_rule=_rule())])
    item = by_id(rec(client, amounts={"housing_deposit": 100_000_000, "housing_rent": 900_000}))["h"]
    assert item["match_status"] == "needs_check" and item["housing_cost"]["meets"] is False
    assert any("줄이면" in m for m in item["needs_check_reasons"])
    ok = by_id(rec(client, amounts={"housing_deposit": 0, "housing_rent": 100_000}))["h"]
    assert ok["housing_cost"]["meets"] is True and ok["match_status"] == "eligible"
    assert rec(client, amounts={"housing_rent": -1}).status_code == 422
    assert rec(client, amounts={"unknown": 1}).status_code == 422


def test_unverified_rule_never_used(client, use):
    p = mk("h", housing_cost_rule=HousingCostRule(type="separate", rent_max=1))
    use([p])
    assert by_id(rec(client, amounts={"housing_rent": 999}))["h"]["housing_cost"] is None
    j = client.post("/api/simulate/housing", json={"profile": BASE, "policy_ids": ["h"], "rent": 9}).json()
    assert j["results"] == [] and j["no_rule_policies"][0]["policy_id"] == "h"


def test_housing_situation_maps_to_existing_conditions(client, use):
    from app.schemas import HousingType
    use([mk("m", housing_required=[HousingType.MONTHLY_RENT]), mk("f", cohabiting_with_family=True)])
    r = by_id(rec(client, answers={"housing_situation": ["monthly_rent"]}))
    assert r["m"]["match_status"] == "eligible"
    r = by_id(rec(client, answers={"housing_situation": ["with_family"]}))
    assert r["f"]["match_status"] == "eligible"
    assert by_id(rec(client, answers={"housing_situation": ["independent_plan"]}))["m"]["match_status"] == "needs_check"


# ---------- form-options ----------
def test_form_options_new_contract(client):
    o = client.get("/api/form-options").json()
    groups = {g["id"]: g["categories"] for g in o["interest_groups"]}
    assert groups["job"] == ["일자리", "창업"] and groups["participation"] == ["참여기반"] and groups["all"] == []
    assert [x["code"] for x in o["education_basic"]["options"]] == ["high_or_below", "univ_enrolled", "univ_graduated", "other"]
    q = {x["id"]: x for x in o["questions"]}
    assert q["enrollment_status"]["show_when"]["education_basic"] == ["high_or_below", "univ_enrolled", "other"]
    assert q["enrollment_status"]["options_by"]["education_basic"]["univ_enrolled"] == ["재학", "휴학", "졸업예정"]
    assert q["housing_deposit"]["type"] == "amount" and q["housing_deposit"]["step"] == 5_000_000
    assert q["housing_rent"]["step"] == 10_000 and "independent_plan" in q["housing_rent"]["show_when"]["housing_situation"]
    assert q["business_age"]["show_when"] == {"startup_status": ["operating", "closed"]}
    assert all(x["allow_unknown"] for x in o["questions"])


# ---------- 상세: FAQ / 질의응답 / 쉬운 설명 ----------
@pytest.fixture
def ai(monkeypatch):
    """AI 호출을 가짜로 대체하고 호출 횟수를 센다."""
    calls = []
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", "dummy")
    state = {"reply": "이 정책은 청년을 돕는 제도예요."}

    def fake(system, user):
        calls.append(user)
        return state["reply"]
    monkeypatch.setattr(policy_qa, "_chat", fake)
    return calls, state


def test_faq_answers_from_policy_data_without_ai(client, use, ai):
    calls, _ = ai
    p = mk("d", apply_always=True, benefit_amount="월 20만원", benefit_type="monthly", benefit_value=200000,
           exclusive_with=["x"], documents=PolicyDocuments(items=["신분증", "통장 사본"], text="", source="verified"))
    use([p, mk("x", name="다른 정책")])
    j = client.get("/api/policies/d/faq").json()
    ans = {i["id"]: i for i in j["items"]}
    assert "상시" in ans["period"]["answer"] and "다른 정책" in ans["duplicate"]["answer"] and "신분증" in ans["documents"]["answer"]
    assert ans["method"]["source"] == "policy_data"
    for q, field in (("중복으로 받을 수 있나요?", "duplicate"), ("준비해야 할 서류는?", "documents"), ("언제까지 신청해요?", "period")):
        r = client.post("/api/policies/d/ask", json={"question": q}).json()
        assert r["answer_source"] == "faq" and r["used_fields"] == [field]
    assert calls == []  # FAQ는 AI 호출 0


def test_missing_data_points_to_official_notice_not_invented(client, use, ai):
    calls, _ = ai
    use([mk("n", benefit_amount="지원 내용은 공고에서 확인")])
    j = client.get("/api/policies/n/faq").json()
    ans = {i["id"]: i for i in j["items"]}
    assert ans["documents"]["source"] == "none" and "공식 공고" in ans["documents"]["answer"]
    r = client.post("/api/policies/n/ask", json={"question": "필요한 서류가 뭐예요?"}).json()
    assert r["answer_source"] == "fallback" and "공식 공고" in r["answer"] and calls == []


def test_free_question_uses_ai_once_then_cache_and_validates(client, use, ai):
    calls, state = ai
    use([mk("p", summary="청년에게 월세를 지원합니다.")])
    q = {"question": "이 정책 취지가 뭐예요? 번호 01012345678"}
    r = client.post("/api/policies/p/ask", json=q).json()
    assert r["answer_source"] == "ai" and len(calls) == 1
    assert "01012345678" not in calls[0] and "[숫자]" in calls[0]  # 긴 숫자열은 외부로 보내지 않음
    assert "income" not in calls[0] and '"age"' not in calls[0]  # 사용자 프로필 없음
    assert client.post("/api/policies/p/ask", json=q).json()["answer_source"] == "ai" and len(calls) == 1  # 캐시
    state["reply"] = "월 99만원을 반드시 받을 수 있습니다."  # 지어낸 숫자 + 과장
    r = client.post("/api/policies/p/ask", json={"question": "다른 질문이에요"}).json()
    assert r["answer_source"] == "fallback" and "99" not in r["answer"]
    state["reply"] = policy_qa.NO_DATA
    assert client.post("/api/policies/p/ask", json={"question": "또 다른 질문"}).json()["answer_source"] == "fallback"


def test_ai_budget_caps_and_failures_fall_back(client, use, ai, monkeypatch):
    calls, _ = ai
    use([mk("p")])
    monkeypatch.setattr(config, "AI_IP_HOURLY_LIMIT", 1)
    assert client.post("/api/policies/p/ask", json={"question": "첫번째 질문"}).json()["answer_source"] == "ai"
    r = client.post("/api/policies/p/ask", json={"question": "두번째 질문"}).json()
    assert r["answer_source"] == "fallback" and len(calls) == 1
    monkeypatch.setattr(config, "AI_IP_HOURLY_LIMIT", 20)
    monkeypatch.setattr(config, "AI_DAILY_CALL_LIMIT", 1)
    assert client.post("/api/policies/p/ask", json={"question": "세번째 질문"}).json()["answer_source"] == "fallback"
    monkeypatch.setattr(config, "AI_DAILY_CALL_LIMIT", 100)

    def boom(*a):
        raise httpx.ConnectError("secret-url")
    monkeypatch.setattr(policy_qa, "_chat", boom)
    r = client.post("/api/policies/p/ask", json={"question": "네번째 질문"})
    assert r.status_code == 200 and r.json()["answer_source"] == "fallback" and "secret" not in r.text


def test_without_key_ai_is_never_called(client, use, monkeypatch):
    use([mk("p", summary="요약")])
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", "")
    assert client.post("/api/policies/p/ask", json={"question": "이게 뭐예요"}).json()["answer_source"] == "fallback"
    j = client.get("/api/policies/p/easy-explanation").json()
    assert j["source"] == "template" and "요약" in j["text"]


def test_easy_explanation_cache_is_shared_per_policy(client, use, ai):
    calls, _ = ai
    use([mk("p", summary="월세를 지원해요")])
    a = client.get("/api/policies/p/easy-explanation").json()
    b = client.get("/api/policies/p/easy-explanation").json()
    assert (a["source"], a["cached"], b["cached"], len(calls)) == ("ai", False, True, 1)
    assert 'age' not in calls[0]


def test_ask_validation_and_404(client, use):
    use([mk("p")])
    assert client.post("/api/policies/p/ask", json={"question": ""}).status_code == 422
    assert client.post("/api/policies/p/ask", json={"question": "a" * 201}).status_code == 422
    assert client.post("/api/policies/zzz/ask", json={"question": "x"}).status_code == 404
    assert client.get("/api/policies/zzz/faq").status_code == 404


def test_evaluate_endpoint(client, use):
    use([mk("e", min_age=30), mk("ok", benefit_type="one_time", benefit_value=100000, exclusive_with=[])])
    assert client.post("/api/policies/e/evaluate", json=BASE).json()["excluded"] == "ineligible"
    j = client.post("/api/policies/ok/evaluate", json=BASE).json()
    assert j["excluded"] is None and j["match_status"] == "eligible" and j["benefit_calc"]["total_amount"] == 100000


# ---------- 공공 API 정규화 추가분 ----------
RAW = {"plcyNo": "1", "plcyNm": "n", "lclsfNm": "주거", "mclsfNm": "x", "plcyAprvSttsCd": "0044002", "aplyPrdSeCd": "0057002"}


def test_public_documents_split_and_sigungu_and_attrs():
    p = normalize_public_policy({**RAW, "sbmsnDcmntCn": "① 신청서\r\n② 등본, 소득증명서\r\n③ 동의서", "zipCd": "41110,41130,41000,",
                                 "sbizCd": "0014001,0014002", "refUrlAddr1": "https://a.kr", "refUrlAddr2": "javascript:x",
                                 "plcyExplnCn": "설명", "plcyAplyMthdCn": "방문 신청"})
    assert p.documents.items == ["신청서", "등본, 소득증명서", "동의서"] and p.documents.source == "public_api"
    assert p.sigungu_codes == ["41110", "41130"] and p.region == "경기"
    assert p.required_attributes == ["sme", "female"] and p.reference_urls == ["https://a.kr"]
    assert p.summary == "설명" and p.application_method == "방문 신청"
    assert normalize_public_policy(RAW).documents is None and normalize_public_policy(RAW).sigungu_codes == []
    assert split_documents("신청서, 등본(원본, 3개월 이내), 사진") == ["신청서", "등본(원본, 3개월 이내)", "사진"]


def test_overrides_documents_and_rule_need_notice():
    base = normalize_public_policy(RAW)
    ok = apply_overrides([base], {"1": {"notice_url": "https://n.kr", "documents": ["신분증"],
                                         "housing_cost_rule": {"type": "separate", "rent_max": 500000, "verified": True}}})[0]
    assert ok.documents.source == "verified" and ok.documents.items == ["신분증"]
    assert ok.housing_cost_rule.notice_url == "https://n.kr"  # 정책의 notice_url을 근거로 채움
    bad = apply_overrides([base], {"1": {"documents": ["신분증"], "housing_cost_rule": {"type": "separate", "rent_max": 1, "verified": True}}})[0]
    assert bad.documents is None and bad.housing_cost_rule is None  # 근거 공고가 없으면 반영하지 않음


def test_region_prefix_12_is_merged_gwangju_jeonnam():
    p = normalize_public_policy({**RAW, "zipCd": "12110,12130"})
    assert p.region == "전남광주" and p.sigungu_codes == ["12110", "12130"]


# ---------- 모집 마감 정책: 지난 공고 기준 비교 (합계·순위 제외) ----------
from datetime import date as _date  # noqa: E402


def _closed(pid="c", **kw):
    base = dict(apply_always=False, apply_start=_date(2026, 5, 6), apply_end=_date(2026, 5, 19), benefit_type="monthly",
                benefit_value=200000, benefit_months=12, benefit_is_maximum=True, exclusive_with=[],
                category=PolicyCategory.HOUSING, housing_cost_rule=_rule())
    base.update(kw)
    return mk(pid, **base)


def test_closed_policy_is_reference_only_and_not_summed(client, use):
    c = _closed()
    open_p = mk("o", benefit_type="one_time", benefit_value=100000, exclusive_with=[])
    use([c, open_p])
    j = rec(client, amounts={"housing_deposit": 0, "housing_rent": 100_000}).json()
    assert [i["policy"]["id"] for i in j["items"]] == ["o"] and j["excluded_count"]["expired"] == 1
    ref = j["closed_reference"][0]
    assert ref["policy"]["id"] == "c" and ref["application_state"] == "closed" and ref["reference_only"] is True
    assert (ref["last_apply_start"], ref["last_apply_end"]) == ("2026-05-06", "2026-05-19")  # 날짜는 바꾸지 않음
    assert ref["policy"]["apply_start"] == "2026-05-06" and ref["policy"]["apply_end"] == "2026-05-19"
    assert ref["benefit_calc"]["counted_in"] == "none" and ref["housing_cost"]["meets"] is True
    assert "다음 모집" in ref["reference_note"]
    assert j["benefit_summary"]["potential"]["policy_ids"] == ["o"] and j["benefit_summary"]["potential"]["monthly_sum"] == 0
    assert j["benefit_summary"]["scope"]["policy_count"] == 1


def test_closed_reference_only_for_curated_and_hard_fail_excluded(client, use):
    uncurated = mk("u", apply_always=False, apply_end=_date(2026, 5, 19), conditions_verified=False)
    too_old = _closed("old", min_age=30)
    api_closed = mk("ac", apply_closed=True, benefit_value=1, benefit_type="one_time")
    use([uncurated, too_old, api_closed])
    j = rec(client).json()
    assert [r["policy"]["id"] for r in j["closed_reference"]] == ["ac"]  # 보완 데이터 있는 정책만, 나이 불일치는 제외
    assert j["items"] == [] and j["excluded_count"]["expired"] == 3


def test_closed_reference_shows_amount_over_rule_without_changing_dates(client, use):
    use([_closed()])
    j = rec(client, amounts={"housing_deposit": 120_000_000, "housing_rent": 100_000}).json()
    ref = j["closed_reference"][0]
    assert ref["housing_cost"]["meets"] is False and ref["match_status"] == "needs_check"
    assert ref["policy"]["apply_end"] == "2026-05-19"


def test_evaluate_and_simulate_closed_are_reference_only(client, use):
    use([_closed()])
    ev = client.post("/api/policies/c/evaluate", json={**BASE, "amounts": {"housing_deposit": 0, "housing_rent": 100_000}}).json()
    assert ev["excluded"] is None and ev["reference_only"] is True and ev["application_state"] == "closed"
    sim = client.post("/api/simulate/housing", json={"profile": BASE, "deposit": 0, "rent": 100_000}).json()  # 기본 후보에도 포함
    item = sim["results"][0]
    assert item["policy_id"] == "c" and item["reference_only"] is True and item["application_state"] == "closed"
    assert item["verdict"] == "cost_ok_other_unconfirmed" or item["verdict"] == "cost_ok_pending_notice"
    assert "마감" in sim["notice"] and "공고" in sim["notice"]
    assert client.post("/api/policies/c/evaluate", json={**BASE, "age": 90}).json()["excluded"] is None  # 나이 제한 없는 정책


def test_open_policy_unaffected_by_closed_feature(client, use):
    use([mk("o")])
    j = rec(client).json()
    assert j["closed_reference"] == [] and [i["policy"]["id"] for i in j["items"]] == ["o"]


# ---------- overrides.json: 서울시 청년월세지원 ----------
SEOUL_ID = "20261021005400214208"


def test_seoul_override_applies_and_does_not_invent(monkeypatch):
    from app.data.public_api import load_overrides
    ov = load_overrides()
    assert SEOUL_ID in ov
    base = normalize_public_policy({**RAW, "plcyNo": SEOUL_ID, "plcyNm": "2026 청년 월세 지원", "aplyPrdSeCd": "0057001",
                                    "aplyYmd": "20260101 ~ 20261231", "sprtTrgtMinAge": "19", "sprtTrgtMaxAge": "39", "zipCd": "11110,11140"})
    p = apply_overrides([base], ov)[0]
    assert (p.apply_start, p.apply_end) == (_date(2026, 5, 6), _date(2026, 5, 19))
    assert (p.benefit_type.value, p.benefit_value, p.benefit_months, p.benefit_is_maximum) == ("monthly", 200000, 12, True)
    assert p.housing_cost_rule is not None and p.housing_cost_rule.verified and p.housing_cost_rule.conversion_rate_pct == 4.5
    assert p.exclusive_with is None  # 중복 수혜는 조건부라 확인 불가로 둠 (extra_conditions에 문구만)
    assert p.conditions_verified is False  # 일부만 확인했으므로 검증 완료로 두지 않음
    assert p.documents.source == "verified" and p.documents.items == [
        "확정일자가 포함된 임대차계약서 사본", "최근 3개월 월세 납부 증빙", "상세 가족관계증명서", "행정정보 공동이용 사전동의서"]
    assert any("국토교통부" in c for c in p.extra_conditions) and "48%" in p.income_condition
    assert any("42세" in c for c in p.extra_conditions) and any("추가 서류" in c for c in p.extra_conditions)
    assert (p.min_age, p.max_age, p.max_age_basic) == (19, 42, 39)  # 제대군인 복무기간 연장(최대 42세), 기본 39세
    assert len(p.reference_urls) == 5 and all(u.startswith("https://housing.seoul.go.kr") for u in p.reference_urls)


def test_all_override_entries_are_accepted_by_validation():
    """보완 파일의 모든 항목이 형식 검증을 통과해 실제로 반영되는지 (형식 오류는 서버가 조용히 무시하므로 테스트로 막는다)."""
    from app.data.public_api import load_overrides
    for pid, ov in load_overrides().items():
        base = normalize_public_policy({**RAW, "plcyNo": pid, "plcyNm": "n"})
        out = apply_overrides([base], {pid: ov})[0]
        applied = [k for k in ov if not k.startswith("_") and k != "documents"]
        assert out != base, pid
        for k in applied:
            if k == "housing_cost_rule":
                assert out.housing_cost_rule is not None, pid
            else:
                assert getattr(out, k) is not None, (pid, k)


# ---------- 공고 확인 보완 데이터 12건 (2026-12-19 기준) ----------
IDS = {
    "seoul_rent": "20261021005400214208", "molit_rent": "20260319005400112218", "broker_move": "20260618005400213241",
    "allowance": "20261018005400213994", "kuk_chwi": "20260710005400113256", "naeil_card": "20250123005400110393",
    "tuition_interest": "20261021005400214163", "hope2x": "20261021005400214205", "naeil_saving": "20260430005400113009",
    "culture_pass": "20261023005400214275", "exam_fee": "20260527005400113224", "startup_school": "20260323005400112246",
}


def _applied():
    from app.data.public_api import load_overrides
    ov = load_overrides()
    out = {}
    for k, pid in IDS.items():
        base = normalize_public_policy({**RAW, "plcyNo": pid, "plcyNm": k, "zipCd": "11110,11140"})
        out[k] = apply_overrides([base], {pid: ov[pid]})[0]
    return out, ov


def test_override_entries_exist_for_exactly_the_confirmed_policies():
    _, ov = _applied()
    assert set(ov) == set(IDS.values())  # 13번(2027 서울청년정책네트워크)은 API에 항목이 없어 만들지 않음
    assert all(v["_verified_on"] == "2026-12-19" and v["notice_url"].startswith("https://") for v in ov.values())


def test_no_override_activates_conditions_verified_or_invents_exclusivity():
    pols, ov = _applied()
    assert all(p.conditions_verified is False for p in pols.values())
    assert {k for k, p in pols.items() if p.exclusive_with is not None} == {"hope2x"}  # 근거 문구가 확인된 한 건뿐
    assert pols["hope2x"].exclusive_with == [IDS["naeil_saving"]]


def test_cash_sum_only_for_cash_policies_with_confirmed_amounts():
    pols, _ = _applied()
    cash = {k: (p.benefit_type.value, p.benefit_value, p.benefit_months) for k, p in pols.items() if p.benefit_value is not None}
    assert cash == {"seoul_rent": ("monthly", 200000, 12), "molit_rent": ("monthly", 200000, 24),
                    "broker_move": ("one_time", 400000, None), "allowance": ("monthly", 500000, 6)}
    # 금액 문구만 있는 정책: 자산형성·문화이용권·훈련비·사업화 자금·응시료·이자지원·구직촉진수당은 합계에서 제외
    for k in ("kuk_chwi", "naeil_card", "tuition_interest", "hope2x", "naeil_saving", "culture_pass", "exam_fee", "startup_school"):
        assert pols[k].benefit_value is None and pols[k].benefit_type is None, k
    assert "60만원" in pols["kuk_chwi"].benefit_amount and "요건을 충족한 경우" in pols["kuk_chwi"].benefit_amount


def test_override_dates_and_ages_match_official_notices():
    pols, _ = _applied()
    d = lambda k: (pols[k].apply_start, pols[k].apply_end)
    assert d("molit_rent") == (_date(2026, 3, 30), _date(2026, 5, 29)) and d("broker_move") == (_date(2026, 8, 18), _date(2026, 8, 31))
    assert d("allowance") == (_date(2026, 5, 27), _date(2026, 5, 29)) and d("tuition_interest") == (_date(2026, 8, 3), _date(2026, 9, 15))
    assert d("hope2x") == (_date(2026, 6, 8), _date(2026, 6, 19)) and d("naeil_saving") == (_date(2026, 5, 4), _date(2026, 5, 20))
    assert pols["culture_pass"].apply_end == _date(2026, 11, 30) and d("startup_school") == (_date(2026, 1, 30), _date(2026, 2, 13))
    # 내일배움카드: 현재 운영 중인 동일 사업인지 확인되지 않아 상시로 단정하지 않고 신청 시기를 확인 필요로 둠
    assert pols["naeil_card"].apply_always is False and pols["naeil_card"].apply_closed is False
    assert (pols["molit_rent"].min_age, pols["molit_rent"].max_age) == (19, 34)
    assert (pols["culture_pass"].min_age, pols["culture_pass"].max_age) == (21, 24)
    assert (pols["hope2x"].min_age, pols["hope2x"].max_age) == (18, 34) and pols["startup_school"].max_age == 39
    assert pols["exam_fee"].max_age == 34


def test_molit_rent_structured_conditions_never_exclude_without_verification(client, use):
    pols, _ = _applied()
    p = pols["molit_rent"].model_copy(update={"region": "전국"})
    use([p])
    # 마감 정책 -> 추천 목록에는 없고 closed_reference로만 (benefit_value가 있는 보완 데이터)
    j = rec(client, interests=["주거"]).json()
    assert j["items"] == [] and j["closed_reference"][0]["policy"]["id"] == IDS["molit_rent"]
    assert j["benefit_summary"]["potential"]["monthly_sum"] == 0
    ref = j["closed_reference"][0]
    assert ref["last_apply_end"] == "2026-05-29" and ref["application_state"] == "closed"
    assert any("무주택" in r or "가족과 따로" in r or "부모" in r for r in ref["needs_check_reasons"] + [c["message"] for c in ref["checks"]])


def test_documents_checklist_only_for_seoul_rent():
    pols, _ = _applied()
    assert [k for k, p in pols.items() if p.documents is not None] == ["seoul_rent"]


# ---------- 연령 연장(병역) / 내일배움카드 / 마감 9건 / 합계 0원 구분 ----------
class _Dec19(_date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 19)


def test_age_above_basic_is_needs_check_not_pass(client, use):
    pols, _ = _applied()
    use([pols["seoul_rent"].model_copy(update={"apply_start": None, "apply_end": None, "apply_always": True, "min_age": 19})])
    def age_check(age):
        r = rec(client, age=age, region="서울")
        items = r.json()["items"]
        return [(c["result"], c["message"]) for c in items[0]["checks"] if c["item"] == "age"] if items else None
    assert age_check(39)[0][0] == "pass"
    for age in (40, 41, 42):
        res, msg = age_check(age)[0]
        assert res == "unknown" and "병역" in msg and "39세" in msg
    assert age_check(43) is None and age_check(18) is None  # 연장 한도(42) 초과·최소 연령 미만은 제외


def test_naeil_card_is_needs_check_not_always_open_nor_closed(client, use):
    pols, _ = _applied()
    use([pols["naeil_card"]])
    j = rec(client, age=30, region="서울").json()
    item = j["items"][0]
    assert item["application_state"] == "unknown" and item["match_status"] == "needs_check"
    assert any("고용24" in r for r in item["needs_check_reasons"]) and item["policy"]["region"] == "전국"
    assert j["closed_reference"] == []


def test_nine_closed_policies_appear_as_closed_reference_only(client, use, monkeypatch):
    monkeypatch.setattr("app.scoring.date", _Dec19)
    pols, _ = _applied()
    for k in ("seoul_rent", "broker_move", "allowance", "tuition_interest", "hope2x", "culture_pass"):  # 서울 정책 지역 확정
        pols[k] = pols[k].model_copy(update={"region": "서울"})
    use(list(pols.values()))
    j = rec(client, age=23, region="서울").json()
    closed = {IDS_REV[r["policy"]["id"]] for r in j["closed_reference"]}
    assert closed == {"seoul_rent", "molit_rent", "broker_move", "allowance", "tuition_interest", "hope2x", "naeil_saving",
                      "culture_pass", "startup_school"}
    assert all(r["reference_only"] and r["application_state"] == "closed" and r["benefit_calc"]["counted_in"] == "none"
               for r in j["closed_reference"])
    assert {IDS_REV[i["policy"]["id"]] for i in j["items"]} == {"kuk_chwi", "naeil_card", "exam_fee"}  # 신청 가능(또는 확인 필요) 정책과 분리
    assert j["benefit_summary"]["potential"]["monthly_sum"] == 0 and j["benefit_summary"]["potential"]["one_time_sum"] == 0


IDS_REV = {v: k for k, v in IDS.items()}


def test_zero_total_is_distinguished_from_no_benefit(client, use):
    use([mk("a"), mk("b")])  # 금액 정보가 없는 정책들
    cov = rec(client).json()["benefit_summary"]["coverage"]
    assert (cov["status"], cov["amount_known"], cov["amount_unknown"]) == ("unconfirmed", 0, 2)
    assert "혜택이 없다는 뜻이 아니에요" in cov["message"]
    use([mk("a", benefit_type="one_time", benefit_value=1000, exclusive_with=[]), mk("b")])
    cov = rec(client).json()["benefit_summary"]["coverage"]
    assert (cov["status"], cov["amount_known"], cov["amount_unknown"]) == ("partial", 1, 1)
    use([mk("a", benefit_type="one_time", benefit_value=1000, exclusive_with=[])])
    assert rec(client).json()["benefit_summary"]["coverage"]["status"] == "confirmed"
    use([])
    assert rec(client).json()["benefit_summary"]["coverage"]["status"] == "none"
    # 마감된 금액 정책이 따로 있으면 안내에 포함
    use([mk("b"), _closed("c")])
    msg = rec(client).json()["benefit_summary"]["coverage"]["message"]
    assert "마감" in msg and "참고" in msg
    pv = client.post("/api/preview", json=BASE).json()["benefit_preview"]["coverage"]
    assert pv["status"] == "unconfirmed" and "마감" in pv["message"]
