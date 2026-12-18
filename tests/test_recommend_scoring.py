"""scoring.py 단위 테스트: 상태 유도, 점수의 단조성, 결정성, 가중치 민감도."""
import random
from datetime import date

import pytest

from app import scoring
from app.recommend_schemas import RecommendRequest
from app.schemas import (
    EducationLevel as E, EnrollmentStatus as S, HousingType, PolicyCategory as C, SupportTag as T, UserStatus,
)
from app.scoring import Tri, build_profile, derive_status_tri, rank_policies
from tests.helpers import TODAY, mk


def profile(**over):
    body = {"age": 25, "region": "서울", "explain": False}
    body.update(over)
    return build_profile(RecommendRequest(**body))


def score_of(policies, pr, pid):
    return next(x.score for x in rank_policies(policies, pr, TODAY).ranked if x.ev.policy.id == pid)


def raw_of(policies, pr, pid):
    return next(x.raw for x in rank_policies(policies, pr, TODAY).ranked if x.ev.policy.id == pid)


# ---------- 상태 유도 ----------
@pytest.mark.parametrize("over,expected", [
    ({}, {}),
    ({"education_level": "4년제 대학교", "enrollment_status": "재학"}, {UserStatus.STUDENT: Tri.PASS}),
    ({"education_level": "4년제 대학교", "enrollment_status": "졸업"}, {UserStatus.STUDENT: Tri.FAIL}),
    ({"education_level": "4년제 대학교", "enrollment_status": "중퇴"}, {UserStatus.STUDENT: Tri.FAIL}),
    ({"education_level": "4년제 대학교", "enrollment_status": "휴학"}, {}),  # 모호 → 미확인
    ({"education_level": "4년제 대학교", "enrollment_status": "졸업예정"}, {}),
    ({"education_level": "대학원 박사", "enrollment_status": "수료"}, {}),
    ({"answers": {"work_state": ["employed"]}}, {UserStatus.EMPLOYED: Tri.PASS}),
    ({"answers": {"work_state": ["unemployed"]}}, {UserStatus.JOB_SEEKER: Tri.PASS}),
    ({"answers": {"work_state": ["parttime"]}}, {}),  # 아르바이트·프리랜서는 재직/구직으로 단정하지 않음
    ({"answers": {"work_state": ["freelancer"]}}, {}),
    ({"answers": {"job_goal": ["job_change"]}}, {UserStatus.EMPLOYED: Tri.PASS}),
    ({"answers": {"job_goal": ["job_seeking"]}}, {UserStatus.JOB_SEEKER: Tri.PASS}),
    ({"answers": {"startup_stage": ["prospective"]}}, {UserStatus.FOUNDER_PREP: Tri.PASS}),
    ({"answers": {"startup_stage": ["early"]}}, {}),
])
def test_derive_status(over, expected):
    got = derive_status_tri(profile(**over))
    for s in UserStatus:
        assert got[s] == expected.get(s, Tri.UNKNOWN), s


def test_legacy_status_marks_all_others_fail():
    got = derive_status_tri(profile(status="재직"))
    assert got[UserStatus.EMPLOYED] == Tri.PASS and all(v == Tri.FAIL for s, v in got.items() if s != UserStatus.EMPLOYED)


# ---------- 점수: 단조성 ----------
def test_more_unknown_conditions_never_raise_score():
    pr = profile()
    base = mk("a")
    with_income = mk("a", income_condition="소득 조건")
    with_more = mk("a", income_condition="소득 조건", extra_conditions=["특화"], conditions_verified=False)
    s = [score_of([p], pr, "a") for p in (base, with_income, with_more)]
    assert s[0] > s[1] > s[2]


def test_unknown_discount_is_multiplicative():
    pr = profile()
    assert raw_of([mk("a")], pr, "a") == pytest.approx(raw_of([mk("a", income_condition="x")], pr, "a") / scoring.UNKNOWN_DISCOUNT)


def test_targeted_match_beats_universal_policy():
    pr = profile(education_level="4년제 대학교", enrollment_status="재학")
    targeted = mk("t", education_levels=[E.UNIVERSITY], enrollment_statuses=[S.ENROLLED])
    universal = mk("u")
    assert score_of([targeted, universal], pr, "t") > score_of([targeted, universal], pr, "u")


def test_unanswered_targeted_policy_not_better_than_universal():
    pr = profile()
    targeted = mk("t", education_levels=[E.UNIVERSITY], enrollment_statuses=[S.ENROLLED])
    universal = mk("u")
    assert score_of([targeted, universal], pr, "t") < score_of([targeted, universal], pr, "u")


def test_interest_and_wants_raise_relevance():
    ps = [mk("job", category=C.JOB), mk("home", category=C.HOUSING)]
    assert score_of(ps, profile(interests=["주거"]), "home") > score_of(ps, profile(interests=["주거"]), "job")
    ps2 = [mk("a", support_tags=[T.SCHOLARSHIP]), mk("b", support_tags=[T.TRANSPORT]), mk("c")]
    pr = profile(answers={"wants": ["scholarship"]})
    sa, sb, sc = (score_of(ps2, pr, i) for i in "abc")
    assert sa > sc > sb  # 맞는 지원 > 지원 종류 미상(중립) > 다른 지원


def test_missing_preference_is_neutral_not_penalized():
    """관심 분야·희망을 입력하지 않으면 그 항을 빼고 계산 → 입력하지 않은 사용자가 불이익을 받지 않는다."""
    p = mk("a", category=C.FINANCE)
    none = raw_of([p], profile(), "a")
    wrong = raw_of([p], profile(interests=["교육"]), "a")
    right = raw_of([p], profile(interests=["금융"]), "a")
    assert wrong < none <= right


