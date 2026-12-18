"""추천 API 테스트용 정책 팩토리 / 요청 도우미."""
from datetime import date

from app.schemas import Policy, PolicyCategory, PolicySource


def mk(pid: str = "p1", **kw) -> Policy:
    """기본값: 전국·나이/상태 제한 없음·상시 모집·공고 확인 완료(null = 제한 없음)인 정책."""
    base = dict(
        id=pid, source=PolicySource.TEST, name=f"정책 {pid}", target="청년", min_age=None, max_age=None,
        region="전국", category=PolicyCategory.JOB, benefit_amount="지원금 안내", payment_method="현금",
        apply_start=None, apply_end=None, apply_url="https://example.com/x", conditions_verified=True,
        apply_always=True,
    )
    base.update(kw)
    return Policy(**base)


TODAY = date(2026, 6, 15)  # conftest 가 고정하는 오늘 날짜


def by_id(resp) -> dict:
    return {i["policy"]["id"]: i for i in resp.json()["items"]}


def order(resp) -> list[str]:
    return [i["policy"]["id"] for i in resp.json()["items"]]
