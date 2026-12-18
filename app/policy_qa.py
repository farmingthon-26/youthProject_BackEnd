"""정책 상세 화면: 자주 묻는 질문(코드가 정책 데이터로 답변) + AI 쉬운 설명 + 자유 질문.

비용·안전 원칙
- FAQ는 정책 필드만으로 코드가 답한다 (AI 호출 0). 자유 질문은 FAQ 의도에 맞지 않을 때만 AI를 호출한다.
- AI에는 정책 공개 정보와 질문 문장만 보낸다. 사용자 프로필은 보내지 않고, 질문 속 긴 숫자열은 가린다.
- 정책 데이터에 없는 내용은 AI가 지어내지 않고 '공식 공고 확인'으로 안내한다. 신청 자격 판정은 하지 않는다.
- 답변 검증: 근거에 없는 숫자·단정/과장 표현이 있으면 버리고 기본 안내로 대체한다.
- 호출 상한: 서버 전체 하루 호출 수와 IP별 시간당 호출 수. 캐시 적중은 횟수에 포함하지 않는다.
"""
import json
import re
import time
from collections import OrderedDict
from datetime import date

import httpx

from app import config
from app.explain import OPENROUTER_URL, _numbers, is_over_assertive
from app.recommend_schemas import FaqItem
from app.schemas import Policy

NO_DATA = "정책 데이터에 없는 내용이에요. 공식 공고에서 확인해 주세요."
MAX_ANSWER_LEN = 400
_CACHE: "OrderedDict[tuple, str]" = OrderedDict()
_CACHE_MAX = 1024
_daily = {"day": None, "n": 0}
_ip_calls: dict[str, list[float]] = {}


def reset_state() -> None:
    _CACHE.clear()
    _daily.update(day=None, n=0)
    _ip_calls.clear()


def official_url(p: Policy) -> str | None:
    return next((u for u in (p.apply_url, p.notice_url, *p.reference_urls) if u and u.lower().startswith("http")), None)


# ---------- FAQ (AI 없음) ----------
def _period_text(p: Policy) -> str | None:
    if p.apply_always:
        return "상시 모집이에요."
    if p.apply_start or p.apply_end:
        a = p.apply_start.isoformat() if p.apply_start else "?"
        b = p.apply_end.isoformat() if p.apply_end else "?"
        return f"신청 기간은 {a} ~ {b}예요."
    if p.apply_closed:
        return "공급처에서 마감으로 표시한 정책이에요."
    return None


def _benefit_text(p: Policy) -> str | None:
    if not p.benefit_amount or p.benefit_amount.startswith("지원 내용은 공고에서"):
        return None
    text = f"지원 내용: {p.benefit_amount}"
    if p.benefit_value:
        unit = "월" if p.benefit_type and p.benefit_type.value == "monthly" else "1회"
        text += f" (데이터상 {unit} {p.benefit_value:,}원" + (f", {p.benefit_months}개월" if p.benefit_months else "") + (", 최대 금액" if p.benefit_is_maximum else "") + ")"
    return text


def _docs_text(p: Policy) -> str | None:
    if not p.documents or not (p.documents.items or p.documents.text):
        return None
    items = p.documents.items or [p.documents.text]
    src = "공고로 확인한 목록" if p.documents.source == "verified" else "공공 API 원문 기준"
    return f"필요 서류({src}): " + ", ".join(items)


def _duplicate_text(p: Policy, names: dict[str, str]) -> str | None:
    if p.exclusive_with is None:
        return None
    if not p.exclusive_with:
        return "중복 수혜 제한이 없는 것으로 정책 데이터에 확인돼 있어요."
    return "다음 정책과는 중복 수혜가 불가능해요: " + ", ".join(names.get(i, i) for i in p.exclusive_with)


