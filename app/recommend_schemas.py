"""POST /api/recommend, GET /api/form-options 의 요청·응답 모델. (기존 /api/match 모델은 schemas.py에 그대로 유지)"""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app import form_options as fo
from app.schemas import (
    BenefitCalc, BenefitSummary, ConflictGroup, EducationLevel, EnrollmentStatus, ExcludedBenefit, ExplainStatus,
    MatchCheck, MatchedPolicy, MatchRequest, MatchStatus, UserStatus,
)

EducationBasic = Literal["high_or_below", "univ_enrolled", "univ_graduated", "other"]
WorkState = Literal["unemployed", "parttime", "employed", "freelancer"]


class RecommendRequest(MatchRequest):
    """MatchRequest를 확장. age/region/interests/explain 검증을 그대로 쓰고 status는 선택으로 바꾼다."""
    status: UserStatus | None = Field(
        None, description="(레거시·선택) 현재 상태. 보내면 /api/match처럼 엄격히 적용하고, 생략하면 학적·일자리 답변에서 유도한다")
    education_basic: EducationBasic | None = Field(
        None, description="5번 화면의 기본 학력. high_or_below(고졸 이하) / univ_enrolled(대학교 재학) / univ_graduated(대학교 졸업) / other(기타, 대학원 포함). "
                          "재학·휴학 등 세부 상태는 enrollment_status로 따로 받는다. 생략하면 미확인")
    work_state: WorkState | None = Field(
        None, description="근로 상태(7번 추가 조건). answers.work_state와 같은 값 (둘 다 보내면 같아야 함). 생략하면 미확인")
    district: str | None = Field(None, max_length=30, description="시군구 이름 (표시용). 판정에는 district_code만 사용")
    district_code: str | None = Field(
        None, pattern=r"^\d{5}$", description="시군구 코드 5자리(법정동 앞 5자리). 정책의 시군구 코드와 정확히 일치할 때만 지역 조건 통과, 아니면 '세부 지역 확인 필요' (탈락시키지 않음)")
    amounts: dict[str, int] = Field(
        default_factory=dict, description="금액 입력(원). housing_deposit(보증금, 500만 원 단위 UI), housing_rent(월세, 1만 원 단위 UI)")
    attributes: dict[str, Literal["yes", "no", "unknown"]] = Field(
        default_factory=dict, description="정책이 요구하는 대상 속성 답변 {속성코드: yes|no|unknown}. yes는 일치 문구에만 반영하고 no/unknown은 탈락시키지 않음")
    education_level: EducationLevel | None = Field(
        None, description="가장 최근에 다니는(다닌) 학교의 단계 (전문대학교/4년제 대학교 구분 등 필요할 때만). 생략하면 미확인")
    enrollment_status: EnrollmentStatus | None = Field(
        None, description="education_level 학교의 학적 상태. 학력별로 선택 가능한 값이 다름 (GET /api/form-options)")
    answers: dict[str, list[str]] = Field(
        default_factory=dict,
        description="추가 조건 답변. {질문ID: [선택지 코드]}. 선택하지 않은 질문은 '미확인'. 직접 입력은 코드 'other'")
    others: dict[str, str] = Field(
        default_factory=dict,
        description="'기타'를 선택한 질문의 직접 입력 (질문ID → 최대 50자). education_level이 '기타'면 키 'education_level'")
    explain: bool = Field(False, description="AI 추천 이유 사용 여부. 기본 false(비용 절감, 기본 설명 사용)")
    limit: int = Field(10, ge=1, le=10, description="한 번에 받을 정책 수 (AI 설명도 이 범위만 생성)")
    offset: int = Field(0, ge=0, description="건너뛸 정책 수 (다음 페이지는 offset += limit)")

    model_config = {
        "json_schema_extra": {
            "example": {
                "age": 25, "region": "서울", "interests": ["주거", "교육"],
                "education_level": "4년제 대학교", "enrollment_status": "재학",
                "answers": {"housing_type": ["monthly_rent"], "family_cohabitation": ["independent"],
                            "housing_extra": ["homeless"], "wants": ["scholarship"]},
                "others": {}, "limit": 10, "offset": 0, "explain": True,
            }
        }
    }

    @model_validator(mode="after")
    def _validate_form(self):
        basic = self.education_basic
        if basic is not None:
            spec = fo.EDUCATION_BASIC[basic]
            if self.education_level not in (None, EducationLevel.OTHER) and self.education_level not in spec["levels"]:
                raise ValueError(f"education_basic='{basic}'과 맞지 않는 education_level입니다. 가능한 값: {[l.value for l in spec['levels']]}")
            if self.enrollment_status is not None and self.enrollment_status not in spec["statuses"]:
                raise ValueError(f"education_basic='{basic}'에서 선택할 수 없는 학업 상태입니다. 가능한 값: {[s.value for s in spec['statuses']]}")
        if self.enrollment_status is not None:
            if self.education_level is None and basic is None:
                raise ValueError("학적 상태를 보내려면 education_basic 또는 education_level도 함께 보내야 합니다.")
            if self.education_level is not None:
                allowed = fo.ENROLLMENT_BY_LEVEL[self.education_level]
                if self.enrollment_status not in allowed:
                    raise ValueError(
                        f"'{self.education_level.value}'에서 선택할 수 없는 학적 상태입니다. 가능한 값: {[s.value for s in allowed]}")
        self.interests = list(dict.fromkeys(self.interests))
        if self.work_state is not None:
            current = self.answers.get("work_state")
            if current and current != [self.work_state]:
                raise ValueError("work_state와 answers.work_state가 다릅니다. 같은 값을 보내거나 한쪽만 보내세요.")
            self.answers = {**self.answers, "work_state": [self.work_state]}
        self.answers, self.others = fo.validate_answers(self.answers, self.others)
        if "education_level" in self.others and self.education_level != EducationLevel.OTHER:
            raise ValueError("education_level이 '기타'일 때만 직접 입력을 보낼 수 있습니다.")
        if "education_basic" in self.others and basic != "other":
            raise ValueError("education_basic이 'other'일 때만 직접 입력을 보낼 수 있습니다.")
        limits = {a["id"]: a["max"] for a in fo.AMOUNT_QUESTIONS}
        for k, v in self.amounts.items():
            if k not in limits:
                raise ValueError(f"알 수 없는 금액 항목입니다: {k}. 가능한 값: {sorted(limits)}")
            if not 0 <= v <= limits[k]:
                raise ValueError(f"'{k}'는 0 이상 {limits[k]} 이하의 정수(원)여야 합니다.")
        bad = [k for k in self.attributes if k not in fo.ATTRIBUTE_LABELS]
        if bad:
            raise ValueError(f"알 수 없는 속성입니다: {bad}. 가능한 값: {sorted(fo.ATTRIBUTE_LABELS)}")
        return self


