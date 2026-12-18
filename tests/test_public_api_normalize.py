"""공공 API 정규화·조회 테스트. 실제 호출 없음(httpx.get 모의). 샘플 응답은 레퍼런스의 필드명을 따른 가상 값이다.
※ 날짜(aplyYmd)·지역(zipCd)의 실제 응답 형식은 문서로 확인하지 못했으므로, 여기서는 '확실히 해석되는 형식만 읽고
   나머지는 미확인으로 둔다'는 동작을 검증한다."""
import json
from datetime import date

import httpx
import pytest

from app import config
from app.data import public_api as pa
from app.data.public_api import PublicApiError, apply_overrides, fetch_public_policies, load_overrides, normalize_public_policy
from app.schemas import EducationLevel as E, EnrollmentStatus as S, PolicyCategory, PolicySource, UNKNOWN_REGION, UserStatus
from tests.helpers import mk


def raw(**over):
    base = {
        "plcyNo": "R2026-0001", "plcyNm": "가상 청년 정책", "lclsfNm": "주거", "mclsfNm": "전월세 및 주거급여 지원",
        "plcySprtCn": "월세를 일부 지원합니다.", "plcyPvsnMthdCd": "0042006",
        "sprtTrgtMinAge": "19", "sprtTrgtMaxAge": "34", "zipCd": "11000",
        "aplyPrdSeCd": "0057001", "aplyYmd": "20260301 ~ 20260630", "aplyUrlAddr": "https://example.com/apply",
        "plcyAprvSttsCd": "0044002", "jobCd": "0013010", "schoolCd": "0049010", "earnCndSeCd": "0043001",
        "mrgSttsCd": "0055003", "sbizCd": "0014010", "plcyMajorCd": "0011009",
    }
    base.update(over)
    return base


def test_basic_mapping():
    p = normalize_public_policy(raw())
    assert p.id == "R2026-0001" and p.name == "가상 청년 정책" and p.category == PolicyCategory.HOUSING
    assert (p.min_age, p.max_age) == (19, 34) and p.region == "서울" and p.sub_region is None
    assert (p.apply_start, p.apply_end) == (date(2026, 3, 1), date(2026, 6, 30)) and not p.apply_always
    assert p.payment_method == "보조금" and p.benefit_amount == "월세를 일부 지원합니다." and p.apply_url == "https://example.com/apply"
    assert p.source == PolicySource.PUBLIC_API and p.conditions_verified is False


def test_nothing_is_invented():
    """응답에 없는 정보는 채우지 않는다: 지원 금액·개월·중복 수혜·검증 여부."""
    p = normalize_public_policy(raw())
    assert p.benefit_type is None and p.benefit_value is None and p.benefit_months is None
    assert p.exclusive_with is None and p.conditions_verified is False and p.notice_url is None
    assert p.housing_required is None and p.homeless_required is None and p.cohabiting_with_family is None
    bare = normalize_public_policy({"plcyNo": "x", "plcyNm": "최소 정책", "lclsfNm": "일자리"})
    assert bare.region == UNKNOWN_REGION and bare.min_age is None and bare.apply_url == ""
    assert bare.benefit_amount == "지원 내용은 공고에서 확인" and bare.payment_method == "공고에서 확인"
    assert bare.apply_start is None and bare.apply_end is None and not bare.apply_always and not bare.apply_closed


@pytest.mark.parametrize("over", [{"plcyNo": ""}, {"plcyNm": ""}, {"lclsfNm": "알수없음", "mclsfNm": "청년참여"},
                                  {"plcyAprvSttsCd": "0044004"}])
def test_unmappable_records_are_skipped(over):
    assert normalize_public_policy(raw(**over)) is None
    assert normalize_public_policy("not a dict") is None


def test_participation_and_fullwidth_dot_categories():
    # 실제 API 응답의 분류명은 반각 가운뎃점(･)이 섞여 있다
    assert normalize_public_policy(raw(lclsfNm="참여･기반", mclsfNm="청년참여")).category == PolicyCategory.PARTICIPATION
    assert normalize_public_policy(raw(lclsfNm="참여권리", mclsfNm="청년참여")).category == PolicyCategory.PARTICIPATION
    assert normalize_public_policy(raw(lclsfNm="교육･직업훈련", mclsfNm="미래역량강화")).category == PolicyCategory.EDUCATION
    assert normalize_public_policy(raw(lclsfNm="금융･복지･문화", mclsfNm="건강")).category == PolicyCategory.WELFARE
    assert normalize_public_policy(raw(lclsfNm="금융･복지･문화", mclsfNm="취약계층 및 금융지원")).category == PolicyCategory.FINANCE


