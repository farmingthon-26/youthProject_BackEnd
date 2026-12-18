import logging

from fastapi import APIRouter, HTTPException, Query

from app import config
from app.data.public_api import fetch_public_policies
from app.data.test_policies import TEST_POLICIES
from app.regions import normalize_region
from app.schemas import Policy, PolicyCategory, PolicyListResponse, PolicySource

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/policies", tags=["Policies"])


def load_policies() -> list[Policy]:
    """POLICY_DATA_SOURCE=public_api면 공공 API를 조회하고, 실패하면 테스트 데이터로 대체한다."""
    if config.POLICY_DATA_SOURCE == "public_api":
        try:
            items = fetch_public_policies(config.YOUTH_POLICY_API_KEY)
            if items:
                return items
            logger.warning("공공 API 결과가 비어 있어 테스트 데이터로 대체합니다.")
        except Exception as e:  # 키는 로그에 남기지 않는다
            logger.warning("공공 API 조회 실패 (%s) - 테스트 데이터로 대체합니다.", type(e).__name__)
    return TEST_POLICIES


@router.get("", response_model=PolicyListResponse, summary="정책 목록 조회 (검색/필터)")
def list_policies(
    q: str | None = Query(None, description="검색어 (정책명·신청 대상·지원금·지급 방식)"),
    category: str | None = Query(
        None, description="카테고리 필터 (빈 값이면 전체)",
        json_schema_extra={"enum": [c.value for c in PolicyCategory]},
    ),
    region: str | None = Query(None, description="지역 필터 (예: 서울). '전국' 정책도 함께 반환"),
    age: int | None = Query(None, ge=0, le=100, description="내 나이 (신청 가능 정책만)"),
    source: PolicySource | None = Query(None, description="데이터 출처 필터 (test / public_api)"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    items = load_policies()

    if category:
        try:
            category = PolicyCategory(category)
        except ValueError:
            raise HTTPException(
                status_code=422,
                detail=f"올바르지 않은 카테고리입니다. 가능한 값: {[c.value for c in PolicyCategory]}",
            )

    if source:
        items = [p for p in items if p.source == source]
    if category:
        items = [p for p in items if p.category == category]
    if region:
        region = normalize_region(region) or region.strip()
        items = [p for p in items if p.region == region or p.region == "전국"]
    if age is not None:
        items = [
            p for p in items
            if (p.min_age is None or age >= p.min_age) and (p.max_age is None or age <= p.max_age)
        ]
    if q:
        kw = q.strip().lower()
        items = [
            p for p in items
            if kw in " ".join([p.name, p.target, p.benefit_amount, p.payment_method]).lower()
        ]

    total = len(items)
    start = (page - 1) * size
    return PolicyListResponse(total=total, page=page, size=size, items=items[start:start + size])


@router.get("/{policy_id}", response_model=Policy, summary="정책 상세 조회")
def get_policy(policy_id: str):
    for p in load_policies():
        if p.id == policy_id:
            return p
    raise HTTPException(status_code=404, detail="정책을 찾을 수 없습니다.")
