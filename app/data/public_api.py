"""공공 청년정책 API(온통청년 getPlcy) 조회·정규화.

원칙
- 응답에 없는 정책 정보는 만들지 않는다. 해석할 수 없는 값은 None / 미확인으로 둔다.
- 코드표로 확정할 수 있는 값만 구조화하고, 나머지는 extra_conditions(추가 확인 필요 문구)로 남긴다.
- 공공 API 레코드는 conditions_verified=False 로 시작한다. 공고로 확인한 값은 overrides.json 으로만 보완한다.
- 지원 금액·개월 수·중복 수혜 정보는 API에 구조화된 값이 없으므로 채우지 않는다 (benefit_*, exclusive_with = None).

필드명/코드표는 온통청년 청년정책 API 레퍼런스 기준이다. 날짜(aplyYmd)와 지역(zipCd)의 응답 형식은 공식 문서에서
확인하지 못해, 확실하게 해석되는 형식만 읽고 나머지는 미확인으로 처리한다.
"""
import json
import logging
import os
import re
import time
from datetime import date

import httpx
from pydantic import ValidationError

from app import config
from app.regions import MERGED_REGIONS
from app.schemas import (
    EducationLevel as E, EnrollmentStatus as S, Policy, PolicyCategory, PolicyDocuments, PolicySource, SupportTag,
    UNKNOWN_REGION, UserStatus,
)

logger = logging.getLogger(__name__)


class PublicApiError(Exception):
    pass


# ---------- 코드표 (온통청년 API 레퍼런스) ----------
SIDO_BY_PREFIX = {  # 법정동코드 앞 2자리 → 시도 (강원 42/51, 전북 45/52는 구·신 코드)
    "11": "서울", "26": "부산", "27": "대구", "28": "인천", "29": "광주", "30": "대전", "31": "울산", "36": "세종",
    "41": "경기", "42": "강원", "51": "강원", "43": "충북", "44": "충남", "45": "전북", "52": "전북",
    "46": "전남", "47": "경북", "48": "경남", "50": "제주",
    "12": "전남광주",  # 광주·전남 개편 신설 지역 (전남광주통합특별시). 기존 29(광주)·46(전남) 정책과 구분해 둔다
}
ALL_SIDO = set(SIDO_BY_PREFIX.values()) - set(MERGED_REGIONS)  # 전국 판정은 개편 전 17개 시도 기준

JOB_NAMES = {
    "0013001": "재직자", "0013002": "자영업자", "0013003": "미취업자", "0013004": "프리랜서", "0013005": "일용근로자",
    "0013006": "(예비)창업자", "0013007": "단기근로자", "0013008": "영농종사자", "0013009": "기타", "0013010": "제한없음",
}
JOB_STATUS = {"0013001": UserStatus.EMPLOYED, "0013003": UserStatus.JOB_SEEKER, "0013006": UserStatus.FOUNDER_PREP}

SCHOOL_NAMES = {
    "0049001": "고졸 미만", "0049002": "고교 재학", "0049003": "고졸 예정", "0049004": "고교 졸업", "0049005": "대학 재학",
    "0049006": "대학 예정", "0049007": "대학 졸업", "0049008": "석·박사", "0049009": "기타", "0049010": "제한없음",
}
SCHOOL_FIELDS = {  # 단일 코드일 때만 구조화 (여러 코드는 짝이 깨지므로 문구로만 남김)
    "0049002": {"education_levels": [E.HIGH], "enrollment_statuses": [S.ENROLLED]},
    "0049003": {"education_levels": [E.HIGH], "enrollment_statuses": [S.EXPECTED]},
    "0049004": {"graduated_levels": [E.HIGH]},
    "0049005": {"education_levels": [E.COLLEGE, E.UNIVERSITY], "enrollment_statuses": [S.ENROLLED]},
    "0049006": {"education_levels": [E.COLLEGE, E.UNIVERSITY], "enrollment_statuses": [S.EXPECTED]},
    "0049007": {"graduated_levels": [E.COLLEGE, E.UNIVERSITY]},
    "0049008": {"education_levels": [E.MASTER, E.DOCTOR]},
}
MARRIAGE_NAMES = {"0055001": "기혼", "0055002": "미혼"}
SPECIAL_NAMES = {
    "0014001": "중소기업", "0014002": "여성", "0014003": "기초생활수급자", "0014004": "한부모가정", "0014005": "장애인",
    "0014006": "농업인", "0014007": "군인", "0014008": "지역인재", "0014009": "기타",
}
SPECIAL_ATTRS = {  # 특화 요건 코드 -> 질문용 속성 코드 (탈락 근거가 아니라 follow-up 질문용)
    "0014001": "sme", "0014002": "female", "0014003": "basic_livelihood", "0014004": "single_parent",
    "0014005": "disabled", "0014006": "farmer", "0014007": "soldier", "0014008": "local_talent",
}
MAJOR_NAMES = {
    "0011001": "인문계열", "0011002": "사회계열", "0011003": "상경계열", "0011004": "이학계열", "0011005": "공학계열",
    "0011006": "예체능계열", "0011007": "농산업계열", "0011008": "기타",
}
PAYMENT_NAMES = {
    "0042001": "인프라 구축", "0042002": "프로그램", "0042003": "직접대출", "0042004": "공공기관", "0042005": "계약(위탁운영)",
    "0042006": "보조금", "0042007": "대출보증", "0042008": "공적보험", "0042009": "조세지출", "0042010": "바우처",
    "0042011": "정보제공", "0042012": "경제적 규제", "0042013": "기타",
}
APPROVED = "0044002"
PERIOD_DATED, PERIOD_ALWAYS, PERIOD_CLOSED = "0057001", "0057002", "0057003"
LOAN_KEYWORDS = {"대출", "금리혜택"}


