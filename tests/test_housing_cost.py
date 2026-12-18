"""환산월세·주거비 기준 계산: 경계값, 소수점, 힌트, 규칙 검증. (Decimal로 정확히 계산)"""
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.housing import check_cost, converted_rent, usable_rule
from app.schemas import HousingCostRule


def conv(limit=600_000, rate=6.0, inc=True, **kw):
    return HousingCostRule(type="converted", converted_rent_max=limit, conversion_rate_pct=rate, limit_inclusive=inc,
                           verified=True, notice_url="https://example.com/n", **kw)


def sep(dep=None, rent=None, inc=True):
    return HousingCostRule(type="separate", deposit_max=dep, rent_max=rent, limit_inclusive=inc, verified=True,
                           notice_url="https://example.com/n")


def test_previous_example_was_wrong_and_correct_value_is_591667():
    # 보증금 2천만 원 + 월세 50만 원, 연 5.5%: 50만 + 2천만 x 0.055 / 12 = 591,666.67 (이전 가상 예시 612,500은 오류)
    assert converted_rent(500_000, 20_000_000, 5.5) == Decimal("500000") + Decimal("91666.666666666666666666666667")
    c = check_cost(conv(600_000, 5.5), 20_000_000, 500_000)
    assert c.meets is True and c.converted_rent == 591_667 and c.converted_rent_exact == "591666.67" and c.over_by == 0 and c.hint is None


def test_exact_boundary_inclusive_and_exclusive():
    # 1천만 원 x 6% / 12 = 50,000 (정확히 나누어떨어짐). 월세 550,000 -> 환산월세 정확히 600,000
    assert check_cost(conv(inc=True), 10_000_000, 550_000).meets is True
    c = check_cost(conv(inc=False), 10_000_000, 550_000)
    assert c.meets is False and c.hint == {"reduce_rent_by": 1, "reduce_deposit_by": 1}  # '미만' 규칙은 같으면 미충족, 1원만 줄여도 충족
    assert check_cost(conv(inc=False), 10_000_000, 549_999).meets is True


def test_one_won_over_gives_exact_hints():
    c = check_cost(conv(), 10_000_000, 550_001)
    assert c.meets is False and c.over_by == 1
    assert c.hint == {"reduce_rent_by": 1, "reduce_deposit_by": 200}
    # 힌트대로 줄이면 정확히 충족
    assert check_cost(conv(), 10_000_000, 550_000).meets is True
    assert check_cost(conv(), 10_000_000 - 200, 550_001).meets is True
    assert check_cost(conv(), 10_000_000 - 199, 550_001).meets is False  # 199만 줄이면 아직 초과


def test_fractional_boundaries():
    # 환산월세 591,666.666...: 상한 591,667이면 충족, 591,666이면 초과(0.67원 초과 -> 올림해 1원)
    assert check_cost(conv(591_667, 5.5), 20_000_000, 500_000).meets is True
    c = check_cost(conv(591_666, 5.5), 20_000_000, 500_000)
    assert c.meets is False and c.over_by == 1 and c.hint["reduce_rent_by"] == 1
    assert check_cost(conv(591_666, 5.5), 20_000_000, 499_999).meets is True


def test_no_float_error_on_decimal_rates():
    # 3.3% x 3천만 원 / 12 = 82,500 정확히. float이면 오차가 날 수 있는 값
    assert check_cost(conv(600_000, 3.3), 30_000_000, 517_500).meets is True
    assert check_cost(conv(600_000, 3.3), 30_000_000, 517_501).meets is False


def test_zero_values_and_large_values():
    assert check_cost(conv(), 0, 0).meets is True and check_cost(conv(), 0, 600_000).meets is True
    assert check_cost(conv(), 0, 600_001).meets is False
    big = check_cost(conv(600_000, 5.5), 10_000_000_000, 0)  # 보증금 100억 -> 환산월세 약 4,583만 원
    assert big.meets is False and big.hint["reduce_rent_by"] is None  # 월세가 0이라 월세로는 해결 불가
    assert big.hint["reduce_deposit_by"] is not None
    assert check_cost(conv(600_000, 5.5), 10_000_000_000 - big.hint["reduce_deposit_by"], 0).meets is True


def test_deposit_hint_none_when_deposit_alone_cannot_fix():
    c = check_cost(conv(100_000, 6.0), 1_000_000, 200_000)  # 보증금 환산 5,000원 + 월세 20만 -> 월세가 문제
    assert c.meets is False and c.hint["reduce_deposit_by"] is None and c.hint["reduce_rent_by"] == 105_000


def test_missing_inputs_cannot_be_judged():
    c = check_cost(conv(), None, 500_000)
    assert c.meets is None and c.missing == ["housing_deposit"]
    assert check_cost(conv(), None, None).missing == ["housing_deposit", "housing_rent"]


def test_separate_limits():
    r = sep(dep=50_000_000, rent=500_000)
    assert check_cost(r, 50_000_000, 500_000).meets is True
    c = check_cost(r, 50_500_000, 550_000)
    assert c.meets is False and c.hint == {"reduce_rent_by": 50_000, "reduce_deposit_by": 500_000} and c.over_by == 500_000
    assert check_cost(sep(dep=50_000_000, rent=500_000, inc=False), 50_000_000, 1).meets is False
    # 상한이 없는 항목은 입력이 없어도 판정 가능
    assert check_cost(sep(dep=50_000_000), 40_000_000, None).meets is True
    assert check_cost(sep(rent=500_000), None, 400_000).meets is True
    assert check_cost(sep(rent=500_000), None, None).meets is None


