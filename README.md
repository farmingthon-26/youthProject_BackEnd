# 26청춘 백엔드 API

청년 정책을 조회하고, 사용자 조건(나이·거주지·학력·관심 분야·추가 조건)에 맞는 정책을 추천 순서대로 돌려주는 REST API 서버입니다. (FastAPI)

- 프론트엔드 개발자용 안내 문서입니다. **전체 API 명세는 [`docs/API.md`](docs/API.md)**, OpenAPI 원본은 [`docs/openapi.json`](docs/openapi.json)입니다. 기존 `/api/match` 예시는 [`docs/match_api.md`](docs/match_api.md)에 있습니다.
- **추천 흐름(신규):** `GET /api/form-options`로 입력 선택지를 받아 화면을 그리고, 입력을 모두 받은 뒤 `POST /api/recommend`를 한 번 호출합니다. 기존 `POST /api/match`는 그대로 유지됩니다.
- 기본값은 **테스트 데이터**입니다 (`source: "test"`, ID가 `test-`로 시작, 실제 정책 아님). `POLICY_DATA_SOURCE=public_api`면 공공 청년정책 API(온통청년)를 사용하며, 조회에 실패하면 테스트 데이터로 대체되고 응답(`data_notice`)에 표시됩니다.
- ⚠️ 공공 API 연동은 공식 문서의 필드명으로 구현했지만 **API 키로 실제 호출해 검증하지는 못했습니다.** 응답에 없는 정책 정보(지원 금액·개월 수·중복 수혜·세부 자격)는 임의로 채우지 않고 "추가 확인 필요"로 처리합니다.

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
기본으로 로컬 개발 주소 **`http://localhost:5173`, `http://127.0.0.1:5173`** (Vite 기본 포트)가 항상 허용됩니다.
배포한 프론트엔드 주소는 환경변수 `CORS_ORIGINS`(쉼표로 여러 개, 예: `https://a.azurestaticapps.net,https://b.com`)로 추가합니다. 코드 수정은 필요 없습니다.

### 환경 변수 (`.env`)

| 이름 | 기본값 | 설명 |
|---|---|---|
| `CORS_ORIGINS` | (빈 값) | 허용할 프론트엔드 배포 주소(쉼표 구분). localhost 개발 주소는 항상 허용 |
| `POLICY_DATA_SOURCE` | `test` | `test`: 테스트 데이터 / `public_api`: 공공 API(실패 시 테스트 데이터로 대체) |
| `YOUTH_POLICY_API_KEY` | (빈 값) | 공공 API 키 (`.env`에만 작성, 응답·로그에 노출되지 않음) |
| `YOUTH_POLICY_API_URL` | 온통청년 `getPlcy` | 공공 API 주소 |
| `PUBLIC_API_PAGE_SIZE` / `PUBLIC_API_MAX_PAGES` | `100` / `50` | 공공 API 페이지 크기 / 최대 조회 페이지 수 |
| `PUBLIC_API_CACHE_TTL` | `21600` | 공공 API 결과 메모리 캐시 시간(초). 조회 실패 시 마지막 성공 결과 사용 |
| `POLICY_OVERRIDES_PATH` | `app/data/overrides.json` | 공고로 직접 확인한 자격 조건 보완 파일 |
| `OPENROUTER_API_KEY` | (빈 값) | AI 추천 이유 설명용 키. 없어도 추천은 정상 동작 |
| `OPENROUTER_MODEL` | `anthropic/claude-haiku-5.5` | AI 설명 모델 |
| `OPENROUTER_TIMEOUT` | `10` | AI 호출 타임아웃(초) |
| `AI_DAILY_CALL_LIMIT` / `AI_IP_HOURLY_LIMIT` | `300` / `20` | 정책 쉬운 설명·자유 질의응답의 하루 전체 / IP별 시간당 AI 호출 상한 (캐시 적중 제외, 초과 시 AI 없이 기본 안내) |

