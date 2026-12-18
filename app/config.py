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

# 공공 청년정책 API (온통청년 getPlcy). 키는 .env 에서만 관리하며 코드/응답/로그에 노출하지 않는다.
YOUTH_POLICY_API_URL: str = os.getenv("YOUTH_POLICY_API_URL", "https://www.youthcenter.go.kr/go/ythip/getPlcy")
PUBLIC_API_PAGE_SIZE: int = int(os.getenv("PUBLIC_API_PAGE_SIZE", "100"))
PUBLIC_API_MAX_PAGES: int = int(os.getenv("PUBLIC_API_MAX_PAGES", "50"))
PUBLIC_API_TIMEOUT: float = float(os.getenv("PUBLIC_API_TIMEOUT", "10"))
PUBLIC_API_CACHE_TTL: int = int(os.getenv("PUBLIC_API_CACHE_TTL", "21600"))  # 초 (기본 6시간)
# 공고로 직접 확인한 자격 조건 보완 데이터 (정책 ID → 필드). 파일이 없으면 보완 없이 동작한다.
POLICY_OVERRIDES_PATH: str = os.getenv(
    "POLICY_OVERRIDES_PATH", os.path.join(os.path.dirname(__file__), "data", "overrides.json"))

# AI 비용 상한 (정책 쉬운 설명·자유 질의응답). 캐시 적중은 횟수에 포함하지 않는다.
AI_DAILY_CALL_LIMIT: int = int(os.getenv("AI_DAILY_CALL_LIMIT", "300"))  # 서버 전체 하루 호출 수
AI_IP_HOURLY_LIMIT: int = int(os.getenv("AI_IP_HOURLY_LIMIT", "20"))  # IP별 시간당 호출 수

# CORS 허용 주소. 로컬 개발 주소는 항상 허용하고, 배포한 프론트엔드 주소는 CORS_ORIGINS(쉼표 구분)로 추가한다.
_LOCAL_CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
CORS_ORIGINS: list[str] = _LOCAL_CORS_ORIGINS + [
    o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", "").split(",")
    if o.strip().rstrip("/") and o.strip().rstrip("/") not in _LOCAL_CORS_ORIGINS
]
