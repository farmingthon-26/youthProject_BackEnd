# 26청춘 백엔드 API

청년 정책을 조회하고, 사용자 조건(나이·지역·현재 상태·관심 분야)에 맞는 정책을 추천해 주는 REST API 서버입니다. (FastAPI)

- 프론트엔드 개발자용 안내 문서입니다. 응답 필드 상세는 [`docs/match_api.md`](docs/match_api.md)도 참고하세요.
- 현재는 **테스트 데이터**로 동작합니다 (`source: "test"`, ID가 `test-`로 시작). 공공 API 연동은 진행 중입니다.

## 1. 서버 실행

```bash
pip install -r requirements.txt
cp .env.example .env        # 필요 시 값 수정 (없어도 기본값으로 동작)
uvicorn main:app --reload   # http://localhost:8000
```

| 주소 | 설명 |
|---|---|
| `http://localhost:8000/docs` | Swagger UI (API 직접 테스트 가능) |
| `http://localhost:8000/redoc` | ReDoc 문서 |
| `http://localhost:8000/health` | 서버 연결 확인 → `{"status": "ok"}` |

### CORS
프론트 개발 서버 주소 **`http://localhost:5173`, `http://127.0.0.1:5173`** (Vite 기본 포트)만 허용되어 있습니다.
다른 포트/도메인을 쓰면 `main.py`의 `allow_origins`에 추가해야 합니다.

### 환경 변수 (`.env`)

| 이름 | 기본값 | 설명 |
|---|---|---|
| `POLICY_DATA_SOURCE` | `test` | `test`: 테스트 데이터 / `public_api`: 공공 API(실패 시 테스트 데이터로 대체) |
| `YOUTH_POLICY_API_KEY` | (빈 값) | 공공 API 키 |
| `OPENROUTER_API_KEY` | (빈 값) | AI 추천 이유 설명용 키. 없어도 추천은 정상 동작 |
| `OPENROUTER_MODEL` | `anthropic/claude-haiku-5.5` | AI 설명 모델 |
| `OPENROUTER_TIMEOUT` | `10` | AI 호출 타임아웃(초) |