def test_categories():
    assert normalize_public_policy(raw(lclsfNm="일자리", mclsfNm="창업")).category == PolicyCategory.STARTUP
    assert normalize_public_policy(raw(lclsfNm="복지문화", mclsfNm="취약계층 및 금융지원")).category == PolicyCategory.FINANCE
    assert normalize_public_policy(raw(lclsfNm="교육", mclsfNm="온라인교육")).category == PolicyCategory.EDUCATION
    assert normalize_public_policy(raw(lclsfNm="복지문화", mclsfNm="문화활동")).category == PolicyCategory.WELFARE


@pytest.mark.parametrize("lo,hi,expect", [("19", "34", (19, 34)), ("0", "0", (None, None)), ("", "39", (None, 39)),
                                          ("40", "20", (None, None)), ("abc", "30", (None, 30))])
def test_age_parsing(lo, hi, expect):
    p = normalize_public_policy(raw(sprtTrgtMinAge=lo, sprtTrgtMaxAge=hi))
    assert (p.min_age, p.max_age) == expect


@pytest.mark.parametrize("zip_cd,region,extra,sub", [
    ("11000", "서울", [], None),
    ("11110", "서울", [], "확인"),  # 시도 전체 코드가 없으면 세부 지역 조건
    ("11000,11110", "서울", [], None),
    ("11000,26000", "서울", ["부산"], None),
    ("11000,26110", "서울", ["부산"], "확인"),
    ("", UNKNOWN_REGION, [], None),
    ("abc", UNKNOWN_REGION, [], None),
    ("99000", UNKNOWN_REGION, [], None),
    ("1100", UNKNOWN_REGION, [], None),
    ("51000", "강원", [], None), ("52000", "전북", [], None),
    ("29000", "광주", [], None), ("46000", "전남", [], None),  # 개편 전 광주·전남 정책은 그대로
    ("12000", "전남광주", [], None), ("12110", "전남광주", [], "확인"),  # 지역코드 12 = 전남광주
    ("12000,29000", "전남광주", ["광주"], None), ("29000,46000", "광주", ["전남"], None),
])
def test_region_parsing(zip_cd, region, extra, sub):
    p = normalize_public_policy(raw(zipCd=zip_cd))
    assert (p.region, p.extra_regions) == (region, extra)
    assert (sub is None and p.sub_region is None) or (sub and sub in p.sub_region)


def test_nationwide_list_with_merged_code_is_nationwide():
    # 개편 후 목록(12 = 전남광주)으로 적힌 전국 정책도 전국이어야 한다 (광주·전남 코드 29·46 대신 12)
    codes = ",".join(f"{c}000" for c in ("11", "26", "27", "28", "12", "30", "31", "36", "41", "42", "43", "44", "45", "47", "48", "50"))
    p = normalize_public_policy(raw(zipCd=codes))
    assert p.region == "전국" and p.sub_region is None


def test_all_sido_means_nationwide():
    codes = ",".join(f"{c}000" for c in ("11", "26", "27", "28", "29", "30", "31", "36", "41", "42", "43", "44", "45", "46", "47", "48", "50"))
    p = normalize_public_policy(raw(zipCd=codes))
    assert p.region == "전국" and p.sub_region is None


def test_period_parsing():
    assert normalize_public_policy(raw(aplyPrdSeCd="0057002", aplyYmd="")).apply_always is True
    closed = normalize_public_policy(raw(aplyPrdSeCd="0057003", aplyYmd=""))
    assert closed.apply_closed is True and closed.apply_end is None  # 날짜를 지어내지 않음
    assert normalize_public_policy(raw(aplyYmd="2026.03.01~2026.06.30")).apply_end == date(2026, 6, 30)
    assert normalize_public_policy(raw(aplyYmd="2026-03-01 ~ 2026-06-30")).apply_start == date(2026, 3, 1)
    for text in ("", "상시", "20260301 ~ 20260630, 20260901 ~ 20261031", "20260630 ~ 20260301", "20260230 ~ 20260301"):
        p = normalize_public_policy(raw(aplyYmd=text))
        assert p.apply_start is None and p.apply_end is None and not p.apply_always  # 미확인으로 남김


