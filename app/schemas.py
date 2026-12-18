from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.regions import REGIONS, normalize_region


class PolicySource(str, Enum):
    TEST = "test"  # 개발용 테스트 데이터 (실제 정책 아님)
    PUBLIC_API = "public_api"  # 실제 공공 API 데이터 (연동 예정)


class PolicyCategory(str, Enum):
    JOB = "일자리"
    HOUSING = "주거"
    EDUCATION = "교육"
    FINANCE = "금융"
    WELFARE = "복지문화"
    STARTUP = "창업"
    PARTICIPATION = "참여기반"


class BenefitType(str, Enum):
    MONTHLY = "monthly"  # 매월 지급
    ONE_TIME = "one_time"  # 1회 지급


class UserStatus(str, Enum):
    STUDENT = "학생"
    JOB_SEEKER = "취업준비"
    EMPLOYED = "재직"
    FOUNDER_PREP = "창업준비"
    OTHER = "기타"


class EducationLevel(str, Enum):
    """가장 최근에 다니는(다닌) 학교의 단계. '최종 졸업 학력'과 다르다 (학적 상태가 '졸업'일 때만 졸업 학력이 됨)."""
    MIDDLE_OR_BELOW = "중학교 이하"
    HIGH = "고등학교"
    COLLEGE = "전문대학교"
    UNIVERSITY = "4년제 대학교"
    MASTER = "대학원 석사"
    DOCTOR = "대학원 박사"
    OTHER = "기타"


class EnrollmentStatus(str, Enum):
    ENROLLED = "재학"
    ON_LEAVE = "휴학"
    EXPECTED = "졸업예정"
    COMPLETED = "수료"
    GRADUATED = "졸업"
    DROPPED = "중퇴"


class HousingType(str, Enum):
    """주거 형태 (가족 동거 여부와는 별개의 조건)."""
    MONTHLY_RENT = "월세"
    JEONSE = "전세"
    OWN = "자가"
    DORM = "기숙사"


class SupportTag(str, Enum):
    """정책이 제공하는 지원 / 사용자가 원하는 지원 (순위에만 쓰이며 신청 자격과는 무관)."""
    CERTIFICATE = "certificate"
    LANGUAGE = "language"
    VOCATIONAL = "vocational"
    SCHOLARSHIP = "scholarship"
    ASSET = "asset"
    LOAN_INTEREST = "loan_interest"
    LIVING_COST = "living_cost"
    TRANSPORT = "transport"
    CULTURE = "culture"
    COUNSELING = "counseling"
    STARTUP_EDU = "startup_edu"
    STARTUP_FUND = "startup_fund"
    INDEPENDENCE = "independence"


UNKNOWN_REGION = "미확인"  # 공공 API에서 지역을 확정할 수 없는 정책의 region 값


class HousingCostRule(BaseModel):
    """공고로 확인한 주거비 기준. 공고에 적힌 값만 넣는다 (기본 전환율 같은 가정값은 두지 않는다).
    separate: 보증금·월세 각각 상한 / converted: 환산월세(월세 + 보증금 x 전환율 / 12) 상한.
    converted에 deposit_max를 함께 두면 보증금 상한을 항상 충족해야 하고, rent_max를 함께 두면 월세가 rent_max 이하일 때는 환산 없이 충족한다
    (월세가 rent_max를 넘을 때만 환산월세 상한을 적용하는 공고용)."""
    type: Literal["separate", "converted"]
    deposit_max: int | None = Field(None, ge=0, description="separate: 보증금 상한(원)")
    rent_max: int | None = Field(None, ge=0, description="separate: 월세 상한(원)")
    converted_rent_max: int | None = Field(None, ge=0, description="converted: 환산월세(월세+보증금 환산액) 상한(원)")
    conversion_rate_pct: float | None = Field(None, gt=0, le=100, description="converted: 공고에 적힌 연 전환율(%)")
    limit_inclusive: bool = Field(True, description="true면 '상한 이하'가 충족, false면 '상한 미만'이 충족")
    truncate_unit: int | None = Field(
        None, ge=1, description="공고가 정한 절사 단위(원). 입력 월세와 환산 합계액을 이 단위로 내림해서 비교 (예: 10000=만원 미만 버림). 공고에 절사 규칙이 있을 때만")
    verified: bool = Field(False, description="공고로 확인했는지. true면 notice_url 필수. false인 규칙은 시뮬레이션에 쓰지 않음")
    notice_url: str | None = Field(None, description="기준을 확인한 공식 공고 링크")
    note: str | None = Field(None, description="공고 원문 기준 설명 (선택)")

    @model_validator(mode="after")
    def _check(self):
        if self.type == "separate":
            if self.deposit_max is None and self.rent_max is None:
                raise ValueError("separate 규칙에는 deposit_max 또는 rent_max가 필요합니다.")
        elif self.converted_rent_max is None or self.conversion_rate_pct is None:
            raise ValueError("converted 규칙에는 converted_rent_max와 공고의 conversion_rate_pct가 모두 필요합니다.")
        if self.verified and not self.notice_url:
            raise ValueError("verified=true 규칙에는 notice_url이 필요합니다.")
        return self


