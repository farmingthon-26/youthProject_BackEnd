"""POST /api/recommend: 입력 검증, 자격 판정(통과/미확인/불일치), 제외 규칙, 지원금 합계, 페이지네이션, 데이터 출처."""
from datetime import date

import pytest

from app import config
from app.form_options import ENROLLMENT_BY_LEVEL
from app.schemas import (
    EducationLevel as E, EnrollmentStatus as S, HousingType, PolicyCategory, PolicySource, UserStatus,
)
from tests.helpers import by_id, mk, order


# ---------------- 입력 검증 ----------------
def test_status_is_optional_but_age_and_region_required(client, reco):
    assert reco().status_code == 200
    assert client.post("/api/recommend", json={"region": "서울"}).status_code == 422
    assert client.post("/api/recommend", json={"age": 25}).status_code == 422
    assert client.post("/api/recommend", json={}).status_code == 422


@pytest.mark.parametrize("over", [{"age": 101}, {"age": -1}, {"age": True}, {"region": "화성"}, {"interests": ["게임"]},
                                  {"interests": None}, {"status": "외계인"}, {"limit": 11}, {"limit": 0}, {"offset": -1}])
def test_invalid_basic_input_422(reco, over):
    assert reco(**over).status_code == 422


def test_region_alias_and_multiple_interests_ok(reco):
    r = reco(region="서울특별시", interests=["주거", "교육", "주거"])
    assert r.status_code == 200


@pytest.mark.parametrize("level", list(E))
@pytest.mark.parametrize("status", list(S))
def test_enrollment_must_match_education_level(reco, level, status):
    ok = status in ENROLLMENT_BY_LEVEL[level]
    assert reco(education_level=level.value, enrollment_status=status.value).status_code == (200 if ok else 422)


def test_enrollment_without_level_422(reco):
    r = reco(enrollment_status="재학")
    assert r.status_code == 422 and "education_level" in str(r.json()["detail"])


@pytest.mark.parametrize("answers", [
    {"nope": ["a"]},  # 모르는 질문
    {"housing_type": ["castle"]},  # 모르는 선택지
    {"housing_type": ["monthly_rent", "jeonse"]},  # 단일 선택에 2개
    {"housing_type": ["own"], "housing_extra": ["homeless"]},  # 자가 + 무주택은 양립 불가
    {"work_state": ["unemployed"], "job_goal": ["job_change"]},  # 미취업 + 이직 준비
])
def test_invalid_answers_422(reco, answers):
    assert reco(answers=answers).status_code == 422


def test_multi_select_allows_several(reco):
    assert reco(answers={"wants": ["scholarship", "transport"], "housing_extra": ["homeless", "independence"]}).status_code == 200


def test_other_text_rules(reco):
    assert reco(others={"housing_type": "고시원"}).status_code == 422  # 기타를 선택하지 않았는데 텍스트
    assert reco(answers={"housing_type": ["other"]}, others={"housing_type": "x" * 51}).status_code == 422
    assert reco(answers={"housing_type": ["other"]}, others={"housing_type": "고시원"}).status_code == 200
    assert reco(answers={"housing_type": ["other"]}, others={"nope": "x"}).status_code == 422
    assert reco(education_level="4년제 대학교", others={"education_level": "x"}).status_code == 422
    assert reco(education_level="기타", others={"education_level": "검정고시"}).status_code == 200


# ---------------- 자격 판정: 미확인 / 일치 / 불일치 ----------------
def test_unanswered_condition_is_needs_check_not_excluded(reco):
    p = mk("h", housing_required=[HousingType.MONTHLY_RENT])
    it = by_id(reco([p]))["h"]
    assert it["match_status"] == "needs_check"
    assert any(c["item"] == "housing" and c["result"] == "unknown" for c in it["checks"])


def test_housing_match_and_mismatch(reco):
    p = mk("h", housing_required=[HousingType.MONTHLY_RENT])
    assert by_id(reco([p], answers={"housing_type": ["monthly_rent"]}))["h"]["match_status"] == "eligible"
    r = reco([p], answers={"housing_type": ["jeonse"]})
    assert r.json()["total"] == 0 and r.json()["excluded_count"]["ineligible"] == 1