## 2. API 목록

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/health` | 서버 상태 확인 |
| GET | `/api/policies` | 정책 목록 (검색/필터/페이지) |
| GET | `/api/policies/{policy_id}` | 정책 상세 |
| POST | `/api/match` | 조건 기반 정책 추천 (기존 API · 유지, `status` 필수) |
| GET | `/api/form-options` | 입력 폼 선택지 (학력·학적 상태, 관심 분야별 추가 조건) |
| POST | `/api/recommend` | **맞춤 정책 추천 (신규)** — 추천 순서대로 페이지 반환 |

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

### 2-4. `GET /api/form-options` + `POST /api/recommend` — 신규 추천 흐름

1. 앱 시작 시 `GET /api/form-options`를 한 번 호출해 학력·학적 상태·관심 분야별 추가 조건 선택지를 받습니다. 선택한 관심 분야에 맞는 질문만, 같은 질문은 한 번만 보여주고, 모든 질문은 선택 사항입니다(선택하지 않은 항목은 "해당 없음"이 아니라 **미확인**). 질문마다 `기타` 버튼을 붙이고 눌렀을 때만 직접 입력창을 보여주세요.
2. **입력을 모두 받은 뒤** `POST /api/recommend`를 호출합니다. 필수는 `age`, `region`뿐이고 `status`는 보내지 않아도 됩니다.

```json
{
  "age": 25, "region": "서울", "interests": ["주거", "교육"],
  "education_level": "4년제 대학교", "enrollment_status": "재학",
  "answers": { "housing_type": ["monthly_rent"], "family_cohabitation": ["independent"], "wants": ["scholarship"] },
  "limit": 10, "offset": 0, "explain": true
}
```

3. 응답은 추천 순서대로 `limit`개씩 오며(`has_more`, `offset`으로 다음 페이지), 자격이 명확히 맞지 않거나 마감된 정책은 제외됩니다. 확인할 수 없는 조건은 탈락시키지 않고 `needs_check`로 표시합니다.
4. **`benefit_summary`는 페이지가 아니라 전체 추천 목록 기준**이고 모든 페이지에서 같은 값입니다(`scope` 참고). 페이지별 합계를 더하지 마세요.
5. 중복 수혜가 불가능한 정책은 합산하지 않고 `exclusive_alternatives`/`conflicts[].options`로 비교해서 보여주며, 중복 여부를 확인할 수 없는 정책은 합계에서 빼고 개별 지원금만 표시합니다. 금액·개월 수를 모르면 추정하지 않습니다.
6. 소득은 정확한 자격을 판정하지 않고 항상 공고 확인 대상입니다. `기타` 직접 입력은 선택지 이름과 정확히 같을 때만 반영하고, 그 외에는 `unresolved_inputs`로 안내하며 미확인 처리합니다. 사용자 정보는 외부 AI에 전달하지 않습니다.

### 2-5. 화면 확정안 흐름 (최신)

`GET /api/form-options`(관심 분야 묶음·질문 정의) → 5번 기본 정보 입력 후 `POST /api/preview`(예상 지원금 미리보기 + `follow_ups`) → 7번 추가 조건(모두 선택) 입력 후 `POST /api/recommend` → 정책 상세에서 `GET /api/policies/{id}`, `/faq`, `/easy-explanation`, `POST /ask`. 월세 시뮬레이션은 `POST /api/simulate/housing`입니다.

- 학력은 `education_basic`(고졸 이하/대학교 재학/대학교 졸업/기타), 학업 상태 `enrollment_status`, 근로 상태 `work_state`를 **각각 별도 필드**로 받고, `status`는 보내지 않아도 됩니다(`/api/match`는 기존 그대로).
- 시군구는 `district_code`(5자리)로 받고, 정확히 매칭하지 못하면 **세부 지역 확인 필요**로 표시합니다(자격 판정 안 함).
- 환산월세는 **공고에 적힌 전환율·상한만** 사용하며, 주거비 충족은 신청 자격 충족이 아닙니다. 지원금·중복 수혜·주거비 기준은 팀이 공고로 확인해 `overrides.json`에 추가합니다 → [`docs/overrides_guide.md`](docs/overrides_guide.md)
- 키(`YOUTH_POLICY_API_KEY`, `OPENROUTER_API_KEY`)는 백엔드 `.env`에서만 관리합니다.

자세한 필드·규칙·오류 예시는 [`docs/API.md`](docs/API.md) 4~5장과 **8장(최신 기준)** 을 보세요.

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
- `policy.source`가 `test`면 실제 정책이 아닙니다. 개발 중에는 "테스트" 배지 등으로 구분하면 좋습니다. `/api/recommend`는 `contains_test_data`, `data_sources`, `data_notice`로도 알려줍니다.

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
| `conditions_verified`, `notice_url`, `sub_region`, `extra_regions`, `apply_always`, `apply_closed`, `education_levels`, `enrollment_statuses`, `graduated_levels`, `housing_required`, `homeless_required`, `cohabiting_with_family`, `extra_conditions`, `support_tags` | - | `/api/recommend` 판정용 구조화 조건 (전부 선택, 설명은 `docs/API.md`) |

## 5. 에러 응답

| 코드 | 상황 |
|---|---|
| `404` | 존재하지 않는 `policy_id` |
| `422` | 잘못된 입력 (없는 `status`/`category` 값, 알 수 없는 지역, 나이 범위 초과 등). `detail`에 사유 포함 |

## 6. 프론트 연동 예시

`POST /api/recommend` + `GET /api/form-options` 호출 예시는 [`docs/API.md`](docs/API.md)의 TypeScript 예시를 참고하세요.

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
pip install -r requirements.txt -r requirements-dev.txt
pytest
```