class PolicyDocuments(BaseModel):
    """신청 서류. items는 코드로 줄 단위 분리한 목록(AI 미사용), text는 원문."""
    items: list[str] = Field(default_factory=list)
    text: str = ""
    source: Literal["verified", "public_api"] = "public_api"


class Policy(BaseModel):
    id: str = Field(description="정책 ID (테스트 데이터는 'test-' 접두사)")
    source: PolicySource = Field(description="데이터 출처: test(테스트) / public_api(실제)")
    name: str = Field(description="정책명")
    target: str = Field(description="신청 대상")
    min_age: int | None = Field(None, description="최소 나이 (제한 없으면 null)")
    max_age: int | None = Field(None, description="최대 나이 (제한 없으면 null). 예외(병역 등)로 연장될 수 있는 최대치까지 포함할 수 있음")
    max_age_basic: int | None = Field(
        None, description="기본 최대 나이. 사용자 나이가 이 값을 넘고 max_age 이하이면 '연령 조건 충족'이 아니라 '확인 필요'(예: 병역 연장 대상 여부)로 처리")
    region: str = Field(description="지역 (예: 전국, 서울, 경기)")
    category: PolicyCategory = Field(description="카테고리")
    benefit_amount: str = Field(description="지원금 (예: 월 20만원)")
    payment_method: str = Field(description="지급 방식 (예: 현금, 바우처)")
    apply_start: date | None = Field(None, description="신청 시작일 (상시면 null)")
    apply_end: date | None = Field(None, description="신청 마감일 (상시면 null)")
    apply_url: str = Field(description="신청 링크")
    eligible_statuses: list[UserStatus] | None = Field(
        None, description="신청 가능한 현재 상태 (null이면 상태 제한 없음)")
    income_condition: str | None = Field(
        None, description="소득·재산 등 추가 조건 설명 (있으면 추천 시 '추가 확인 필요')")
    benefit_type: BenefitType | None = Field(None, description="지원금 구분: monthly(매월) / one_time(1회). 모르면 null")
    benefit_value: int | None = Field(None, ge=0, description="지원금 금액(원). monthly면 월 금액. 모르면 null")
    benefit_months: int | None = Field(None, ge=1, description="monthly 지급 개월 수. 모르면 null")
    benefit_is_maximum: bool = Field(False, description="benefit_value가 '최대' 금액인지 여부")
    exclusive_with: list[str] | None = Field(
        None, description="중복 수혜 불가 정책 ID 목록. []=중복 제한 없음 확인됨, null=확인 불가")

    # --- 맞춤 추천(/api/recommend)용 구조화 조건. 전부 선택이며 기존 API 동작에는 영향 없음 ---
    conditions_verified: bool = Field(
        False, description="공고로 자격 조건을 확인했는지. true면 null 조건은 '제한 없음', false면 '미확인'")
    notice_url: str | None = Field(None, description="자격 조건 확인에 쓴 공식 공고 링크")
    sub_region: str | None = Field(None, description="시군구 등 세부 지역 조건 (있으면 항상 '추가 확인 필요')")
    extra_regions: list[str] = Field(default_factory=list, description="region 외에 신청 가능한 시도 (여러 시도 대상 정책)")
    apply_always: bool = Field(False, description="상시 모집이 확인됨 (날짜가 없어도 신청 기간 확인 불필요)")
    apply_closed: bool = Field(False, description="공급처가 마감으로 표시함 (날짜 정보가 없어도 추천에서 제외)")
    education_levels: list[EducationLevel] | None = Field(
        None, description="대상 학교 단계 (가장 최근에 다니는/다닌 학교 기준). null=제한 없음(검증 시)")
    enrollment_statuses: list[EnrollmentStatus] | None = Field(
        None, description="대상 학적 상태. 공고에 명시된 상태만 넣는다 (휴학·졸업예정 등을 임의로 포함하지 않음)")
    graduated_levels: list[EducationLevel] | None = Field(
        None, description="'최종 졸업 학력' 조건. 사용자가 해당 단계를 '졸업'으로 입력해야 확인 가능")
    housing_required: list[HousingType] | None = Field(None, description="신청 가능한 주거 형태")
    homeless_required: bool | None = Field(
        None, description="true=무주택 필요, false=주택 보유 필요, null=제한 없음")
    cohabiting_with_family: bool | None = Field(
        None, description="true=가족과 함께 사는 사람만, false=가족과 따로 사는 사람만, null=제한 없음 (주거 형태와 별개)")
    extra_conditions: list[str] = Field(
        default_factory=list, description="구조화하지 못한 자격 조건 문구. 있으면 항상 '추가 확인 필요'")
    support_tags: list[SupportTag] = Field(default_factory=list, description="정책이 제공하는 지원 종류 (희망 지원 매칭용)")

    # --- 정책 상세·시군구·주거비 (전부 선택) ---
    summary: str | None = Field(None, description="정책 설명 (공공 API 원문 기준, 길면 잘림)")
    application_method: str | None = Field(None, description="신청 방법 (공공 API 원문 기준)")
    documents: PolicyDocuments | None = Field(None, description="신청 서류. null이면 정보 없음 -> 공고에서 확인")
    reference_urls: list[str] = Field(default_factory=list, description="참고 링크 (http로 시작하는 것만)")
    sigungu_codes: list[str] = Field(
        default_factory=list, description="신청 가능한 시군구 코드(5자리). 비어 있으면 시도 단위이거나 미확인. 시군구 단독 판정에는 쓰지 않음")
    required_attributes: list[str] = Field(
        default_factory=list, description="공공 API 특화 요건 코드표 기준 대상 속성 (sme, female, basic_livelihood, single_parent, disabled, farmer, soldier, local_talent). 질문용이며 탈락 근거가 아님")
    housing_cost_rule: HousingCostRule | None = Field(None, description="공고로 확인한 주거비 기준. null이면 월세 시뮬레이션 불가")


