from datetime import date
from enum import Enum

from pydantic import BaseModel, Field, field_validator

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


class BenefitType(str, Enum):
    MONTHLY = "monthly"  # 매월 지급
    ONE_TIME = "one_time"  # 1회 지급


class UserStatus(str, Enum):
    STUDENT = "학생"
    JOB_SEEKER = "취업준비"
    EMPLOYED = "재직"
    FOUNDER_PREP = "창업준비"
    OTHER = "기타"


class Policy(BaseModel):
    id: str = Field(description="정책 ID (테스트 데이터는 'test-' 접두사)")
    source: PolicySource = Field(description="데이터 출처: test(테스트) / public_api(실제)")
    name: str = Field(description="정책명")
    target: str = Field(description="신청 대상")
    min_age: int | None = Field(None, description="최소 나이 (제한 없으면 null)")
    max_age: int | None = Field(None, description="최대 나이 (제한 없으면 null)")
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
