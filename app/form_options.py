"""입력 폼 정의 (학력·학적 상태, 관심 분야별 추가 조건 질문).

- 프론트는 GET /api/form-options 로 이 정의를 받아 버튼을 그린다 (코드/라벨 하드코딩 방지).
- 질문은 두 종류의 선택지를 가진다.
    fact(상황): 신청 자격 판정에 쓰이는 사실 (예: 월세 거주, 재직 중)
    want(희망): 원하는 지원 종류. 추천 순위에만 영향을 주고 신청 자격은 바꾸지 않는다.
- 같은 조건을 여러 분야에서 묻지 않도록 질문/옵션마다 show_for(표시할 관심 분야)를 가진다.
- 모든 질문은 선택 사항이다. 선택하지 않은 항목은 '해당 없음'이 아니라 '미확인'이다.
"""
import re
from dataclasses import dataclass

from app.regions import REGIONS
from app.schemas import EducationLevel as E, EnrollmentStatus as S, PolicyCategory, SupportTag

OTHER_CODE = "other"
OTHER_MAX_LEN = 50
CATEGORIES = [c.value for c in PolicyCategory]

# 학력 단계별로 선택할 수 있는 학적 상태 (그 외 조합은 422)
ENROLLMENT_BY_LEVEL: dict[E, list[S]] = {
    E.MIDDLE_OR_BELOW: [S.ENROLLED, S.GRADUATED, S.DROPPED],
    E.HIGH: [S.ENROLLED, S.EXPECTED, S.GRADUATED, S.DROPPED],
    E.COLLEGE: list(S),
    E.UNIVERSITY: list(S),
    E.MASTER: list(S),
    E.DOCTOR: list(S),
    E.OTHER: [],
}

EDUCATION_HINT = (
    "학력은 '가장 최근에 다니는(다닌) 학교'의 단계입니다. 재학·휴학 등 학적 상태는 그 학교 기준이며, "
    "'최종 졸업 학력'은 학적 상태를 '졸업'으로 선택했을 때만 확인할 수 있습니다."
)


@dataclass(frozen=True)
class Option:
    code: str
    label: str
    show_for: tuple[str, ...] | None = None  # None이면 질문의 show_for를 따른다
    aliases: tuple[str, ...] = ()  # '기타' 직접 입력이 이 값과 정확히 같을 때만 해당 옵션으로 인정


@dataclass(frozen=True)
class Question:
    id: str
    label: str
    select: str  # single | multi
    show_for: tuple[str, ...]
    options: tuple[Option, ...]
    allow_other: bool = True
    request_field: str = "answers"  # answers(answers[id]) | work_state(최상위 필드)
    show_when: tuple[tuple[str, tuple[str, ...]], ...] | None = None  # 다른 질문 답변에 따른 표시 조건 (하나라도 만족하면 표시)
    deprecated: bool = False  # 이전 화면 구성용. 새 화면은 대체 질문을 쓰고 서버는 하위 호환으로만 받는다


