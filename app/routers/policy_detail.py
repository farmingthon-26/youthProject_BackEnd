from fastapi import APIRouter, HTTPException, Request

from app import policy_qa, scoring
from app.benefits import apply_benefits
from app.recommend_schemas import (
    AskRequest, AskResponse, EasyExplanationResponse, EvaluateResponse, FaqResponse, RecommendRequest,
)
from app.routers.policies import load_policies
from app.routers.recommend import build_items, to_closed_reference
from app.schemas import CheckResult, MatchCheck
from app.scoring import Tri, build_profile

router = APIRouter(prefix="/api/policies", tags=["Policy Detail"])


def _find(policy_id: str):
    policies = load_policies()
    for p in policies:
        if p.id == policy_id:
            return p, {x.id: x.name for x in policies}
    raise HTTPException(status_code=404, detail="정책을 찾을 수 없습니다.")


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.get("/{policy_id}/faq", response_model=FaqResponse,
            summary="자주 묻는 질문 (정책 데이터로 코드가 답변, AI 호출 없음)")
def faq(policy_id: str):
    p, names = _find(policy_id)
    return FaqResponse(policy_id=p.id, items=policy_qa.faq_items(p, names), official_url=policy_qa.official_url(p))


@router.post("/{policy_id}/evaluate", response_model=EvaluateResponse,
             summary="이 정책에 대한 내 판정·지원금 (추천과 같은 판정 엔진)")
def evaluate_policy(policy_id: str, req: RecommendRequest):
    """입력 프로필 기준으로 이 정책 한 건을 판정한다. 제외 사유가 있으면 `excluded`만 채운다."""
    p, _ = _find(policy_id)
    pr = build_profile(req)
    today = scoring.date.today()
    ev = scoring.evaluate(p, pr, today, allow_closed=True)
    if ev.excluded:
        return EvaluateResponse(policy_id=p.id, excluded=ev.excluded)
    if ev.state == "closed":  # 마감된 정책: 지난 공고 기준 비교 (신청 가능 여부·합계와 무관)
        m = to_closed_reference(ev, pr)
        return EvaluateResponse(
            policy_id=p.id, reference_only=True, match_status=m.match_status, application_state="closed",
            checks=m.checks, needs_check_reasons=m.needs_check_reasons, fit_reasons=m.fit_reasons,
            benefit_calc=m.benefit_calc, housing_cost=m.housing_cost, notice=m.reference_note)
    _, _, _, items, _ = build_items(req, [p])
    m = items[0]
    apply_benefits([m])
    return EvaluateResponse(
        policy_id=p.id, match_status=m.match_status, application_state=m.application_state, days_left=m.days_left,
        checks=m.checks, needs_check_reasons=m.needs_check_reasons, fit_reasons=m.fit_reasons,
        benefit_calc=m.benefit_calc, housing_cost=m.housing_cost)


@router.get("/{policy_id}/easy-explanation", response_model=EasyExplanationResponse,
            summary="AI 쉬운 설명 (정책 단위 공유 캐시, 실패·상한 초과 시 기본 설명)")
def easy_explanation(policy_id: str, request: Request):
    p, _ = _find(policy_id)
    text, source, cached = policy_qa.easy_explanation(p, _ip(request))
    return EasyExplanationResponse(policy_id=p.id, text=text, source=source, cached=cached)


@router.post("/{policy_id}/ask", response_model=AskResponse,
             summary="정책 질의응답: FAQ는 코드가 답변, 자유 질문만 AI (데이터에 없으면 공식 공고 안내)")
def ask(policy_id: str, body: AskRequest, request: Request):
    p, names = _find(policy_id)
    return AskResponse(**policy_qa.ask(p, body.question, _ip(request), names))