def test_housing_type_and_family_cohabitation_are_independent_conditions(reco):
    """주거 형태 조건은 가족 동거 답변에 영향받지 않고, 가족 동거 조건은 주거 형태 답변에 영향받지 않는다."""
    rent_only = mk("rent", housing_required=[HousingType.MONTHLY_RENT])
    alone_only = mk("alone", cohabiting_with_family=False)
    ps = [rent_only, alone_only]
    # 월세 + 가족과 함께: 월세 정책은 통과, 독립 거주 정책은 불일치로 제외
    r = reco(ps, answers={"housing_type": ["monthly_rent"], "family_cohabitation": ["with_family"]})
    assert order(r) == ["rent"] and by_id(r)["rent"]["match_status"] == "eligible"
    # 월세만 답함: 가족 동거는 미확인 → 독립 거주 정책은 needs_check
    r = reco(ps, answers={"housing_type": ["monthly_rent"]})
    assert by_id(r)["rent"]["match_status"] == "eligible" and by_id(r)["alone"]["match_status"] == "needs_check"
    # 가족과 따로만 답함: 주거 형태 정책은 needs_check, 독립 거주 정책은 eligible
    r = reco(ps, answers={"family_cohabitation": ["independent"]})
    assert by_id(r)["rent"]["match_status"] == "needs_check" and by_id(r)["alone"]["match_status"] == "eligible"


def test_homeless_conditions(reco):
    p = mk("hl", homeless_required=True)
    assert by_id(reco([p], answers={"housing_extra": ["homeless"]}))["hl"]["match_status"] == "eligible"
    assert by_id(reco([p]))["hl"]["match_status"] == "needs_check"  # 선택하지 않음 = 미확인 (유주택으로 보지 않음)
    assert reco([p], answers={"housing_type": ["own"]}).json()["total"] == 0  # 자가 거주면 무주택 조건과 불일치


def test_education_level_and_enrollment_status(reco):
    p = mk("campus", education_levels=[E.COLLEGE, E.UNIVERSITY], enrollment_statuses=[S.ENROLLED])
    assert by_id(reco([p], education_level="4년제 대학교", enrollment_status="재학"))["campus"]["match_status"] == "eligible"
    assert by_id(reco([p]))["campus"]["match_status"] == "needs_check"  # 학력 미입력
    assert by_id(reco([p], education_level="4년제 대학교"))["campus"]["match_status"] == "needs_check"  # 학적 미입력
    assert reco([p], education_level="4년제 대학교", enrollment_status="휴학").json()["total"] == 0  # 공고에 휴학이 없으면 제외
    assert reco([p], education_level="고등학교", enrollment_status="재학").json()["total"] == 0


def test_enrollment_statuses_are_judged_by_notice_not_guessed(reco):
    """공고에 '휴학'이 명시된 정책만 휴학생에게 통과. 졸업예정/수료를 재학으로 간주하지 않는다."""
    p_leave = mk("leave", education_levels=[E.UNIVERSITY], enrollment_statuses=[S.ENROLLED, S.ON_LEAVE])
    p_enrolled = mk("enrolled", education_levels=[E.UNIVERSITY], enrollment_statuses=[S.ENROLLED])
    r = reco([p_leave, p_enrolled], education_level="4년제 대학교", enrollment_status="휴학")
    assert order(r) == ["leave"]
    for status in ("졸업예정", "수료"):
        assert reco([p_enrolled], education_level="4년제 대학교", enrollment_status=status).json()["total"] == 0


def test_graduation_condition_is_not_confused_with_current_school(reco):
    """최종 졸업 학력 조건은 '졸업'으로 입력한 경우만 확정. 재학 중인 학교 단계로 판정하지 않는다."""
    p = mk("grad", graduated_levels=[E.UNIVERSITY])
    assert by_id(reco([p], education_level="4년제 대학교", enrollment_status="졸업"))["grad"]["match_status"] == "eligible"
    r = reco([p], education_level="4년제 대학교", enrollment_status="재학")
    it = by_id(r)["grad"]  # 재학 중 → 졸업 학력은 확인 불가이므로 제외하지 않고 확인 필요
    assert it["match_status"] == "needs_check" and any("졸업" in x for x in it["needs_check_reasons"])
    it = by_id(reco([p], education_level="대학원 석사", enrollment_status="재학"))["grad"]  # 석사 재학 ≠ 학부 졸업 여부 불명
    assert it["match_status"] == "needs_check"
    assert reco([p], education_level="대학원 석사", enrollment_status="졸업").json()["total"] == 0  # 최종 학력이 석사 → 불일치
    assert by_id(reco([p]))["grad"]["match_status"] == "needs_check"