## 2. API 목록

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/health` | 서버 상태 확인 |
| GET | `/api/policies` | 정책 목록 (검색/필터/페이지) |
| GET | `/api/policies/{policy_id}` | 정책 상세 |
| POST | `/api/match` | 조건 기반 정책 추천 |

### 2-1. `GET /api/policies` — 정책 목록

쿼리 파라미터 (모두 선택)

| 이름 | 설명 |
|---|---|
| `q` | 검색어 (정책명·신청 대상·지원금·지급 방식에서 검색) |
| `category` | `일자리` / `주거` / `교육` / `금융` / `복지문화` / `창업` (잘못된 값이면 422) |
| `region` | 지역 (예: `서울`). **`전국` 정책도 함께 반환** |
| `age` | 내 나이 (0~100). 해당 나이에 신청 가능한 정책만 |
| `source` | `test` / `public_api` |
| `page` | 페이지 번호 (기본 1) |
| `size` | 페이지 크기 (기본 20, 최대 100) |

응답
```json
{ "total": 8, "page": 1, "size": 20, "items": [ /* Policy */ ] }
```

### 2-2. `GET /api/policies/{policy_id}` — 정책 상세
`Policy` 객체 1건을 반환합니다. 없으면 `404`.

### 2-3. `POST /api/match` — 정책 추천 (핵심 API)

요청
```json
{
  "age": 25,
  "region": "서울",
  "status": "취업준비",
  "interests": ["일자리", "주거"],
  "explain": true
}
```

| 필드 | 필수 | 설명 |
|---|---|---|
| `age` | O | 만 나이, 0~100 (숫자만, boolean 불가) |
| `region` | O | 거주 지역. 아래 지역 목록 또는 `서울특별시`, `Seoul` 같은 표기도 자동 변환 |
| `status` | O | `학생` / `취업준비` / `재직` / `창업준비` / `기타` |
| `interests` | X | `일자리` / `주거` / `교육` / `금융` / `복지문화` / `창업`. 비우거나 생략하면 전체 |
| `explain` | X | `true`(기본)면 AI 추천 이유 사용, `false`면 기본 설명만 |

지원 지역: 서울, 부산, 대구, 인천, 광주, 대전, 울산, 세종, 경기, 강원, 충북, 충남, 전북, 전남, 경북, 경남, 제주 (그 외 값은 `422`)

응답 구조 (요약)
```jsonc
{
  "total": 3,                    // 추천된 정책 수
  "items": [                     // 정렬: 관심 분야 일치 → 신청 가능(eligible) 순
    {
      "reason": "추천 이유 (화면에 표시)",
      "reason_source": "ai",     // ai | template
      "policy": { /* Policy */ },
      "benefit_calc": { /* 정책별 지원금 계산 */ },
      "match_status": "eligible",// eligible | needs_check
      "interest_match": true,
      "checks": [ { "item": "age", "result": "pass", "message": "나이 조건 충족" } ],
      "needs_check_reasons": []  // needs_check일 때 안내 문구들
    }
  ],
  "benefit_summary": { /* 지원금 합계 */ },
  "explain_status": "ok",        // ok | disabled | unavailable | failed
  "explain_error": null,
  "message": null,               // 결과가 0건일 때 보여줄 안내 문구
  "notice": "추천 결과는 참고용이며, ..."   // 화면 하단에 항상 표시 권장
}
```

## 3. 응답 해석 가이드 (화면 구현 시 중요)

### 추천 판정 규칙
- 나이 / 지역 / 현재 상태가 **맞지 않는 정책은 결과에서 제외**됩니다.
- 조건을 모두 충족하면 `eligible`(신청 가능).
- 소득·재산 조건이 있거나, 신청 기간이 지났거나/아직 시작 전이면 `needs_check`(**추가 확인 필요, 신청 가능 확정 아님**).
  이유는 `needs_check_reasons`에 문장으로 들어 있으니 그대로 안내 문구로 쓰면 됩니다.
- `interest_match`가 `true`인 정책이 위로 정렬됩니다.

### 지원금 표시 (`benefit_calc`, `benefit_summary`)
- `benefit_calc.type`: `monthly`(매월) / `one_time`(1회). `counted_in`: `confirmed` / `potential` / `none`(합산 제외). 제외·주의 사유는 `note`.
- **월 지급(`monthly_sum`)과 1회 지급(`one_time_sum`)은 반드시 따로 표시**하세요. 합치지 않습니다.
- `confirmed`는 신청 가능 정책만의 합계, `potential`은 추가 확인 필요 정책까지 포함한 예상치입니다. 화면에서 **"확정"과 "예상"을 구분**해 주세요.
- `period_total`이 `null`이면 "산정 불가"로 표시합니다 (개월 수를 모르는 월 지급 정책 포함).
- `includes_maximum_amounts`가 `true`면 "최대 약 OO원"으로 표시합니다.
- `conflicts`: 중복 수혜 불가 정책 묶음. 합산되지 않았으며 사용자가 하나를 골라야 합니다.
- `excluded`: 금액 정보가 없는 등의 이유로 합산에서 빠진 정책과 사유.

### AI 추천 이유 (`reason`, `explain_status`)
- `reason`은 항상 채워져 있습니다. `reason_source`가 `ai`면 AI가 풀어쓴 설명, `template`이면 기본 설명입니다.
- AI 키가 없거나 호출이 실패해도 추천 결과는 정상입니다 (`explain_status`: `unavailable` / `failed`). 별도 에러 처리 없이 `reason`만 보여주면 됩니다.

### 테스트 데이터 표시
- `policy.source`가 `test`면 실제 정책이 아닙니다. 개발 중에는 "테스트" 배지 등으로 구분하면 좋습니다.

## 4. Policy 객체

| 필드 | 타입 | 설명 |
|---|---|---|
| `id` | string | 정책 ID |
| `source` | `test` \| `public_api` | 데이터 출처 |
| `name` | string | 정책명 |
| `target` | string | 신청 대상 설명 |
| `min_age`, `max_age` | int \| null | 나이 제한 (null이면 제한 없음) |
| `region` | string | 지역 (`전국` 포함) |
| `category` | string | 일자리/주거/교육/금융/복지문화/창업 |
| `benefit_amount` | string | 지원금 설명 문구 (예: "월 20만원") |
| `payment_method` | string | 지급 방식 (현금, 바우처 등) |
| `apply_start`, `apply_end` | date \| null | 신청 기간 (`YYYY-MM-DD`, 상시면 null) |
| `apply_url` | string | 신청 링크 |
| `eligible_statuses` | string[] \| null | 신청 가능한 현재 상태 (null이면 제한 없음) |
| `income_condition` | string \| null | 소득·재산 등 추가 조건 설명 |
| `benefit_type`, `benefit_value`, `benefit_months`, `benefit_is_maximum`, `exclusive_with` | - | 지원금 계산용 내부 필드 (`benefit_calc`로 가공되어 제공됨) |

## 5. 에러 응답

| 코드 | 상황 |
|---|---|
| `404` | 존재하지 않는 `policy_id` |
| `422` | 잘못된 입력 (없는 `status`/`category` 값, 알 수 없는 지역, 나이 범위 초과 등). `detail`에 사유 포함 |

## 6. 프론트 연동 예시

```js
const res = await fetch("http://localhost:8000/api/match", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    age: 25,
    region: "서울",
    status: "취업준비",
    interests: ["일자리", "주거"],
  }),
});
if (!res.ok) throw new Error((await res.json()).detail);
const data = await res.json();
```

## 7. 테스트 / 프로젝트 구조

```bash
pip install -r requirements-dev.txt
pytest
```

```
main.py                 # FastAPI 앱, CORS, 라우터 등록
app/
  config.py             # 환경 변수
  schemas.py            # 요청/응답 모델 (API 명세의 기준)
  regions.py            # 지역명 정규화
  benefits.py           # 지원금 계산·합산·중복 수혜 처리
  explain.py            # AI 추천 이유 생성 (OpenRouter)
  routers/policies.py   # /api/policies
  routers/match.py      # /api/match
  data/                 # 테스트 데이터, 공공 API 연동
docs/match_api.md       # /api/match 응답 예시
tests/                  # 백엔드 테스트
```

> 정확한 최신 스펙은 서버 실행 후 `/docs`(Swagger)에서 확인할 수 있습니다.