QUESTIONS: tuple[Question, ...] = (
    Question("work_state", "근로 형태는 어떤가요?", "single", ("일자리",), (
        Option("unemployed", "미취업", aliases=("무직",)),
        Option("parttime", "아르바이트", aliases=("알바", "단기근로")),
        Option("employed", "재직 중", aliases=("직장인", "회사원", "정규직", "계약직")),
        Option("freelancer", "프리랜서", aliases=("프리랜스",)),
    ), request_field="work_state"),
    Question("job_goal", "준비하고 있는 것이 있나요?", "single", ("일자리",), (
        Option("job_seeking", "취업 준비", aliases=("구직", "구직중")),
        Option("job_change", "이직 준비", aliases=("이직",)),
    ), deprecated=True),
    Question("housing_situation", "주거 상황은 어떤가요?", "single", ("주거",), (
        Option("independent_plan", "독립 예정"),
        Option("monthly_rent", "월세"),
        Option("jeonse", "전세"),
        Option("with_family", "가족과 거주"),
    ), allow_other=False),
    Question("housing_type", "어떤 형태로 살고 있나요?", "single", ("주거",), (
        Option("monthly_rent", "월세", aliases=("월세방",)),
        Option("jeonse", "전세"),
        Option("own", "자가", aliases=("자기집", "내집")),
        Option("dorm", "기숙사", aliases=("학교기숙사", "생활관")),
    ), deprecated=True),
    Question("family_cohabitation", "가족과 함께 살고 있나요?", "single", ("주거",), (
        Option("with_family", "가족과 함께", aliases=("가족동거", "부모님과", "부모님과함께")),
        Option("independent", "가족과 따로", aliases=("혼자", "자취", "1인가구")),
    ), deprecated=True),
    Question("housing_extra", "해당되는 것을 모두 골라주세요", "multi", ("주거",), (
        Option("homeless", "무주택", aliases=("무주택자",)),
        Option("independence", "독립 준비", aliases=("독립준비",)),
    )),
    Question("income_status", "소득이 있나요?", "single", ("금융", "주거"), (
        Option("has_income", "소득 있음"),
        Option("no_income", "소득 없음"),
        Option("unknown", "모름"),
    ), deprecated=True),
    Question("monthly_income", "월 소득은 어느 정도인가요?", "single", ("금융",), (
        Option("lt100", "100만 원 미만"),
        Option("100_200", "100~200만 원 미만"),
        Option("gte200", "200만 원 이상"),
        Option("unknown", "모름"),
    ), allow_other=False),
    Question("startup_stage", "창업 단계는 어디쯤인가요?", "single", ("창업",), (
        Option("prospective", "예비 창업자"),
        Option("early", "초기 창업자"),
    ), deprecated=True),
    Question("startup_status", "창업 상태는 어떤가요?", "single", ("창업",), (
        Option("prospective", "준비 중"),
        Option("operating", "사업 운영 중"),
        Option("closed", "폐업"),
    )),
    Question("business_age", "사업 기간은 어느 정도인가요?", "single", ("창업",), (
        Option("lt1", "1년 미만"),
        Option("1_3", "1~3년 미만"),
        Option("gte3", "3년 이상"),
    ), allow_other=False, show_when=(("startup_status", ("operating", "closed")),)),
    Question("wants", "도움받고 싶은 지원을 골라주세요", "multi", tuple(CATEGORIES), (
        Option(SupportTag.CERTIFICATE.value, "자격증 준비", ("교육",)),
        Option(SupportTag.LANGUAGE.value, "어학 공부", ("교육",)),
        Option(SupportTag.VOCATIONAL.value, "직업교육", ("교육",)),
        Option(SupportTag.SCHOLARSHIP.value, "장학금", ("교육",)),
        Option(SupportTag.ASSET.value, "자산형성", ("금융",)),
        Option(SupportTag.LOAN_INTEREST.value, "대출·이자 지원", ("금융",)),
        Option(SupportTag.LIVING_COST.value, "생활비", ("금융", "복지문화")),
        Option(SupportTag.TRANSPORT.value, "교통비", ("복지문화",)),
        Option(SupportTag.CULTURE.value, "문화생활", ("복지문화",)),
        Option(SupportTag.COUNSELING.value, "심리상담", ("복지문화",)),
        Option(SupportTag.STARTUP_EDU.value, "창업교육", ("창업",)),
        Option(SupportTag.STARTUP_FUND.value, "창업자금", ("창업",)),
    )),
)

# --- 5번 화면(기본 학력) ---
# 5번 선택은 '가능한 값의 집합'이다. 7번(추가 조건)에서 학업 상태를 답하면 집합이 좁혀진다.
EDUCATION_BASIC: dict[str, dict] = {
    "high_or_below": {"label": "고졸 이하", "levels": [E.MIDDLE_OR_BELOW, E.HIGH],
                      "statuses": [S.ENROLLED, S.EXPECTED, S.GRADUATED, S.DROPPED]},
    "univ_enrolled": {"label": "대학교 재학", "levels": [E.COLLEGE, E.UNIVERSITY],
                      "statuses": [S.ENROLLED, S.ON_LEAVE, S.EXPECTED]},
    "univ_graduated": {"label": "대학교 졸업", "levels": [E.COLLEGE, E.UNIVERSITY], "statuses": [S.GRADUATED]},
    "other": {"label": "기타", "levels": [e for e in E if e != E.OTHER], "statuses": list(S)},
}
EDUCATION_BASIC_CODES = list(EDUCATION_BASIC)
_BASIC_BY_LABEL = {normalize_text_label: code for code, v in EDUCATION_BASIC.items() if code != "other"
                   for normalize_text_label in [re.sub(r"[\s\-_·.,/]+", "", v["label"]).lower()]}

INTEREST_GROUPS = [
    {"id": "housing", "label": "주거", "categories": ["주거"]},
    {"id": "job", "label": "일자리", "categories": ["일자리", "창업"]},
    {"id": "education", "label": "교육·직업훈련", "categories": ["교육"]},
    {"id": "finance_welfare", "label": "금융·복지·문화", "categories": ["금융", "복지문화"]},
    {"id": "participation", "label": "참여·기반", "categories": ["참여기반"]},
    {"id": "all", "label": "전체 보기", "categories": []},
]

