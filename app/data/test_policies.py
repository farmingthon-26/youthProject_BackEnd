"""개발용 가상 데이터. 실제 정책이 아니며 링크도 example.com 입니다.
공공 API 연동 후에는 source=public_api 데이터로 대체됩니다."""
from datetime import date

from app.schemas import (
    EducationLevel, EnrollmentStatus, HousingCostRule, HousingType, Policy, PolicyCategory as C, PolicySource, SupportTag,
    UserStatus as U,
)

_T = PolicySource.TEST

TEST_POLICIES: list[Policy] = [
    Policy(id="test-001", source=_T, name="[테스트] 청년 월세 지원", target="무주택 청년 1인 가구",
           min_age=19, max_age=34, region="전국", category=C.HOUSING,
           benefit_amount="월 20만원", payment_method="현금", apply_start=date(2026, 1, 1),
           apply_end=date(2026, 12, 31), apply_url="https://example.com/test/001",
           benefit_type="monthly", benefit_value=200000, exclusive_with=["test-008"],
           income_condition="중위소득 150% 이하 (테스트 조건)"),
    Policy(id="test-002", source=_T, name="[테스트] 청년 구직활동 수당", target="미취업 청년",
           min_age=18, max_age=34, region="서울", category=C.JOB,
           benefit_amount="월 50만원 (최대 6개월)", payment_method="체크카드 포인트",
           apply_start=date(2026, 3, 1), apply_end=date(2026, 3, 31), apply_url="https://example.com/test/002",
           benefit_type="monthly", benefit_value=500000, benefit_months=6, exclusive_with=[],
           eligible_statuses=[U.JOB_SEEKER]),
    Policy(id="test-003", source=_T, name="[테스트] 청년 창업 지원금", target="예비 창업 청년",
           min_age=19, max_age=39, region="경기", category=C.STARTUP,
           benefit_amount="최대 1,000만원", payment_method="계좌 입금",
           apply_start=date(2026, 4, 1), apply_end=date(2026, 5, 15), apply_url="https://example.com/test/003",
           benefit_type="one_time", benefit_value=10000000, benefit_is_maximum=True,
           eligible_statuses=[U.FOUNDER_PREP, U.JOB_SEEKER]),
    Policy(id="test-004", source=_T, name="[테스트] 청년 국가장학 보조", target="대학생 및 대학원생",
           min_age=18, max_age=29, region="전국", category=C.EDUCATION,
           benefit_amount="학기당 최대 200만원", payment_method="학비 감면",
           apply_start=None, apply_end=None, apply_url="https://example.com/test/004",
           eligible_statuses=[U.STUDENT]),
    Policy(id="test-005", source=_T, name="[테스트] 청년 문화패스", target="만 19~24세 청년",
           min_age=19, max_age=24, region="전국", category=C.WELFARE,
           benefit_amount="연 15만원", payment_method="바우처",
           apply_start=date(2026, 2, 1), apply_end=date(2026, 11, 30), apply_url="https://example.com/test/005"),
    Policy(id="test-006", source=_T, name="[테스트] 청년 도약 적금", target="소득 요건 충족 청년",
           min_age=19, max_age=34, region="전국", category=C.FINANCE,
           benefit_amount="정부 기여금 월 최대 2.4만원", payment_method="적금 기여금 지급",
           apply_start=None, apply_end=None, apply_url="https://example.com/test/006",
           benefit_type="monthly", benefit_value=24000, benefit_is_maximum=True, exclusive_with=[],
           income_condition="총급여 6,000만원 이하 (테스트 조건)"),
    Policy(id="test-007", source=_T, name="[테스트] 부산 청년 교통비 지원", target="부산 거주 청년",
           min_age=19, max_age=34, region="부산", category=C.WELFARE,
           benefit_amount="월 5만원", payment_method="교통카드 충전",
           apply_start=date(2026, 1, 15), apply_end=date(2026, 2, 28), apply_url="https://example.com/test/007",
           benefit_type="monthly", benefit_value=50000, exclusive_with=[]),
    Policy(id="test-008", source=_T, name="[테스트] 서울 청년 전세보증금 이자 지원", target="서울 거주 무주택 청년",
           min_age=19, max_age=39, region="서울", category=C.HOUSING,
           benefit_amount="대출이자 최대 연 150만원", payment_method="이자 환급",
           apply_start=date(2026, 5, 1), apply_end=date(2026, 6, 30), apply_url="https://example.com/test/008",
           exclusive_with=["test-001"],
           income_condition="부부합산 소득 기준 있음 (테스트 조건)"),
]


# --- /api/recommend 용 구조화 조건 (테스트 데이터의 가상 조건. 기존 필드·날짜·개수는 그대로) ---
_T_SUPPORT = SupportTag
_RECOMMEND_FIELDS: dict[str, dict] = {
    "test-001": dict(housing_required=[HousingType.MONTHLY_RENT], homeless_required=True, cohabiting_with_family=False,
                     support_tags=[_T_SUPPORT.INDEPENDENCE, _T_SUPPORT.LIVING_COST],
                     # 가상 기준 (실제 공고 아님). 실제 정책의 기준은 overrides.json 으로만 추가한다
                     housing_cost_rule=HousingCostRule(type="converted", converted_rent_max=600000, conversion_rate_pct=5.5,
                                                       verified=True, notice_url="https://example.com/test/001",
                                                       note="[테스트] 가상 환산월세 기준")),
    "test-002": dict(support_tags=[_T_SUPPORT.LIVING_COST]),
    "test-003": dict(support_tags=[_T_SUPPORT.STARTUP_FUND]),
    "test-004": dict(education_levels=[EducationLevel.COLLEGE, EducationLevel.UNIVERSITY],
                     enrollment_statuses=[EnrollmentStatus.ENROLLED], apply_always=True,
                     support_tags=[_T_SUPPORT.SCHOLARSHIP]),
    "test-005": dict(support_tags=[_T_SUPPORT.CULTURE]),
    "test-006": dict(apply_always=True, support_tags=[_T_SUPPORT.ASSET]),
    "test-007": dict(support_tags=[_T_SUPPORT.TRANSPORT]),
    "test-008": dict(housing_required=[HousingType.JEONSE], homeless_required=True,
                     support_tags=[_T_SUPPORT.LOAN_INTEREST, _T_SUPPORT.INDEPENDENCE],
                     housing_cost_rule=HousingCostRule(type="separate", deposit_max=100_000_000, verified=True,
                                                       notice_url="https://example.com/test/008",
                                                       note="[테스트] 가상 보증금 기준")),
}
# 테스트 데이터는 조건이 이미 정해진 가상 데이터이므로 conditions_verified=True (null 조건 = 제한 없음)
TEST_POLICIES = [
    p.model_copy(update={**_RECOMMEND_FIELDS.get(p.id, {}), "conditions_verified": True}) for p in TEST_POLICIES
]