def test_value_is_percentile_and_unknown_amount_is_neutral():
    ps = [mk(f"p{i}", benefit_type="one_time", benefit_value=(i + 1) * 100000, exclusive_with=[]) for i in range(5)]
    ps.append(mk("none"))
    pr = profile()
    s = {p.id: score_of(ps, pr, p.id) for p in ps}
    assert s["p4"] > s["p3"] > s["p2"] > s["p1"] > s["p0"]
    assert s["p0"] < s["none"] < s["p4"]  # 금액을 모르면 중립 (추정 금액으로 올리거나 내리지 않음)


def test_value_ignored_when_fewer_than_three_amounts_known():
    ps = [mk("a", benefit_type="one_time", benefit_value=10_000_000, exclusive_with=[]), mk("b")]
    pr = profile()
    assert score_of(ps, pr, "a") == score_of(ps, pr, "b")


def test_monthly_without_months_has_no_total_and_neutral_value():
    ps = [mk(f"m{i}", benefit_type="monthly", benefit_value=100000 * (i + 1), benefit_months=None) for i in range(4)]
    pr = profile()
    assert len({score_of(ps, pr, p.id) for p in ps}) == 1  # 개월 수를 추정하지 않으므로 금액 차이가 점수에 반영되지 않음


def test_deadline_boost_only_when_close():
    pr = profile()
    close = mk("c", apply_always=False, apply_end=date(2026, 6, 20))
    far = mk("f", apply_always=False, apply_end=date(2026, 9, 1))
    assert raw_of([close, far], pr, "c") == pytest.approx(raw_of([close, far], pr, "f") * scoring.URGENT_BOOST)


def test_score_bounds_and_determinism():
    ps = [mk(f"p{i}", category=list(C)[i % 6]) for i in range(30)]
    pr = profile(interests=["주거", "교육"])
    a = rank_policies(ps, pr, TODAY)
    b = rank_policies(list(reversed(ps)), pr, TODAY)
    assert [x.ev.policy.id for x in a.ranked] == [x.ev.policy.id for x in b.ranked]  # 입력 순서와 무관 (동점은 ID순)
    assert all(0 <= x.score <= 100 for x in a.ranked)
    assert [x.rank for x in a.ranked] == list(range(1, 31))


def test_eligible_before_needs_check_at_equal_score_inputs():
    ps = [mk("chk", income_condition="x"), mk("ok")]
    assert [x.ev.policy.id for x in rank_policies(ps, profile(), TODAY).ranked] == ["ok", "chk"]


def test_upcoming_always_last_even_with_top_score():
    up = mk("up", apply_always=False, apply_start=date(2026, 7, 1), category=C.HOUSING)
    others = [mk(f"o{i}", income_condition="x", conditions_verified=False) for i in range(3)]
    ranked = rank_policies([up, *others], profile(interests=["주거"]), TODAY).ranked
    assert ranked[-1].ev.policy.id == "up"


# ---------- 가중치 민감도: 가중치를 ±30% 흔들어도 상위 결과가 안정적인가 ----------
def _persona_policies():
    return [
        mk("rent", category=C.HOUSING, housing_required=[HousingType.MONTHLY_RENT], homeless_required=True,
           support_tags=[T.INDEPENDENCE, T.LIVING_COST], benefit_type="monthly", benefit_value=200000, benefit_months=12,
           exclusive_with=[]),
        mk("jeonse", category=C.HOUSING, housing_required=[HousingType.JEONSE], exclusive_with=[]),
        mk("campus", category=C.EDUCATION, education_levels=[E.UNIVERSITY], enrollment_statuses=[S.ENROLLED],
           support_tags=[T.SCHOLARSHIP], benefit_type="one_time", benefit_value=2_000_000, exclusive_with=[]),
        mk("job", category=C.JOB, eligible_statuses=[UserStatus.JOB_SEEKER], benefit_type="monthly", benefit_value=500000,
           benefit_months=6, exclusive_with=[]),
        mk("asset", category=C.FINANCE, income_condition="소득 기준", support_tags=[T.ASSET]),
        mk("culture", category=C.WELFARE, support_tags=[T.CULTURE], benefit_type="one_time", benefit_value=150000,
           exclusive_with=[]),
        mk("unverified", category=C.HOUSING, conditions_verified=False),
    ]


def test_top_results_stable_under_weight_perturbation(monkeypatch):
    pr = profile(interests=["주거", "교육"], education_level="4년제 대학교", enrollment_status="재학",
                 answers={"housing_type": ["monthly_rent"], "housing_extra": ["homeless"], "wants": ["scholarship"]})
    ps = _persona_policies()
    base = [x.ev.policy.id for x in rank_policies(ps, pr, TODAY).ranked]
    assert set(base[:2]) == {"rent", "campus"}

    rng = random.Random(7)
    top2_same = top1_same = 0
    trials = 200
    for _ in range(trials):
        monkeypatch.setattr(scoring, "W_FIT", 0.35 * rng.uniform(0.7, 1.3))
        monkeypatch.setattr(scoring, "W_REL", 0.35 * rng.uniform(0.7, 1.3))
        monkeypatch.setattr(scoring, "W_VALUE", 0.30 * rng.uniform(0.7, 1.3))
        monkeypatch.setattr(scoring, "UNKNOWN_DISCOUNT", 0.8 * rng.uniform(0.85, 1.1))
        got = [x.ev.policy.id for x in rank_policies(ps, pr, TODAY).ranked]
        top1_same += got[0] == base[0]
        top2_same += set(got[:2]) == set(base[:2])
    assert top1_same / trials >= 0.9 and top2_same / trials >= 0.9
    # 미검증 정책은 어떤 가중치에서도 검증된 적합 정책보다 앞서지 않는다
    assert base.index("unverified") > base.index("rent")