# ---------- 파싱 도우미 ----------
def _s(raw: dict, key: str) -> str:
    v = raw.get(key)
    return str(v).strip() if v is not None else ""


def _tokens(value: str) -> list[str]:
    return [t for t in re.split(r"[,;\s]+", value) if t]


def _int(value) -> int | None:
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None  # 0/빈 값은 '제한 없음'을 뜻하는 자리표시로 보고 None 처리


# 분류명은 '･'(U+FF65 반각 가운뎃점)·'·' 등이 섞여 오므로 구분 기호를 제거해 비교한다. 실제 API 응답에서 확인한 분류명 기준.
_LCLSF = {
    "일자리": PolicyCategory.JOB, "주거": PolicyCategory.HOUSING, "교육": PolicyCategory.EDUCATION,
    "교육직업훈련": PolicyCategory.EDUCATION, "참여기반": PolicyCategory.PARTICIPATION,
    "참여권리": PolicyCategory.PARTICIPATION,
}
_WELFARE_LCLSF = {"복지문화", "금융복지문화"}


def _squash(text: str) -> str:
    return re.sub(r"[\s･·ㆍ]+", "", text)


def _category(raw: dict) -> PolicyCategory | None:
    """분류명을 확실히 대응되는 7개 카테고리로만 변환한다. 대응되지 않으면 None."""
    for mcl in [_squash(t) for t in re.split(r"[,;]", _s(raw, "mclsfNm"))]:
        if mcl == "창업":
            return PolicyCategory.STARTUP
        if mcl == "취약계층및금융지원":
            return PolicyCategory.FINANCE
    for lcl in [_squash(t) for t in re.split(r"[,;]", _s(raw, "lclsfNm")) if t.strip()]:
        if lcl in _LCLSF:
            return _LCLSF[lcl]
        if lcl in _WELFARE_LCLSF:
            return PolicyCategory.WELFARE
    return None


def _region(zip_value: str) -> tuple[str, list[str], str | None]:
    """zipCd → (region, extra_regions, sub_region). 해석할 수 없으면 '미확인'."""
    toks = [t for t in re.split(r"\D+", zip_value) if t]
    if not toks or any(len(t) not in (5, 10) for t in toks):
        return UNKNOWN_REGION, [], None
    codes = [t[:5] for t in toks]
    prefixes = list(dict.fromkeys(c[:2] for c in codes))
    if any(p not in SIDO_BY_PREFIX for p in prefixes):
        return UNKNOWN_REGION, [], None
    sidos = list(dict.fromkeys(SIDO_BY_PREFIX[p] for p in prefixes))
    covered = {s for s in sidos if s not in MERGED_REGIONS} | {part for s in sidos for part in MERGED_REGIONS.get(s, ())}  # 전남광주 = 광주+전남
    if covered == ALL_SIDO:
        return "전국", [], None
    whole = all(f"{p}000" in codes for p in prefixes)  # 시도 전체 코드(예: 11000)가 있으면 시도 단위 정책
    sub = None if whole else "시군구 단위 지역 조건이 있을 수 있어요 (공고에서 확인)"
    return sidos[0], sidos[1:], sub


def _dates(text: str) -> list[date]:
    out = []
    for y, m, d in re.findall(r"(\d{4})[-./]?(\d{2})[-./]?(\d{2})", text):
        try:
            out.append(date(int(y), int(m), int(d)))
        except ValueError:
            continue
    return out