def test_job_codes():
    assert normalize_public_policy(raw(jobCd="0013003")).eligible_statuses == [UserStatus.JOB_SEEKER]
    assert normalize_public_policy(raw(jobCd="0013001,0013006")).eligible_statuses == [UserStatus.EMPLOYED, UserStatus.FOUNDER_PREP]
    p = normalize_public_policy(raw(jobCd="0013003,0013004"))  # 프리랜서는 UserStatus로 표현 불가
    assert p.eligible_statuses is None and any("프리랜서" in x for x in p.extra_conditions)
    assert normalize_public_policy(raw(jobCd="0013010")).eligible_statuses is None
    assert normalize_public_policy(raw(jobCd="0013003,0013010")).eligible_statuses is None


def test_school_codes():
    p = normalize_public_policy(raw(schoolCd="0049005"))
    assert p.education_levels == [E.COLLEGE, E.UNIVERSITY] and p.enrollment_statuses == [S.ENROLLED]
    p = normalize_public_policy(raw(schoolCd="0049007"))
    assert p.graduated_levels == [E.COLLEGE, E.UNIVERSITY] and p.education_levels is None
    p = normalize_public_policy(raw(schoolCd="0049008"))
    assert p.education_levels == [E.MASTER, E.DOCTOR] and p.enrollment_statuses is None
    p = normalize_public_policy(raw(schoolCd="0049002,0049007"))  # 여러 코드는 짝이 깨지므로 문구로만
    assert p.education_levels is None and p.graduated_levels is None and any("고교 재학" in x for x in p.extra_conditions)
    assert any("고졸 미만" in x for x in normalize_public_policy(raw(schoolCd="0049001")).extra_conditions)


def test_other_conditions_become_extra_conditions():
    p = normalize_public_policy(raw(mrgSttsCd="0055002", sbizCd="0014002,0014005", plcyMajorCd="0011005",
                                    addAplyQlfcCndCn="무주택 세대주", ptcpPrpTrgtCn="기수혜자"))
    text = " ".join(p.extra_conditions)
    for needle in ("미혼", "여성", "장애인", "공학계열", "무주택 세대주", "기수혜자"):
        assert needle in text
    assert normalize_public_policy(raw()).extra_conditions == []


def test_income_condition():
    assert normalize_public_policy(raw(earnCndSeCd="0043001")).income_condition is None
    p = normalize_public_policy(raw(earnCndSeCd="0043002", earnMinAmt="0", earnMaxAmt="3000"))
    assert "연소득" in p.income_condition and "최대 3000" in p.income_condition and "최소" not in p.income_condition
    assert "공고" in normalize_public_policy(raw(earnCndSeCd="0043002")).income_condition
    assert normalize_public_policy(raw(earnCndSeCd="0043003", earnEtcCn="건강보험료 기준")).income_condition == "건강보험료 기준"


def test_apply_url_only_http():
    assert normalize_public_policy(raw(aplyUrlAddr="", refUrlAddr1="https://ref.example.com")).apply_url == "https://ref.example.com"
    assert normalize_public_policy(raw(aplyUrlAddr="javascript:alert(1)", refUrlAddr1="")).apply_url == ""


def test_loan_keyword_tag():
    from app.schemas import SupportTag
    assert normalize_public_policy(raw(plcyKywdNm="대출,보조금")).support_tags == [SupportTag.LOAN_INTEREST]
    assert normalize_public_policy(raw(plcyKywdNm="보조금")).support_tags == []


# ---------------- 조회 / 캐시 / 오류 ----------------
def page(rows, tot):
    return {"resultCode": 200, "result": {"pagging": {"pageNum": 1, "pageSize": 2, "totCount": tot}, "youthPolicyList": rows}}