def test_education_other_is_unresolved_not_excluded(reco):
    p = mk("campus", education_levels=[E.UNIVERSITY])
    r = reco([p], education_level="기타", others={"education_level": "방송통신대"})
    assert by_id(r)["campus"]["match_status"] == "needs_check"
    assert r.json()["unresolved_inputs"][0]["question_id"] == "education_level"


def test_student_status_derived_from_enrollment(reco):
    stu = mk("stu", eligible_statuses=[UserStatus.STUDENT])
    assert by_id(reco([stu], education_level="4년제 대학교", enrollment_status="재학"))["stu"]["match_status"] == "eligible"
    assert reco([stu], education_level="4년제 대학교", enrollment_status="졸업").json()["total"] == 0
    assert reco([stu], education_level="4년제 대학교", enrollment_status="중퇴").json()["total"] == 0
    assert by_id(reco([stu], education_level="4년제 대학교", enrollment_status="휴학"))["stu"]["match_status"] == "needs_check"
    assert by_id(reco([stu]))["stu"]["match_status"] == "needs_check"


def test_work_state_derives_status(reco):
    seeker = mk("seek", eligible_statuses=[UserStatus.JOB_SEEKER])
    assert by_id(reco([seeker], answers={"work_state": ["unemployed"]}))["seek"]["match_status"] == "eligible"
    assert by_id(reco([seeker], answers={"job_goal": ["job_seeking"]}))["seek"]["match_status"] == "eligible"
    assert by_id(reco([seeker], answers={"work_state": ["employed"]}))["seek"]["match_status"] == "needs_check"  # 재직 ≠ 구직 단정 안 함


def test_legacy_status_is_strict_when_sent(reco):
    p = mk("seek", eligible_statuses=[UserStatus.JOB_SEEKER])
    assert reco([p], status="재직").json()["total"] == 0
    assert by_id(reco([p], status="취업준비"))["seek"]["match_status"] == "eligible"


def test_income_condition_always_needs_check_whatever_the_answer(reco):
    p = mk("inc", income_condition="중위소득 100% 이하")
    for ans in ({}, {"income_status": ["has_income"]}, {"income_status": ["no_income"]}, {"income_status": ["unknown"]}):
        it = by_id(reco([p], answers=ans))["inc"]
        assert it["match_status"] == "needs_check"
        assert any(c["item"] == "income" and c["result"] == "unknown" for c in it["checks"])
        assert any("공고" in r for r in it["needs_check_reasons"])


def test_unknown_income_answer_same_as_unanswered(reco):
    p = mk("a", income_condition="x")
    a = reco([p], answers={"income_status": ["unknown"]}).json()
    b = reco([p]).json()
    assert a["items"][0]["score"] == b["items"][0]["score"]


def test_extra_conditions_and_unverified_policies_need_check(reco):
    assert by_id(reco([mk("e", extra_conditions=["특화 요건: 여성"])]))["e"]["match_status"] == "needs_check"
    it = by_id(reco([mk("u", conditions_verified=False)]))["u"]
    assert it["match_status"] == "needs_check" and any(c["item"] == "verification" for c in it["checks"])


def test_unverified_structured_mismatch_is_not_excluded(reco):
    """공고로 검증되지 않은 정책의 코드 기반 조건은 불일치여도 제외하지 않고 확인 필요로 둔다."""
    p = mk("u", conditions_verified=False, housing_required=[HousingType.MONTHLY_RENT])
    assert by_id(reco([p], answers={"housing_type": ["jeonse"]}))["u"]["match_status"] == "needs_check"


def test_age_and_region_exclude_even_when_unverified(reco):
    old = mk("old", conditions_verified=False, min_age=19, max_age=24)
    busan = mk("busan", conditions_verified=False, region="부산")
    r = reco([old, busan])
    assert r.json()["total"] == 0 and r.json()["excluded_count"]["ineligible"] == 2


def test_unverified_policy_without_age_limit_is_unknown_age(reco):
    it = by_id(reco([mk("u", conditions_verified=False)]))["u"]
    assert any(c["item"] == "age" and c["result"] == "unknown" for c in it["checks"])