# ---------- 응답 ----------
class ConflictOption(BaseModel):
    policy_id: str
    name: str
    match_status: MatchStatus
    benefit_calc: BenefitCalc


class ConflictGroupV2(BaseModel):
    policy_ids: list[str]
    message: str
    options: list[ConflictOption] = Field(description="서로 중복 수혜가 불가능한 정책들. 하나를 골라야 하므로 각각 비교해서 보여준다")


class BenefitCoverage(BaseModel):
    """합계가 얼마나 확인된 금액에 근거하는지. 합계가 0원이어도 '금액을 확인하지 못한 정책'과 '혜택 없음'을 구분하기 위한 정보."""
    amount_known: int = Field(description="지원 금액을 데이터로 확인할 수 있는 정책 수")
    amount_unknown: int = Field(description="금액을 알 수 없어 합계에서 빠진 정책 수 (지원 내용 문구만 표시)")
    status: Literal["none", "confirmed", "partial", "unconfirmed"] = Field(
        description="none=신청 가능 후보 없음 / confirmed=모든 정책 금액 확인 / partial=일부만 확인 / unconfirmed=금액이 확인된 정책이 없음(합계 0원은 '혜택 없음'이 아님)")
    message: str | None = Field(None, description="화면에 그대로 보여줄 수 있는 안내 문구")