# 금액 입력 (요청의 amounts[id], 단위 원)
AMOUNT_QUESTIONS = (
    {"id": "housing_deposit", "label": "보증금", "step": 5_000_000, "max": 10_000_000_000,
     "show_when": {"housing_situation": ["independent_plan", "monthly_rent", "jeonse"]}},
    {"id": "housing_rent", "label": "월세", "step": 10_000, "max": 100_000_000,
     "show_when": {"housing_situation": ["independent_plan", "monthly_rent"]}},
)
AMOUNT_IDS = {a["id"] for a in AMOUNT_QUESTIONS}

# 속성 질문 (요청의 attributes[code] = yes|no|unknown). 정책이 요구할 때만 묻는다 (follow_ups)
ATTRIBUTE_NAMES = {
    "sme": "중소기업", "female": "여성", "basic_livelihood": "기초생활수급자", "single_parent": "한부모가정",
    "disabled": "장애인", "farmer": "농업인", "soldier": "군인", "local_talent": "지역인재",
}
ATTRIBUTE_LABELS = {
    "sme": "중소기업에 재직 중인가요?", "female": "여성인가요?", "basic_livelihood": "기초생활수급 대상인가요?",
    "single_parent": "한부모가정인가요?", "disabled": "장애가 있나요?", "farmer": "농업인(영농 종사자)인가요?",
    "soldier": "군인(군 복무 중)인가요?", "local_talent": "지역인재에 해당하나요?",
}

QUESTION_BY_ID: dict[str, Question] = {q.id: q for q in QUESTIONS}
OPTION_LABELS: dict[str, dict[str, str]] = {q.id: {o.code: o.label for o in q.options} for q in QUESTIONS}
WANT_LABELS: dict[str, str] = OPTION_LABELS["wants"]

# 서로 양립할 수 없는 선택 (질문ID, 코드) 쌍. 프론트는 비활성화하고 서버는 422로 거부한다.
CONFLICTS: tuple[tuple[tuple[str, str], tuple[str, str]], ...] = (
    (("housing_type", "own"), ("housing_extra", "homeless")),  # 자가 거주 ↔ 무주택
    (("work_state", "unemployed"), ("job_goal", "job_change")),  # 미취업 ↔ 이직 준비
)

# 사용자 입력에서 '희망'(순위용)으로만 쓰는 코드
def wants_from_answers(answers: dict[str, list[str]]) -> set[str]:
    wants = set(answers.get("wants", []))
    if "independence" in answers.get("housing_extra", []) or "independent_plan" in answers.get("housing_situation", []):
        wants.add(SupportTag.INDEPENDENCE.value)
    return wants


def normalize_text(text: str) -> str:
    """직접 입력 비교용 정규화 (공백·구두점 제거, 소문자)."""
    return re.sub(r"[\s\-_·.,/]+", "", text).lower()


def clean_other_text(text: str) -> str:
    """제어문자 제거, 공백 정리, 최대 길이 제한."""
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def resolve_basic_other(text: str) -> str | None:
    """education_basic '기타' 입력이 5번 보기 라벨과 정확히 같을 때만 그 코드를 돌려준다 (대학원 등은 해석하지 않음)."""
    return _BASIC_BY_LABEL.get(normalize_text(text)) if text else None


def resolve_other(question_id: str, text: str) -> str | None:
    """'기타' 입력이 해당 질문의 옵션 라벨/별칭과 정확히 같을 때만 그 코드를 돌려준다. 그 외에는 None(해석 불가)."""
    q = QUESTION_BY_ID[question_id]
    key = normalize_text(text)
    if not key:
        return None
    for o in q.options:
        if key == normalize_text(o.label) or key in {normalize_text(a) for a in o.aliases}:
            return o.code
    return None


