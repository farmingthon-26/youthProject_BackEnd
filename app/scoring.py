"""맞춤 정책 추천: 신청 자격 판정(3상태) + 순위 점수. 전부 Python으로 계산하며 AI는 관여하지 않는다.

[자격 판정] 조건마다 통과(PASS) / 미확인(UNKNOWN) / 불일치(FAIL).
  - FAIL이면 추천에서 제외한다. 단, 구조화되고 공고로 검증된(conditions_verified) 조건만 FAIL이 될 수 있다.
    (나이·지역·신청 기간은 값 자체가 명확하므로 검증 여부와 무관하게 제외 근거가 된다.)
  - 사용자가 답하지 않았거나 해석할 수 없는 입력은 FAIL이 아니라 UNKNOWN(추가 확인 필요)이다.
  - '원하는 지원(희망)'은 자격 판정에 전혀 쓰이지 않고 순위에만 영향을 준다.
  - 소득 조건은 정확한 자격을 판정할 수 없으므로 정책에 소득 조건이 있으면 항상 UNKNOWN이다.

[순위 점수]  점수 = 확신도 P × 관련도 R × 긴급도 U
  P = 0.8 ^ (미확인 조건 수)                      # 자격 정보 결측은 보수적으로 할인
  R = 0.35·Fit + 0.35·Relevance + 0.30·Value     # 관련도 정보 결측은 중립(해당 항을 빼고 재정규화)
  U = 1.15 (마감 14일 이내) / 1.0
  가중치와 할인율은 초기 가정값이며 tests/test_recommend_scoring.py 의 민감도 테스트로 안정성을 확인한다.
"""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from datetime import date
from enum import Enum

from app import form_options as fo
from app.regions import is_reorg_pair
from app.benefits import policy_total_amount
from app.housing import check_cost, usable_rule
from app.schemas import (
    EducationLevel, EnrollmentStatus, MatchStatus, Policy, PolicyCategory, UNKNOWN_REGION, UserStatus,
)

W_FIT, W_REL, W_VALUE = 0.35, 0.35, 0.30
UNKNOWN_DISCOUNT = 0.8
URGENT_DAYS = 14
URGENT_BOOST = 1.15
OFF_INTEREST = 0.3  # 관심 분야/희망과 맞지 않을 때의 관련도 (완전히 0으로 만들지 않음)

_CHECK_SUFFIX = " ('기타'로 입력한 내용은 자동 반영하기 어려워 미확인으로 처리했어요)"


class Tri(str, Enum):
    PASS = "pass"
    UNKNOWN = "unknown"
    FAIL = "fail"


@dataclass
class Cond:
    item: str
    tri: Tri
    message: str  # 사용자 화면용 (사용자 입력 값이 섞일 수 있음)
    ai_message: str  # 외부 AI에 전달해도 되는 일반 문구 (사용자 정보 없음)
    explicit: bool = False  # 정책이 이 조건을 명시적으로 제한하는가 (Fit 계산용)
    fit_text: str | None = None  # PASS일 때 사용자에게 보여줄 일치 문구


@dataclass
class Profile:
    age: int
    region: str
    interests: set[PolicyCategory] = field(default_factory=set)
    education_level: EducationLevel | None = None
    enrollment_status: EnrollmentStatus | None = None
    status_legacy: UserStatus | None = None
    education_basic: str | None = None
    education_levels: set[EducationLevel] = field(default_factory=set)  # 학교 단계 후보 (비어 있으면 전체=미확인)
    enrollment_candidates: set[EnrollmentStatus] = field(default_factory=set)  # 학업 상태 후보 (비어 있으면 전체=미확인)
    amounts: dict[str, int] = field(default_factory=dict)
    district: str | None = None
    district_code: str | None = None
    attributes: dict[str, str] = field(default_factory=dict)
    answers: dict[str, set[str]] = field(default_factory=dict)  # 해석된 코드만 (기타/모름 제외)
    wants: set[str] = field(default_factory=set)
    other_keywords: list[str] = field(default_factory=list)
    unresolved: list[tuple[str, str, str]] = field(default_factory=list)  # (질문ID, 입력, 안내)
    unresolved_ids: set[str] = field(default_factory=set)

    def one(self, qid: str) -> str | None:
        vals = self.answers.get(qid)
        return next(iter(vals)) if vals else None

    def has(self, qid: str, code: str) -> bool:
        return code in self.answers.get(qid, set())