class BenefitScope(BaseModel):
    type: Literal["all_recommended"] = "all_recommended"
    policy_count: int = Field(description="합계 계산에 사용한 추천 정책 수 (신청 기간 전 정책 제외)")
    excludes: list[str] = Field(description="합계에서 제외한 대상 종류")
    note: str


class RecommendBenefitSummary(BenefitSummary):
    """페이지가 아니라 '전체 추천 목록' 기준 합계. 모든 페이지에서 같은 값이므로 페이지별로 더하면 안 된다."""
    conflicts: list[ConflictGroupV2]
    scope: BenefitScope
    coverage: BenefitCoverage


class AlternativePolicy(BaseModel):
    policy_id: str
    name: str
    match_status: MatchStatus
    benefit_calc: BenefitCalc


class HousingCostOut(BaseModel):
    meets: bool | None = Field(description="주거비 기준 충족 여부. null=입력이 부족해 판정 불가 (신청 자격과 별개)")
    converted_rent: int | None = Field(None, description="환산월세(원, 표시용 올림). converted 규칙에서만")
    converted_rent_exact: str | None = Field(None, description="환산월세 정확값(소수 둘째 자리)")
    limit: int | None = None
    over_by: int | None = Field(None, description="기준 초과분(원). 충족이면 0")
    hint: dict[str, int | None] | None = Field(
        None, description="조건 변경 안내. reduce_rent_by: 월세만 줄일 때 필요한 금액, reduce_deposit_by: 보증금만 줄일 때 필요한 금액 (null=그 항목만으로는 불가)")
    formula: str | None = None
    missing: list[str] | None = Field(None, description="판정에 필요하지만 입력되지 않은 금액 항목")
    rent_used: int | None = Field(None, description="공고의 절사 규칙을 적용한 월세 (비교에 실제 사용한 값)")
    stage: Literal["deposit_cap", "basic_rent", "converted", "separate"] | None = Field(
        None, description="판정이 결정된 단계: deposit_cap=보증금 상한 초과 / basic_rent=기본 월세 기준 이내 / converted=환산월세 기준 / separate=항목별 상한")
    rule_type: Literal["separate", "converted"]
    source: Literal["verified", "test"] = Field(description="규칙 출처. test는 가상 테스트 데이터")
    notice_url: str | None = None


class RecommendedPolicy(MatchedPolicy):
    rank: int = Field(description="전체 추천 목록에서의 순위 (1부터, 페이지와 무관)")
    score: int = Field(description="0~100 정렬용 점수 (화면 노출 비권장)")
    application_state: Literal["open", "always", "unknown", "upcoming"] = Field(
        description="open=신청 기간 중 / always=상시 / unknown=기간 확인 필요 / upcoming=신청 기간 전")
    days_left: int | None = Field(None, description="마감까지 남은 일수 (마감일이 없으면 null)")
    fit_reasons: list[str] = Field(description="일치한 조건 문구")
    matched_wants: list[str] = Field(description="사용자가 원한 지원 중 이 정책과 일치한 항목")
    exclusive_alternatives: list[AlternativePolicy] = Field(
        description="이 정책과 중복 수혜가 불가능한 정책 (전체 추천 목록 기준). 있으면 비교해서 하나를 고르게 안내")
    housing_cost: "HousingCostOut | None" = Field(
        None, description="주거비 기준이 확인된 정책에서 금액을 입력한 경우만. 주거비 충족은 신청 자격 충족이 아님")


