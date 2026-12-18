from collections import Counter

from fastapi import APIRouter

from app import scoring
from app.benefits import apply_benefits, policy_total_amount
from app.form_options import ATTRIBUTE_LABELS
from app.housing import rule_source, usable_rule
from app.recommend_schemas import (
    ExcludedSim, FollowUp, HousingSimItem, HousingSimRequest, HousingSimResponse, NoRulePolicy, PreviewBenefit,
    PreviewCoverage, PreviewResponse, PreviewScope, RecommendRequest, RuleOut, SimEligibility, UnresolvedInput,
)
from app.routers.policies import load_policies
from app.routers.recommend import build_items, coverage_info, housing_cost_out, profile_resolved, remaining_unknown, to_closed_reference
from app.schemas import PolicySource
from app.scoring import Tri, build_profile

router = APIRouter(prefix="/api", tags=["Preview & Simulation"])

PREVIEW_TOP_N = 10
_PREVIEW_SCOPE_NOTE = ("합계는 순위 상위 추천 정책(신청 기간 전 제외)만 대상으로 하며, 지원 금액이 데이터로 확인된 정책만 더했어요. "
                       "금액을 알 수 없는 정책은 합계에서 빠지고 지원 내용 문구만 보여줘요. 신청 자격은 확정이 아니에요.")

# 미확인 조건 항목 -> 답하면 해소될 수 있는 질문 (form-options 질문 ID와 라벨)
_ITEM_TO_QUESTION = {
    "education": "enrollment_status", "graduation": "enrollment_status",
    "status": "work_state", "housing": "housing_situation", "homeless": "housing_extra", "family": "housing_situation",
    "housing_cost": "housing_situation", "income": "monthly_income",
}
_QUESTION_LABELS = {"enrollment_status": "학업 상태", "work_state": "근로 형태", "housing_situation": "주거 상황",
                    "housing_extra": "무주택 여부", "monthly_income": "월 소득", "district_code": "시군구"}


def _follow_ups(items, pr) -> list[FollowUp]:
    answered = {"enrollment_status": len(pr.enrollment_candidates) == 1 or pr.education_basic == "univ_graduated",
                "work_state": pr.one("work_state") is not None, "housing_situation": pr.one("housing_situation") is not None,
                "housing_extra": bool(pr.answers.get("housing_extra")), "monthly_income": pr.one("monthly_income") is not None,
                "district_code": pr.district_code is not None}
    q_cnt: Counter = Counter()
    attr_cnt: Counter = Counter()
    for m in items:
        qs = {_ITEM_TO_QUESTION[c.item] for c in m.checks if c.result.value != "pass" and c.item in _ITEM_TO_QUESTION}
        if any(c.item == "sub_region" and c.result.value != "pass" for c in m.checks):
            qs.add("district_code")
        for q in qs:
            if not answered.get(q):
                q_cnt[q] += 1
        for a in m.policy.required_attributes:
            if pr.attributes.get(a) is None:
                attr_cnt[a] += 1
    out = [FollowUp(kind="question", id=q, label=_QUESTION_LABELS.get(q, q), policy_count=n) for q, n in q_cnt.items()]
    out += [FollowUp(kind="attribute", id=a, label=ATTRIBUTE_LABELS[a], policy_count=n) for a, n in attr_cnt.items()
            if a in ATTRIBUTE_LABELS]
    return sorted(out, key=lambda f: (-f.policy_count, f.id))


@router.post("/preview", response_model=PreviewResponse,
             summary="기본 정보(5번 화면)만으로 예상 지원금 미리보기 + 추가로 물어볼 질문(follow_ups)")
def preview(req: RecommendRequest):
    """`/api/recommend`와 같은 입력·같은 판정 엔진을 쓰되 AI를 호출하지 않고, 합계는 상위 N건 기준으로 계산한다.
    limit/offset/explain은 무시한다. 추가 조건에 답하지 않아도 되며, 답하면 `/api/recommend`에서 확인 필요가 줄어든다."""
    policies, pr, result, items, _ctx = build_items(req)
    active = [m for m in items if m.application_state != "upcoming"]
    top = active[:PREVIEW_TOP_N]
    base = apply_benefits(top)
    sources = Counter(m.policy.source.value for m in items)
    notice = None
    if sources.get(PolicySource.TEST.value, 0):
        notice = "미리보기에 테스트 데이터(실제 정책 아님)가 포함되어 있어요."
    return PreviewResponse(
        total_candidates=len(items), counts_by_category=dict(Counter(m.policy.category.value for m in items)),
        highlights=items[:5],
        benefit_preview=PreviewBenefit(
            **base.model_dump(exclude={"conflicts"}), conflicts=base.conflicts,
            scope=PreviewScope(n=PREVIEW_TOP_N, policy_count=len(top), note=_PREVIEW_SCOPE_NOTE),
            coverage=coverage_info(top, sum(1 for e in result.closed_refs if e.policy.benefit_value is not None))),
        follow_ups=_follow_ups(items, pr), profile_resolved=profile_resolved(req, pr),
        remaining_unknown=remaining_unknown(items),
        unresolved_inputs=[UnresolvedInput(question_id=q, text=t, message=m) for q, t, m in pr.unresolved],
        contains_test_data=sources.get(PolicySource.TEST.value, 0) > 0, data_notice=notice)