_ALL_LEVELS = {e for e in EducationLevel if e != EducationLevel.OTHER}
_ALL_STATUSES = set(EnrollmentStatus)


def _levels(pr: Profile) -> set[EducationLevel]:
    return pr.education_levels or set(_ALL_LEVELS)


def _statuses(pr: Profile) -> set[EnrollmentStatus]:
    return pr.enrollment_candidates or set(_ALL_STATUSES)


def build_profile(req) -> Profile:
    """RecommendRequest → Profile. '기타' 직접 입력은 옵션 라벨/별칭과 정확히 같을 때만 해석하고, 그 외는 미확인으로 둔다."""
    basic = getattr(req, "education_basic", None)
    work_state = getattr(req, "work_state", None)
    # 새 입력(education_basic/work_state)이 있으면 legacy status는 쓰지 않는다 (새 필드 우선). status만 오면 기존처럼 엄격 적용
    legacy = req.status if (basic is None and work_state is None) else None
    pr = Profile(
        age=req.age, region=req.region, interests=set(req.interests),
        education_level=req.education_level, enrollment_status=req.enrollment_status, status_legacy=legacy,
        education_basic=basic, amounts=dict(getattr(req, "amounts", {}) or {}),
        district=getattr(req, "district", None), district_code=getattr(req, "district_code", None),
        attributes=dict(getattr(req, "attributes", {}) or {}),
    )
    # 학력·학업 상태는 '가능한 값의 집합'으로 관리한다. 답할수록 집합이 좁혀진다.
    eff = basic
    if basic == "other":
        text = req.others.get("education_basic", "")
        eff = fo.resolve_basic_other(text) or "other"
        if text and eff == "other":
            pr.unresolved.append(("education_basic", text, "학력을 '기타'로 입력해 자동 반영하기 어려워 미확인으로 처리했어요."))
            pr.unresolved_ids.add("education_basic")
    if eff is not None:
        spec = fo.EDUCATION_BASIC[eff]
        pr.education_levels, pr.enrollment_candidates = set(spec["levels"]), set(spec["statuses"])
    if req.education_level is not None and req.education_level != EducationLevel.OTHER:
        pr.education_levels = {req.education_level}
    if req.enrollment_status is not None:
        pr.enrollment_candidates = {req.enrollment_status}
    for qid, codes in req.answers.items():
        resolved = {c for c in codes if c != fo.OTHER_CODE}
        if qid == "income_status":
            resolved.discard("unknown")  # '모름'은 답하지 않은 것과 같다
        if fo.OTHER_CODE in codes:
            text = req.others.get(qid, "")
            code = fo.resolve_other(qid, text) if text else None
            if code:
                resolved.add(code)
            elif qid == "wants" and text:
                if len(text) >= 2:
                    pr.other_keywords.append(text)
                pr.unresolved.append((qid, text, "'기타'로 입력한 지원은 정책 설명에 같은 단어가 있을 때만 순위에 반영돼요. 신청 자격 판단에는 쓰이지 않아요."))
                pr.unresolved_ids.add(qid)
            else:
                msg = ("'기타'로 입력한 내용은 자동 반영하기 어려워 미확인으로 처리했어요." if text
                       else "'기타'를 선택했지만 내용이 없어 미확인으로 처리했어요.")
                pr.unresolved.append((qid, text, msg))
                pr.unresolved_ids.add(qid)
        if resolved:
            pr.answers[qid] = resolved
    if req.education_level == EducationLevel.OTHER and req.others.get("education_level"):
        pr.unresolved.append(("education_level", req.others["education_level"],
                              "학력을 '기타'로 입력해 자동 반영하기 어려워 미확인으로 처리했어요."))
        pr.unresolved_ids.add("education_level")
    # 화면 확정안의 복합 질문을 기존 판정 조건으로 풀어 쓴다 (사용자가 답한 값만, 이미 있는 값은 덮어쓰지 않음)
    sit = pr.one("housing_situation")
    if sit in ("monthly_rent", "jeonse"):
        pr.answers.setdefault("housing_type", {sit})
    elif sit == "with_family":
        pr.answers.setdefault("family_cohabitation", {"with_family"})
    if pr.one("startup_status") == "prospective":
        pr.answers.setdefault("startup_stage", {"prospective"})
    pr.wants = fo.wants_from_answers(pr.answers)
    return pr