def validate_answers(answers: dict[str, list[str]], others: dict[str, str]) -> tuple[dict[str, list[str]], dict[str, str]]:
    """answers/others 검증 후 정리된 값을 돌려준다. 잘못된 값은 ValueError."""
    clean: dict[str, list[str]] = {}
    for qid, codes in answers.items():
        q = QUESTION_BY_ID.get(qid)
        if q is None:
            raise ValueError(f"알 수 없는 질문입니다: {qid}")
        valid = {o.code for o in q.options} | ({OTHER_CODE} if q.allow_other else set())
        uniq = list(dict.fromkeys(codes))
        bad = [c for c in uniq if c not in valid]
        if bad:
            raise ValueError(f"'{qid}'에 없는 선택지입니다: {bad}. 가능한 값: {sorted(valid)}")
        if q.select == "single" and len(uniq) > 1:
            raise ValueError(f"'{qid}'는 하나만 선택할 수 있습니다.")
        clean[qid] = uniq

    for (qa, ca), (qb, cb) in CONFLICTS:
        if ca in clean.get(qa, []) and cb in clean.get(qb, []):
            raise ValueError(f"함께 선택할 수 없는 항목입니다: {qa}={ca}, {qb}={cb}")

    clean_others: dict[str, str] = {}
    for qid, text in others.items():
        if qid not in ("education_level", "education_basic") and qid not in QUESTION_BY_ID:
            raise ValueError(f"알 수 없는 질문입니다: {qid}")
        if qid not in ("education_level", "education_basic") and OTHER_CODE not in clean.get(qid, []):
            raise ValueError(f"'{qid}'에서 '기타'를 선택했을 때만 직접 입력을 보낼 수 있습니다.")
        text = clean_other_text(text)
        if len(text) > OTHER_MAX_LEN:
            raise ValueError(f"직접 입력은 {OTHER_MAX_LEN}자 이하여야 합니다.")
        if text:
            clean_others[qid] = text
    return clean, clean_others


def _question_out(q: Question) -> dict:
    return {
        "id": q.id, "label": q.label, "type": "choice", "select": q.select, "show_for": list(q.show_for),
        "allow_other": q.allow_other, "allow_unknown": True, "deprecated": q.deprecated,
        "request_field": q.request_field, "show_when": {k: list(v) for k, v in q.show_when} if q.show_when else None,
        "options_by": None, "unit": None, "step": None, "max": None,
        "options": [{"code": o.code, "label": o.label, "show_for": list(o.show_for) if o.show_for else None}
                    for o in q.options],
    }


def _enrollment_question() -> dict:
    labels = {s.value: s.value for s in S}
    return {
        "id": "enrollment_status", "label": "학업 상태는 어떤가요?", "type": "choice", "select": "single",
        "show_for": ["일자리", "교육"], "allow_other": False, "allow_unknown": True, "deprecated": False,
        "request_field": "enrollment_status",
        "show_when": {"education_basic": ["high_or_below", "univ_enrolled", "other"]},  # 대학교 졸업이면 이미 졸업이라 묻지 않음
        "options_by": {"education_basic": {k: [s.value for s in v["statuses"]] for k, v in EDUCATION_BASIC.items()
                                           if k != "univ_graduated"}},
        "unit": None, "step": None, "max": None,
        "options": [{"code": v, "label": v, "show_for": None} for v in labels],
    }


def _amount_out(a: dict) -> dict:
    return {
        "id": a["id"], "label": a["label"], "type": "amount", "select": "single", "show_for": ["주거"],
        "allow_other": False, "allow_unknown": True, "deprecated": False, "request_field": "amounts",
        "show_when": a["show_when"], "options_by": None, "unit": "KRW", "step": a["step"], "max": a["max"], "options": [],
    }


def build_form_options() -> dict:
    return {
        "categories": CATEGORIES,
        "interest_groups": INTEREST_GROUPS,
        "regions": REGIONS,
        "education_basic": {
            "label": "학력", "request_field": "education_basic", "allow_other": True, "other_field": "others.education_basic",
            "options": [{"code": c, "label": v["label"]} for c, v in EDUCATION_BASIC.items()],
            "hint": "기본 학력만 묻고, 재학·휴학·졸업예정 같은 세부 상태는 추가 조건에서 (선택으로) 묻습니다. 대학원은 '기타'로 입력합니다.",
        },
        "education_levels": [e.value for e in E],
        "enrollment_by_level": {lvl.value: [s.value for s in sts] for lvl, sts in ENROLLMENT_BY_LEVEL.items()},
        "education_hint": EDUCATION_HINT,
        "other_code": OTHER_CODE,
        "other_max_length": OTHER_MAX_LEN,
        "district": {"request_fields": ["district", "district_code"],
                     "note": "시군구는 선택입니다. 정확히 매칭하지 못하면 '세부 지역 확인 필요'로 표시하고 자격을 판정하지 않습니다."},
        "questions": [_question_out(q) for q in QUESTIONS] + [_enrollment_question()] + [_amount_out(a) for a in AMOUNT_QUESTIONS],
        "attribute_questions": [{"code": c, "label": t} for c, t in ATTRIBUTE_LABELS.items()],
        "conflicts": [
            {"a": {"question_id": a[0], "code": a[1]}, "b": {"question_id": b[0], "code": b[1]}}
            for a, b in CONFLICTS
        ],
    }