- 테스트 중에는 **외부 HTTP 호출이 모두 차단**됩니다(`httpx.get`/`post`). AI(OpenRouter)와 공공 API는 모의 응답만 사용하므로 유료 API가 호출되지 않습니다.
- `tests/test_recommend_*.py`(추천 API·점수·AI), `tests/test_form_options.py`, `tests/test_public_api_normalize.py`(공공 API 정규화)가 신규 기능을 검증하고, 기존 `/api/match` 테스트는 그대로 통과해야 합니다.

```
main.py                 # FastAPI 앱, CORS, 라우터 등록
app/
  config.py             # 환경 변수
  schemas.py            # 정책·기존 /api/match 모델 (API 명세의 기준)
  recommend_schemas.py  # /api/recommend, /api/form-options 요청/응답 모델
  form_options.py       # 학력·학적 상태, 추가 조건 질문 정의, '기타' 입력 해석
  scoring.py            # 신청 자격 판정(통과/미확인/불일치) + 추천 순위 점수 (Python)
  regions.py            # 지역명 정규화
  benefits.py           # 지원금 계산·합산·중복 수혜 처리
  explain.py            # AI 추천 이유 생성 (OpenRouter). 자격·금액은 만들지 않고, 단정 표현은 기본 설명으로 대체
  routers/policies.py   # /api/policies
  routers/match.py      # /api/match (기존)
  routers/form.py       # /api/form-options
  routers/recommend.py  # /api/recommend
  data/                 # 테스트 데이터, 공공 API 조회·정규화, 공고 확인 보완(overrides.json)
docs/API.md             # 프론트 전달용 전체 API 명세
docs/openapi.json       # OpenAPI 원본
docs/match_api.md       # /api/match 응답 예시
tests/                  # 백엔드 테스트
```

> 정확한 최신 스펙은 서버 실행 후 `/docs`(Swagger)에서 확인할 수 있습니다.

## 8. Docker / Azure Container Apps 배포