def test_region_rules(reco):
    ps = [mk("nat"), mk("seoul", region="서울"), mk("busan", region="부산"), mk("multi", region="부산", extra_regions=["서울"]),
          mk("unk", region="미확인"), mk("sub", region="서울", sub_region="강남구")]
    r = reco(ps)
    got = by_id(r)
    assert set(got) == {"nat", "seoul", "multi", "unk", "sub"}
    assert got["nat"]["match_status"] == got["seoul"]["match_status"] == got["multi"]["match_status"] == "eligible"
    assert got["unk"]["match_status"] == got["sub"]["match_status"] == "needs_check"
    assert any("세부 지역" in x for x in got["sub"]["needs_check_reasons"])


def test_gwangju_jeonnam_reorg_is_needs_check(reco):
    # 광주·전남 개편: 전남광주 거주자는 개편 전 광주/전남 정책을 '확인 필요'로, 반대도 마찬가지. 무관한 지역은 여전히 제외.
    ps = [mk("merged", region="전남광주"), mk("gj", region="광주"), mk("jn", region="전남"), mk("nat")]
    got = by_id(reco(ps, region="전남광주"))
    assert set(got) == {"merged", "gj", "jn", "nat"}
    assert got["merged"]["match_status"] == "eligible"
    assert got["gj"]["match_status"] == got["jn"]["match_status"] == "needs_check"
    assert any("개편" in x for x in got["gj"]["needs_check_reasons"])

    got = by_id(reco(ps, region="광주"))
    assert set(got) == {"gj", "merged", "nat"}
    assert got["gj"]["match_status"] == "eligible" and got["merged"]["match_status"] == "needs_check"

    got = by_id(reco(ps, region="전남"))
    assert set(got) == {"jn", "merged", "nat"}

    assert set(by_id(reco(ps, region="서울"))) == {"nat"}


# ---------------- 신청 기간 ----------------
def test_expired_and_closed_policies_are_excluded(reco):
    expired = mk("exp", apply_always=False, apply_start=date(2026, 1, 1), apply_end=date(2026, 6, 14))
    closed = mk("closed", apply_closed=True, apply_always=False)
    open_ = mk("open", apply_always=False, apply_start=date(2026, 6, 1), apply_end=date(2026, 6, 30))
    j = reco([expired, closed, open_]).json()
    assert [i["policy"]["id"] for i in j["items"]] == ["open"]
    assert j["excluded_count"] == {"ineligible": 0, "expired": 2}
    assert j["items"][0]["application_state"] == "open" and j["items"][0]["days_left"] == 15


def test_application_states(reco):
    ps = [mk("always"), mk("unknown", apply_always=False), mk("up", apply_always=False, apply_start=date(2026, 7, 1)),
          mk("today", apply_always=False, apply_end=date(2026, 6, 15))]
    got = by_id(reco(ps))
    assert got["always"]["application_state"] == "always" and got["always"]["match_status"] == "eligible"
    assert got["unknown"]["application_state"] == "unknown" and got["unknown"]["match_status"] == "needs_check"
    assert got["up"]["application_state"] == "upcoming" and got["up"]["match_status"] == "needs_check"
    assert got["today"]["application_state"] == "open" and got["today"]["days_left"] == 0  # 마감 당일은 신청 가능


def test_upcoming_policies_go_last_and_are_not_summed(reco):
    up = mk("up", apply_always=False, apply_start=date(2026, 7, 1), benefit_type="monthly", benefit_value=900000,
            benefit_months=12, exclusive_with=[])
    ok = mk("ok", benefit_type="one_time", benefit_value=100000, exclusive_with=[])
    j = reco([up, ok]).json()
    assert [i["policy"]["id"] for i in j["items"]] == ["ok", "up"] and j["upcoming_count"] == 1
    s = j["benefit_summary"]
    assert s["confirmed"]["policy_ids"] == ["ok"] and s["potential"]["policy_ids"] == ["ok"]
    assert s["scope"]["policy_count"] == 1 and "upcoming" in s["scope"]["excludes"]
    assert j["items"][1]["benefit_calc"]["counted_in"] == "none" and j["items"][1]["benefit_calc"]["amount"] == 900000


