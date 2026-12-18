"""추천된 정책의 지원금 합산. 정책 데이터에 있는 구조화된 금액만 사용하고, 추정하지 않는다."""
from app.schemas import (
    BenefitCalc, BenefitSummary, BenefitTotals, BenefitType, ConflictGroup, CountedIn,
    ExcludedBenefit, MatchedPolicy, MatchStatus, Policy,
)


def _total_amount(p: Policy) -> int | None:
    if p.benefit_type is None or p.benefit_value is None:
        return None
    if p.benefit_type == BenefitType.ONE_TIME:
        return p.benefit_value
    return p.benefit_value * p.benefit_months if p.benefit_months else None


def policy_total_amount(p: Policy) -> int | None:
    """정책의 전체 기간 지원금(원). 금액이나 개월 수를 모르면 추정하지 않고 None."""
    return _total_amount(p)


def _conflict_groups(policies: list[Policy]) -> list[list[str]]:
    """추천 목록 안에서 서로 중복 수혜 불가로 선언된 정책들을 묶는다 (연결 요소)."""
    ids = {p.id for p in policies}
    adj: dict[str, set[str]] = {i: set() for i in ids}
    for p in policies:
        for other in p.exclusive_with or []:
            if other in ids and other != p.id:
                adj[p.id].add(other)
                adj[other].add(p.id)
    seen: set[str] = set()
    groups = []
    for start in sorted(ids):
        if start in seen or not adj[start]:
            continue
        stack, comp = [start], []
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            comp.append(n)
            stack.extend(adj[n] - seen)
        groups.append(sorted(comp))
    return groups


def _totals(items: list[tuple[MatchedPolicy, BenefitCalc]]) -> BenefitTotals:
    monthly = sum(c.amount for _, c in items if c.type == BenefitType.MONTHLY)
    one_time = sum(c.amount for _, c in items if c.type == BenefitType.ONE_TIME)
    totals = [c.total_amount for _, c in items]
    return BenefitTotals(
        policy_ids=[m.policy.id for m, _ in items],
        monthly_sum=monthly,
        one_time_sum=one_time,
        period_total=None if any(t is None for t in totals) else sum(totals),
    )


def apply_benefits(matched: list[MatchedPolicy]) -> BenefitSummary:
    policies = [m.policy for m in matched]
    groups = _conflict_groups(policies)
    in_conflict = {i for g in groups for i in g}

    excluded: list[ExcludedBenefit] = []
    confirmed: list[tuple[MatchedPolicy, BenefitCalc]] = []
    potential: list[tuple[MatchedPolicy, BenefitCalc]] = []

    for m in matched:
        p = m.policy
        counted, note = CountedIn.NONE, None
        if p.benefit_type is None or p.benefit_value is None:
            note = "지원금 금액 정보가 없어 합산에서 제외"
        elif p.id in in_conflict:
            note = "함께 추천된 정책과 중복 수혜 불가라 합산에서 제외 (하나를 선택해야 함)"
        elif p.exclusive_with is None:
            note = "중복 수혜 조건을 확인할 수 없어 합산에서 제외"
        else:
            counted = CountedIn.CONFIRMED if m.match_status == MatchStatus.ELIGIBLE else CountedIn.POTENTIAL
            if p.benefit_type == BenefitType.MONTHLY and not p.benefit_months:
                note = "지급 개월 수 정보가 없어 전체 기간 총액은 계산하지 않음"
            if p.benefit_is_maximum:
                note = (note + " / " if note else "") + "'최대' 금액 기준"

        calc = BenefitCalc(
            type=p.benefit_type, amount=p.benefit_value, months=p.benefit_months,
            total_amount=_total_amount(p), is_maximum=p.benefit_is_maximum,
            counted_in=counted, note=note,
        )
        m.benefit_calc = calc
        if counted == CountedIn.NONE:
            excluded.append(ExcludedBenefit(policy_id=p.id, reason=note))
        else:
            potential.append((m, calc))
            if counted == CountedIn.CONFIRMED:
                confirmed.append((m, calc))

    return BenefitSummary(
        confirmed=_totals(confirmed),
        potential=_totals(potential),
        conflicts=[
            ConflictGroup(policy_ids=g, message="서로 중복 수혜가 불가능한 정책입니다. 합산하지 않았습니다.")
            for g in groups
        ],
        excluded=excluded,
        includes_maximum_amounts=any(c.is_maximum for _, c in potential),
    )
