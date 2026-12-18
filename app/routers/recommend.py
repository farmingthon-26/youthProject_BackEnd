from collections import Counter

from fastapi import APIRouter

from app import config
from app.benefits import apply_benefits
from app.explain import add_recommend_explanations
from app.housing import check_cost, rule_source, usable_rule
from app.recommend_schemas import (
    AlternativePolicy, BenefitCoverage, BenefitScope, ClosedReference, ConflictGroupV2, ConflictOption, ExcludedCount, HousingCostOut, ProfileResolved,
    RecommendBenefitSummary, RecommendedPolicy, RecommendRequest, RecommendResponse, UnresolvedInput,
)
from app.routers.policies import load_policies
from app.schemas import (
    BenefitCalc, CheckResult, CountedIn, EducationLevel, EnrollmentStatus, MatchCheck, PolicySource,
)
from app.scoring import Profile, Tri, build_profile, rank_policies

router = APIRouter(prefix="/api/recommend", tags=["Recommend"])

_AI_SAFE_PASS = {"age", "region", "period"}
_AI_GENERIC_PASS = "입력한 세부 조건과 일치"
_EMPTY_CALC = BenefitCalc(type=None, amount=None, months=None, total_amount=None,
                          is_maximum=False, counted_in=CountedIn.NONE, note=None)
_SCOPE_NOTE = ("합계는 이번에 받은 페이지가 아니라 전체 추천 정책 기준이며, 모든 페이지에서 같은 값입니다. "
               "페이지별 합계를 더하지 마세요. 신청 기간 전 정책은 제외했고, 중복 수혜 여부를 확인할 수 없는 정책은 "
               "합계에서 빼고 개별 지원금만 표시합니다.")


def housing_cost_out(policy, pr: Profile, always: bool = False) -> HousingCostOut | None:
    """공고로 확인된 주거비 기준이 있는 정책에서, 금액을 하나라도 입력했을 때만 계산 결과를 돌려준다."""
    rule = usable_rule(policy.housing_cost_rule)
    if rule is None or (not pr.amounts and not always):
        return None
    chk = check_cost(rule, pr.amounts.get("housing_deposit"), pr.amounts.get("housing_rent"))
    return HousingCostOut(
        meets=chk.meets, converted_rent=chk.converted_rent, converted_rent_exact=chk.converted_rent_exact,
        limit=chk.limit, over_by=chk.over_by, hint=chk.hint, formula=chk.formula, missing=chk.missing,
        rent_used=chk.rent_used, stage=chk.stage,
        rule_type=rule.type, source=rule_source(policy.source.value), notice_url=rule.notice_url)


def profile_resolved(req: RecommendRequest, pr: Profile) -> ProfileResolved:
    order = {v: i for i, v in enumerate(EnrollmentStatus)}
    levels = sorted((l.value for l in (pr.education_levels or [])), key=lambda v: list(EducationLevel).index(EducationLevel(v)))
    return ProfileResolved(
        education_basic=pr.education_basic, education_levels=levels,
        enrollment_candidates=[s.value for s in sorted(pr.enrollment_candidates, key=order.get)],
        work_state=req.work_state or pr.one("work_state"), district=pr.district, district_code=pr.district_code)


MAX_CLOSED_REFERENCE = 10


def coverage_info(active, closed_with_amount: int = 0) -> BenefitCoverage:
    """합계가 0원이어도 '혜택이 없음'이 아니라 '금액 미확인'일 수 있음을 구분한다. active: 신청 가능 후보(신청 기간 전 제외)."""
    known = sum(1 for m in active if m.benefit_calc.amount is not None)
    unknown = len(active) - known
    if not active:
        status, msg = "none", "지금 신청할 수 있는 추천 정책이 없어요."
    elif unknown == 0:
        status, msg = "confirmed", None
    elif known == 0:
        status = "unconfirmed"
        msg = (f"지원 금액이 확인된 정책이 없어 합계가 0원으로 표시돼요. 추천된 {unknown}건은 금액을 확인하지 못했을 뿐 "
               "받을 수 있는 혜택이 없다는 뜻이 아니에요. 각 정책의 지원 내용을 확인해 주세요.")
    else:
        status, msg = "partial", f"금액이 확인된 {known}건만 합산했어요. 나머지 {unknown}건은 금액을 확인하지 못해 합계에서 빠졌어요."
    if msg and closed_with_amount:
        msg += f" 모집이 마감된 정책 {closed_with_amount}건의 지원 금액은 '지난 공고 기준 참고'에서 따로 확인할 수 있어요."
    return BenefitCoverage(amount_known=known, amount_unknown=unknown, status=status, message=msg)