# ---------------- 기타 직접 입력 ----------------
def test_other_text_that_cannot_be_resolved_is_unknown_with_notice(reco):
    p = mk("h", housing_required=[HousingType.MONTHLY_RENT])
    r = reco([p], answers={"housing_type": ["other"]}, others={"housing_type": "고시원"})
    j = r.json()
    it = j["items"][0]
    assert it["match_status"] == "needs_check"  # 월세 조건을 확정할 수 없음 → 제외하지도, 통과로 보지도 않음
    assert j["unresolved_inputs"] == [{"question_id": "housing_type", "text": "고시원",
                                       "message": "'기타'로 입력한 내용은 자동 반영하기 어려워 미확인으로 처리했어요."}]
    assert any("자동 반영하기 어려워" in x for x in it["needs_check_reasons"])


def test_other_text_exactly_matching_an_option_is_applied(reco):
    p = mk("h", housing_required=[HousingType.MONTHLY_RENT])
    j = reco([p], answers={"housing_type": ["other"]}, others={"housing_type": "월세방"}).json()
    assert j["items"][0]["match_status"] == "eligible" and j["unresolved_inputs"] == []
    p2 = mk("h2", housing_required=[HousingType.JEONSE])
    assert reco([p2], answers={"housing_type": ["other"]}, others={"housing_type": "월세방"}).json()["total"] == 0


def test_other_selected_without_text_is_unresolved(reco):
    j = reco([mk("a", housing_required=[HousingType.OWN])], answers={"housing_type": ["other"]}).json()
    assert j["items"][0]["match_status"] == "needs_check" and len(j["unresolved_inputs"]) == 1


def test_other_text_never_makes_a_policy_eligible_or_excluded(reco):
    p = mk("s", eligible_statuses=[UserStatus.EMPLOYED])
    j = reco([p], answers={"work_state": ["other"]}, others={"work_state": "회사 다녀요 아마도"}).json()
    assert j["items"][0]["match_status"] == "needs_check"
    j = reco([p], answers={"work_state": ["other"]}, others={"work_state": "직장인"}).json()  # 별칭과 정확히 같을 때만 인정
    assert j["items"][0]["match_status"] == "eligible"


# ---------------- 희망 지원 vs 신청 자격 ----------------
def test_wants_change_order_but_never_eligibility(reco):
    from app.schemas import SupportTag as T
    ps = [mk("a", support_tags=[T.TRANSPORT], income_condition="소득 조건"), mk("b", support_tags=[T.SCHOLARSHIP]),
          mk("c", housing_required=[HousingType.MONTHLY_RENT], support_tags=[T.SCHOLARSHIP])]
    base = reco(ps, answers={"housing_type": ["jeonse"]})
    wanted = reco(ps, answers={"housing_type": ["jeonse"], "wants": ["scholarship", "counseling"]})
    assert {k: v["match_status"] for k, v in by_id(base).items()} == {k: v["match_status"] for k, v in by_id(wanted).items()}
    assert set(order(base)) == set(order(wanted)) == {"a", "b"}  # c는 자격 불일치로 제외 (희망과 무관)
    assert order(wanted)[0] == "b" and by_id(wanted)["b"]["matched_wants"] == ["장학금"]


def test_wants_alone_cannot_rescue_ineligible_policy(reco):
    from app.schemas import SupportTag as T
    p = mk("x", min_age=40, support_tags=[T.SCHOLARSHIP])
    assert reco([p], answers={"wants": ["scholarship"]}).json()["total"] == 0


def test_other_want_keyword_only_affects_order(reco):
    ps = [mk("a", name="청년 교통 지원"), mk("b", name="청년 도서 구입 지원")]
    j = reco(ps, answers={"wants": ["other"]}, others={"wants": "도서"}).json()
    assert [i["policy"]["id"] for i in j["items"]][0] == "b" and j["items"][0]["matched_wants"] == ["도서"]
    assert {i["match_status"] for i in j["items"]} == {"eligible"}
    assert j["unresolved_inputs"][0]["question_id"] == "wants"


# ---------------- 순위 / 페이지네이션 ----------------
def test_interest_orders_but_does_not_filter(reco):
    ps = [mk("job", category=PolicyCategory.JOB), mk("home", category=PolicyCategory.HOUSING)]
    r = reco(ps, interests=["주거"])
    assert order(r) == ["home", "job"] and by_id(r)["home"]["interest_match"] and not by_id(r)["job"]["interest_match"]