class ClosedReference(MatchedPolicy):
    """모집이 마감된 정책의 '지난 공고 기준' 비교. 신청 가능한 정책이 아니므로 순위·지원금 합계에 포함되지 않는다."""
    application_state: Literal["closed"] = "closed"
    reference_only: Literal[True] = True
    last_apply_start: date | None = Field(None, description="지난 모집 시작일 (정책 데이터 그대로, 바꾸지 않음)")
    last_apply_end: date | None = Field(None, description="지난 모집 마감일 (정책 데이터 그대로)")
    fit_reasons: list[str] = Field(default_factory=list)
    housing_cost: HousingCostOut | None = None
    reference_note: str = ("모집이 마감된 정책이에요. 지난 공고 기준으로 비교한 결과이며, 다음 모집의 일정과 조건은 "
                           "달라질 수 있어요. 지원금 합계에는 포함되지 않아요.")


class UnresolvedInput(BaseModel):
    question_id: str
    text: str
    message: str


class ExcludedCount(BaseModel):
    ineligible: int = Field(description="자격이 명확히 불일치해 제외된 정책 수")
    expired: int = Field(description="신청이 마감되어 제외된 정책 수")


class ProfileResolved(BaseModel):
    """서버가 이해한 입력 (본인 입력만 돌려주며 외부 AI에는 전달하지 않음)."""
    education_basic: str | None = None
    education_levels: list[str] = Field(description="학교 단계 후보. 하나로 정해지지 않으면 여러 개")
    enrollment_candidates: list[str] = Field(description="학업 상태 후보. 하나로 정해지지 않으면 여러 개")
    work_state: str | None = None
    district: str | None = None
    district_code: str | None = None


class RecommendResponse(BaseModel):
    total: int = Field(description="전체 추천 정책 수 (페이지와 무관, 신청 기간 전 정책 포함)")
    upcoming_count: int = Field(description="total 중 신청 기간 전 정책 수 (목록 맨 뒤에 위치)")
    limit: int
    offset: int
    has_more: bool
    items: list[RecommendedPolicy]
    closed_reference: list[ClosedReference] = Field(
        default_factory=list,
        description="모집 마감된 정책 중 공고로 확인한 데이터가 있는 정책의 '지난 공고 기준' 비교 (최대 10건, 페이지와 무관). 지원금 합계·순위에 포함되지 않음")
    benefit_summary: RecommendBenefitSummary
    excluded_count: ExcludedCount
    unresolved_inputs: list[UnresolvedInput] = Field(description="자동 반영하지 못한 '기타' 직접 입력 (미확인으로 처리됨)")
    data_sources: dict[str, int] = Field(description="전체 추천 정책의 데이터 출처별 개수 (test / public_api)")
    contains_test_data: bool
    data_notice: str | None = None
    profile_resolved: "ProfileResolved"
    remaining_unknown: dict[str, int] = Field(
        description="추천 결과에서 아직 미확인인 조건별 정책 수 (키=조건 항목: education, status, housing, homeless, family, sub_region, housing_cost, income, extra ...). 추가 조건 입력 유도용")
    explain_status: ExplainStatus = ExplainStatus.DISABLED
    explain_error: str | None = None
    message: str | None = None
    notice: str = "추천 결과는 참고용이며, 최종 신청 자격은 신청 링크의 공고문에서 확인해야 합니다."


# ---------- GET /api/form-options ----------
class OptionOut(BaseModel):
    code: str
    label: str
    show_for: list[str] | None = Field(None, description="이 옵션만 표시할 관심 분야. null이면 질문의 show_for를 따름")