def _eligibility_text(p: Policy) -> str:
    parts = [f"신청 대상: {p.target}"]
    if p.min_age or p.max_age:
        parts.append(f"나이 {p.min_age or ''}~{p.max_age or ''}세")
    if p.region and p.region != "미확인":
        parts.append(f"지역: {p.region}")
    if p.income_condition:
        parts.append(f"소득 조건: {p.income_condition}")
    parts += p.extra_conditions[:3]
    return " / ".join(parts) + ". 개인별 신청 자격 판정은 하지 않아요. 최종 자격은 공고에서 확인해 주세요."


def faq_items(p: Policy, names: dict[str, str] | None = None) -> list[FaqItem]:
    names = names or {}
    link = official_url(p)
    method = p.application_method or None
    if method is None and p.apply_url:
        method = f"신청 링크에서 신청해요: {p.apply_url}"
    raw = [
        ("period", "신청 기간은 언제인가요?", _period_text(p)),
        ("benefit", "어떤 지원을 받나요?", _benefit_text(p)),
        ("method", "어떻게 신청하나요?", method),
        ("documents", "어떤 서류가 필요한가요?", _docs_text(p)),
        ("link", "신청 링크는 어디인가요?", f"공식 링크: {link}" if link else None),
        ("duplicate", "다른 정책과 중복으로 받을 수 있나요?", _duplicate_text(p, names)),
        ("eligibility", "누가 신청할 수 있나요?", _eligibility_text(p)),
    ]
    return [FaqItem(id=i, question=q, answer=a or NO_DATA, source="policy_data" if a else "none") for i, q, a in raw]


_INTENTS = [  # 우선순위 순
    ("duplicate", re.compile(r"중복|동시에|같이\s*받|함께\s*받")),
    ("documents", re.compile(r"서류|준비물|제출|증빙")),
    ("link", re.compile(r"링크|사이트|홈페이지|url|주소|어디서\s*신청", re.I)),
    ("period", re.compile(r"기간|언제|마감|시작일|상시|기한")),
    ("method", re.compile(r"어떻게\s*신청|신청\s*방법|방법|절차|접수")),
    ("benefit", re.compile(r"얼마|금액|지원금|혜택|지원\s*내용|뭘\s*받|무엇을\s*받")),
    ("eligibility", re.compile(r"자격|대상|조건|누가|나이|연령|소득|지역|받을\s*수\s*있|신청할\s*수\s*있")),
]


def match_intent(question: str) -> str | None:
    q = question.strip()
    return next((i for i, rx in _INTENTS if rx.search(q)), None)


# ---------- AI ----------
def _facts(p: Policy) -> dict:
    return {k: v for k, v in {
        "정책명": p.name, "분야": p.category.value, "신청 대상": p.target, "지역": p.region if p.region != "미확인" else None,
        "지원 내용": p.benefit_amount, "지급 방식": p.payment_method, "신청 기간": _period_text(p),
        "정책 설명": p.summary, "신청 방법": p.application_method, "필요 서류": _docs_text(p),
        "소득 조건": p.income_condition, "추가 조건": p.extra_conditions or None,
    }.items() if v}


_SYS_COMMON = ("규칙: 1) 아래 facts에 있는 내용만 사용한다. facts에 없는 금액·날짜·조건·서류를 절대 만들지 않는다. "
               "2) 사용자가 신청할 수 있는지(자격)를 판정하거나 단정하지 않는다. 3) 반드시/무조건/보장 같은 표현을 쓰지 않는다. "
               "4) 쉬운 한국어 존댓말, 최대 5문장.")
SYSTEM_EASY = "너는 청년 정책을 쉽게 풀어 설명하는 도우미다. facts의 정책을 중학생도 이해할 수 있게 설명한다. " + _SYS_COMMON
SYSTEM_ASK = ("너는 청년 정책 질의응답 도우미다. facts만 근거로 질문에 답한다. facts에 답이 없으면 정확히 다음 문장으로만 답한다: "
              f"'{NO_DATA}' ") + _SYS_COMMON