def _period(raw: dict) -> tuple[bool, bool, date | None, date | None]:
    """(상시, 마감, 시작일, 종료일). 기간이 하나로 확정되지 않으면 날짜는 None(= 신청 기간 미확인)."""
    code = _s(raw, "aplyPrdSeCd")
    if code == PERIOD_ALWAYS:
        return True, False, None, None
    if code == PERIOD_CLOSED:
        return False, True, None, None
    ds = _dates(_s(raw, "aplyYmd"))
    if len(ds) == 2 and ds[0] <= ds[1]:  # 기간이 여러 개이면 하나로 합칠 수 없어 미확인으로 둔다
        return False, False, ds[0], ds[1]
    return False, False, None, None


def _sigungu_codes(zip_value: str) -> list[str]:
    """시도 전체 코드(xx000)가 아닌 5자리 시군구 코드. 해석할 수 없는 값이 섞여 있으면 빈 목록."""
    toks = [t for t in re.split(r"\D+", zip_value) if t]
    if not toks or any(len(t) not in (5, 10) for t in toks):
        return []
    return list(dict.fromkeys(t[:5] for t in toks if not t[:5].endswith("000")))


_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"


def split_documents(text: str) -> list[str]:
    """제출서류 원문을 코드로만 목록화한다 (줄바꿈·원문자 번호 기준, 한 줄이면 괄호 밖 쉼표 기준). 내용은 바꾸지 않는다."""
    text = text.replace("\r", "")
    lines = [ln for ln in re.split(r"\n|(?=[" + _CIRCLED + r"])", text) if ln.strip()]
    if len(lines) == 1:
        parts, depth, cur = [], 0, ""
        for ch in lines[0]:
            depth += ch in "([{（" ; depth -= ch in ")]}）"
            if ch in ",、" and depth <= 0:
                parts.append(cur)
                cur = ""
            else:
                cur += ch
        parts.append(cur)
        lines = parts
    out = []
    for ln in lines:
        item = re.sub(r"^[\s" + _CIRCLED + r"\-•·ㆍ*]+|^\d+[.)]\s*", "", ln).strip()
        if item:
            out.append(item)
    return out