class QuestionOut(BaseModel):
    id: str
    label: str
    type: Literal["choice", "amount"] = "choice"
    select: Literal["single", "multi"]
    show_for: list[str] = Field(description="선택한 관심 분야 중 하나라도 여기 있으면 질문을 표시 (같은 질문은 한 번만 표시)")
    allow_other: bool = Field(description="true면 '기타' 버튼을 붙이고, 선택했을 때만 입력창 표시")
    allow_unknown: bool = Field(True, description="모든 질문은 건너뛰기/모름 가능. 미응답은 확인 필요로 처리")
    deprecated: bool = Field(False, description="true면 새 화면에서 표시하지 않음 (하위 호환용)")
    request_field: str = Field("answers", description="답을 보낼 요청 필드: answers(answers[id]) / work_state / enrollment_status / amounts(amounts[id], 원)")
    show_when: dict[str, list[str]] | None = Field(None, description="다른 질문/기본 학력(education_basic) 값이 이 중 하나일 때만 표시")
    options_by: dict[str, dict[str, list[str]]] | None = Field(None, description="기본 학력 값별 선택지 목록 (예: 대학교 재학이면 재학/휴학/졸업예정)")
    unit: str | None = None
    step: int | None = Field(None, description="amount 입력 UI 단위(원)")
    max: int | None = None
    options: list[OptionOut]


class ConflictSide(BaseModel):
    question_id: str
    code: str


class ConflictOut(BaseModel):
    a: ConflictSide
    b: ConflictSide


class FormOptionsResponse(BaseModel):
    categories: list[str]
    interest_groups: list[dict]
    education_basic: dict
    district: dict
    attribute_questions: list[dict]
    regions: list[str]
    education_levels: list[str]
    enrollment_by_level: dict[str, list[str]]
    education_hint: str
    other_code: str
    other_max_length: int
    questions: list[QuestionOut]
    conflicts: list[ConflictOut]


# ---------- POST /api/preview ----------
class PreviewScope(BaseModel):
    type: Literal["top_n"] = "top_n"
    n: int = Field(description="합계에 사용한 상위 추천 정책 수 상한")
    policy_count: int = Field(description="실제 합계에 사용한 정책 수 (신청 기간 전 정책 제외)")
    note: str


PreviewCoverage = BenefitCoverage


class PreviewBenefit(BenefitSummary):
    conflicts: list[ConflictGroup] = Field(default_factory=list)
    scope: PreviewScope
    coverage: PreviewCoverage


class FollowUp(BaseModel):
    kind: Literal["question", "attribute"]
    id: str = Field(description="question이면 질문 ID(form-options), attribute면 attributes 키")
    label: str
    policy_count: int = Field(description="이 질문에 답하면 확인 필요가 해소될 수 있는 정책 수")


class PreviewResponse(BaseModel):
    total_candidates: int = Field(description="추천 후보 수 (신청 기간 전 포함)")
    counts_by_category: dict[str, int]
    highlights: list[RecommendedPolicy] = Field(description="순위 상위 5건 (신청 기간 전 정책은 뒤로)")
    benefit_preview: PreviewBenefit
    follow_ups: list[FollowUp] = Field(description="답하면 정확도가 올라가는 추가 질문 (영향받는 정책 수 내림차순, 0건이면 제외)")
    profile_resolved: ProfileResolved
    remaining_unknown: dict[str, int]
    unresolved_inputs: list[UnresolvedInput]
    contains_test_data: bool
    data_notice: str | None = None
    notice: str = "예상 지원금은 금액이 확인된 정책만 합산한 참고용이며, 신청 자격은 확정이 아닙니다."


# ---------- POST /api/simulate/housing ----------
class HousingSimRequest(BaseModel):
    profile: RecommendRequest
    deposit: int | None = Field(None, ge=0, le=10_000_000_000, description="보증금(원). 생략하면 profile.amounts.housing_deposit")
    rent: int | None = Field(None, ge=0, le=100_000_000, description="월세(원). 생략하면 profile.amounts.housing_rent")
    policy_ids: list[str] | None = Field(None, max_length=10, description="비교할 정책 ID. 생략하면 추천 후보 중 주거비 기준이 있는 최대 10건")