def derive_status_tri(pr: Profile) -> dict[UserStatus, Tri]:
    """학적·일자리 답변에서 UserStatus별 통과/미확인/불일치를 유도한다. 모호한 건 전부 UNKNOWN."""
    tri = {s: Tri.UNKNOWN for s in UserStatus}
    if pr.status_legacy is not None:  # 레거시: /api/match와 동일하게 엄격 적용
        return {s: (Tri.PASS if s == pr.status_legacy else Tri.FAIL) for s in UserStatus}
    sts = _statuses(pr)
    if sts <= {EnrollmentStatus.ENROLLED}:
        tri[UserStatus.STUDENT] = Tri.PASS
    elif sts <= {EnrollmentStatus.GRADUATED, EnrollmentStatus.DROPPED}:
        tri[UserStatus.STUDENT] = Tri.FAIL
    # 휴학·졸업예정·수료는 공고마다 학생 포함 여부가 달라 UNKNOWN으로 둔다
    if pr.has("work_state", "employed") or pr.has("job_goal", "job_change"):
        tri[UserStatus.EMPLOYED] = Tri.PASS
    if pr.has("work_state", "unemployed") or pr.has("job_goal", "job_seeking"):
        tri[UserStatus.JOB_SEEKER] = Tri.PASS
    if pr.has("startup_stage", "prospective"):
        tri[UserStatus.FOUNDER_PREP] = Tri.PASS
    return tri


# ---------- 조건별 판정 ----------
def _suffix(pr: Profile, *qids: str) -> str:
    return _CHECK_SUFFIX if any(q in pr.unresolved_ids for q in qids) else ""


def _mismatch(p: Policy, pr: Profile, strict: bool = False) -> Tri:
    """구조화 조건 불일치: 공고로 검증된 정책(또는 사용자가 레거시 status를 직접 보낸 경우)만 FAIL."""
    return Tri.FAIL if (p.conditions_verified or strict) else Tri.UNKNOWN


def _age(p: Policy, pr: Profile) -> Cond:
    lo, hi = p.min_age, p.max_age
    if lo is None and hi is None:
        if p.conditions_verified:
            return Cond("age", Tri.PASS, "나이 제한 없음", "나이 제한 없음")
        return Cond("age", Tri.UNKNOWN, "연령 조건은 공고에서 확인해야 해요", "연령 조건 확인 필요")
    if (lo is not None and pr.age < lo) or (hi is not None and pr.age > hi):
        return Cond("age", Tri.FAIL, "나이 조건 불일치", "나이 조건 불일치")
    if p.max_age_basic is not None and pr.age > p.max_age_basic:  # 기본 연령 초과: 예외(병역 등) 해당 여부를 알 수 없으므로 충족으로 보지 않는다
        return Cond("age", Tri.UNKNOWN, f"기본 연령(만 {p.max_age_basic}세 이하)을 넘어요. 병역 이행 등 연장 대상인지 공고에서 확인해야 해요",
                    "연령 조건 확인 필요", explicit=True)
    return Cond("age", Tri.PASS, "나이 조건 충족", "나이 조건 충족", fit_text="나이 조건에 맞아요")


