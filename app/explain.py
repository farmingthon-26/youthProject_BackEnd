"""추천 이유 설명 생성.
- 기본 설명(template)은 항상 코드로 만들어 AI 실패와 무관하게 제공한다.
- AI(OpenRouter)는 '이미 판정된 사실'을 쉬운 말로 풀어쓰기만 한다. 자격/금액 판정은 하지 않는다.
"""
import json
import re
from collections import OrderedDict

import httpx

from app import config
from app.schemas import ExplainStatus, MatchedPolicy, MatchRequest, MatchStatus

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_AI_ITEMS = 10

SYSTEM_PROMPT = """너는 청년 정책 추천 결과를 사용자에게 쉽게 설명하는 도우미다.
규칙:
- 입력 JSON의 facts에 있는 내용만 사용한다. facts에 없는 자격 조건, 금액, 기간, 혜택은 절대 만들거나 추측하지 않는다.
- 정책 이름, 금액, 나이, 날짜 등 숫자는 facts에 있는 값 그대로만 쓴다.
- needs_check_reasons가 있으면 '신청 가능하다'고 단정하지 말고 해당 내용을 추가로 확인해야 한다고 알려준다.
- 각 설명은 한국어 존댓말 1~2문장, 100자 이내로 쓴다.
- 출력은 JSON 객체 하나만: {"설명": ...} 형태가 아니라 {"<policy_id>": "<설명>", ...}. 다른 텍스트 금지."""


def build_facts(m: MatchedPolicy, req: MatchRequest) -> dict:
    p = m.policy
    facts = {
        "policy_name": p.name,
        "category": p.category.value,
        "user_age": req.age,
        "user_region": req.region,
        "user_status": req.status.value,
        "age_range": [p.min_age, p.max_age],
        "policy_region": p.region,
        "allowed_statuses": [s.value for s in p.eligible_statuses] if p.eligible_statuses else None,
        "interest_match": m.interest_match,
        "match_status": m.match_status.value,
        "needs_check_reasons": m.needs_check_reasons,
        "benefit_text": p.benefit_amount,
    }
    if m.benefit_calc.amount is not None and m.benefit_calc.type is not None:
        facts["benefit_type"] = m.benefit_calc.type.value
        facts["benefit_amount_won"] = m.benefit_calc.amount
        facts["benefit_is_maximum"] = m.benefit_calc.is_maximum
    return facts


def template_reason(m: MatchedPolicy, req: MatchRequest) -> str:
    """AI 없이 만드는 기본 설명 (판정 결과 그대로)."""
    p = m.policy
    parts = [f"{req.age}세, {req.region} 거주 조건에 맞습니다."]
    if p.eligible_statuses:
        parts.append(f"'{req.status.value}' 상태가 신청 대상에 포함됩니다.")
    if m.interest_match and req.interests:
        parts.append(f"관심 분야({p.category.value})와 일치합니다.")
    if m.needs_check_reasons:
        parts.append("다만 추가 확인이 필요합니다: " + " / ".join(m.needs_check_reasons))
    return " ".join(parts)


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+", text.replace(",", "")))


def _is_grounded(reason: str, facts: dict, req: MatchRequest) -> bool:
    """설명 속 숫자가 모두 facts에 있는 값인지 검사 (지어낸 금액·나이 차단)."""
    allowed = _numbers(json.dumps(facts, ensure_ascii=False))
    return _numbers(reason) <= allowed


def _call_openrouter(facts_by_id: dict[str, dict], system_prompt: str = SYSTEM_PROMPT) -> dict[str, str]:
    resp = httpx.post(
        OPENROUTER_URL,
        headers={"Authorization": f"Bearer {config.OPENROUTER_API_KEY}"},
        json={
            "model": config.OPENROUTER_MODEL,
            "temperature": 0,
            "max_tokens": 300 * len(facts_by_id) + 1000,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps({"facts": facts_by_id}, ensure_ascii=False)},
            ],
        },
        timeout=config.OPENROUTER_TIMEOUT,
    )
    resp.raise_for_status()
    choice = resp.json()["choices"][0]
    content = choice["message"].get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError(f"empty content (finish_reason={choice.get('finish_reason')})")
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip())
    data = json.loads(content)
    if not isinstance(data, dict):
        raise ValueError("unexpected response shape")
    return {k: v for k, v in data.items() if isinstance(v, str) and v.strip()}


