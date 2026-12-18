import os

from dotenv import load_dotenv

load_dotenv()

# 공공 API 키 (.env 에서만 관리, 코드/응답에 노출 금지)
YOUTH_POLICY_API_KEY: str = os.getenv("YOUTH_POLICY_API_KEY", "")
# 현재는 test 데이터만 지원. 공공 API 명세 확정 후 public_api 추가 예정
POLICY_DATA_SOURCE: str = os.getenv("POLICY_DATA_SOURCE", "test")

# 추천 이유 설명용 OpenRouter (키가 없으면 AI 설명 없이 기본 설명만 제공)
OPENROUTER_API_KEY: str = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_MODEL: str = os.getenv("OPENROUTER_MODEL", "anthropic/claude-haiku-5.5")
OPENROUTER_TIMEOUT: float = float(os.getenv("OPENROUTER_TIMEOUT", "10"))