def test_rule_validation_rejects_invented_values():
    with pytest.raises(ValidationError):
        HousingCostRule(type="converted", converted_rent_max=600_000)  # 전환율 없이는 규칙을 만들 수 없다 (기본값 없음)
    with pytest.raises(ValidationError):
        HousingCostRule(type="separate")
    with pytest.raises(ValidationError):
        HousingCostRule(type="separate", rent_max=1, verified=True)  # verified는 notice_url 필요
    with pytest.raises(ValidationError):
        HousingCostRule(type="converted", converted_rent_max=1, conversion_rate_pct=0)


def test_unverified_rule_is_not_used():
    r = HousingCostRule(type="separate", rent_max=1)
    assert usable_rule(r) is None and usable_rule(None) is None
    assert usable_rule(sep(rent=1)) is not None


# ---------- 서울시 청년월세지원 규칙 (보증금 상한 + 기본 월세 + 환산월세 합계 + 절사) ----------
def seoul():
    return HousingCostRule(type="converted", deposit_max=80_000_000, rent_max=600_000, converted_rent_max=900_000,
                           conversion_rate_pct=4.5, truncate_unit=10_000, verified=True, notice_url="https://example.com/n")


def test_seoul_official_faq_example():
    # 공식 FAQ: 5천만원 x 4.5% / 12 + 62만원 = 807,500원 -> 80만원(천원 단위 절사), 합산 90만원 이하라 신청 가능
    c = check_cost(seoul(), 50_000_000, 620_000)
    assert c.meets is True and c.stage == "converted" and c.converted_rent == 800_000
    assert c.converted_rent_exact == "807500.00" and c.rent_used == 620_000 and c.over_by == 0


def test_seoul_rent_input_is_truncated_like_official_faq():
    # 공식 FAQ: 월세 108,000원은 100,000원으로 입력
    assert check_cost(seoul(), 0, 108_000).rent_used == 100_000
    assert check_cost(seoul(), 50_000_000, 625_000).converted_rent == 800_000  # 625,000 -> 620,000 으로 입력
    assert check_cost(seoul(), 0, 609_999).rent_used == 600_000 and check_cost(seoul(), 0, 609_999).stage == "basic_rent"


def test_seoul_deposit_cap_boundary():
    assert check_cost(seoul(), 80_000_000, 600_000).meets is True and check_cost(seoul(), 80_000_000, 600_000).stage == "basic_rent"
    c = check_cost(seoul(), 80_000_001, 600_000)
    assert c.meets is False and c.stage == "deposit_cap" and c.over_by == 1
    assert c.hint == {"reduce_rent_by": None, "reduce_deposit_by": 1}  # 월세를 줄여도 보증금 상한은 해결되지 않음
    c = check_cost(seoul(), 80_000_001, 0)
    assert c.meets is False and c.hint["reduce_rent_by"] is None and c.hint["reduce_deposit_by"] == 1


def test_seoul_basic_rent_boundary_and_combined_limit():
    assert check_cost(seoul(), 80_000_000, 600_000).meets is True  # 월세 60만 이하는 환산 없이 충족 (보증금 8천만이면 합계 90만)
    c = check_cost(seoul(), 80_000_000, 610_000)  # 환산 30만 + 61만 = 91만 > 90만
    assert c.meets is False and c.stage == "converted" and c.converted_rent == 910_000 and c.over_by == 10_000
    assert c.hint["reduce_rent_by"] == 10_000  # 월세 60만 이하(기본 기준)로 낮추면 충족
    assert c.hint["reduce_deposit_by"] == 1  # 보증금을 1원만 줄여도 절사 후 합계가 90만원
    assert check_cost(seoul(), 0, 900_000).meets is True and check_cost(seoul(), 0, 910_000).meets is False


def test_seoul_truncation_boundary_of_total():
    # 월세 62만: 합계가 909,999.99...이면 절사 후 90만원(충족), 910,000.0025이면 91만원(초과)
    ok = check_cost(seoul(), 77_333_333, 620_000)
    assert ok.meets is True and ok.converted_rent == 900_000 and ok.converted_rent_exact == "910000.00"
    bad = check_cost(seoul(), 77_333_334, 620_000)
    assert bad.meets is False and bad.converted_rent == 910_000 and bad.converted_rent_exact == "910000.00"
    assert bad.hint["reduce_deposit_by"] == 1 and bad.hint["reduce_rent_by"] == 10_000  # 월세 61만이면 합계 900,000.0025 -> 절사 90만원


def test_seoul_missing_inputs():
    c = check_cost(seoul(), 50_000_000, None)
    assert c.meets is None and c.missing == ["housing_rent"]


def test_seoul_rule_matches_override_file():
    import json
    from app.config import POLICY_OVERRIDES_PATH
    rule = json.load(open(POLICY_OVERRIDES_PATH, encoding="utf-8"))["20261021005400214208"]["housing_cost_rule"]
    parsed = HousingCostRule.model_validate(rule)
    assert (parsed.deposit_max, parsed.rent_max, parsed.converted_rent_max, parsed.conversion_rate_pct, parsed.truncate_unit) \
        == (80_000_000, 600_000, 900_000, 4.5, 10_000)
