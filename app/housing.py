"""주거비 기준 판정 + 환산월세 계산 (전부 Python, 정수 원 단위는 Decimal로 정확히 계산).

- 기준은 Policy.housing_cost_rule(공고로 확인한 값, verified=true)만 사용한다. 없으면 시뮬레이션 대상이 아니다.
- 전환율은 공고에 적힌 값만 쓴다. 기본값은 없다.
- 환산월세 = 월세 + 보증금 x (연 전환율% / 100) / 12
- converted 규칙의 선택 항목 (공고에 있을 때만 설정):
    deposit_max : 보증금 상한 (항상 충족해야 함)
    rent_max    : 월세가 이 이하이면 환산 없이 충족 (넘을 때만 환산월세 상한 적용)
    truncate_unit: 입력 월세와 환산 합계액을 이 단위로 내림(절사)한 값으로 비교
- 비교는 반올림 없이 정확한 값으로 한다. 화면 표시용 환산월세만 올림(ceil)이다 (절사 규칙이 있으면 절사한 값).
- 주거비 충족은 '주거비 기준'만 충족한 것이며 신청 자격 충족이 아니다.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR

from app.schemas import HousingCostRule

MAX_DEPOSIT = 10_000_000_000
MAX_RENT = 100_000_000


@dataclass
class CostCheck:
    meets: bool | None  # None = 입력이 부족해 판정 불가
    converted_rent: int | None = None  # 표시용 (올림, 절사 규칙이 있으면 절사한 값)
    converted_rent_exact: str | None = None  # 절사 전 정확값
    limit: int | None = None
    over_by: int | None = None  # 기준 초과분(올림, 표시용). 충족이면 0
    hint: dict | None = None  # {"reduce_rent_by": int|None, "reduce_deposit_by": int|None}
    formula: str | None = None
    missing: list[str] | None = None
    rent_used: int | None = None  # 절사 규칙이 적용된 월세 (비교에 사용한 값)
    stage: str | None = None  # deposit_cap | basic_rent | converted | separate


def usable_rule(rule: HousingCostRule | None) -> HousingCostRule | None:
    """공고로 확인된(verified) 규칙만 사용한다."""
    return rule if rule is not None and rule.verified and rule.notice_url else None


def converted_rent(rent: int, deposit: int, rate_pct: float) -> Decimal:
    return Decimal(rent) + Decimal(deposit) * Decimal(str(rate_pct)) / Decimal(100) / Decimal(12)


def _ok(value: Decimal | int, limit: int, inclusive: bool) -> bool:
    return value <= limit if inclusive else value < limit


def _floor_unit(v: int, unit: int | None) -> int:
    return v if not unit else (v // unit) * unit


def _ceil(d: Decimal) -> int:
    return int(d.to_integral_value(rounding=ROUND_CEILING))


def _min_reduction(over: Decimal, inclusive: bool) -> int:
    """기준을 충족하려면 줄여야 하는 최소 정수 금액. inclusive: 줄인 값 <= 상한, 아니면 < 상한."""
    if inclusive:
        return _ceil(over)
    return int(over.to_integral_value(rounding=ROUND_FLOOR)) + 1


@dataclass
class _Result:
    meets: bool
    stage: str
    value: Decimal | None  # 환산월세 정확값 (converted 규칙, 입력이 있으면 항상 계산)
    value_cmp: Decimal | None  # 절사 적용 후 비교값
    rent_used: int
    over: Decimal  # 가장 큰 초과분 (충족이면 0)


def _evaluate(rule: HousingCostRule, deposit: int, rent: int) -> _Result:
    inc = rule.limit_inclusive
    rent_u = _floor_unit(rent, rule.truncate_unit)
    if rule.type == "separate":
        over = Decimal(0)
        ok = True
        for v, m in ((deposit, rule.deposit_max), (rent_u, rule.rent_max)):
            if m is not None and not _ok(v, m, inc):
                ok = False
                over = max(over, Decimal(v - m))
        return _Result(ok, "separate", None, None, rent_u, over)

    value = converted_rent(rent_u, deposit, rule.conversion_rate_pct)
    unit = rule.truncate_unit
    cmp_value = Decimal((int(value) // unit) * unit) if unit else value  # value >= 0 이므로 int()는 내림
    limit = rule.converted_rent_max
    if rule.deposit_max is not None and not _ok(deposit, rule.deposit_max, inc):
        return _Result(False, "deposit_cap", value, cmp_value, rent_u, Decimal(deposit - rule.deposit_max))
    if rule.rent_max is not None and _ok(rent_u, rule.rent_max, inc):
        return _Result(True, "basic_rent", value, cmp_value, rent_u, Decimal(0))
    ok = _ok(cmp_value, limit, inc)
    return _Result(ok, "converted", value, cmp_value, rent_u, Decimal(0) if ok else cmp_value - limit)


def _search_reduction(passes, current: int, step: int) -> int | None:
    """passes(줄인 뒤 금액)가 True가 되는 최소 감액(step의 배수, 이분 탐색). 0원까지 줄여도 안 되면 None."""
    if current <= 0 or not passes(0):
        return None
    lo, hi = 1, -(-current // step)  # k 범위: 1..ceil(current/step)
    while lo < hi:
        mid = (lo + hi) // 2
        if passes(max(current - mid * step, 0)):
            hi = mid
        else:
            lo = mid + 1
    return min(lo * step, current)


def check_cost(rule: HousingCostRule, deposit: int | None, rent: int | None) -> CostCheck:
    inc = rule.limit_inclusive
    if rule.type == "converted":
        formula = "월세 + 보증금 × 전환율(%) ÷ 100 ÷ 12"
        if rule.truncate_unit:
            formula += f" (월세와 합계액은 {rule.truncate_unit:,}원 미만 버림)"
        missing = [n for n, v in (("housing_deposit", deposit), ("housing_rent", rent)) if v is None]
        if missing:
            return CostCheck(None, limit=rule.converted_rent_max, formula=formula, missing=missing)
        r = _evaluate(rule, deposit, rent)
        shown = int(r.value_cmp) if rule.truncate_unit else _ceil(r.value)
        hint = None
        if not r.meets:
            hint = {
                "reduce_rent_by": _search_reduction(lambda x: _evaluate(rule, deposit, x).meets, rent, rule.truncate_unit or 1),
                "reduce_deposit_by": _search_reduction(lambda x: _evaluate(rule, x, rent).meets, deposit, 1),
            }
        over_by = 0 if r.meets else (_ceil(r.over) if r.stage == "deposit_cap" else max(_ceil(r.over), 0))
        return CostCheck(r.meets, shown, f"{r.value:.2f}", rule.converted_rent_max, over_by, hint, formula,
                         rent_used=r.rent_used, stage=r.stage)

    # separate: 보증금·월세 각각 상한. 상한이 있는 항목의 입력이 없으면 판정 불가
    need_fields = [(n, v, m) for n, v, m in (("housing_deposit", deposit, rule.deposit_max),
                                            ("housing_rent", rent, rule.rent_max)) if m is not None]
    missing = [n for n, v, _ in need_fields if v is None]
    if missing:
        return CostCheck(None, missing=missing)
    rent_u = _floor_unit(rent, rule.truncate_unit) if rent is not None else None
    meets = all(_ok(Decimal(_floor_unit(v, rule.truncate_unit) if n == "housing_rent" else v), m, inc)
                for n, v, m in need_fields)
    hint = {"reduce_rent_by": None, "reduce_deposit_by": None}
    over_total = 0
    for name, v, m in need_fields:
        used = rent_u if name == "housing_rent" else v
        if not _ok(Decimal(used), m, inc):
            need = _min_reduction(Decimal(used - m), inc)
            hint["reduce_deposit_by" if name == "housing_deposit" else "reduce_rent_by"] = need
            over_total = max(over_total, used - m)
    return CostCheck(meets, over_by=0 if meets else over_total, hint=None if meets else hint,
                     rent_used=rent_u, stage="separate")


def rule_source(policy_source: str) -> str:
    return "test" if policy_source == "test" else "verified"