class PolicyListResponse(BaseModel):
    total: int = Field(description="필터 조건에 맞는 전체 개수")
    page: int
    size: int
    items: list[Policy]


class MatchRequest(BaseModel):
    age: int = Field(ge=0, le=100, description="만 나이")
    region: str = Field(min_length=1, description="거주 지역 (예: 서울, 경기)")
    status: UserStatus = Field(description="현재 상태")
    interests: list[PolicyCategory] = Field(default_factory=list, description="관심 분야 (비우면 전체)")
    explain: bool = Field(True, description="AI 추천 이유 설명 사용 여부 (false면 기본 설명만)")

    @field_validator("region")
    @classmethod
    def _normalize_region(cls, v: str) -> str:
        norm = normalize_region(v)
        if norm is None:
            raise ValueError(f"알 수 없는 지역입니다. 가능한 값: {REGIONS} (또는 '서울특별시' 같은 정식 명칭)")
        return norm

    @field_validator("age", mode="before")
    @classmethod
    def _reject_bool_age(cls, v):
        if isinstance(v, bool):
            raise ValueError("나이는 숫자여야 합니다.")
        return v

    model_config = {
        "json_schema_extra": {
            "example": {"age": 25, "region": "서울", "status": "취업준비", "interests": ["주거", "일자리"]}
        }
    }