def add_explanations(items: list[MatchedPolicy], req: MatchRequest) -> tuple[ExplainStatus, str | None]:
    """각 항목에 reason/reason_source를 채운다. 절대 예외를 밖으로 던지지 않는다."""
    for m in items:
        m.reason = template_reason(m, req)
        m.reason_source = "template"

    if not req.explain or not items:
        return ExplainStatus.DISABLED, None
    if not config.OPENROUTER_API_KEY:
        return ExplainStatus.UNAVAILABLE, "OPENROUTER_API_KEY가 설정되지 않아 기본 설명만 제공합니다."

    targets = items[:MAX_AI_ITEMS]
    facts_by_id = {m.policy.id: build_facts(m, req) for m in targets}
    try:
        ai = _call_openrouter(facts_by_id)
    except httpx.TimeoutException:
        return ExplainStatus.FAILED, "OpenRouter 응답 시간 초과"
    except httpx.HTTPStatusError as e:
        return ExplainStatus.FAILED, f"OpenRouter HTTP {e.response.status_code} 오류"
    except httpx.HTTPError as e:
        return ExplainStatus.FAILED, f"OpenRouter 연결 실패 ({type(e).__name__})"
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        return ExplainStatus.FAILED, f"OpenRouter 응답 형식 오류 ({type(e).__name__})"
    except Exception as e:  # 설명 실패가 추천 응답을 깨뜨리면 안 된다
        return ExplainStatus.FAILED, f"AI 설명 생성 중 오류 ({type(e).__name__})"

    used = 0
    for m in targets:
        text = ai.get(m.policy.id)
        if text and _is_grounded(text, facts_by_id[m.policy.id], req):
            m.reason, m.reason_source = text.strip(), "ai"
            used += 1
    if used == 0:
        return ExplainStatus.FAILED, "AI 설명이 검증을 통과하지 못해 기본 설명만 제공합니다."
    return ExplainStatus.OK, None


# =====================================================================================
# /api/recommend 전용: 자격 판정·금액 계산은 Python이 끝낸 뒤, AI는 '추천 이유 문장'만 쉽게 풀어쓴다.
# - AI에는 허용 목록(allow-list)의 정보만 보낸다: 정책 공개 정보 + 일반화된 일치/확인 문구.
#   소득, 정확한 나이, 학력·학적, 거주 형태·가족 동거, 희망 지원(심리상담 등), '기타' 직접 입력은 보내지 않는다.
# - AI 문장이 자격/수령을 단정하거나, facts에 없는 숫자를 쓰면 버리고 기본 설명으로 대체한다.
# =====================================================================================
SYSTEM_PROMPT_V2 = """너는 청년 정책 추천 결과를 사용자에게 쉽게 설명하는 도우미다.
규칙:
- 입력 JSON의 facts에 있는 내용만 사용한다. facts에 없는 자격 조건, 금액, 기간, 혜택은 절대 만들거나 추측하지 않는다.
- 정책 이름, 금액, 날짜 등 숫자는 facts에 있는 값 그대로만 쓴다.
- 사용자의 나이, 소득, 거주지, 학력, 주거 상황 같은 개인 정보는 언급하지 않는다. fit_points의 일반적인 표현만 쓴다.
- match_status가 needs_check이거나 needs_check_points가 있으면 '신청 가능하다', '받을 수 있다', '대상이다'라고 단정하지 말고, 확인이 필요하다는 점을 알려준다.
- match_status가 eligible이어도 '반드시', '무조건', '확실히'처럼 보장하는 표현은 쓰지 않는다. 최종 자격은 공고에서 확인해야 한다.
- 각 설명은 한국어 존댓말 1~2문장, 100자 이내로 쓴다.
- 출력은 JSON 객체 하나만: {"<policy_id>": "<설명>", ...} 형태. 다른 텍스트 금지."""

MAX_REASON_LEN = 200
_ASSERTIVE = re.compile(
    r"신청\s*(이\s*)?가능(합니다|해요|하세요|해)|신청할\s*수\s*있(습니다|어요|으세요)|받을\s*수\s*있(습니다|어요|으세요)"
    r"|수령\s*(이\s*)?가능(합니다|해요)|(자격|조건)(이|을)\s*(됩니다|충족합니다|충족해요|갖췄)|대상(입니다|이에요|이예요|이세요)"
    r"|해당(됩니다|돼요|해요|하세요)|지급(됩니다|돼요)"
)
_OVERCLAIM = re.compile(r"반드시|무조건|확실히|보장|100\s*%")

_AI_CACHE: "OrderedDict[tuple, str]" = OrderedDict()
_AI_CACHE_MAX = 512


def clear_explain_cache() -> None:
    _AI_CACHE.clear()


def is_over_assertive(reason: str, match_status: str) -> bool:
    """AI 문장이 신청 가능/수령을 단정하는지 검사. needs_check 정책에는 단정 표현을 허용하지 않는다."""
    if _OVERCLAIM.search(reason):
        return True
    return match_status == MatchStatus.NEEDS_CHECK.value and bool(_ASSERTIVE.search(reason))


