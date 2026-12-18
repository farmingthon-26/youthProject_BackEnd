from fastapi import APIRouter

from app.benefits import apply_benefits
from app.explain import add_explanations
from app.routers.policies import load_policies
from app.schemas import (
    BenefitCalc, CheckResult, CountedIn, MatchCheck, MatchedPolicy, MatchRequest, MatchResponse, MatchStatus, Policy,
)

router = APIRouter(prefix="/api/match", tags=["Match"])


def _evaluate(policy: Policy, req: MatchRequest) -> MatchedPolicy | None:
    """조건 불일치면 None(추천 제외), 아니면 eligible / needs_check 판정."""
    checks: list[MatchCheck] = []

    # 1) 나이 - 불일치 시 제외
    if policy.min_age is not None and req.age < policy.min_age:
        return None
    if policy.max_age is not None and req.age > policy.max_age:
        return None
    checks.append(MatchCheck(item="age", result=CheckResult.PASS, message="나이 조건 충족"))

    # 2) 지역 - 불일치 시 제외
    if policy.region not in ("전국", req.region):
        return None
    checks.append(MatchCheck(item="region", result=CheckResult.PASS, message="지역 조건 충족"))

    # 3) 현재 상태 - 제한이 있는데 해당 안 되면 제외
    if policy.eligible_statuses is not None and req.status not in policy.eligible_statuses:
        return None
    checks.append(MatchCheck(item="status", result=CheckResult.PASS, message="상태 조건 충족"))

    # 4) 소득 등 - 입력 정보가 없으므로 확정 불가
    reasons: list[str] = []
    if policy.income_condition:
        msg = f"소득·재산 조건 확인 필요: {policy.income_condition}"
        checks.append(MatchCheck(item="income", result=CheckResult.UNKNOWN, message=msg))
        reasons.append(msg)

    return MatchedPolicy(
        policy=policy,
        benefit_calc=BenefitCalc(type=None, amount=None, months=None, total_amount=None,
                                 is_maximum=False, counted_in=CountedIn.NONE, note=None),
        match_status=MatchStatus.NEEDS_CHECK if reasons else MatchStatus.ELIGIBLE,
        interest_match=(not req.interests) or policy.category in req.interests,
        checks=checks,
        needs_check_reasons=reasons,
    )


@router.post("", response_model=MatchResponse, summary="나이·지역·상태·관심분야 기반 정책 추천")
def match_policies(req: MatchRequest):
    results = [m for p in load_policies() if (m := _evaluate(p, req))]
    # 관심 분야 일치 → 신청 가능(eligible) 우선
    results.sort(key=lambda m: (not m.interest_match, m.match_status != MatchStatus.ELIGIBLE))
    summary = apply_benefits(results)
    explain_status, explain_error = add_explanations(results, req)
    return MatchResponse(
        total=len(results), items=results, benefit_summary=summary,
        explain_status=explain_status, explain_error=explain_error,
    )