def to_closed_reference(ev, pr: Profile) -> ClosedReference:
    """마감된 정책의 '지난 공고 기준' 비교 항목. 지원금은 개별 표시만 하고 합계·순위에는 쓰지 않는다."""
    m = ClosedReference(
        reason="", reason_source="template", policy=ev.policy, benefit_calc=_EMPTY_CALC, match_status=ev.match_status,
        interest_match=(not pr.interests) or ev.policy.category in pr.interests,
        checks=[MatchCheck(item=c.item, result=CheckResult.PASS if c.tri == Tri.PASS else CheckResult.UNKNOWN,
                           message=c.message) for c in ev.conds],
        needs_check_reasons=[c.message for c in ev.conds if c.tri == Tri.UNKNOWN],
        last_apply_start=ev.policy.apply_start, last_apply_end=ev.policy.apply_end,
        fit_reasons=_fit_reasons(ev, pr), housing_cost=housing_cost_out(ev.policy, pr))
    apply_benefits([m])  # benefit_calc 채우기 (단일 정책)
    m.benefit_calc = m.benefit_calc.model_copy(update={"counted_in": CountedIn.NONE, "note": "모집 마감 정책이라 합계에서 제외"})
    return m


def remaining_unknown(items) -> dict[str, int]:
    """아직 미확인인 조건 항목별 정책 수 (추가 조건 입력을 유도하는 안내용). 신청 기간 전 정책 포함."""
    cnt: Counter = Counter()
    for m in items:
        for c in m.checks:
            if c.result != CheckResult.PASS:
                cnt[c.item] += 1
    return dict(cnt)


def _fit_reasons(ev, pr: Profile) -> list[str]:
    out = [c.fit_text for c in ev.conds if c.tri == Tri.PASS and c.fit_text]
    out += [f"대상 조건({a})에 해당한다고 답하셨어요" for a in ev.attr_hits]
    if pr.interests and ev.policy.category in pr.interests:
        out.append(f"관심 분야({ev.policy.category.value})와 일치해요")
    return out


def build_items(req: RecommendRequest, policies=None):
    """추천 판정·순위 계산 (recommend / preview / evaluate가 공유). 반환: (policies, pr, result, items, ctx)"""
    policies = load_policies() if policies is None else policies
    pr = build_profile(req)
    result = rank_policies(policies, pr)

    items: list[RecommendedPolicy] = []
    ctx: dict[str, dict] = {}
    for x in result.ranked:
        ev = x.ev
        items.append(RecommendedPolicy(
            reason="", reason_source="template", policy=ev.policy, benefit_calc=_EMPTY_CALC,
            match_status=ev.match_status,
            interest_match=(not pr.interests) or ev.policy.category in pr.interests,
            checks=[MatchCheck(item=c.item, result=CheckResult.PASS if c.tri == Tri.PASS else CheckResult.UNKNOWN,
                               message=c.message) for c in ev.conds],
            needs_check_reasons=[c.message for c in ev.conds if c.tri == Tri.UNKNOWN],
            rank=x.rank, score=x.score, application_state=ev.state, days_left=ev.days_left,
            fit_reasons=_fit_reasons(ev, pr), matched_wants=ev.matched_wants, exclusive_alternatives=[],
            housing_cost=housing_cost_out(ev.policy, pr),
        ))
        # 외부 AI에는 사용자 정보가 없는 일반 문구만 전달한다
        # 통과한 조건 중 나이·지역·신청 기간 외에는 어떤 조건이 맞았는지 알려주지 않는다 (맞았다는 사실만으로도 사용자의
        # 학력·주거·가족·소득 상황이 드러나기 때문). 확인 필요 항목은 정책 쪽 요구 사항이라 그대로 전달한다.
        fit = [c.ai_message if c.item in _AI_SAFE_PASS else _AI_GENERIC_PASS for c in ev.conds if c.tri == Tri.PASS]
        ctx[ev.policy.id] = {
            "fit": list(dict.fromkeys(fit)),
            "needs": [c.ai_message for c in ev.conds if c.tri == Tri.UNKNOWN],
        }

    return policies, pr, result, items, ctx


