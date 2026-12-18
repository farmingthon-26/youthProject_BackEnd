"""공공 청년정책 API 조회 (명세 확정 전 자리표시).
실제 엔드포인트/응답 필드가 확정되면 fetch_public_policies 안을 구현한다.
어떤 실패든 호출부(load_policies)가 테스트 데이터로 대체하므로 예외를 그대로 던져도 된다."""
from app.schemas import Policy


class PublicApiError(Exception):
    pass


def fetch_public_policies(api_key: str) -> list[Policy]:
    if not api_key:
        raise PublicApiError("YOUTH_POLICY_API_KEY가 설정되지 않았습니다.")
    raise PublicApiError("공공 API 연동이 아직 구현되지 않았습니다.")