### 로컬에서 Docker 실행
```bash
docker build -t youth-backend .
docker run -d --name youth-backend -p 8000:8000 --env-file .env youth-backend
curl http://localhost:8000/health
```
- 이미지에는 `main.py`, `app/`, `requirements.txt` 설치분만 들어갑니다. `.env`는 `.dockerignore`로 제외되므로 **키가 이미지에 포함되지 않습니다.**
- 컨테이너는 `0.0.0.0:${PORT}`(기본 `8000`)에서 대기하고, Azure ingress 뒤에서 실제 클라이언트 IP(`X-Forwarded-For`)를 사용합니다(IP별 AI 호출 제한용).
- `--env-file`은 값에 따옴표를 붙이면 따옴표까지 값으로 읽으므로 `KEY=value` 형태로 쓰세요.

### Azure Container Apps 배포
아래 `<...>`는 본인 값으로 바꿉니다. (Azure CLI 로그인: `az login`, 확장: `az extension add --name containerapp`)

```bash
RG=youth-rg; LOC=koreacentral; ACR=<고유한ACR이름>; ENV=youth-env; APP=youth-backend

# 1) 리소스 그룹 / 컨테이너 레지스트리 / 이미지 빌드 (로컬 Docker 없이 ACR에서 빌드)
az group create -n $RG -l $LOC
az acr create -n $ACR -g $RG --sku Basic --admin-enabled true
az acr build -r $ACR -t youth-backend:v1 .

# 2) Container Apps 환경 생성
az containerapp env create -n $ENV -g $RG -l $LOC

# 3) 앱 생성 (외부 접속 허용, 컨테이너 포트 8000). API 키는 secret 으로 저장
az containerapp create -n $APP -g $RG --environment $ENV \
  --image $ACR.azurecr.io/youth-backend:v1 \
  --registry-server $ACR.azurecr.io \
  --registry-username $(az acr credential show -n $ACR --query username -o tsv) \
  --registry-password $(az acr credential show -n $ACR --query "passwords[0].value" -o tsv) \
  --ingress external --target-port 8000 \
  --min-replicas 1 --max-replicas 2 \
  --secrets youth-api-key=<청년정책API키> openrouter-key=<OpenRouter키> \
  --env-vars POLICY_DATA_SOURCE=public_api \
             YOUTH_POLICY_API_KEY=secretref:youth-api-key \
             OPENROUTER_API_KEY=secretref:openrouter-key \
             CORS_ORIGINS=https://<프론트엔드주소>

# 4) 주소 확인 및 동작 확인
az containerapp show -n $APP -g $RG --query properties.configuration.ingress.fqdn -o tsv
curl https://<위에서 나온 FQDN>/health
```

- **Secrets**: 키는 `--secrets`로 저장하고 `secretref:`로만 환경변수에 연결합니다. 명령 기록에 키가 남지 않게 주의하고, GitHub·이미지에는 절대 넣지 않습니다. 키 변경은 `az containerapp secret set`으로 한 뒤 새 리비전이 필요하면 `az containerapp update`를 실행하세요.
- **CORS 변경**: `az containerapp update -n $APP -g $RG --set-env-vars CORS_ORIGINS=https://a.com,https://b.com`
- **코드 업데이트**: `az acr build ... -t youth-backend:v2 .` 후 `az containerapp update -n $APP -g $RG --image $ACR.azurecr.io/youth-backend:v2`
- **로그 확인**: `az containerapp logs show -n $APP -g $RG --follow`
- 공공 API 결과 캐시와 AI 호출 횟수는 **메모리에 저장**되므로 레플리카마다 따로 집계되고 재시작하면 초기화됩니다. 호출 상한을 엄격히 지키려면 `--max-replicas 1`로 두세요.
- 프론트 `.env` 등의 API 주소는 위 FQDN(`https://...azurecontainerapps.io`)으로 설정합니다.