def build_recommend_facts(item, fit: list[str], needs: list[str]) -> dict:
    """item: RecommendedPolicy. 반환 값이 외부 AI로 나가는 전부다 (허용 목록)."""
    p, calc = item.policy, item.benefit_calc
    facts = {
        "policy_name": p.name,
        "category": p.category.value,
        "benefit_text": p.benefit_amount,
        "match_status": item.match_status.value,
        "application_state": item.application_state,
        "fit_points": fit,
        "needs_check_points": needs,
    }
    if p.apply_end is not None:
        facts["apply_end"] = p.apply_end.isoformat()
    if calc.amount is not None and calc.type is not None:
        facts["benefit_type"] = calc.type.value
        facts["benefit_amount_won"] = calc.amount
        facts["benefit_is_maximum"] = calc.is_maximum
    return facts


def template_reason_recommend(item) -> str:
    """AI 없이 만드는 기본 설명. 판정 결과(fit_reasons/needs_check_reasons)를 그대로 옮긴다."""
    parts = []
    if item.fit_reasons:
        parts.append("맞는 점: " + ", ".join(item.fit_reasons[:3]) + ".")
    else:
        parts.append("입력하신 나이·지역 조건에 맞는 정책이에요.")
    if item.matched_wants:
        parts.append("원하신 " + ", ".join(item.matched_wants[:2]) + " 지원과 관련 있어요.")
    if item.needs_check_reasons:
        parts.append("다만 신청 가능 여부는 아직 확정이 아니에요. 확인할 내용: " + " / ".join(item.needs_check_reasons[:2]))
    return " ".join(parts)


def _safe_call(facts_by_id: dict[str, dict]) -> tuple[dict[str, str] | None, ExplainStatus | None, str | None]:
    try:
        return _call_openrouter(facts_by_id, SYSTEM_PROMPT_V2), None, None
    except httpx.TimeoutException:
        return None, ExplainStatus.FAILED, "OpenRouter 응답 시간 초과"
    except httpx.HTTPStatusError as e:
        return None, ExplainStatus.FAILED, f"OpenRouter HTTP {e.response.status_code} 오류"
    except httpx.HTTPError as e:
        return None, ExplainStatus.FAILED, f"OpenRouter 연결 실패 ({type(e).__name__})"
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        return None, ExplainStatus.FAILED, f"OpenRouter 응답 형식 오류 ({type(e).__name__})"
    except Exception as e:  # 설명 실패가 추천 응답을 깨뜨리면 안 된다
        return None, ExplainStatus.FAILED, f"AI 설명 생성 중 오류 ({type(e).__name__})"


def add_recommend_explanations(items: list, ctx: dict[str, dict], explain: bool) -> tuple[ExplainStatus, str | None]:
    """items(RecommendedPolicy)의 reason/reason_source를 채운다. 절대 예외를 밖으로 던지지 않는다.
    ctx[policy_id] = {"fit": [...], "needs": [...]}  (AI에 보내도 되는 일반 문구)"""
    for m in items:
        m.reason = template_reason_recommend(m)
        m.reason_source = "template"

    if not explain or not items:
        return ExplainStatus.DISABLED, None
    if not config.OPENROUTER_API_KEY:
        return ExplainStatus.UNAVAILABLE, "OPENROUTER_API_KEY가 설정되지 않아 기본 설명만 제공합니다."

    targets = items[:MAX_AI_ITEMS]
    facts_by_id, keys = {}, {}
    for m in targets:
        c = ctx[m.policy.id]
        facts_by_id[m.policy.id] = build_recommend_facts(m, c["fit"], c["needs"])
        keys[m.policy.id] = (json.dumps(facts_by_id[m.policy.id], ensure_ascii=False, sort_keys=True), config.OPENROUTER_MODEL)

    used = 0
    pending = {}
    for m in targets:
        cached = _AI_CACHE.get(keys[m.policy.id])
        if cached:
            m.reason, m.reason_source = cached, "ai"
            used += 1
        else:
            pending[m.policy.id] = facts_by_id[m.policy.id]

    if pending:
        ai, status, error = _safe_call(pending)
        if status is not None:
            return (ExplainStatus.OK, None) if used else (status, error)
        for m in targets:
            if m.policy.id not in pending:
                continue
            text = (ai.get(m.policy.id) or "").strip()
            if (text and len(text) <= MAX_REASON_LEN
                    and _is_grounded(text, pending[m.policy.id], None)
                    and not is_over_assertive(text, m.match_status.value)):
                m.reason, m.reason_source = text, "ai"
                _AI_CACHE[keys[m.policy.id]] = text
                if len(_AI_CACHE) > _AI_CACHE_MAX:
                    _AI_CACHE.popitem(last=False)
                used += 1
    if used == 0:
        return ExplainStatus.FAILED, "AI 설명이 검증을 통과하지 못해 기본 설명만 제공합니다."
    return ExplainStatus.OK, None