def test_ranks_are_global_and_pagination_is_consistent(reco):
    ps = [mk(f"p{i:02d}", name=f"정책 {i:02d}") for i in range(25)]
    p1 = reco(ps, limit=10, offset=0).json()
    p2 = reco(ps, limit=10, offset=10).json()
    p3 = reco(ps, limit=10, offset=20).json()
    assert [i["rank"] for i in p1["items"]] == list(range(1, 11)) and [i["rank"] for i in p2["items"]][0] == 11
    assert p1["total"] == p2["total"] == p3["total"] == 25
    assert (p1["has_more"], p2["has_more"], p3["has_more"]) == (True, True, False)
    assert len(p3["items"]) == 5
    ids = [i["policy"]["id"] for p in (p1, p2, p3) for i in p["items"]]
    assert len(set(ids)) == 25  # 페이지 사이에 중복·누락 없음
    again = reco(ps, limit=10, offset=10).json()
    assert [i["policy"]["id"] for i in again["items"]] == [i["policy"]["id"] for i in p2["items"]]  # 결정적


def test_offset_beyond_total_is_empty_page_not_error(reco):
    j = reco([mk("a")], offset=5).json()
    assert j["items"] == [] and j["has_more"] is False and j["total"] == 1 and j["message"] is None


def test_no_recommendations(reco):
    j = reco([mk("old", min_age=60)]).json()
    assert j["total"] == 0 and j["items"] == [] and j["message"] and j["explain_status"] == "disabled"
    assert j["benefit_summary"]["scope"]["policy_count"] == 0


# ---------------- 지원금 합계 / 중복 수혜 ----------------
def _paid(pid, amount=100000, **kw):
    return mk(pid, benefit_type="monthly", benefit_value=amount, benefit_months=1, exclusive_with=[], **kw)


def test_benefit_summary_covers_all_pages_and_is_identical_on_each_page(reco):
    ps = [_paid(f"p{i:02d}") for i in range(12)]
    p1 = reco(ps, limit=5, offset=0).json()
    p2 = reco(ps, limit=5, offset=5).json()
    p3 = reco(ps, limit=5, offset=10).json()
    for p in (p1, p2, p3):
        assert p["benefit_summary"]["confirmed"]["monthly_sum"] == 1_200_000  # 한 페이지(5건)가 아니라 전체 12건 기준
        assert p["benefit_summary"]["confirmed"]["period_total"] == 1_200_000
        assert p["benefit_summary"]["scope"]["type"] == "all_recommended" and p["benefit_summary"]["scope"]["policy_count"] == 12
        assert "더하지 마세요" in p["benefit_summary"]["scope"]["note"]
    assert p1["benefit_summary"] == p2["benefit_summary"] == p3["benefit_summary"]


def test_unknown_exclusivity_is_excluded_from_sum_but_individual_benefit_is_shown(reco):
    unknown = mk("unk", benefit_type="one_time", benefit_value=777000, exclusive_with=None)
    ok = mk("ok", benefit_type="one_time", benefit_value=100000, exclusive_with=[])
    j = reco([unknown, ok]).json()
    s = j["benefit_summary"]
    assert s["confirmed"]["policy_ids"] == ["ok"] and s["confirmed"]["one_time_sum"] == 100000
    assert [e["policy_id"] for e in s["excluded"]] == ["unk"] and "중복 수혜" in s["excluded"][0]["reason"]
    unk = by_id(reco([unknown, ok]))["unk"]["benefit_calc"]
    assert unk["amount"] == 777000 and unk["total_amount"] == 777000 and unk["counted_in"] == "none"


def test_exclusive_policies_are_not_summed_and_can_be_compared(reco):
    a = mk("a", benefit_type="monthly", benefit_value=200000, benefit_months=12, exclusive_with=["b"], name="월세 A")
    b = mk("b", benefit_type="one_time", benefit_value=1500000, exclusive_with=["a"], name="전세 B")
    c = mk("c", benefit_type="one_time", benefit_value=50000, exclusive_with=[])
    j = reco([a, b, c]).json()
    s = j["benefit_summary"]
    assert s["confirmed"]["policy_ids"] == ["c"] and s["confirmed"]["one_time_sum"] == 50000 and s["confirmed"]["monthly_sum"] == 0
    assert len(s["conflicts"]) == 1 and s["conflicts"][0]["policy_ids"] == ["a", "b"]
    opts = {o["policy_id"]: o for o in s["conflicts"][0]["options"]}
    assert opts["a"]["name"] == "월세 A" and opts["a"]["benefit_calc"]["total_amount"] == 2_400_000
    assert opts["b"]["benefit_calc"]["amount"] == 1_500_000
    got = by_id(reco([a, b, c]))
    assert [x["policy_id"] for x in got["a"]["exclusive_alternatives"]] == ["b"]
    assert [x["policy_id"] for x in got["b"]["exclusive_alternatives"]] == ["a"]  # 한쪽만 선언해도 양방향
    assert got["c"]["exclusive_alternatives"] == []


