"""추천 이유 설명 생성.
- 기본 설명(template)은 항상 코드로 만들어 AI 실패와 무관하게 제공한다.
- AI(OpenRouter)는 '이미 판정된 사실'을 쉬운 말로 풀어쓰기만 한다. 자격/금액 판정은 하지 않는다.
"""
import json
import re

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


def _call_openrouter(facts_by_id: dict[str, dict]) -> dict[str, str]:
    resp = httpx.post(
        OPENROUTER_URL,
        headers={"Authorization": f"Bearer {config.OPENROUTER_API_KEY}"},
        json={
            "model": config.OPENROUTER_MODEL,
            "temperature": 0,
            "max_tokens": 300 * len(facts_by_id) + 1000,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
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