def _rule_out(p, rule) -> RuleOut:
    return RuleOut(type=rule.type, deposit_max=rule.deposit_max, rent_max=rule.rent_max,
                   converted_rent_max=rule.converted_rent_max, conversion_rate_pct=rule.conversion_rate_pct,
                   limit_inclusive=rule.limit_inclusive, truncate_unit=rule.truncate_unit, source=rule_source(p.source.value),
                   notice_url=rule.notice_url, note=rule.note)


@router.post("/simulate/housing", response_model=HousingSimResponse,
             summary="월세 시뮬레이션: 보증금·월세가 정책의 주거비 기준(환산월세 포함)을 충족하는지 + 조건 변경 안내")
def simulate_housing(body: HousingSimRequest):
    """공고로 확인된 주거비 기준(`housing_cost_rule`)이 있는 정책만 계산한다. 전환율은 공고에 적힌 값만 쓰고 기본값은 없다.
    **주거비 충족은 신청 자격 충족이 아니다**: 신청 자격 판정은 `eligibility`에 따로 내려가고, `verdict`에 '확정' 값은 없다.
    기준을 넘어도 제외하지 않고 `cost_check.hint`로 줄여야 할 금액을 안내한다."""
    req = body.profile
    amounts = dict(req.amounts)
    if body.deposit is not None:
        amounts["housing_deposit"] = body.deposit
    if body.rent is not None:
        amounts["housing_rent"] = body.rent
    req = req.model_copy(update={"amounts": amounts})
    policies = load_policies()
    by_id = {p.id: p for p in policies}
    pr = build_profile(req)
    today = scoring.date.today()

    no_rule: list[NoRulePolicy] = []
    closed_refs = []
    if body.policy_ids is not None:
        cands = []
        for pid in dict.fromkeys(body.policy_ids):
            p = by_id.get(pid)
            if p is None:
                no_rule.append(NoRulePolicy(policy_id=pid, message="정책을 찾을 수 없어요"))
            elif usable_rule(p.housing_cost_rule) is None:
                no_rule.append(NoRulePolicy(policy_id=pid, name=p.name, message="주거비 기준은 공고에서 확인해야 해요"))
            else:
                cands.append(p)
    else:
        _, _, rk, items, _ = build_items(req, policies)
        closed_refs = rk.closed_refs
        cands = [m.policy for m in items if usable_rule(m.policy.housing_cost_rule) is not None][:10]

    if body.policy_ids is None:  # 기본 후보: 신청 가능한 정책 + 마감됐지만 주거비 기준이 있는 정책(지난 공고 기준 비교, 최대 5건)
        cands += [e.policy for e in closed_refs if usable_rule(e.policy.housing_cost_rule) is not None][:5]

    results: list[HousingSimItem] = []
    excluded: list[ExcludedSim] = []
    for p in cands:
        ev = scoring.evaluate(p, pr, today, allow_closed=True)
        if ev.excluded:
            excluded.append(ExcludedSim(policy_id=p.id, reason=ev.excluded))
            continue
        cost = housing_cost_out(p, pr, always=True)
        others = [c.message for c in ev.conds if c.tri == Tri.UNKNOWN and c.item != "housing_cost"]
        status = "needs_check" if others else "eligible"
        if cost.meets is None:
            verdict = "cost_unknown"
        elif not cost.meets:
            verdict = "cost_exceeds"
        else:
            verdict = "cost_ok_other_unconfirmed" if others else "cost_ok_pending_notice"
        results.append(HousingSimItem(
            policy_id=p.id, name=p.name, rule=_rule_out(p, usable_rule(p.housing_cost_rule)), cost_check=cost,
            application_state=ev.state, reference_only=ev.state == "closed",
            eligibility=SimEligibility(match_status=status, needs_check_reasons=others), verdict=verdict))
    closed_note = ("모집이 마감된 정책은 지난 공고 기준으로 비교한 참고용이며, 다음 모집의 조건과 일정은 달라질 수 있어요. "
                   if any(r.reference_only for r in results) else "")
    return HousingSimResponse(results=results, no_rule_policies=no_rule, excluded=excluded,
                              contains_test_data=any(p.source == PolicySource.TEST for p in cands),
                              notice=closed_note + HousingSimResponse.model_fields["notice"].default)