@pytest.fixture
def api(monkeypatch):
    """httpx.get 모의. api.pages 로 페이지별 응답을 지정."""
    monkeypatch.setattr(config, "PUBLIC_API_PAGE_SIZE", 2)
    calls = []
    state = {"pages": [], "error": None}

    def fake_get(url, params=None, timeout=None):
        calls.append(dict(params))
        if state["error"] is not None:
            raise state["error"]
        idx = params["pageNum"] - 1
        body = state["pages"][idx] if idx < len(state["pages"]) else page([], 0)
        return httpx.Response(200, json=body, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", fake_get)

    class H:
        pass
    h = H()
    h.calls, h.state = calls, state
    return h


def test_fetch_collects_all_pages_and_sends_key_as_param(api):
    r1, r2, r3 = raw(plcyNo="1"), raw(plcyNo="2"), raw(plcyNo="3")
    api.state["pages"] = [page([r1, r2], 3), page([r3], 3)]
    got = fetch_public_policies("KEY-1")
    assert [p.id for p in got] == ["1", "2", "3"] and len(api.calls) == 2
    assert api.calls[0]["apiKeyNm"] == "KEY-1" and api.calls[0]["rtnType"] == "json" and api.calls[1]["pageNum"] == 2


def test_fetch_skips_unmappable_rows(api):
    api.state["pages"] = [page([raw(plcyNo="1"), raw(plcyNo="2", lclsfNm="알수없음", mclsfNm="청년참여")], 2)]
    assert [p.id for p in fetch_public_policies("KEY-1")] == ["1"]


def test_fetch_is_cached_and_cache_expires(api, monkeypatch):
    api.state["pages"] = [page([raw(plcyNo="1")], 1)]
    fetch_public_policies("KEY-1")
    fetch_public_policies("KEY-1")
    assert len(api.calls) == 1
    monkeypatch.setattr(config, "PUBLIC_API_CACHE_TTL", 0)
    fetch_public_policies("KEY-1")
    assert len(api.calls) == 2
    fetch_public_policies("OTHER-KEY")
    assert len(api.calls) == 3  # 키가 바뀌면 캐시를 재사용하지 않음


def test_stale_cache_used_when_refresh_fails(api, monkeypatch):
    api.state["pages"] = [page([raw(plcyNo="1")], 1)]
    fetch_public_policies("KEY-1")
    monkeypatch.setattr(config, "PUBLIC_API_CACHE_TTL", 0)
    api.state["error"] = httpx.ConnectError("down")
    assert [p.id for p in fetch_public_policies("KEY-1")] == ["1"]


def test_empty_result_is_not_cached(api):
    api.state["pages"] = [page([], 0)]
    assert fetch_public_policies("KEY-1") == []
    api.state["pages"] = [page([raw(plcyNo="1")], 1)]
    assert [p.id for p in fetch_public_policies("KEY-1")] == ["1"]


@pytest.mark.parametrize("err", [httpx.ReadTimeout("slow"), httpx.ConnectError("down")])
def test_errors_become_public_api_error_without_leaking_key(api, err):
    api.state["error"] = err
    with pytest.raises(PublicApiError) as e:
        fetch_public_policies("SECRET-PUBKEY")
    assert "SECRET-PUBKEY" not in str(e.value) and e.value.__cause__ is None


def test_http_status_error_does_not_leak_key(monkeypatch):
    def fake_get(url, params=None, timeout=None):
        return httpx.Response(500, request=httpx.Request("GET", f"{url}?apiKeyNm={params['apiKeyNm']}"))

    monkeypatch.setattr(httpx, "get", fake_get)
    with pytest.raises(PublicApiError) as e:
        fetch_public_policies("SECRET-PUBKEY")
    assert "500" in str(e.value) and "SECRET-PUBKEY" not in str(e.value)


@pytest.mark.parametrize("body", [[], {}, {"result": {}}, {"result": {"youthPolicyList": "x"}}])
def test_unexpected_shape_raises(monkeypatch, body):
    monkeypatch.setattr(httpx, "get", lambda url, params=None, timeout=None: httpx.Response(200, json=body, request=httpx.Request("GET", url)))
    with pytest.raises(PublicApiError):
        fetch_public_policies("KEY-1")


def test_non_json_raises(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda url, params=None, timeout=None: httpx.Response(200, text="<xml/>", request=httpx.Request("GET", url)))
    with pytest.raises(PublicApiError):
        fetch_public_policies("KEY-1")


# ---------------- 공고 확인 보완 ----------------
def test_overrides_apply_verified_conditions():
    base = normalize_public_policy(raw(plcyNo="1"))
    ov = {"1": {"conditions_verified": True, "notice_url": "https://notice.example.com/1",
                "housing_required": ["월세"], "homeless_required": True, "exclusive_with": [],
                "benefit_type": "monthly", "benefit_value": 200000, "benefit_months": 12}}
    p = apply_overrides([base], ov)[0]
    assert p.conditions_verified and p.notice_url and p.housing_required and p.benefit_value == 200000 and p.exclusive_with == []
    assert p.name == base.name and p.source == PolicySource.PUBLIC_API  # 나머지는 API 값 유지


def test_override_cannot_verify_without_notice_url():
    base = normalize_public_policy(raw(plcyNo="1"))
    p = apply_overrides([base], {"1": {"conditions_verified": True, "benefit_value": 1}})[0]
    assert p.conditions_verified is False and p.benefit_value is None  # 근거 공고 없이는 전체를 무시


def test_override_with_invalid_or_unknown_fields_is_ignored():
    base = normalize_public_policy(raw(plcyNo="1"))
    assert apply_overrides([base], {"1": {"min_age": "abc"}})[0] == base
    p = apply_overrides([base], {"1": {"id": "hack", "source": "test", "benefit_value": 5}})[0]
    assert p.id == "1" and p.source == PolicySource.PUBLIC_API and p.benefit_value == 5  # 허용 목록 밖 필드는 무시


def test_load_overrides(tmp_path):
    assert load_overrides(str(tmp_path / "missing.json")) == {}
    f = tmp_path / "o.json"
    f.write_text(json.dumps({"_comment": "x", "1": {"benefit_value": 1}, "2": "bad"}, ensure_ascii=False), encoding="utf-8")
    assert load_overrides(str(f)) == {"1": {"benefit_value": 1}}
    f.write_text("{bad", encoding="utf-8")
    assert load_overrides(str(f)) == {}


def test_shipped_overrides_file_is_valid():
    """저장소에 포함된 보완 파일은 유효해야 한다 (공고 확인 전에는 비어 있음)."""
    data = load_overrides()
    for pid, ov in data.items():
        if ov.get("conditions_verified"):
            assert ov.get("notice_url"), pid


# ---------------- 엔드포인트 통합 ----------------
def test_recommend_with_public_data_needs_check_and_is_not_labelled_test(client, monkeypatch):
    monkeypatch.setattr(config, "POLICY_DATA_SOURCE", "public_api")
    monkeypatch.setattr(config, "YOUTH_POLICY_API_KEY", "KEY-1")
    monkeypatch.setattr("app.routers.policies.fetch_public_policies", lambda key: [normalize_public_policy(raw())])
    j = client.post("/api/recommend", json={"age": 25, "region": "서울", "explain": False}).json()
    assert j["data_sources"] == {"public_api": 1} and j["contains_test_data"] is False and j["data_notice"] is None
    it = j["items"][0]
    assert it["policy"]["source"] == "public_api" and it["match_status"] == "needs_check"  # 공고 확인 전이라 확정하지 않음
    assert it["benefit_calc"]["amount"] is None and j["benefit_summary"]["potential"]["policy_ids"] == []
    assert any(c["item"] == "verification" for c in it["checks"])


def test_recommend_excludes_public_policy_closed_by_source(client, monkeypatch):
    monkeypatch.setattr(config, "POLICY_DATA_SOURCE", "public_api")
    monkeypatch.setattr(config, "YOUTH_POLICY_API_KEY", "KEY-1")
    closed = normalize_public_policy(raw(plcyNo="c", aplyPrdSeCd="0057003", aplyYmd=""))
    monkeypatch.setattr("app.routers.policies.fetch_public_policies", lambda key: [closed])
    j = client.post("/api/recommend", json={"age": 25, "region": "서울", "explain": False}).json()
    assert j["total"] == 0 and j["excluded_count"]["expired"] == 1