def test_exclusive_declared_on_one_side_only_still_links_both(reco):
    a = mk("a", exclusive_with=["b"], benefit_type="one_time", benefit_value=10)
    b = mk("b", exclusive_with=[], benefit_type="one_time", benefit_value=20)
    got = by_id(reco([a, b]))
    assert [x["policy_id"] for x in got["b"]["exclusive_alternatives"]] == ["a"]


def test_months_and_amounts_are_never_estimated(reco):
    no_months = mk("nm", benefit_type="monthly", benefit_value=100000, benefit_months=None, exclusive_with=[])
    no_amount = mk("na", benefit_amount="공고 참고", exclusive_with=[])
    j = reco([no_months, no_amount]).json()
    got = {i["policy"]["id"]: i["benefit_calc"] for i in j["items"]}
    assert got["nm"]["amount"] == 100000 and got["nm"]["months"] is None and got["nm"]["total_amount"] is None
    assert got["na"]["amount"] is None and got["na"]["total_amount"] is None and got["na"]["counted_in"] == "none"
    s = j["benefit_summary"]
    assert s["confirmed"]["monthly_sum"] == 100000 and s["confirmed"]["period_total"] is None  # 산정 불가
    assert [e["policy_id"] for e in s["excluded"]] == ["na"]


def test_needs_check_goes_to_potential_not_confirmed(reco):
    ok = mk("ok", benefit_type="one_time", benefit_value=100, exclusive_with=[])
    chk = mk("chk", benefit_type="one_time", benefit_value=200, exclusive_with=[], income_condition="소득")
    s = reco([ok, chk]).json()["benefit_summary"]
    assert s["confirmed"]["policy_ids"] == ["ok"] and set(s["potential"]["policy_ids"]) == {"ok", "chk"}


# ---------------- 데이터 출처 (테스트 vs 실제) ----------------
def test_default_test_data_is_labelled(client):
    j = client.post("/api/recommend", json={"age": 25, "region": "서울", "explain": False}).json()
    assert j["contains_test_data"] is True and "테스트 데이터" in j["data_notice"]
    assert set(j["data_sources"]) == {"test"} and all(i["policy"]["source"] == "test" for i in j["items"])
    assert all(i["policy"]["id"].startswith("test-") for i in j["items"])
    assert j["excluded_count"]["expired"] >= 1  # 6/15 기준 마감 정책(test-002 등) 제외


def test_public_data_is_not_labelled_as_test(reco):
    p = mk("pub-1", source=PolicySource.PUBLIC_API)
    j = reco([p]).json()
    assert j["contains_test_data"] is False and j["data_notice"] is None and j["data_sources"] == {"public_api": 1}


def test_public_mode_fallback_to_test_data_is_disclosed(client, monkeypatch):
    monkeypatch.setattr(config, "POLICY_DATA_SOURCE", "public_api")
    monkeypatch.setattr(config, "YOUTH_POLICY_API_KEY", "SECRET-PUBKEY")

    def fail(key):
        raise RuntimeError("down")

    monkeypatch.setattr("app.routers.policies.fetch_public_policies", fail)
    r = client.post("/api/recommend", json={"age": 25, "region": "서울", "explain": False})
    j = r.json()
    assert r.status_code == 200 and "대체" in j["data_notice"] and j["contains_test_data"] is True
    assert "SECRET-PUBKEY" not in r.text


# ---------------- 기존 API 유지 ----------------
def test_legacy_match_still_requires_status(client):
    assert client.post("/api/match", json={"age": 25, "region": "서울"}).status_code == 422
    assert client.post("/api/match", json={"age": 25, "region": "서울", "status": "재직", "explain": False}).status_code == 200