def _region(p: Policy, pr: Profile) -> list[Cond]:
    out: list[Cond] = []
    if p.region == UNKNOWN_REGION:
        out.append(Cond("region", Tri.UNKNOWN, "지역 조건은 공고에서 확인해야 해요", "지역 조건 확인 필요"))
    elif p.region == "전국":
        out.append(Cond("region", Tri.PASS, "전국 대상", "전국 대상"))
    elif pr.region == p.region or pr.region in p.extra_regions:
        out.append(Cond("region", Tri.PASS, "지역 조건 충족", "지역 조건 충족", explicit=True,
                        fit_text=f"거주 지역({pr.region}) 조건에 맞아요"))
    elif is_reorg_pair(pr.region, [p.region, *p.extra_regions]):  # 광주·전남 개편 전후: 적용 여부를 단정할 수 없음
        return [Cond("region", Tri.UNKNOWN, f"광주·전남 개편 전후 지역({pr.region} ↔ 정책 지역)이라 신청 자격을 공고에서 확인해야 해요",
                     "지역 조건 확인 필요")]
    else:
        return [Cond("region", Tri.FAIL, "지역 조건 불일치", "지역 조건 불일치")]
    if p.sigungu_codes and pr.district_code and pr.district_code in p.sigungu_codes and p.region not in ("전국", UNKNOWN_REGION):
        out.append(Cond("sub_region", Tri.PASS, "세부 지역(시군구) 조건 충족", "세부 지역 조건 충족", explicit=True,
                        fit_text="거주 시군구 조건에 맞아요"))
    elif p.sub_region:
        out.append(Cond("sub_region", Tri.UNKNOWN,
                        f"세부 지역(시군구) 조건은 공고에서 확인해야 해요: {p.sub_region}", "세부 지역 조건 확인 필요"))
    return out


def _status(p: Policy, pr: Profile, tri: dict[UserStatus, Tri]) -> list[Cond]:
    if not p.eligible_statuses:
        return []
    states = [tri.get(s, Tri.UNKNOWN) for s in p.eligible_statuses]
    names = "/".join(s.value for s in p.eligible_statuses)
    if Tri.PASS in states:
        return [Cond("status", Tri.PASS, "상태 조건 충족", "현재 상태 조건 충족", explicit=True,
                     fit_text="현재 상태가 신청 대상에 포함돼요")]
    if all(s == Tri.FAIL for s in states) and (pr.status_legacy is not None or p.conditions_verified):
        return [Cond("status", Tri.FAIL, "상태 조건 불일치", "현재 상태 조건 불일치", explicit=True)]
    msg = f"현재 상태(학업·일자리) 조건은 확인이 필요해요 (대상: {names})" + _suffix(pr, "work_state", "job_goal", "startup_stage")
    return [Cond("status", Tri.UNKNOWN, msg, "현재 상태 조건 확인 필요", explicit=True)]


def _combine(item: str, parts: list[Tri], msgs: list[str], ai_msg: str, pass_ai: str, fit_text: str) -> Cond:
    if Tri.FAIL in parts:
        return Cond(item, Tri.FAIL, "조건 불일치", ai_msg, explicit=True)
    if Tri.UNKNOWN in parts:
        return Cond(item, Tri.UNKNOWN, " / ".join(m for m in msgs if m), ai_msg, explicit=True)
    return Cond(item, Tri.PASS, "조건 충족", pass_ai, explicit=True, fit_text=fit_text)


def _set_tri(user: set, allowed, p: Policy, pr: Profile) -> Tri:
    """사용자 후보 집합 vs 정책 허용 집합. 부분집합=통과 / 일부 겹침=미확인 / 안 겹침=불일치(검증된 정책만 FAIL)."""
    allowed = set(allowed)
    if user <= allowed:
        return Tri.PASS
    if user & allowed:
        return Tri.UNKNOWN
    return _mismatch(p, pr)