def _short(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= n else text[: n - 1] + "…"


# ---------- 정규화 ----------
def normalize_public_policy(raw: dict) -> Policy | None:
    """API 항목 1건 → Policy. 정책 ID/이름/카테고리를 확정할 수 없으면 None(추천에서 제외)."""
    if not isinstance(raw, dict):
        return None
    pid, name = _s(raw, "plcyNo"), _s(raw, "plcyNm")
    if not pid or not name:
        return None
    approval = _s(raw, "plcyAprvSttsCd")
    if approval and approval != APPROVED:
        return None
    category = _category(raw)
    if category is None:
        return None

    lo, hi = _int(raw.get("sprtTrgtMinAge")), _int(raw.get("sprtTrgtMaxAge"))
    if lo is not None and hi is not None and lo > hi:
        lo = hi = None
    if lo and hi:
        target = f"만 {lo}~{hi}세"
    elif lo:
        target = f"만 {lo}세 이상"
    elif hi:
        target = f"만 {hi}세 이하"
    else:
        target = "대상은 공고에서 확인"
    target += " (세부 대상은 공고에서 확인)" if (lo or hi) else ""

    region, extra_regions, sub_region = _region(_s(raw, "zipCd"))
    sigungu = _sigungu_codes(_s(raw, "zipCd")) if region != UNKNOWN_REGION else []
    always, closed, start, end = _period(raw)

    extras: list[str] = []
    statuses = None
    jobs = _tokens(_s(raw, "jobCd"))
    if jobs and "0013010" not in jobs:
        if all(j in JOB_STATUS for j in jobs):
            statuses = list(dict.fromkeys(JOB_STATUS[j] for j in jobs))
        else:
            names = ", ".join(JOB_NAMES.get(j, f"코드 {j}") for j in jobs)
            extras.append(f"취업 요건: {names} (공고에서 확인)")

    school_fields: dict = {}
    schools = [c for c in _tokens(_s(raw, "schoolCd")) if c != "0049010"]
    if len(schools) == 1 and schools[0] in SCHOOL_FIELDS:
        school_fields = SCHOOL_FIELDS[schools[0]]
    elif schools:
        extras.append("학력 요건: " + ", ".join(SCHOOL_NAMES.get(c, f"코드 {c}") for c in schools) + " (공고에서 확인)")

    marriage = MARRIAGE_NAMES.get(_s(raw, "mrgSttsCd"))
    if marriage:
        extras.append(f"결혼 상태 요건: {marriage}")
    special_codes = [c for c in _tokens(_s(raw, "sbizCd")) if c != "0014010"]
    special = [SPECIAL_NAMES.get(c, f"코드 {c}") for c in special_codes]
    attrs = [SPECIAL_ATTRS[c] for c in special_codes if c in SPECIAL_ATTRS]
    if special:
        extras.append("특화 요건: " + ", ".join(special))
    majors = [MAJOR_NAMES.get(c, f"코드 {c}") for c in _tokens(_s(raw, "plcyMajorCd")) if c != "0011009"]
    if majors:
        extras.append("전공 요건: " + ", ".join(majors))
    if _s(raw, "addAplyQlfcCndCn"):
        extras.append("추가 신청 자격: " + _short(_s(raw, "addAplyQlfcCndCn"), 120))
    if _s(raw, "ptcpPrpTrgtCn"):
        extras.append("참여 제한 대상: " + _short(_s(raw, "ptcpPrpTrgtCn"), 120))

    income = None
    earn = _s(raw, "earnCndSeCd")
    if earn == "0043002":
        bounds = [f"{label} {v}" for label, v in (("최소", _s(raw, "earnMinAmt")), ("최대", _s(raw, "earnMaxAmt"))) if v and v != "0"]
        income = "연소득 기준이 있어요" + (f" ({', '.join(bounds)}, 단위·세부 기준은 공고에서 확인)" if bounds else " (세부 금액은 공고에서 확인)")
    elif earn == "0043003":
        income = _short(_s(raw, "earnEtcCn"), 120) or "소득 관련 기타 조건이 있어요 (공고에서 확인)"

    url = next((u for u in (_s(raw, "aplyUrlAddr"), _s(raw, "refUrlAddr1")) if u.lower().startswith("http")), "")
    tags = [SupportTag.LOAN_INTEREST] if LOAN_KEYWORDS & set(_tokens(_s(raw, "plcyKywdNm"))) else []

    doc_text = _s(raw, "sbmsnDcmntCn")
    documents = PolicyDocuments(items=split_documents(doc_text), text=doc_text[:2000], source="public_api") if doc_text else None
    refs = [u for u in (_s(raw, "refUrlAddr1"), _s(raw, "refUrlAddr2")) if u.lower().startswith("http")]

    return Policy(
        id=pid, source=PolicySource.PUBLIC_API, name=name, target=target,
        min_age=lo, max_age=hi, region=region, extra_regions=extra_regions, sub_region=sub_region,
        category=category,
        benefit_amount=_short(_s(raw, "plcySprtCn"), 120) or "지원 내용은 공고에서 확인",
        payment_method=PAYMENT_NAMES.get(_s(raw, "plcyPvsnMthdCd"), "공고에서 확인"),
        apply_start=start, apply_end=end, apply_always=always, apply_closed=closed, apply_url=url,
        eligible_statuses=statuses, income_condition=income, extra_conditions=extras, support_tags=tags,
        conditions_verified=False, **school_fields,
        summary=_s(raw, "plcyExplnCn")[:1500] or None, application_method=_s(raw, "plcyAplyMthdCn")[:1500] or None,
        documents=documents, reference_urls=refs, sigungu_codes=sigungu, required_attributes=attrs,
    )


# ---------- 공고 확인 보완 데이터 ----------
OVERRIDE_FIELDS = {
    "name", "target", "min_age", "max_age", "max_age_basic", "region", "extra_regions", "sub_region", "benefit_amount", "payment_method",
    "apply_start", "apply_end", "apply_always", "apply_closed", "apply_url", "eligible_statuses", "income_condition",
    "benefit_type", "benefit_value", "benefit_months", "benefit_is_maximum", "exclusive_with", "education_levels",
    "enrollment_statuses", "graduated_levels", "housing_required", "homeless_required", "cohabiting_with_family",
    "extra_conditions", "support_tags", "conditions_verified", "notice_url", "summary", "application_method",
    "documents", "reference_urls", "housing_cost_rule",
}


def load_overrides(path: str | None = None) -> dict[str, dict]:
    path = path or config.POLICY_OVERRIDES_PATH
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        logger.warning("보완 데이터를 읽지 못했습니다 (%s)", type(e).__name__)
        return {}
    return {k: v for k, v in data.items() if isinstance(v, dict) and not k.startswith("_")} if isinstance(data, dict) else {}


def apply_overrides(policies: list[Policy], overrides: dict[str, dict]) -> list[Policy]:
    """공고로 확인한 값만 덮어쓴다. conditions_verified=true 는 근거 공고(notice_url)가 있을 때만 인정한다."""
    out = []
    for p in policies:
        ov = overrides.get(p.id)
        if not ov:
            out.append(p)
            continue
        ov = {k: v for k, v in ov.items() if k in OVERRIDE_FIELDS}
        if ov.get("conditions_verified") and not (ov.get("notice_url") or p.notice_url):
            logger.warning("보완 데이터 무시: %s (conditions_verified=true 는 notice_url 이 필요합니다)", p.id)
            out.append(p)
            continue
        notice = ov.get("notice_url") or p.notice_url
        if "documents" in ov:  # 보완 데이터의 서류는 문자열 목록으로 받고, 근거 공고가 있을 때만 verified로 인정
            docs = ov["documents"]
            if isinstance(docs, list) and docs and all(isinstance(d, str) for d in docs) and notice:
                ov["documents"] = {"items": docs, "text": "", "source": "verified"}
            else:
                logger.warning("보완 데이터의 documents 무시: %s (문자열 목록 + notice_url 필요)", p.id)
                ov.pop("documents")
        rule = ov.get("housing_cost_rule")
        if isinstance(rule, dict) and rule.get("verified") and not (rule.get("notice_url") or notice):
            logger.warning("보완 데이터의 housing_cost_rule 무시: %s (notice_url 필요)", p.id)
            ov.pop("housing_cost_rule")
        elif isinstance(rule, dict) and rule.get("verified") and not rule.get("notice_url"):
            rule["notice_url"] = notice
        try:
            out.append(Policy.model_validate({**p.model_dump(), **ov}))
        except ValidationError:
            logger.warning("보완 데이터 무시: %s (형식 오류)", p.id)
            out.append(p)
    return out


# ---------- 조회 + 캐시 ----------
_cache: dict = {"at": 0.0, "key": None, "items": None}


def clear_cache() -> None:
    _cache.update(at=0.0, key=None, items=None)


def _fetch_all(api_key: str) -> list[dict]:
    items: list[dict] = []
    for page in range(1, max(config.PUBLIC_API_MAX_PAGES, 1) + 1):
        try:
            resp = httpx.get(
                config.YOUTH_POLICY_API_URL,
                params={"apiKeyNm": api_key, "pageNum": page, "pageSize": config.PUBLIC_API_PAGE_SIZE,
                        "rtnType": "json", "pageType": "1"},
                timeout=config.PUBLIC_API_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.TimeoutException:
            raise PublicApiError("공공 API 응답 시간 초과") from None
        except httpx.HTTPStatusError as e:  # 메시지에 키가 담긴 URL이 들어갈 수 있어 상태 코드만 남긴다
            raise PublicApiError(f"공공 API HTTP {e.response.status_code} 오류") from None
        except httpx.HTTPError as e:
            raise PublicApiError(f"공공 API 연결 실패 ({type(e).__name__})") from None
        except ValueError:
            raise PublicApiError("공공 API 응답이 JSON이 아닙니다") from None

        result = data.get("result") if isinstance(data, dict) else None
        rows = result.get("youthPolicyList") if isinstance(result, dict) else None
        if not isinstance(rows, list):
            raise PublicApiError("공공 API 응답 형식이 예상과 다릅니다")
        items.extend(r for r in rows if isinstance(r, dict))
        total = _int((result.get("pagging") or {}).get("totCount")) if isinstance(result.get("pagging"), dict) else None
        if not rows or (total is not None and len(items) >= total):
            break
    return items


def fetch_public_policies(api_key: str) -> list[Policy]:
    """공공 API 정책 목록 (정규화 + 보완 데이터 병합). 결과는 메모리에 캐시하고, 조회 실패 시 마지막 성공 결과를 쓴다."""
    if not api_key:
        raise PublicApiError("YOUTH_POLICY_API_KEY가 설정되지 않았습니다.")
    key_id = hash(api_key)
    now = time.monotonic()
    if _cache["items"] is not None and _cache["key"] == key_id and now - _cache["at"] < config.PUBLIC_API_CACHE_TTL:
        return list(_cache["items"])
    try:
        raw = _fetch_all(api_key)
    except PublicApiError:
        if _cache["items"] is not None and _cache["key"] == key_id:
            logger.warning("공공 API 조회 실패 - 마지막 성공 결과를 사용합니다.")
            return list(_cache["items"])
        raise
    policies = [p for r in raw if (p := normalize_public_policy(r))]
    policies = apply_overrides(policies, load_overrides())
    if policies:
        _cache.update(at=now, key=key_id, items=policies)
    return policies