def attach_benefits(items, closed_with_amount: int = 0):
    """전체 추천 목록 기준 지원금 계산 + 중복 수혜 비교 연결. 반환: benefit_summary 객체 (active=신청 기간 전 제외)"""
    # 지원금 합계: 페이지와 무관하게 '전체 추천 목록' 기준으로 한 번만 계산 (신청 기간 전 정책 제외)
    active = [m for m in items if m.application_state != "upcoming"]
    base = apply_benefits(active)
    for m in items:
        if m.application_state == "upcoming":
            apply_benefits([m])
            m.benefit_calc = m.benefit_calc.model_copy(
                update={"counted_in": CountedIn.NONE, "note": "신청 기간 전이라 합계에서 제외"})

    by_id = {m.policy.id: m for m in items}
    conflicts = [
        ConflictGroupV2(policy_ids=g.policy_ids, message=g.message, options=[
            ConflictOption(policy_id=i, name=by_id[i].policy.name, match_status=by_id[i].match_status,
                           benefit_calc=by_id[i].benefit_calc) for i in g.policy_ids])
        for g in base.conflicts
    ]
    summary = RecommendBenefitSummary(
        **base.model_dump(exclude={"conflicts"}), conflicts=conflicts,
        scope=BenefitScope(policy_count=len(active), excludes=["upcoming"], note=_SCOPE_NOTE),
        coverage=coverage_info(active, closed_with_amount),
    )

    # 중복 수혜 불가 정책 비교용: exclusive_with 를 양방향으로 보고 전체 추천 목록에 있는 상대만 연결
    partners: dict[str, set[str]] = {i: set() for i in by_id}
    for m in items:
        for other in m.policy.exclusive_with or []:
            if other in by_id and other != m.policy.id:
                partners[m.policy.id].add(other)
                partners[other].add(m.policy.id)
    for m in items:
        m.exclusive_alternatives = [
            AlternativePolicy(policy_id=o, name=by_id[o].policy.name, match_status=by_id[o].match_status,
                              benefit_calc=by_id[o].benefit_calc)
            for o in sorted(partners[m.policy.id], key=lambda i: by_id[i].rank)
        ]

    return summary, active


@router.post("", response_model=RecommendResponse, summary="나이·거주지·학력·관심 분야·추가 조건 기반 맞춤 정책 추천")
def recommend(req: RecommendRequest):
    """모든 입력을 받은 뒤 한 번 호출한다. 추천 순서대로 `limit`개씩 돌려주며(`offset`으로 다음 페이지),
    신청 자격이 명확히 맞지 않거나 마감된 정책은 제외한다. 확인할 수 없는 조건은 탈락시키지 않고 `needs_check`로 표시한다.
    신청 자격·지원금 계산은 모두 서버 코드가 하고 AI는 추천 이유 문장만 만든다(기본 꺼짐)."""
    policies, pr, result, items, ctx = build_items(req)
    summary, active = attach_benefits(items, sum(1 for e in result.closed_refs if e.policy.benefit_value is not None))
    page = items[req.offset: req.offset + req.limit]
    closed_reference = [to_closed_reference(e, pr) for e in result.closed_refs[:MAX_CLOSED_REFERENCE]]
    explain_status, explain_error = add_recommend_explanations(page, ctx, req.explain)

    sources = Counter(m.policy.source.value for m in items)
    contains_test = sources.get(PolicySource.TEST.value, 0) > 0
    notice = None
    if config.POLICY_DATA_SOURCE == "public_api" and all(p.source == PolicySource.TEST for p in policies):
        notice = "공공 API 데이터를 불러오지 못해 테스트 데이터(실제 정책 아님)로 대체되었어요."
    elif contains_test:
        notice = "추천 결과에 테스트 데이터(실제 정책 아님)가 포함되어 있어요."

    return RecommendResponse(
        total=len(items), upcoming_count=len(items) - len(active), limit=req.limit, offset=req.offset,
        has_more=req.offset + len(page) < len(items), items=page, closed_reference=closed_reference,
        benefit_summary=summary,
        excluded_count=ExcludedCount(ineligible=result.ineligible, expired=result.expired),
        unresolved_inputs=[UnresolvedInput(question_id=q, text=t, message=m) for q, t, m in pr.unresolved],
        data_sources=dict(sources), contains_test_data=contains_test, data_notice=notice,
        profile_resolved=profile_resolved(req, pr), remaining_unknown=remaining_unknown(items),
        explain_status=explain_status, explain_error=explain_error,
        message=None if items else "입력하신 조건에 맞는 정책이 없어요. 거주지나 관심 분야를 바꿔 다시 확인해 보세요.",
    )