def _education(p: Policy, pr: Profile) -> list[Cond]:
    out: list[Cond] = []
    levels, statuses = _levels(pr), _statuses(pr)
    other_note = " ('기타'로 입력한 학력은 자동 반영하기 어려워요)" if "education_basic" in pr.unresolved_ids or "education_level" in pr.unresolved_ids else ""

    if p.education_levels is not None or p.enrollment_statuses is not None:
        parts: list[Tri] = []
        msgs: list[str] = []
        if p.education_levels is not None:
            t = _set_tri(levels, p.education_levels, p, pr)
            parts.append(t)
            if t == Tri.UNKNOWN and levels & set(p.education_levels):
                msgs.append("학력 조건은 확인이 필요해요" + other_note)
            elif t != Tri.PASS:
                msgs.append("학교 단계 조건은 공고에서 확인해야 해요")
        if p.enrollment_statuses is not None:
            t = _set_tri(statuses, p.enrollment_statuses, p, pr)
            parts.append(t)
            if t == Tri.UNKNOWN:
                msgs.append("학적 상태(재학·휴학 등) 조건은 확인이 필요해요")
            elif t != Tri.PASS:
                msgs.append("학적 상태 조건은 공고에서 확인해야 해요")
        out.append(_combine("education", parts, msgs, "학력·학적 조건 확인 필요", "학력·학적 조건 충족",
                            "학력·학적 조건에 맞아요"))

    if p.graduated_levels is not None:
        if statuses == {EnrollmentStatus.GRADUATED}:
            t = _set_tri(levels, p.graduated_levels, p, pr)
            if t == Tri.PASS:
                out.append(Cond("graduation", Tri.PASS, "졸업 학력 조건 충족", "졸업 학력 조건 충족", explicit=True,
                                fit_text="졸업 학력 조건에 맞아요"))
            else:
                out.append(Cond("graduation", t, "졸업 학력 조건은 공고에서 확인해야 해요",
                                "졸업 학력 조건 확인 필요", explicit=True))
        else:
            out.append(Cond(
                "graduation", Tri.UNKNOWN,
                "최종 졸업 학력 조건이에요. 지금 다니는 학교와 다른 기준이라, 학적 상태를 '졸업'으로 입력해야 확인할 수 있어요",
                "최종 졸업 학력 조건 확인 필요", explicit=True))
    return out


def _housing_cost(p: Policy, pr: Profile) -> list[Cond]:
    """공고로 확인된 주거비 기준이 있는 정책만. 주거비 충족은 '주거비 기준 충족'일 뿐 신청 자격 충족이 아니다.
    기준을 넘어도 제외하지 않고 확인 필요로 둔다 (조건을 바꾸면 대상이 될 수 있음)."""
    rule = usable_rule(p.housing_cost_rule)
    if rule is None:
        return []
    chk = check_cost(rule, pr.amounts.get("housing_deposit"), pr.amounts.get("housing_rent"))
    if chk.meets is None:
        return [Cond("housing_cost", Tri.UNKNOWN, "주거비 기준은 보증금·월세를 입력하면 확인할 수 있어요",
                     "주거비 기준 확인 필요", explicit=True)]
    if chk.meets:
        return [Cond("housing_cost", Tri.PASS, "입력한 주거비는 공고 기준 이내예요 (다른 자격 조건은 별도 확인)",
                     "주거비 기준 충족", explicit=True, fit_text="입력한 주거비가 공고 기준 이내예요 (다른 자격은 별도 확인)")]
    tips = []
    if chk.hint:
        if chk.hint.get("reduce_rent_by"):
            tips.append(f"월세를 {chk.hint['reduce_rent_by']:,}원")
        if chk.hint.get("reduce_deposit_by"):
            tips.append(f"보증금을 {chk.hint['reduce_deposit_by']:,}원")
    tip = f" ({' 또는 '.join(tips)} 줄이면 주거비 기준을 충족할 수 있어요)" if tips else ""
    return [Cond("housing_cost", Tri.UNKNOWN, "입력한 주거비가 공고 기준을 넘어요" + tip + ". 다른 자격 조건은 별도 확인이 필요해요",
                 "주거비 기준 확인 필요", explicit=True)]