def _chat(system: str, user: str) -> str:
    resp = httpx.post(
        OPENROUTER_URL, headers={"Authorization": f"Bearer {config.OPENROUTER_API_KEY}"},
        json={"model": config.OPENROUTER_MODEL, "temperature": 0, "max_tokens": 500,
              "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
        timeout=config.OPENROUTER_TIMEOUT)
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"].get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("empty content")
    return content.strip()


def _budget_ok(ip: str) -> bool:
    """서버 전체 하루 호출 수 + IP별 시간당 호출 수 상한. 통과하면 호출 1회로 센다."""
    if not config.OPENROUTER_API_KEY:
        return False
    today = date.today().isoformat()
    if _daily["day"] != today:
        _daily.update(day=today, n=0)
    now = time.monotonic()
    calls = [t for t in _ip_calls.get(ip, []) if now - t < 3600]
    if _daily["n"] >= config.AI_DAILY_CALL_LIMIT or len(calls) >= config.AI_IP_HOURLY_LIMIT:
        _ip_calls[ip] = calls
        return False
    _daily["n"] += 1
    _ip_calls[ip] = calls + [now]
    return True


def _grounded(answer: str, allowed_text: str) -> bool:
    return (len(answer) <= MAX_ANSWER_LEN and _numbers(answer) <= _numbers(allowed_text)
            and not is_over_assertive(answer, "needs_check"))


def clean_question(q: str) -> str:
    q = re.sub(r"[\x00-\x1f\x7f]", " ", q)
    q = re.sub(r"\d{6,}", "[숫자]", q)  # 주민번호·전화번호 등 긴 숫자열은 외부로 보내지 않는다
    return re.sub(r"\s+", " ", q).strip()


def easy_explanation(p: Policy, ip: str) -> tuple[str, str, bool]:
    """(text, source, cached). source: ai | template. 캐시는 사용자와 무관한 정책 단위라 모든 사용자가 공유한다."""
    key = ("easy", p.id, hash(json.dumps(_facts(p), ensure_ascii=False)))
    if key in _CACHE:
        return _CACHE[key], "ai", True
    facts = _facts(p)
    if _budget_ok(ip):
        try:
            text = _chat(SYSTEM_EASY, json.dumps({"facts": facts}, ensure_ascii=False))
            if _grounded(text, json.dumps(facts, ensure_ascii=False)):
                _CACHE[key] = text
                while len(_CACHE) > _CACHE_MAX:
                    _CACHE.popitem(last=False)
                return text, "ai", False
        except Exception:  # 키·URL은 남기지 않는다
            pass
    base = (p.summary or "").strip()
    text = (re.sub(r"\s+", " ", base)[:300] if base else
            f"{p.name}: {p.target}. 지원 내용은 {p.benefit_amount}.") + " 자세한 내용은 공식 공고에서 확인해 주세요."
    return text, "template", False


def ask(p: Policy, question: str, ip: str, names: dict[str, str] | None = None) -> dict:
    link = official_url(p)
    q = clean_question(question)
    intent = match_intent(q)
    if intent:
        item = next(i for i in faq_items(p, names) if i.id == intent)
        if item.source == "policy_data":
            return {"answer": item.answer, "answer_source": "faq", "used_fields": [intent], "official_url": link}
        return {"answer": NO_DATA, "answer_source": "fallback", "used_fields": [], "official_url": link}
    key = ("ask", p.id, re.sub(r"\s+", "", q).lower())
    if key in _CACHE:
        return {"answer": _CACHE[key], "answer_source": "ai", "used_fields": [], "official_url": link}
    facts = _facts(p)
    if _budget_ok(ip):
        try:
            text = _chat(SYSTEM_ASK, json.dumps({"facts": facts, "question": q}, ensure_ascii=False))
            if text.strip() == NO_DATA:
                return {"answer": NO_DATA, "answer_source": "fallback", "used_fields": [], "official_url": link}
            if _grounded(text, json.dumps(facts, ensure_ascii=False) + " " + q):
                _CACHE[key] = text
                while len(_CACHE) > _CACHE_MAX:
                    _CACHE.popitem(last=False)
                return {"answer": text, "answer_source": "ai", "used_fields": list(facts), "official_url": link}
        except Exception:
            pass
    return {"answer": NO_DATA, "answer_source": "fallback", "used_fields": [], "official_url": link}
