import pytest

from app import form_options as fo
from app.regions import REGIONS


@pytest.fixture
def opts(client):
    r = client.get("/api/form-options")
    assert r.status_code == 200
    return r.json()


def test_basic_lists(opts):
    assert opts["categories"] == ["일자리", "주거", "교육", "금융", "복지문화", "창업", "참여기반"]
    assert opts["regions"] == REGIONS and len(opts["regions"]) == 18 and "전남광주" in opts["regions"]
    assert opts["education_levels"] == ["중학교 이하", "고등학교", "전문대학교", "4년제 대학교", "대학원 석사", "대학원 박사", "기타"]
    assert opts["other_code"] == "other" and opts["other_max_length"] == 50


def test_enrollment_by_level(opts):
    e = opts["enrollment_by_level"]
    assert e["중학교 이하"] == ["재학", "졸업", "중퇴"]
    assert e["고등학교"] == ["재학", "졸업예정", "졸업", "중퇴"]
    for lvl in ("전문대학교", "4년제 대학교", "대학원 석사", "대학원 박사"):
        assert e[lvl] == ["재학", "휴학", "졸업예정", "수료", "졸업", "중퇴"]
    assert e["기타"] == []


def test_education_hint_separates_current_and_final(opts):
    assert "가장 최근" in opts["education_hint"] and "최종 졸업 학력" in opts["education_hint"]


def test_questions_are_well_formed(opts):
    qs = opts["questions"]
    assert len({q["id"] for q in qs}) == len(qs)
    for q in qs:
        assert q["select"] in ("single", "multi") and isinstance(q["allow_other"], bool)
        assert set(q["show_for"]) <= set(opts["categories"]) and q["show_for"]
        codes = [o["code"] for o in q["options"]]
        assert len(codes) == len(set(codes)) and fo.OTHER_CODE not in codes  # 기타는 서버가 공통으로 붙임
        for o in q["options"]:
            assert o["show_for"] is None or set(o["show_for"]) <= set(opts["categories"])


def test_shared_conditions_are_asked_once(opts):
    """여러 분야에서 같은 조건을 중복해서 묻지 않는다: 생활비/소득은 각각 한 번만 정의된다."""
    all_codes = [(q["id"], o["code"]) for q in opts["questions"] for o in q["options"]]
    assert len(all_codes) == len(set(all_codes))
    wants = next(q for q in opts["questions"] if q["id"] == "wants")
    living = [o for o in wants["options"] if o["label"] == "생활비"]
    assert len(living) == 1 and set(living[0]["show_for"]) == {"금융", "복지문화"}
    income = [q for q in opts["questions"] if q["id"] == "income_status"]
    assert len(income) == 1 and set(income[0]["show_for"]) == {"금융", "주거"}
    assert sum(1 for _, c in all_codes if c == "living_cost") == 1


def test_income_options_are_has_none_unknown(opts):
    q = next(q for q in opts["questions"] if q["id"] == "income_status")
    assert [o["label"] for o in q["options"]] == ["소득 있음", "소득 없음", "모름"]


def test_housing_type_and_family_cohabitation_are_separate(opts):
    ids = {q["id"] for q in opts["questions"]}
    assert {"housing_type", "family_cohabitation"} <= ids
    housing = next(q for q in opts["questions"] if q["id"] == "housing_type")
    family = next(q for q in opts["questions"] if q["id"] == "family_cohabitation")
    assert {o["label"] for o in housing["options"]} == {"월세", "전세", "자가", "기숙사"}
    assert {o["label"] for o in family["options"]} == {"가족과 함께", "가족과 따로"}
    assert housing["select"] == family["select"] == "single"


def test_single_vs_multi_selection(opts):
    sel = {q["id"]: q["select"] for q in opts["questions"]}
    assert sel["work_state"] == "single" and sel["housing_type"] == "single" and sel["startup_stage"] == "single"
    assert sel["wants"] == "multi" and sel["housing_extra"] == "multi"


def test_conflicts_reference_existing_options(opts):
    codes = {(q["id"], o["code"]) for q in opts["questions"] for o in q["options"]}
    assert opts["conflicts"]
    for c in opts["conflicts"]:
        assert (c["a"]["question_id"], c["a"]["code"]) in codes and (c["b"]["question_id"], c["b"]["code"]) in codes


def test_wants_codes_match_support_tags():
    from app.schemas import SupportTag
    tags = {t.value for t in SupportTag}
    wants = {o.code for o in fo.QUESTION_BY_ID["wants"].options}
    assert wants <= tags


# ---- '기타' 직접 입력 해석: 라벨/별칭과 정확히 같을 때만 ----
@pytest.mark.parametrize("text,expected", [
    ("월세방", "monthly_rent"), (" 월 세 ", "monthly_rent"), ("월세", "monthly_rent"),
    ("고시원", None), ("월세 비슷한 거", None), ("", None),
])
def test_resolve_other_exact_only(text, expected):
    assert fo.resolve_other("housing_type", text) == expected


def test_clean_other_text_removes_control_chars():
    assert fo.clean_other_text("고시원\x00\n  살아요\t") == "고시원 살아요"