def _housing(p: Policy, pr: Profile) -> list[Cond]:
    out: list[Cond] = []
    ht, fam = pr.one("housing_type"), pr.one("family_cohabitation")
    homeless = pr.has("housing_extra", "homeless")

    if p.housing_required is not None:
        allowed = {h.value for h in p.housing_required}
        codes = {"monthly_rent": "월세", "jeonse": "전세", "own": "자가", "dorm": "기숙사"}
        if ht is None:
            out.append(Cond("housing", Tri.UNKNOWN,
                            f"주거 형태 조건은 확인이 필요해요 (대상: {'/'.join(sorted(allowed))})" + _suffix(pr, "housing_type"),
                            "주거 형태 조건 확인 필요", explicit=True))
        elif codes[ht] in allowed:
            out.append(Cond("housing", Tri.PASS, "주거 형태 조건 충족", "주거 형태 조건 충족", explicit=True,
                            fit_text=f"거주 형태({codes[ht]}) 조건에 맞아요"))
        else:
            out.append(Cond("housing", _mismatch(p, pr), "주거 형태 조건은 공고에서 확인해야 해요",
                            "주거 형태 조건 확인 필요", explicit=True))

    if p.homeless_required is not None:
        own = ht == "own"
        if p.homeless_required:
            tri = Tri.PASS if homeless else (_mismatch(p, pr) if own else Tri.UNKNOWN)
            text = "무주택 조건"
        else:
            tri = Tri.PASS if own else (_mismatch(p, pr) if homeless else Tri.UNKNOWN)
            text = "주택 보유 조건"
        if tri == Tri.PASS:
            out.append(Cond("homeless", tri, f"{text} 충족", f"{text} 충족", explicit=True, fit_text=f"{text}에 맞아요"))
        else:
            out.append(Cond("homeless", tri, f"{text}은 확인이 필요해요" + _suffix(pr, "housing_type", "housing_extra"),
                            f"{text} 확인 필요", explicit=True))

    if p.cohabiting_with_family is not None:
        want = "with_family" if p.cohabiting_with_family else "independent"
        text = "가족과 함께 사는 경우만 해당" if p.cohabiting_with_family else "가족과 따로 사는 경우만 해당"
        if fam is None:
            out.append(Cond("family", Tri.UNKNOWN, f"가족 동거 여부 조건은 확인이 필요해요 ({text})" + _suffix(pr, "family_cohabitation"),
                            "가족 동거 여부 조건 확인 필요", explicit=True))
        elif fam == want:
            out.append(Cond("family", Tri.PASS, "가족 동거 조건 충족", "가족 동거 조건 충족", explicit=True,
                            fit_text="가족 동거 조건에 맞아요"))
        else:
            out.append(Cond("family", _mismatch(p, pr), "가족 동거 조건은 공고에서 확인해야 해요",
                            "가족 동거 조건 확인 필요", explicit=True))
    return out


def _others(p: Policy) -> list[Cond]:
    out: list[Cond] = []
    if p.income_condition:  # 정확한 소득 자격은 판정하지 않는다
        out.append(Cond("income", Tri.UNKNOWN, f"소득·재산 조건은 공고에서 확인해야 해요: {p.income_condition}",
                        "소득·재산 조건 확인 필요"))
    if p.extra_conditions:
        out.append(Cond("extra", Tri.UNKNOWN, "추가 자격 조건은 공고에서 확인해야 해요: " + " / ".join(p.extra_conditions),
                        "추가 자격 조건 확인 필요"))
    if not p.conditions_verified:
        out.append(Cond("verification", Tri.UNKNOWN, "세부 자격 조건은 공고에서 확인해야 해요 (아직 공고 확인이 끝나지 않은 정책)",
                        "세부 자격 조건 확인 필요"))
    return out