class MatchStatus(str, Enum):
    ELIGIBLE = "eligible"  # 확인 가능한 모든 조건 충족
    NEEDS_CHECK = "needs_check"  # 추가 확인 필요 (신청 가능 확정 아님)


class CheckResult(str, Enum):
    PASS = "pass"
    UNKNOWN = "unknown"


class MatchCheck(BaseModel):
    item: str = Field(description="검사 항목: age / region / status / income / period")
    result: CheckResult
    message: str


class CountedIn(str, Enum):
    CONFIRMED = "confirmed"  # 신청 가능(eligible)한 정책의 확정 합계에 포함
    POTENTIAL = "potential"  # 추가 확인 필요 정책의 예상 합계에만 포함
    NONE = "none"  # 합산 제외


class BenefitCalc(BaseModel):
    type: BenefitType | None
    amount: int | None = Field(description="1회 금액 또는 월 금액(원)")
    months: int | None
    total_amount: int | None = Field(description="one_time=amount, monthly=amount×months. 계산 불가면 null")
    is_maximum: bool
    counted_in: CountedIn
    note: str | None = Field(description="합산 제외/주의 사유")


class ExplainStatus(str, Enum):
    OK = "ok"  # AI 설명 사용됨
    DISABLED = "disabled"  # 요청에서 끔 / 추천 결과 없음
    UNAVAILABLE = "unavailable"  # API 키 미설정
    FAILED = "failed"  # 호출 실패 또는 검증 실패 → 기본 설명으로 대체


class MatchedPolicy(BaseModel):
    reason: str = Field("", description="추천 이유 (사용자 표시용)")
    reason_source: str = Field("template", description="ai: AI가 쉽게 풀어쓴 설명 / template: 기본 설명")
    policy: Policy
    benefit_calc: BenefitCalc
    match_status: MatchStatus
    interest_match: bool = Field(description="관심 분야와 일치 여부")
    checks: list[MatchCheck]
    needs_check_reasons: list[str] = Field(description="추가 확인이 필요한 사유 (eligible이면 빈 배열)")


class BenefitTotals(BaseModel):
    policy_ids: list[str]
    monthly_sum: int = Field(description="매월 받는 금액 합계(원/월)")
    one_time_sum: int = Field(description="1회 받는 금액 합계(원)")
    period_total: int | None = Field(description="전체 기간 총액. 포함된 monthly 정책 중 개월 수를 모르는 게 있으면 null")


class ExcludedBenefit(BaseModel):
    policy_id: str
    reason: str


class ConflictGroup(BaseModel):
    policy_ids: list[str]
    message: str


class BenefitSummary(BaseModel):
    confirmed: BenefitTotals = Field(description="신청 가능(eligible) 정책만")
    potential: BenefitTotals = Field(description="confirmed + 추가 확인 필요(needs_check) 정책")
    conflicts: list[ConflictGroup]
    excluded: list[ExcludedBenefit]
    includes_maximum_amounts: bool = Field(description="합계에 '최대' 금액이 포함됐는지")
    notice: str = "금액은 정책 데이터에 있는 값만 합산했으며, 실제 수령액은 달라질 수 있습니다."


class MatchResponse(BaseModel):
    total: int
    items: list[MatchedPolicy]
    benefit_summary: BenefitSummary
    explain_status: ExplainStatus = ExplainStatus.DISABLED
    explain_error: str | None = Field(None, description="AI 설명 실패 원인 (키 값은 포함되지 않음)")
    message: str | None = Field(None, description="추천 결과가 없을 때 사용자에게 보여줄 안내")
    notice: str = "추천 결과는 참고용이며, 최종 신청 자격은 신청 링크의 공고문에서 확인해야 합니다."
