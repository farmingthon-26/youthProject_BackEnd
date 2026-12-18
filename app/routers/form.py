from fastapi import APIRouter

from app.form_options import build_form_options
from app.recommend_schemas import FormOptionsResponse

router = APIRouter(prefix="/api/form-options", tags=["Recommend"])


@router.get("", response_model=FormOptionsResponse, summary="입력 폼 선택지 (학력·학적 상태, 관심 분야별 추가 조건)")
def get_form_options():
    """프론트는 이 응답으로 입력 화면을 그린다. 선택한 관심 분야와 `show_for`가 겹치는 질문만 한 번씩 표시하고,
    모든 질문은 선택 사항이다. `allow_other`가 true인 질문은 '기타' 버튼을 붙이고, 선택했을 때만 입력창을 보여준다."""
    return build_form_options()