def _period(p: Policy, today: date) -> tuple[Cond, str, int | None]:
    if p.apply_start and today < p.apply_start:
        return (Cond("period", Tri.UNKNOWN, f"아직 신청 기간 전이에요 (시작일 {p.apply_start.isoformat()})", "신청 기간 전"),
                "upcoming", None)
    if p.apply_start or p.apply_end:
        days = (p.apply_end - today).days if p.apply_end else None
        return Cond("period", Tri.PASS, "신청 기간 중", "신청 기간 중"), "open", days
    if p.apply_always:
        return Cond("period", Tri.PASS, "상시 모집", "상시 모집"), "always", None
    return (Cond("period", Tri.UNKNOWN, "신청 기간은 공고에서 확인해야 해요", "신청 기간 확인 필요"), "unknown", None)


# ---------- 평가 ----------
@dataclass
class Evaluation:
    policy: Policy
    conds: list[Cond] = field(default_factory=list)
    state: str = "open"
    days_left: int | None = None
    excluded: str | None = None  # None | "ineligible" | "expired"
    matched_wants: list[str] = field(default_factory=list)
    attr_hits: list[str] = field(default_factory=list)  # 사용자가 '예'라고 답한 대상 속성 중 정책이 요구하는 것 (일치 문구용)

    @property
    def unknown_count(self) -> int:
        return sum(1 for c in self.conds if c.tri == Tri.UNKNOWN)

    @property
    def match_status(self) -> MatchStatus:
        return MatchStatus.NEEDS_CHECK if self.unknown_count else MatchStatus.ELIGIBLE


def is_closed(p: Policy, today: date) -> bool:
    return p.apply_closed or (p.apply_end is not None and today > p.apply_end)


def has_curated_data(p: Policy) -> bool:
    """공식 출처(notice_url)와 함께 공고로 확인해 보완한 데이터가 있는 정책 (마감 후에도 '지난 공고 기준 비교'로 보여줄 가치가 있는 정책)."""
    return bool(p.conditions_verified or p.notice_url or p.housing_cost_rule or p.benefit_value is not None
                or (p.documents and p.documents.source == "verified"))


def evaluate(p: Policy, pr: Profile, today: date, allow_closed: bool = False) -> Evaluation:
    """allow_closed=True면 마감된 정책도 신청 기간을 뺀 나머지 조건으로 비교한다 (state='closed', 지난 공고 기준 참고용)."""
    ev = Evaluation(policy=p)
    closed = is_closed(p, today)
    if closed and not allow_closed:
        ev.excluded = "expired"
        return ev

    tri = derive_status_tri(pr)
    conds: list[Cond] = [_age(p, pr), *_region(p, pr), *_status(p, pr, tri), *_education(p, pr), *_housing(p, pr),
             *_housing_cost(p, pr)]
    if any(c.tri == Tri.FAIL for c in conds):
        ev.excluded = "ineligible"
        return ev

    conds.extend(_others(p))
    if closed:  # 신청은 불가능하므로 기간 조건은 판정에 넣지 않고 state만 표시한다
        ev.state, ev.days_left = "closed", None
    else:
        period, ev.state, ev.days_left = _period(p, today)
        conds.append(period)
    ev.conds = conds

    tags = {t.value for t in p.support_tags}
    hits = [fo.WANT_LABELS.get(w, w) for w in sorted(tags & pr.wants)]
    text = " ".join([p.name, p.target, p.benefit_amount]).lower()
    hits += [kw for kw in pr.other_keywords if kw.lower() in text]
    ev.matched_wants = hits
    ev.attr_hits = [fo.ATTRIBUTE_NAMES[a] for a in p.required_attributes if pr.attributes.get(a) == "yes" and a in fo.ATTRIBUTE_NAMES]
    return ev