class RuleOut(BaseModel):
    type: Literal["separate", "converted"]
    deposit_max: int | None = None
    rent_max: int | None = None
    converted_rent_max: int | None = None
    conversion_rate_pct: float | None = None
    limit_inclusive: bool
    truncate_unit: int | None = None
    source: Literal["verified", "test"]
    notice_url: str | None = None
    note: str | None = None


class SimEligibility(BaseModel):
    match_status: MatchStatus
    needs_check_reasons: list[str] = Field(description="주거비 외 확인 필요 사유")


class HousingSimItem(BaseModel):
    policy_id: str
    name: str
    rule: RuleOut
    cost_check: HousingCostOut
    application_state: Literal["open", "always", "unknown", "upcoming", "closed"] = "open"
    reference_only: bool = Field(False, description="true면 모집이 마감된 정책의 지난 공고 기준 비교 (지금 신청 가능한 정책이 아님)")
    eligibility: SimEligibility = Field(description="주거비와 별개인 신청 자격 판정")
    verdict: Literal["cost_exceeds", "cost_ok_other_unconfirmed", "cost_ok_pending_notice", "cost_unknown"] = Field(
        description="cost_exceeds=주거비 기준 초과(조건 변경 안내) / cost_ok_other_unconfirmed=주거비는 충족, 다른 조건 확인 필요 / "
                    "cost_ok_pending_notice=주거비는 충족, 최종 대상 여부는 공고 확인 / cost_unknown=금액 입력 부족. '확정' 값은 없음")


class NoRulePolicy(BaseModel):
    policy_id: str
    name: str | None = None
    message: str


class ExcludedSim(BaseModel):
    policy_id: str
    reason: Literal["ineligible", "expired"]


class HousingSimResponse(BaseModel):
    results: list[HousingSimItem]
    no_rule_policies: list[NoRulePolicy]
    excluded: list[ExcludedSim]
    contains_test_data: bool
    notice: str = "주거비 기준을 충족해도 다른 자격 조건과 최종 대상 여부는 공고에서 확인해야 합니다."


# ---------- 정책 상세 하위 API ----------
class EvaluateResponse(BaseModel):
    policy_id: str
    excluded: Literal["ineligible", "expired"] | None = Field(None, description="내 입력 기준으로 제외 사유가 있으면 표시")
    reference_only: bool = Field(False, description="true면 모집이 마감된 정책의 지난 공고 기준 비교 (신청 가능 여부·합계와 무관)")
    match_status: MatchStatus | None = None
    application_state: str | None = None
    days_left: int | None = None
    checks: list[MatchCheck] = Field(default_factory=list)
    needs_check_reasons: list[str] = Field(default_factory=list)
    fit_reasons: list[str] = Field(default_factory=list)
    benefit_calc: BenefitCalc | None = None
    housing_cost: HousingCostOut | None = None
    notice: str = "최종 신청 자격은 신청 링크의 공고문에서 확인해야 합니다."


class FaqItem(BaseModel):
    id: str
    question: str
    answer: str
    source: Literal["policy_data", "none"] = Field(description="policy_data=정책 데이터로 답변 / none=데이터 없음 -> 공고 확인 안내")


class FaqResponse(BaseModel):
    policy_id: str
    items: list[FaqItem]
    official_url: str | None = None


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=200, description="질문 (개인정보는 입력하지 마세요)")


class AskResponse(BaseModel):
    answer: str
    answer_source: Literal["faq", "ai", "fallback"] = Field(
        description="faq=정책 데이터로 코드가 답변 / ai=AI가 정책 데이터만 근거로 답변 / fallback=데이터 없음 또는 AI 사용 불가 -> 공식 공고 안내")
    used_fields: list[str] = Field(default_factory=list)
    official_url: str | None = None


class EasyExplanationResponse(BaseModel):
    policy_id: str
    text: str
    source: Literal["ai", "template"]
    cached: bool
    disclaimer: str = "정책 설명을 쉽게 풀어쓴 것이며 신청 자격은 공고에서 확인해야 합니다."