# ---------- 점수 ----------
def _fit(ev: Evaluation) -> float:
    explicit = [c for c in ev.conds if c.explicit]
    if not explicit:
        return 0.5  # 특정 대상을 겨냥하지 않은 정책은 중립
    return 0.5 + 0.5 * sum(1 for c in explicit if c.tri == Tri.PASS) / len(explicit)


def _relevance(ev: Evaluation, pr: Profile) -> float | None:
    terms: list[float] = []
    if pr.interests:
        terms.append(1.0 if ev.policy.category in pr.interests else OFF_INTEREST)
    if pr.wants or pr.other_keywords:
        if ev.matched_wants:
            terms.append(1.0)
        elif not ev.policy.support_tags:
            terms.append(0.5)  # 정책의 지원 종류를 모르면 중립
        else:
            terms.append(OFF_INTEREST)
    return sum(terms) / len(terms) if terms else None


def _value(total: int | None, known: list[int]) -> float:
    """금액을 아는 후보들 사이의 백분위. 금액을 모르면 중립(0.5)이며 금액을 추정하지 않는다."""
    if total is None or len(known) < 3:
        return 0.5
    lo, hi = bisect_left(known, total), bisect_right(known, total)
    return (lo + 0.5 * (hi - lo)) / len(known)


@dataclass
class Ranked:
    ev: Evaluation
    raw: float
    score: int
    rank: int = 0


@dataclass
class RankResult:
    ranked: list[Ranked]
    ineligible: int
    expired: int
    closed_refs: list[Evaluation] = field(default_factory=list)  # 마감됐지만 보완 데이터가 있어 '지난 공고 기준'으로 보여줄 정책


def rank_policies(policies: list[Policy], pr: Profile, today: date | None = None) -> RankResult:
    today = today or date.today()
    evals: list[Evaluation] = []
    ineligible = expired = 0
    closed_refs: list[Evaluation] = []
    for p in policies:
        ev = evaluate(p, pr, today)
        if ev.excluded == "expired":
            expired += 1
            if has_curated_data(p):
                ref = evaluate(p, pr, today, allow_closed=True)
                if ref.excluded is None:
                    closed_refs.append(ref)
        elif ev.excluded == "ineligible":
            ineligible += 1
        else:
            evals.append(ev)

    known = sorted(t for t in (policy_total_amount(ev.policy) for ev in evals) if t is not None)
    ranked: list[Ranked] = []
    for ev in evals:
        fit, rel = _fit(ev), _relevance(ev, pr)
        val = _value(policy_total_amount(ev.policy), known)
        if rel is None:
            r = (W_FIT * fit + W_VALUE * val) / (W_FIT + W_VALUE)
        else:
            r = W_FIT * fit + W_REL * rel + W_VALUE * val
        p_conf = UNKNOWN_DISCOUNT ** ev.unknown_count
        urgent = URGENT_BOOST if ev.days_left is not None and 0 <= ev.days_left <= URGENT_DAYS else 1.0
        raw = min(1.0, p_conf * r * urgent)
        ranked.append(Ranked(ev=ev, raw=raw, score=round(raw * 100)))

    ranked.sort(key=lambda x: (
        x.ev.state == "upcoming",  # 신청 기간 전 정책은 맨 뒤
        -x.raw,
        x.ev.match_status != MatchStatus.ELIGIBLE,
        x.ev.days_left if x.ev.days_left is not None else 10**6,
        x.ev.policy.id,
    ))
    for i, x in enumerate(ranked, 1):
        x.rank = i
    closed_refs.sort(key=lambda e: (e.match_status != MatchStatus.ELIGIBLE, e.unknown_count, e.policy.id))
    return RankResult(ranked=ranked, ineligible=ineligible, expired=expired, closed_refs=closed_refs)
