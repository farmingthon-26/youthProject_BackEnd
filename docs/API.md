# 26청춘 백엔드 API 명세서 (프론트엔드 전달용)

> 기준: 현재 구현된 백엔드 코드(`app/`)와 FastAPI가 생성한 OpenAPI 명세(`docs/openapi.json`).
> 아래 응답 예시는 실제 앱을 호출해 얻은 값입니다. 예외로 **AI 설명이 성공한 예시(3-3)** 만 외부 API 호출을 모의(mock)해 만든 것이라 문장 내용은 샘플입니다.
> 이번에 추가된 `GET /api/form-options`, `POST /api/recommend`(4~5장)는 입력을 모두 받은 뒤 한 번 호출하는 새 추천 흐름이며, `POST /api/match`(3장)는 기존 그대로 유지됩니다.
> 최신 스펙은 서버 실행 후 `http://localhost:8000/docs` (Swagger UI)에서도 확인할 수 있습니다.

## 0. 공통 사항

| 항목 | 값 |
|---|---|
| Base URL (로컬) | `http://localhost:8000` |
| 형식 | 요청·응답 모두 `application/json` (UTF-8) |
| 인증 | 없음 (프론트에서 API 키를 보낼 필요 없음) |
| CORS 허용 Origin | `http://localhost:5173`, `http://127.0.0.1:5173` (다른 Origin은 백엔드 `main.py` 수정 필요) |
| 서버 실행 | `uvicorn main:app --reload` |

### API 목록

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/health` | 서버 연결 확인 |
| GET | `/api/policies` | 정책 목록 조회 (검색·필터·페이지) |
| GET | `/api/policies/{policy_id}` | 정책 상세 조회 |
| POST | `/api/match` | 맞춤 정책 추천 (기존 API · 유지) |
| GET | `/api/form-options` | 입력 폼 선택지 (학력·학적 상태, 관심 분야별 추가 조건) |
| POST | `/api/recommend` | **맞춤 정책 추천 (신규)** — 나이·거주지·학력·관심 분야·추가 조건, 추천 순서대로 페이지 반환 |
| POST | `/api/preview` | 기본 정보만으로 예상 지원금 미리보기 + 추가 질문(`follow_ups`) — **8장** |
| POST | `/api/simulate/housing` | 월세 시뮬레이션(환산월세 포함) — **8장** |
| GET | `/api/policies/{policy_id}/faq` | 자주 묻는 질문 (정책 데이터로 답변, AI 없음) — **8장** |
| POST | `/api/policies/{policy_id}/evaluate` | 이 정책에 대한 내 판정·지원금 — **8장** |
| GET | `/api/policies/{policy_id}/easy-explanation` | AI 쉬운 설명 — **8장** |
| POST | `/api/policies/{policy_id}/ask` | 정책 질의응답 (FAQ는 코드, 자유 질문만 AI) — **8장** |

> **최신 화면 확정안(5번 기본 학력 4지선다, 시군구, 주거비, 참여기반 등)은 8장이 기준입니다.** 4~5장의 `education_level` 중심 설명은 하위 호환용입니다.

### 데이터 출처 안내 (중요)
- 정책 데이터는 `source`로 구분합니다. **`test` = 개발용 테스트 데이터**(id가 `test-`로 시작, 링크는 `example.com`, 실제 정책 아님), **`public_api` = 공공 청년정책 API(온통청년) 데이터**입니다.
- 서버 환경 변수 `POLICY_DATA_SOURCE=test`(기본)이면 테스트 데이터 8건(`test-001` ~ `test-008`)만 사용합니다.
- `POLICY_DATA_SOURCE=public_api`이면 공공 API를 조회해 사용합니다(결과는 서버 메모리에 캐시). **조회에 실패하면 테스트 데이터로 대체**되며, `/api/recommend` 응답의 `data_notice`/`contains_test_data`/`data_sources`로 화면에서 구분할 수 있습니다.
- 공공 API 응답에 없는 정보(지원 금액·개월 수·중복 수혜 여부·세부 자격)는 **채우지 않고 미확인**으로 둡니다. 공공 API 정책은 공고 확인 전까지 `conditions_verified=false`이며 항상 `needs_check`(추가 확인 필요)입니다.
- 공공 API는 **실제 호출로 응답 형식을 확인**했습니다(4,000건, 40페이지). 확인 결과는 8-9장 참고. 정책 지원 금액·개월 수·중복 수혜·주거비 기준은 API에 구조화돼 있지 않아 **팀이 공고로 확인해 `overrides.json`에 추가**해야 합니다(`docs/overrides_guide.md`).

### 공통 Enum 값

| 이름 | 값 |
|---|---|
| 카테고리 (`PolicyCategory`) | `일자리`, `주거`, `교육`, `금융`, `복지문화`, `창업`, `참여기반` |
| 현재 상태 (`UserStatus`) | `학생`, `취업준비`, `재직`, `창업준비`, `기타` |
| 지역 | `서울`, `부산`, `대구`, `인천`, `광주`, `대전`, `울산`, `세종`, `경기`, `강원`, `충북`, `충남`, `전북`, `전남`, `경북`, `경남`, `제주` (정책 데이터에는 `전국`도 있음) |
| 데이터 출처 (`PolicySource`) | `test`, `public_api` |
| 학력 (`EducationLevel`) | `중학교 이하`, `고등학교`, `전문대학교`, `4년제 대학교`, `대학원 석사`, `대학원 박사`, `기타` |
| 학적 상태 (`EnrollmentStatus`) | `재학`, `휴학`, `졸업예정`, `수료`, `졸업`, `중퇴` (학력별로 선택 가능한 값이 다름, 4장 참고) |
| 주거 형태 (`HousingType`) | `월세`, `전세`, `자가`, `기숙사` |
| 지원금 구분 (`BenefitType`) | `monthly`(매월), `one_time`(1회) |

---

## 1. 서버 확인 `GET /health`

- 요청값 없음
- 응답 `200`
```json
{
  "status": "ok"
}
```

---

## 2. 정책 조회

### 2-1. 정책 목록 `GET /api/policies`

쿼리 파라미터 (모두 선택)

| 이름 | 타입 | 기본값 | 제약 | 설명 |
|---|---|---|---|---|
| `q` | string | - | - | 검색어. 정책명·신청 대상·지원금 문구·지급 방식에서 대소문자 무시 부분 일치 |
| `category` | string | - | 카테고리 6종 중 하나 | 빈 값이면 전체 |
| `region` | string | - | - | 지역 필터. `서울특별시`, `Seoul` 등은 `서울`로 변환. **해당 지역 + `전국` 정책**을 반환 |
| `age` | integer | - | 0~100 | 이 나이로 신청 가능한 정책만 (`min_age`/`max_age`가 null이면 제한 없음으로 간주) |
| `source` | string | - | `test` / `public_api` | 데이터 출처 필터 |
| `page` | integer | `1` | ≥ 1 | 페이지 번호 |
| `size` | integer | `20` | 1~100 | 페이지 크기 |

- 조건은 모두 AND로 적용됩니다.
- 이 API는 신청 기간/상태/소득은 판정하지 않습니다 (판정은 `/api/match`).
- `region`에 알 수 없는 값을 넣어도 에러 없이 입력값 그대로 비교합니다 (결과는 `전국` 정책만 나올 수 있음).

요청 예시
```
GET /api/policies?category=주거&region=서울&age=25&size=10
```

응답 `200`
```json
{
  "total": 2,
  "page": 1,
  "size": 10,
  "items": [
    {
      "id": "test-001",
      "source": "test",
      "name": "[테스트] 청년 월세 지원",
      "target": "무주택 청년 1인 가구",
      "min_age": 19,
      "max_age": 34,
      "region": "전국",
      "category": "주거",
      "benefit_amount": "월 20만원",
      "payment_method": "현금",
      "apply_start": "2026-01-01",
      "apply_end": "2026-12-31",
      "apply_url": "https://example.com/test/001",
      "eligible_statuses": null,
      "income_condition": "중위소득 150% 이하 (테스트 조건)",
      "benefit_type": "monthly",
      "benefit_value": 200000,
      "benefit_months": null,
      "benefit_is_maximum": false,
      "exclusive_with": [
        "test-008"
      ],
      "conditions_verified": true,
      "notice_url": null,
      "sub_region": null,
      "extra_regions": [],
      "apply_always": false,
      "apply_closed": false,
      "education_levels": null,
      "enrollment_statuses": null,
      "graduated_levels": null,
      "housing_required": [
        "월세"
      ],
      "homeless_required": true,
      "cohabiting_with_family": false,
      "extra_conditions": [],
      "support_tags": [
        "independence",
        "living_cost"
      ]
    },
    {
      "id": "test-008",
      "source": "test",
      "name": "[테스트] 서울 청년 전세보증금 이자 지원",
      "target": "서울 거주 무주택 청년",
      "min_age": 19,
      "max_age": 39,
      "region": "서울",
      "category": "주거",
      "benefit_amount": "대출이자 최대 연 150만원",
      "payment_method": "이자 환급",
      "apply_start": "2026-05-01",
      "apply_end": "2026-06-30",
      "apply_url": "https://example.com/test/008",
      "eligible_statuses": null,
      "income_condition": "부부합산 소득 기준 있음 (테스트 조건)",
      "benefit_type": null,
      "benefit_value": null,
      "benefit_months": null,
      "benefit_is_maximum": false,
      "exclusive_with": [
        "test-001"
      ],
      "conditions_verified": true,
      "notice_url": null,
      "sub_region": null,
      "extra_regions": [],
      "apply_always": false,
      "apply_closed": false,
      "education_levels": null,
      "enrollment_statuses": null,
      "graduated_levels": null,
      "housing_required": [
        "전세"
      ],
      "homeless_required": true,
      "cohabiting_with_family": null,
      "extra_conditions": [],
      "support_tags": [
        "loan_interest",
        "independence"
      ]
    }
  ]
}
```

| 필드 | 타입 | 설명 |
|---|---|---|
| `total` | integer | 필터 조건에 맞는 전체 개수 (페이지와 무관) |
| `page` | integer | 요청한 페이지 |
| `size` | integer | 요청한 페이지 크기 |
| `items` | Policy[] | 현재 페이지의 정책들 (아래 Policy 객체 참고) |

### 2-2. 정책 상세 `GET /api/policies/{policy_id}`

| 경로 변수 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `policy_id` | string | O | 정책 ID (예: `test-005`) |

요청 예시
```
GET /api/policies/test-005
```

응답 `200` — Policy 객체 1건
```json
{
  "id": "test-005",
  "source": "test",
  "name": "[테스트] 청년 문화패스",
  "target": "만 19~24세 청년",
  "min_age": 19,
  "max_age": 24,
  "region": "전국",
  "category": "복지문화",
  "benefit_amount": "연 15만원",
  "payment_method": "바우처",
  "apply_start": "2026-02-01",
  "apply_end": "2026-11-30",
  "apply_url": "https://example.com/test/005",
  "eligible_statuses": null,
  "income_condition": null,
  "benefit_type": null,
  "benefit_value": null,
  "benefit_months": null,
  "benefit_is_maximum": false,
  "exclusive_with": null,
  "conditions_verified": true,
  "notice_url": null,
  "sub_region": null,
  "extra_regions": [],
  "apply_always": false,
  "apply_closed": false,
  "education_levels": null,
  "enrollment_statuses": null,
  "graduated_levels": null,
  "housing_required": null,
  "homeless_required": null,
  "cohabiting_with_family": null,
  "extra_conditions": [],
  "support_tags": [
    "culture"
  ]
}
```

### Policy 객체

| 필드 | 타입 | null 가능 | 설명 |
|---|---|---|---|
| `id` | string | X | 정책 ID |
| `source` | `"test"` \| `"public_api"` | X | 데이터 출처 |
| `name` | string | X | 정책명 |
| `target` | string | X | 신청 대상 설명 |
| `min_age` | integer | O | 최소 나이 (null이면 제한 없음) |
| `max_age` | integer | O | 최대 나이 (null이면 제한 없음) |
| `region` | string | X | 지역 (`전국` 포함) |
| `category` | string(Enum) | X | 카테고리 |
| `benefit_amount` | string | X | 지원금 설명 문구 (표시용, 예: "월 20만원") |
| `payment_method` | string | X | 지급 방식 |
| `apply_start` | string(date `YYYY-MM-DD`) | O | 신청 시작일 (null이면 상시) |
| `apply_end` | string(date `YYYY-MM-DD`) | O | 신청 마감일 (null이면 상시) |
| `apply_url` | string | X | 신청 링크 |
| `eligible_statuses` | string[](UserStatus) | O | 신청 가능한 현재 상태 (null이면 제한 없음) |
| `income_condition` | string | O | 소득·재산 등 추가 조건 설명 (있으면 추천 시 "추가 확인 필요") |
| `benefit_type` | `"monthly"` \| `"one_time"` | O | 지원금 구분 (모르면 null) |
| `benefit_value` | integer(≥0) | O | 지원금 금액(원). monthly면 월 금액 (모르면 null) |
| `benefit_months` | integer(≥1) | O | monthly 지급 개월 수 (모르면 null) |
| `benefit_is_maximum` | boolean | X | `benefit_value`가 "최대" 금액인지 |
| `exclusive_with` | string[] | O | 중복 수혜 불가 정책 ID. `[]`=중복 제한 없음 확인됨, null=확인 불가 |
| `conditions_verified` | boolean | X | 공고로 자격 조건을 확인했는지. true면 null 조건은 "제한 없음", false면 "미확인" |
| `notice_url` | string | O | 자격 조건 확인에 쓴 공식 공고 링크 |
| `sub_region` | string | O | 시군구 등 세부 지역 조건 (있으면 항상 추가 확인 필요) |
| `extra_regions` | string[] | X | `region` 외에 신청 가능한 시도 |
| `apply_always` | boolean | X | 상시 모집이 확인됨 |
| `apply_closed` | boolean | X | 공급처가 마감으로 표시함 |
| `education_levels` | string[] | O | 대상 학교 단계 (가장 최근에 다니는/다닌 학교 기준) |
| `enrollment_statuses` | string[] | O | 대상 학적 상태 (공고에 명시된 상태만) |
| `graduated_levels` | string[] | O | "최종 졸업 학력" 조건. 사용자가 해당 단계를 `졸업`으로 입력해야 확인 가능 |
| `housing_required` | string[] | O | 신청 가능한 주거 형태 |
| `homeless_required` | boolean | O | true=무주택 필요, false=주택 보유 필요 |
| `cohabiting_with_family` | boolean | O | true=가족과 함께 사는 사람만, false=가족과 따로 사는 사람만 (주거 형태와 별개) |
| `extra_conditions` | string[] | X | 구조화하지 못한 자격 조건 문구 (있으면 항상 추가 확인 필요) |
| `support_tags` | string[] | X | 정책이 제공하는 지원 종류 코드 (`scholarship` 등, 희망 지원 매칭용) |

> 위 새 필드는 `/api/recommend`의 판정에만 쓰이며 기존 `/api/match`·`/api/policies` 동작에는 영향이 없습니다. 값이 `null`/`[]`/`false`인 것이 "제한 없음"을 뜻하려면 `conditions_verified=true`여야 합니다.

> `benefit_*`, `exclusive_with`는 지원금 계산용 필드입니다. 화면에 표시할 금액은 `benefit_amount`(문구)를 쓰거나, 추천 결과의 `benefit_calc`를 쓰세요.

### 정책 조회 오류 응답

**정책을 찾을 수 없음** — 없는 `policy_id`
`404`
```json
{
  "detail": "정책을 찾을 수 없습니다."
}
```

**잘못된 카테고리** — `GET /api/policies?category=없음` (직접 만든 오류라 `detail`이 **문자열**)
`422`
```json
{
  "detail": "올바르지 않은 카테고리입니다. 가능한 값: ['일자리', '주거', '교육', '금융', '복지문화', '창업']"
}
```

**잘못된 나이** — `GET /api/policies?age=200` (FastAPI 검증 오류, `detail`이 **배열**)
`422`
```json
{
  "detail": [
    {
      "type": "less_than_equal",
      "loc": [
        "query",
        "age"
      ],
      "msg": "Input should be less than or equal to 100",
      "input": "200",
      "ctx": {
        "le": 100
      }
    }
  ]
}
```

**잘못된 페이지** — `GET /api/policies?page=0`
`422`
```json
{
  "detail": [
    {
      "type": "greater_than_equal",
      "loc": [
        "query",
        "page"
      ],
      "msg": "Input should be greater than or equal to 1",
      "input": "0",
      "ctx": {
        "ge": 1
      }
    }
  ]
}
```

**잘못된 출처** — `GET /api/policies?source=x`
`422`
```json
{
  "detail": [
    {
      "type": "enum",
      "loc": [
        "query",
        "source"
      ],
      "msg": "Input should be 'test' or 'public_api'",
      "input": "x",
      "ctx": {
        "expected": "'test' or 'public_api'"
      }
    }
  ]
}
```

---

## 3. 맞춤 정책 추천 `POST /api/match` (기존 API · 유지)

사용자의 나이·지역·현재 상태·관심 분야로 정책을 추천합니다. 한 번의 호출로 **추천 목록 + 지원금 계산 + 추천 이유**가 모두 내려옵니다.

### 요청 본문 (`Content-Type: application/json`)

| 필드 | 타입 | 필수 | 기본값 | 제약 / 설명 |
|---|---|---|---|---|
| `age` | integer | **O** | - | 만 나이, 0~100. 숫자만 허용 (`true` 같은 boolean은 422) |
| `region` | string | **O** | - | 거주 지역. 위 지역 목록 또는 `서울특별시`·`Seoul` 같은 표기(자동 변환). `전국`도 허용. 공백은 무시. 그 외는 422 |
| `status` | string(Enum) | **O** | - | `학생` / `취업준비` / `재직` / `창업준비` / `기타` |
| `interests` | string[](Enum) | X | `[]` | 관심 분야. 비우거나 생략하면 전체를 관심으로 간주 |
| `explain` | boolean | X | `true` | `true`면 AI 추천 이유 시도, `false`면 기본 설명만 |

요청 예시
```json
{
  "age": 25,
  "region": "서울",
  "status": "취업준비",
  "interests": [
    "일자리",
    "주거"
  ],
  "explain": true
}
```

### 추천 판정 규칙
1. **나이** `min_age`~`max_age` 밖이면 제외 (null이면 제한 없음)
2. **지역** 정책 지역이 `전국`이거나 입력 지역과 같아야 함. 아니면 제외
3. **현재 상태** 정책에 `eligible_statuses`가 있는데 입력 상태가 없으면 제외 (null이면 제한 없음)
4. **소득** `income_condition`이 있으면 사용자 소득을 받지 않으므로 확정 불가 → `needs_check`
5. **신청 기간** 오늘이 `apply_end` 이후이거나 `apply_start` 이전이면 제외하지 않고 `needs_check` (`period` 항목)
6. 위 1~3을 통과하고 4·5에 걸리지 않으면 `eligible`

정렬: **관심 분야 일치 → 신청 가능(eligible)** 우선. (나머지는 데이터 순서 유지)

### 응답 `200` — 예시 (items는 4건 중 2건만 발췌)
> 예시는 오늘이 2026-03-15라고 가정하고 `explain: false`로 호출한 결과입니다. 실제 오늘 날짜에 따라 `match_status`·`checks`(period)가 달라집니다.

```json
{
  "total": 4,
  "items": [
    {
      "reason": "25세, 서울 거주 조건에 맞습니다. '취업준비' 상태가 신청 대상에 포함됩니다. 관심 분야(일자리)와 일치합니다.",
      "reason_source": "template",
      "policy": {
        "id": "test-002",
        "source": "test",
        "name": "[테스트] 청년 구직활동 수당",
        "target": "미취업 청년",
        "min_age": 18,
        "max_age": 34,
        "region": "서울",
        "category": "일자리",
        "benefit_amount": "월 50만원 (최대 6개월)",
        "payment_method": "체크카드 포인트",
        "apply_start": "2026-03-01",
        "apply_end": "2026-03-31",
        "apply_url": "https://example.com/test/002",
        "eligible_statuses": [
          "취업준비"
        ],
        "income_condition": null,
        "benefit_type": "monthly",
        "benefit_value": 500000,
        "benefit_months": 6,
        "benefit_is_maximum": false,
        "exclusive_with": [],
        "conditions_verified": true,
        "notice_url": null,
        "sub_region": null,
        "extra_regions": [],
        "apply_always": false,
        "apply_closed": false,
        "education_levels": null,
        "enrollment_statuses": null,
        "graduated_levels": null,
        "housing_required": null,
        "homeless_required": null,
        "cohabiting_with_family": null,
        "extra_conditions": [],
        "support_tags": [
          "living_cost"
        ]
      },
      "benefit_calc": {
        "type": "monthly",
        "amount": 500000,
        "months": 6,
        "total_amount": 3000000,
        "is_maximum": false,
        "counted_in": "confirmed",
        "note": null
      },
      "match_status": "eligible",
      "interest_match": true,
      "checks": [
        {
          "item": "age",
          "result": "pass",
          "message": "나이 조건 충족"
        },
        {
          "item": "region",
          "result": "pass",
          "message": "지역 조건 충족"
        },
        {
          "item": "status",
          "result": "pass",
          "message": "상태 조건 충족"
        }
      ],
      "needs_check_reasons": []
    },
    {
      "reason": "25세, 서울 거주 조건에 맞습니다. 다만 추가 확인이 필요합니다: 소득·재산 조건 확인 필요: 중위소득 150% 이하 (테스트 조건)",
      "reason_source": "template",
      "policy": {
        "id": "test-001",
        "source": "test",
        "name": "[테스트] 청년 월세 지원",
        "target": "무주택 청년 1인 가구",
        "min_age": 19,
        "max_age": 34,
        "region": "전국",
        "category": "주거",
        "benefit_amount": "월 20만원",
        "payment_method": "현금",
        "apply_start": "2026-01-01",
        "apply_end": "2026-12-31",
        "apply_url": "https://example.com/test/001",
        "eligible_statuses": null,
        "income_condition": "중위소득 150% 이하 (테스트 조건)",
        "benefit_type": "monthly",
        "benefit_value": 200000,
        "benefit_months": null,
        "benefit_is_maximum": false,
        "exclusive_with": [
          "test-008"
        ],
        "conditions_verified": true,
        "notice_url": null,
        "sub_region": null,
        "extra_regions": [],
        "apply_always": false,
        "apply_closed": false,
        "education_levels": null,
        "enrollment_statuses": null,
        "graduated_levels": null,
        "housing_required": [
          "월세"
        ],
        "homeless_required": true,
        "cohabiting_with_family": false,
        "extra_conditions": [],
        "support_tags": [
          "independence",
          "living_cost"
        ]
      },
      "benefit_calc": {
        "type": "monthly",
        "amount": 200000,
        "months": null,
        "total_amount": null,
        "is_maximum": false,
        "counted_in": "none",
        "note": "함께 추천된 정책과 중복 수혜 불가라 합산에서 제외 (하나를 선택해야 함)"
      },
      "match_status": "needs_check",
      "interest_match": false,
      "checks": [
        {
          "item": "age",
          "result": "pass",
          "message": "나이 조건 충족"
        },
        {
          "item": "region",
          "result": "pass",
          "message": "지역 조건 충족"
        },
        {
          "item": "status",
          "result": "pass",
          "message": "상태 조건 충족"
        },
        {
          "item": "income",
          "result": "unknown",
          "message": "소득·재산 조건 확인 필요: 중위소득 150% 이하 (테스트 조건)"
        }
      ],
      "needs_check_reasons": [
        "소득·재산 조건 확인 필요: 중위소득 150% 이하 (테스트 조건)"
      ]
    }
  ],
  "benefit_summary": {
    "confirmed": {
      "policy_ids": [
        "test-002"
      ],
      "monthly_sum": 500000,
      "one_time_sum": 0,
      "period_total": 3000000
    },
    "potential": {
      "policy_ids": [
        "test-002",
        "test-006"
      ],
      "monthly_sum": 524000,
      "one_time_sum": 0,
      "period_total": null
    },
    "conflicts": [
      {
        "policy_ids": [
          "test-001",
          "test-008"
        ],
        "message": "서로 중복 수혜가 불가능한 정책입니다. 합산하지 않았습니다."
      }
    ],
    "excluded": [
      {
        "policy_id": "test-001",
        "reason": "함께 추천된 정책과 중복 수혜 불가라 합산에서 제외 (하나를 선택해야 함)"
      },
      {
        "policy_id": "test-008",
        "reason": "지원금 금액 정보가 없어 합산에서 제외"
      }
    ],
    "includes_maximum_amounts": true,
    "notice": "금액은 정책 데이터에 있는 값만 합산했으며, 실제 수령액은 달라질 수 있습니다."
  },
  "explain_status": "disabled",
  "explain_error": null,
  "message": null,
  "notice": "추천 결과는 참고용이며, 최종 신청 자격은 신청 링크의 공고문에서 확인해야 합니다."
}
```

### 응답 최상위 필드

| 필드 | 타입 | 설명 |
|---|---|---|
| `total` | integer | 추천된 정책 수 (`items`에는 전부 포함됨) |
| `items` | MatchedPolicy[] | 추천 정책 목록 |
| `benefit_summary` | BenefitSummary | 지원금 합계 (3-2) |
| `explain_status` | string | AI 설명 상태 (3-3) |
| `explain_error` | string \| null | AI 설명을 못 썼을 때 사유 (API 키 값은 포함되지 않음) |
| `message` | string \| null | 결과가 0건일 때만 값이 있는 안내 문구 |
| `notice` | string | 고정 안내: "추천 결과는 참고용이며…". 화면에 표시 권장 |

### MatchedPolicy (items의 각 항목)

| 필드 | 타입 | 설명 |
|---|---|---|
| `reason` | string | 추천 이유 (사용자 표시용, 항상 채워짐) |
| `reason_source` | `"ai"` \| `"template"` | `ai`: AI가 풀어쓴 설명 / `template`: 기본 설명 |
| `policy` | Policy | 정책 정보 (2장의 Policy 객체) |
| `benefit_calc` | BenefitCalc | 이 정책의 지원금 계산 (3-2) |
| `match_status` | `"eligible"` \| `"needs_check"` | 신청 가능 / 추가 확인 필요(신청 가능 확정 아님) |
| `interest_match` | boolean | 관심 분야 일치 여부 (`interests`가 비어 있으면 항상 true) |
| `checks` | MatchCheck[] | 항목별 검사 결과 |
| `needs_check_reasons` | string[] | 추가 확인 사유 (eligible이면 빈 배열). 안내 문구로 그대로 사용 가능 |

MatchCheck: `item`(`age`/`region`/`status`/`income`/`period`), `result`(`pass`/`unknown`), `message`(string)

### 3-1. 결과가 없을 때 (`200`, 오류 아님)
조건에 맞는 정책이 없어도 `200`이며 `total: 0`, `message`에 안내 문구가 옵니다. (`POST /api/match` `{"age":60,"region":"서울","status":"재직"}`)
```json
{
  "total": 0,
  "items": [],
  "benefit_summary": {
    "confirmed": {
      "policy_ids": [],
      "monthly_sum": 0,
      "one_time_sum": 0,
      "period_total": 0
    },
    "potential": {
      "policy_ids": [],
      "monthly_sum": 0,
      "one_time_sum": 0,
      "period_total": 0
    },
    "conflicts": [],
    "excluded": [],
    "includes_maximum_amounts": false,
    "notice": "금액은 정책 데이터에 있는 값만 합산했으며, 실제 수령액은 달라질 수 있습니다."
  },
  "explain_status": "disabled",
  "explain_error": null,
  "message": "입력하신 조건(나이·지역·현재 상태)에 맞는 정책이 없습니다. 지역이나 관심 분야를 바꿔 다시 검색해 보세요.",
  "notice": "추천 결과는 참고용이며, 최종 신청 자격은 신청 링크의 공고문에서 확인해야 합니다."
}
```

### 3-2. 지원금 계산 (`benefit_calc`, `benefit_summary`)

정책 데이터에 **이미 들어 있는 구조화된 금액만** 합산하며, 금액을 추정하지 않습니다. 금액이 없는 정책은 합산에서 빠지고 사유가 `note`/`excluded`에 담깁니다.

**BenefitCalc** (각 `items[].benefit_calc`)

| 필드 | 타입 | 설명 |
|---|---|---|
| `type` | `"monthly"` \| `"one_time"` \| null | 매월 / 1회. 금액 정보가 없으면 null |
| `amount` | integer \| null | 1회 금액 또는 월 금액(원) |
| `months` | integer \| null | monthly 지급 개월 수 |
| `total_amount` | integer \| null | one_time=`amount`, monthly=`amount × months`. 계산 불가면 null |
| `is_maximum` | boolean | "최대" 금액인지 |
| `counted_in` | `"confirmed"` \| `"potential"` \| `"none"` | confirmed: eligible 정책의 확정 합계에 포함 / potential: needs_check 정책의 예상 합계에만 포함 / none: 합산 제외 |
| `note` | string \| null | 합산 제외·주의 사유 |

`note`가 나올 수 있는 경우
- `지원금 금액 정보가 없어 합산에서 제외`
- `함께 추천된 정책과 중복 수혜 불가라 합산에서 제외 (하나를 선택해야 함)`
- `중복 수혜 조건을 확인할 수 없어 합산에서 제외` (`exclusive_with`가 null)
- `지급 개월 수 정보가 없어 전체 기간 총액은 계산하지 않음`
- `'최대' 금액 기준`

**BenefitSummary** (`benefit_summary`)

| 필드 | 타입 | 설명 |
|---|---|---|
| `confirmed` | BenefitTotals | 신청 가능(eligible) 정책만의 합계 → "확정" |
| `potential` | BenefitTotals | confirmed + 추가 확인 필요(needs_check) 정책 포함 합계 → "예상" |
| `conflicts` | ConflictGroup[] | 중복 수혜 불가 정책 묶음 (`policy_ids`, `message`). 합산하지 않았으며 사용자가 하나를 골라야 함 |
| `excluded` | ExcludedBenefit[] | 합산에서 빠진 정책 (`policy_id`, `reason`) |
| `includes_maximum_amounts` | boolean | true면 "최대" 금액이 포함된 합계 → "최대 약 OO원"으로 표시 |
| `notice` | string | "금액은 정책 데이터에 있는 값만 합산했으며, 실제 수령액은 달라질 수 있습니다." |

BenefitTotals: `policy_ids`(string[]), `monthly_sum`(integer, 원/월), `one_time_sum`(integer, 원), `period_total`(integer \| null)

표시 규칙
- **`monthly_sum`(매월)과 `one_time_sum`(1회)은 합치지 말고 따로 표시**하세요.
- `period_total`이 `null`이면 "산정 불가"로 표시 (개월 수를 모르는 월 지급 정책이 포함된 경우).
- 결과가 0건이면 합계는 모두 0, `period_total`도 `0`입니다.
- 3장 예시에서: 확정은 `test-002`(월 50만원 × 6개월 = 300만원)뿐이고, 예상에는 `test-006`(월 최대 2.4만원, 개월 수 모름)이 더해져 `period_total`이 `null`입니다. `test-001`과 `test-008`은 서로 중복 수혜 불가라 `conflicts`로 묶여 합산에서 제외되었습니다.

### 3-3. AI 추천 이유 (`reason`, `reason_source`, `explain_status`)

- 모든 항목의 `reason`은 **서버가 코드로 만든 기본 설명**(`template`)이 먼저 채워지고, AI가 성공한 항목만 AI 문장(`ai`)으로 바뀝니다. 따라서 `reason`은 항상 표시할 수 있습니다.
- AI는 이미 판정된 사실을 쉬운 말로 풀어쓰기만 하며 자격·금액을 판정하지 않습니다. 설명 속 숫자가 판정 데이터에 없는 값이면 그 항목은 AI 문장을 버리고 기본 설명을 씁니다.
- AI는 추천 결과 **상위 10건**까지만 시도합니다.
- AI 설명은 서버의 `OPENROUTER_API_KEY` 설정이 있어야 동작합니다. 프론트에서 키를 보낼 필요는 없습니다.
- AI 호출은 외부 API를 부르므로 **응답이 느려질 수 있습니다** (서버 타임아웃 기본 10초). 빠른 응답이 필요하면 `explain: false`로 호출하세요.

`explain_status` 값

| 값 | 의미 | `explain_error` |
|---|---|---|
| `ok` | 1건 이상 AI 설명 사용됨 (일부 항목은 `template`일 수 있음) | null |
| `disabled` | 요청에서 `explain: false`로 껐거나 추천 결과가 0건 | null |
| `unavailable` | 서버에 AI 키가 설정되지 않음 | 안내 문구 |
| `failed` | 호출 실패·시간 초과·응답 형식 오류·검증 탈락 → 기본 설명 사용 | 실패 사유 |

어떤 상태여도 HTTP는 `200`이고 추천 결과는 정상입니다. 프론트는 `reason`만 보여주면 되고, 필요하면 `reason_source`로 "AI 설명" 배지를 붙일 수 있습니다.

**AI 설명 성공 예시** (`explain: true`, 외부 호출을 모의한 샘플 — 문장은 예시)
```json
{
  "explain_status": "ok",
  "explain_error": null,
  "items": [
    {
      "reason": "25세 서울 거주 취업준비 청년이라 신청 대상에 해당합니다.",
      "reason_source": "ai",
      "...": "..."
    },
    {
      "reason": "추가 확인이 필요합니다: 소득·재산 조건을 확인하세요.",
      "reason_source": "ai",
      "...": "..."
    }
  ]
}
```

**AI 키가 없는 서버에서 `explain: true`로 호출한 경우** (실제 응답의 해당 필드)
```json
{
  "explain_status": "unavailable",
  "explain_error": "OPENROUTER_API_KEY가 설정되지 않아 기본 설명만 제공합니다."
}
```

**AI 호출이 실패한 경우** (예시)
```json
{
  "explain_status": "failed",
  "explain_error": "OpenRouter 응답 형식 오류 (ValueError)"
}
```
`explain_error`에는 `OpenRouter 응답 시간 초과`, `OpenRouter HTTP 429 오류`처럼 사유 문구가 들어갑니다.

### 추천 오류 응답

모든 입력 오류는 `422`이며 `detail`은 **배열**입니다 (`loc`: 위치, `msg`: 사유).

**필수값 누락** — `{"age": 25}`
`422`
```json
{
  "detail": [
    {
      "type": "missing",
      "loc": [
        "body",
        "region"
      ],
      "msg": "Field required",
      "input": {
        "age": 25
      }
    },
    {
      "type": "missing",
      "loc": [
        "body",
        "status"
      ],
      "msg": "Field required",
      "input": {
        "age": 25
      }
    }
  ]
}
```

**알 수 없는 지역** — `"region": "화성"`
`422`
```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": [
        "body",
        "region"
      ],
      "msg": "Value error, 알 수 없는 지역입니다. 가능한 값: ['서울', '부산', '대구', '인천', '광주', '대전', '울산', '세종', '경기', '강원', '충북', '충남', '전북', '전남', '경북', '경남', '제주'] (또는 '서울특별시' 같은 정식 명칭)",
      "input": "화성",
      "ctx": {
        "error": {}
      }
    }
  ]
}
```

**없는 상태값** — `"status": "백수"`
`422`
```json
{
  "detail": [
    {
      "type": "enum",
      "loc": [
        "body",
        "status"
      ],
      "msg": "Input should be '학생', '취업준비', '재직', '창업준비' or '기타'",
      "input": "백수",
      "ctx": {
        "expected": "'학생', '취업준비', '재직', '창업준비' or '기타'"
      }
    }
  ]
}
```

**나이 범위 초과** — `"age": 101`
`422`
```json
{
  "detail": [
    {
      "type": "less_than_equal",
      "loc": [
        "body",
        "age"
      ],
      "msg": "Input should be less than or equal to 100",
      "input": 101,
      "ctx": {
        "le": 100
      }
    }
  ]
}
```

**나이에 boolean** — `"age": true`
`422`
```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": [
        "body",
        "age"
      ],
      "msg": "Value error, 나이는 숫자여야 합니다.",
      "input": true,
      "ctx": {
        "error": {}
      }
    }
  ]
}
```

**없는 관심 분야** — `"interests": ["게임"]`
`422`
```json
{
  "detail": [
    {
      "type": "enum",
      "loc": [
        "body",
        "interests",
        0
      ],
      "msg": "Input should be '일자리', '주거', '교육', '금융', '복지문화' or '창업'",
      "input": "게임",
      "ctx": {
        "expected": "'일자리', '주거', '교육', '금융', '복지문화' or '창업'"
      }
    }
  ]
}
```

**JSON 형식 오류** — 본문이 올바른 JSON이 아님
`422`
```json
{
  "detail": [
    {
      "type": "json_invalid",
      "loc": [
        "body",
        0
      ],
      "msg": "JSON decode error",
      "input": {},
      "ctx": {
        "error": "Expecting value"
      }
    }
  ]
}
```

### 오류 응답 요약

| 코드 | 상황 | `detail` 형태 |
|---|---|---|
| `404` | 없는 `policy_id` | string |
| `422` | 잘못된 `category` (목록 조회) | string |
| `422` | 그 외 모든 입력 검증 오류 (쿼리·본문) | 배열 (`type`, `loc`, `msg`, `input`, `ctx`) |

> 정의된 오류 코드는 위 3종뿐입니다. 서버 내부 오류(500) 형식은 별도로 정의돼 있지 않습니다. 단, 공공 API·AI 호출 실패는 모두 서버가 흡수하여 `200`으로 응답합니다.
> `openapi.json`의 422 스키마(`HTTPValidationError`)는 배열형만 기술하며, 문자열형 `detail`은 포함하지 않습니다. 프론트는 `detail`이 문자열/배열 둘 다일 수 있다고 처리하세요.

---

## 4. 입력 폼 선택지 `GET /api/form-options`

입력 화면을 그리는 데 필요한 모든 선택지를 한 번에 내려줍니다. 프론트가 버튼 라벨·코드를 하드코딩하지 않고 이 응답으로 그리면 서버와 어긋나지 않습니다. 앱 시작 시 한 번만 호출해 캐시하세요. (요청값 없음, 항상 같은 값)

응답 `200` 최상위 필드

| 필드 | 설명 |
|---|---|
| `categories` | 관심 분야 6개 (복수 선택) |
| `regions` | 거주지 17개 시도 |
| `education_levels` | 학력 7개 (단일 선택) |
| `enrollment_by_level` | 학력별로 선택 가능한 학적 상태 |
| `education_hint` | 학력 입력 화면에 보여줄 안내 문구 |
| `questions` | 관심 분야별 추가 조건 질문 목록 |
| `conflicts` | 함께 선택할 수 없는 항목 쌍 (프론트는 비활성화, 서버는 422) |
| `other_code` / `other_max_length` | `기타` 선택지 코드(`other`)와 직접 입력 최대 길이(50자) |

### 학력과 학적 상태
**학력은 "가장 최근에 다니는(다닌) 학교"의 단계**이고, 학적 상태는 그 학교 기준입니다. 따라서 "최종 졸업 학력"은 학적 상태를 `졸업`으로 선택했을 때만 알 수 있습니다. 학력을 고르면 아래 표의 학적 상태만 선택지로 보여주세요 (그 외 조합은 422).

| 학력 | 선택 가능한 학적 상태 |
|---|---|
| 중학교 이하 | 재학, 졸업, 중퇴 |
| 고등학교 | 재학, 졸업예정, 졸업, 중퇴 |
| 전문대학교 | 재학, 휴학, 졸업예정, 수료, 졸업, 중퇴 |
| 4년제 대학교 | 재학, 휴학, 졸업예정, 수료, 졸업, 중퇴 |
| 대학원 석사 | 재학, 휴학, 졸업예정, 수료, 졸업, 중퇴 |
| 대학원 박사 | 재학, 휴학, 졸업예정, 수료, 졸업, 중퇴 |
| 기타 | (선택 없음) |

학력·학적 상태는 모두 선택 사항이며, 선택하지 않으면 "해당 없음"이 아니라 **미확인**으로 처리됩니다.

### 추가 조건 질문 (`questions`)
- 사용자가 선택한 관심 분야 중 하나라도 질문의 `show_for`에 있으면 그 질문을 표시합니다. **같은 질문은 한 번만** 표시하세요(예: 금융+주거를 모두 골라도 `income_status`는 한 번).
- 옵션에 `show_for`가 있으면(`wants`) 그 옵션도 선택한 관심 분야와 겹칠 때만 표시합니다. `생활비`처럼 여러 분야에 걸친 옵션은 한 번만 보여줍니다.
- **모든 질문은 선택 사항**입니다. 선택하지 않은 항목은 미확인이며, 불리하게 판단되지 않습니다.
- `select`가 `single`이면 라디오처럼 하나만, `multi`이면 토글로 여러 개 선택합니다.
- `allow_other`가 true인 질문은 `기타` 버튼을 붙이고(`code="other"`), **기타를 눌렀을 때만 입력창**을 보여주세요.
- 질문 항목 두 종류: **상황**(월세 거주, 재직 중 등, 신청 자격 판정에 쓰임)과 **희망**(`wants`와 `독립 준비`, 원하는 지원 종류로 순위에만 영향을 주고 자격은 바꾸지 않음).

| 질문 ID | 질문 | 선택 | 표시 분야 | 선택지 (`코드`=라벨, 괄호는 옵션별 표시 분야) |
|---|---|---|---|---|
| `work_state` | 지금 일하는 상태는 어떤가요? | 단일 | 일자리 | `unemployed`=미취업, `parttime`=아르바이트, `employed`=재직 중, `freelancer`=프리랜서 |
| `job_goal` | 준비하고 있는 것이 있나요? | 단일 | 일자리 | `job_seeking`=취업 준비, `job_change`=이직 준비 |
| `housing_type` | 어떤 형태로 살고 있나요? | 단일 | 주거 | `monthly_rent`=월세, `jeonse`=전세, `own`=자가, `dorm`=기숙사 |
| `family_cohabitation` | 가족과 함께 살고 있나요? | 단일 | 주거 | `with_family`=가족과 함께, `independent`=가족과 따로 |
| `housing_extra` | 해당되는 것을 모두 골라주세요 | 복수 | 주거 | `homeless`=무주택, `independence`=독립 준비 |
| `income_status` | 소득이 있나요? | 단일 | 금융, 주거 | `has_income`=소득 있음, `no_income`=소득 없음, `unknown`=모름 |
| `startup_stage` | 창업 단계는 어디쯤인가요? | 단일 | 창업 | `prospective`=예비 창업자, `early`=초기 창업자 |
| `wants` | 도움받고 싶은 지원을 골라주세요 | 복수 | 일자리, 주거, 교육, 금융, 복지문화, 창업 | `certificate`=자격증 준비(교육), `language`=어학 공부(교육), `vocational`=직업교육(교육), `scholarship`=장학금(교육), `asset`=자산형성(금융), `loan_interest`=대출·이자 지원(금융), `living_cost`=생활비(금융/복지문화), `transport`=교통비(복지문화), `culture`=문화생활(복지문화), `counseling`=심리상담(복지문화), `startup_edu`=창업교육(창업), `startup_fund`=창업자금(창업) |

양립할 수 없어 함께 선택할 수 없는 항목:
- `housing_type=own` ↔ `housing_extra=homeless`
- `work_state=unemployed` ↔ `job_goal=job_change`

응답 일부 (질문 1개)
```json
{
  "id": "housing_type",
  "label": "어떤 형태로 살고 있나요?",
  "select": "single",
  "show_for": [
    "주거"
  ],
  "allow_other": true,
  "options": [
    {
      "code": "monthly_rent",
      "label": "월세",
      "show_for": null
    },
    {
      "code": "jeonse",
      "label": "전세",
      "show_for": null
    },
    {
      "code": "own",
      "label": "자가",
      "show_for": null
    },
    {
      "code": "dorm",
      "label": "기숙사",
      "show_for": null
    }
  ]
}
```

---

## 5. 맞춤 정책 추천 `POST /api/recommend` (신규)

**관심 분야, 나이, 거주지, 학력과 추가 조건을 모두 입력받은 뒤 한 번 호출**합니다. 추천 순서대로(가장 적합한 정책부터) `limit`개씩 돌려주며, `offset`으로 다음 페이지를 받습니다. 신청 자격은 서버 코드가 판정하고 지원금도 서버가 계산하며, AI는 추천 이유 문장만 만듭니다.

### 요청 본문 (`Content-Type: application/json`)

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `age` | integer | **O** | - | 만 나이 0~100 (boolean은 422) |
| `region` | string | **O** | - | 거주지. `서울특별시`·`Seoul` 같은 표기도 자동 변환, 알 수 없는 값은 422 |
| `interests` | string[] | X | `[]` | 관심 분야(복수). 비우면 전체. **순위에만 영향**을 주고 정책을 걸러내지 않음 |
| `education_level` | string | X | null | 학력(가장 최근에 다니는/다닌 학교). 생략하면 미확인 |
| `enrollment_status` | string | X | null | 학적 상태. `education_level`과 함께 보내야 하고 학력별 허용 값만 가능 |
| `answers` | object | X | `{}` | 추가 조건 답변. `{"질문ID": ["선택지 코드", ...]}`. 답하지 않은 질문은 미확인 |
| `others` | object | X | `{}` | `기타`를 선택한 질문의 직접 입력. `{"질문ID": "텍스트"}` (최대 50자). 학력이 `기타`면 키는 `education_level` |
| `limit` | integer | X | `10` | 1~10. AI 추천 이유도 이 범위의 정책만 생성 |
| `offset` | integer | X | `0` | 건너뛸 정책 수. 다음 페이지는 `offset += limit` |
| `explain` | boolean | X | `true` | false면 AI 없이 기본 설명만 |
| `status` | string | X | null | (레거시) 현재 상태. **보내지 않아도 됩니다.** 보내면 `/api/match`처럼 엄격히 적용 |

`status`는 `/api/match`에서는 필수지만 여기서는 선택입니다. 생략하면 학적 상태·일자리 답변에서 유도합니다(아래 판정 규칙).

요청 예시 (이 요청의 실제 응답이 아래 예시입니다)
```json
{
  "age": 25,
  "region": "서울",
  "interests": [
    "주거",
    "교육"
  ],
  "education_level": "4년제 대학교",
  "enrollment_status": "재학",
  "answers": {
    "housing_type": [
      "monthly_rent"
    ],
    "family_cohabitation": [
      "independent"
    ],
    "housing_extra": [
      "homeless"
    ],
    "income_status": [
      "has_income"
    ],
    "wants": [
      "scholarship"
    ]
  },
  "limit": 10,
  "offset": 0,
  "explain": false
}
```

### 자격 판정 규칙 (서버가 Python으로 계산)
조건마다 **통과 / 미확인 / 불일치**로 판정합니다.
- **불일치** → 추천에서 제외 (`excluded_count.ineligible`). 단 **공고로 확인된(`conditions_verified=true`) 구조화 조건만** 제외 근거가 됩니다. 나이·지역·신청 기간은 값 자체가 명확해 검증 여부와 무관하게 제외 근거입니다.
- **미확인** → 제외하지 않고 `needs_check`(추가 확인 필요)로 표시하고 이유를 `needs_check_reasons`에 담습니다. 사용자가 답하지 않은 항목, 해석할 수 없는 `기타` 입력, 공고 확인이 끝나지 않은 정책, 소득 조건이 있는 정책, 세부 지역(시군구) 조건이 있는 정책이 해당됩니다.
- 미확인이 하나도 없으면 `eligible`입니다. 이것도 "최종 자격 확정"이 아니며 신청 전 공고 확인이 필요합니다.
- **신청 기간**: 마감된 정책은 제외(`excluded_count.expired`), 시작 전 정책은 목록 맨 뒤에 `application_state="upcoming"`으로 표시하고, 날짜가 없고 상시 모집이 확인되지 않으면 `unknown`(확인 필요)입니다.

| 조건 | 판정 기준 |
|---|---|
| 나이 | 정책의 `min_age`~`max_age` 밖이면 제외. 공공 API 정책은 나이 제한이 없는 경우 "연령 확인 필요" |
| 지역 | `전국`이거나 `region`/`extra_regions`에 있으면 통과. 지역이 `미확인`이거나 `sub_region`(시군구) 조건이 있으면 확인 필요 |
| 학력·학적 | `education_levels`/`enrollment_statuses`에 **공고에 명시된 값만** 비교합니다. 휴학·졸업예정·수료를 재학으로 임의 간주하지 않습니다. 입력이 없으면 확인 필요 |
| 졸업 학력 | `graduated_levels`는 최종 졸업 학력 조건입니다. **학적 상태를 `졸업`으로 입력한 경우에만** 확정하고, 재학 중이면 현재 학교 단계로 판정하지 않고 확인 필요로 둡니다 |
| 현재 상태(레거시 `eligible_statuses`) | 재학→학생 통과, 졸업·중퇴→학생 불일치, 재직 중/이직 준비→재직, 미취업/취업 준비→취업준비, 예비 창업자→창업준비. 휴학·졸업예정·수료·아르바이트·프리랜서·초기 창업자는 확정하지 않고 확인 필요 |
| 주거 형태 | `housing_required`와 `housing_type` 답변 비교 |
| 무주택 | `homeless_required`와 `무주택` 선택 비교. `자가`로 답하면 무주택 필요 정책과 불일치 |
| 가족 동거 | **주거 형태와 별개 조건**입니다. `cohabiting_with_family`와 `family_cohabitation` 답변 비교 |
| 소득 | **정확한 소득 자격은 판정하지 않습니다.** 정책에 소득 조건(`income_condition`)이 있으면 `소득 있음/없음/모름` 답변과 관계없이 항상 공고 확인 필요입니다 |
| 희망 지원(`wants`, 독립 준비) | **자격 판정에 쓰이지 않습니다.** 순위에만 영향 (`matched_wants`로 일치 항목 표시) |

### `기타` 직접 입력 처리
- 직접 입력은 **그 질문의 선택지 이름(또는 정해진 동의어)과 정확히 같을 때만** 해당 선택지로 반영합니다 (예: 거주 형태에 `월세방` → `월세`).
- 그 외에는 **자동 반영하지 않고 미확인**으로 처리하며, 응답 `unresolved_inputs`에 안내 문구를 담습니다. 해당 조건이 걸린 정책은 `needs_check_reasons`에도 안내가 붙습니다. 직접 입력으로 정책이 제외되거나 `eligible`이 되는 일은 없습니다.
- 희망 지원의 `기타` 텍스트는 정책명·대상·지원 문구에 **같은 단어가 있을 때만** 순위에 반영하며 자격 판정에는 쓰이지 않습니다.
- 직접 입력은 외부 AI에 전달하지 않으며 서버에 저장하지 않습니다.

### 추천 순위 (점수 0~100, 높을수록 앞)
`점수 = 확신도 × 관련도 × 긴급도`
- **확신도** = `0.8 ^ (미확인 조건 수)` — 확인되지 않은 조건이 많을수록 낮아집니다.
- **관련도** = `0.35·Fit + 0.35·Relevance + 0.30·Value` — Fit: 정책이 명시한 조건 중 일치한 비율(특정 대상을 겨냥한 정책일수록 높음), Relevance: 관심 분야·희망 지원 일치, Value: 전체 지원금을 아는 정책들 사이의 백분위. **금액이나 개월 수를 모르면 중립(0.5)이며 추정하지 않습니다.** 입력하지 않은 항목은 감점 없이 계산에서 빠집니다.
- **긴급도** = 마감 14일 이내면 ×1.15
- 가중치는 초기 가정값이며 테스트로 민감도를 확인합니다. 점수 자체는 화면에 노출하지 않는 것을 권장합니다 (`rank`로 정렬된 순서를 그대로 쓰세요).
- 정렬: 점수 내림차순 → 신청 가능(`eligible`) 우선 → 마감 임박 → ID. 신청 기간 전 정책은 항상 맨 뒤입니다.

### 응답 `200` 예시 (`items`는 4건 중 2건만 발췌)
> 오늘이 2026-03-15라고 가정한 실제 응답입니다 (`explain: false`, 테스트 데이터).
```json
{
  "total": 4,
  "upcoming_count": 0,
  "limit": 10,
  "offset": 0,
  "has_more": false,
  "items": [
    {
      "reason": "맞는 점: 나이 조건에 맞아요, 현재 상태가 신청 대상에 포함돼요, 학력·학적 조건에 맞아요. 원하신 장학금 지원과 관련 있어요.",
      "reason_source": "template",
      "policy": {
        "id": "test-004",
        "source": "test",
        "name": "[테스트] 청년 국가장학 보조",
        "target": "대학생 및 대학원생",
        "min_age": 18,
        "max_age": 29,
        "region": "전국",
        "category": "교육",
        "benefit_amount": "학기당 최대 200만원",
        "payment_method": "학비 감면",
        "apply_start": null,
        "apply_end": null,
        "apply_url": "https://example.com/test/004",
        "eligible_statuses": [
          "학생"
        ],
        "income_condition": null,
        "benefit_type": null,
        "benefit_value": null,
        "benefit_months": null,
        "benefit_is_maximum": false,
        "exclusive_with": null,
        "conditions_verified": true,
        "notice_url": null,
        "sub_region": null,
        "extra_regions": [],
        "apply_always": true,
        "apply_closed": false,
        "education_levels": [
          "전문대학교",
          "4년제 대학교"
        ],
        "enrollment_statuses": [
          "재학"
        ],
        "graduated_levels": null,
        "housing_required": null,
        "homeless_required": null,
        "cohabiting_with_family": null,
        "extra_conditions": [],
        "support_tags": [
          "scholarship"
        ]
      },
      "benefit_calc": {
        "type": null,
        "amount": null,
        "months": null,
        "total_amount": null,
        "is_maximum": false,
        "counted_in": "none",
        "note": "지원금 금액 정보가 없어 합산에서 제외"
      },
      "match_status": "eligible",
      "interest_match": true,
      "checks": [
        {
          "item": "age",
          "result": "pass",
          "message": "나이 조건 충족"
        },
        {
          "item": "region",
          "result": "pass",
          "message": "전국 대상"
        },
        {
          "item": "status",
          "result": "pass",
          "message": "상태 조건 충족"
        },
        {
          "item": "education",
          "result": "pass",
          "message": "조건 충족"
        },
        {
          "item": "period",
          "result": "pass",
          "message": "상시 모집"
        }
      ],
      "needs_check_reasons": [],
      "rank": 1,
      "score": 85,
      "application_state": "always",
      "days_left": null,
      "fit_reasons": [
        "나이 조건에 맞아요",
        "현재 상태가 신청 대상에 포함돼요",
        "학력·학적 조건에 맞아요",
        "관심 분야(교육)와 일치해요"
      ],
      "matched_wants": [
        "장학금"
      ],
      "exclusive_alternatives": []
    },
    {
      "reason": "맞는 점: 나이 조건에 맞아요, 거주 형태(월세) 조건에 맞아요, 무주택 조건에 맞아요. 다만 신청 가능 여부는 아직 확정이 아니에요. 확인할 내용: 소득·재산 조건은 공고에서 확인해야 해요: 중위소득 150% 이하 (테스트 조건)",
      "reason_source": "template",
      "policy": {
        "id": "test-001",
        "source": "test",
        "name": "[테스트] 청년 월세 지원",
        "target": "무주택 청년 1인 가구",
        "min_age": 19,
        "max_age": 34,
        "region": "전국",
        "category": "주거",
        "benefit_amount": "월 20만원",
        "payment_method": "현금",
        "apply_start": "2026-01-01",
        "apply_end": "2026-12-31",
        "apply_url": "https://example.com/test/001",
        "eligible_statuses": null,
        "income_condition": "중위소득 150% 이하 (테스트 조건)",
        "benefit_type": "monthly",
        "benefit_value": 200000,
        "benefit_months": null,
        "benefit_is_maximum": false,
        "exclusive_with": [
          "test-008"
        ],
        "conditions_verified": true,
        "notice_url": null,
        "sub_region": null,
        "extra_regions": [],
        "apply_always": false,
        "apply_closed": false,
        "education_levels": null,
        "enrollment_statuses": null,
        "graduated_levels": null,
        "housing_required": [
          "월세"
        ],
        "homeless_required": true,
        "cohabiting_with_family": false,
        "extra_conditions": [],
        "support_tags": [
          "independence",
          "living_cost"
        ]
      },
      "benefit_calc": {
        "type": "monthly",
        "amount": 200000,
        "months": null,
        "total_amount": null,
        "is_maximum": false,
        "counted_in": "potential",
        "note": "지급 개월 수 정보가 없어 전체 기간 총액은 계산하지 않음"
      },
      "match_status": "needs_check",
      "interest_match": true,
      "checks": [
        {
          "item": "age",
          "result": "pass",
          "message": "나이 조건 충족"
        },
        {
          "item": "region",
          "result": "pass",
          "message": "전국 대상"
        },
        {
          "item": "housing",
          "result": "pass",
          "message": "주거 형태 조건 충족"
        },
        {
          "item": "homeless",
          "result": "pass",
          "message": "무주택 조건 충족"
        },
        {
          "item": "family",
          "result": "pass",
          "message": "가족 동거 조건 충족"
        },
        {
          "item": "income",
          "result": "unknown",
          "message": "소득·재산 조건은 공고에서 확인해야 해요: 중위소득 150% 이하 (테스트 조건)"
        },
        {
          "item": "period",
          "result": "pass",
          "message": "신청 기간 중"
        }
      ],
      "needs_check_reasons": [
        "소득·재산 조건은 공고에서 확인해야 해요: 중위소득 150% 이하 (테스트 조건)"
      ],
      "rank": 2,
      "score": 58,
      "application_state": "open",
      "days_left": 291,
      "fit_reasons": [
        "나이 조건에 맞아요",
        "거주 형태(월세) 조건에 맞아요",
        "무주택 조건에 맞아요",
        "가족 동거 조건에 맞아요",
        "관심 분야(주거)와 일치해요"
      ],
      "matched_wants": [],
      "exclusive_alternatives": []
    }
  ],
  "benefit_summary": {
    "confirmed": {
      "policy_ids": [],
      "monthly_sum": 0,
      "one_time_sum": 0,
      "period_total": 0
    },
    "potential": {
      "policy_ids": [
        "test-001",
        "test-002",
        "test-006"
      ],
      "monthly_sum": 724000,
      "one_time_sum": 0,
      "period_total": null
    },
    "conflicts": [],
    "excluded": [
      {
        "policy_id": "test-004",
        "reason": "지원금 금액 정보가 없어 합산에서 제외"
      }
    ],
    "includes_maximum_amounts": true,
    "notice": "금액은 정책 데이터에 있는 값만 합산했으며, 실제 수령액은 달라질 수 있습니다.",
    "scope": {
      "type": "all_recommended",
      "policy_count": 4,
      "excludes": [
        "upcoming"
      ],
      "note": "합계는 이번에 받은 페이지가 아니라 전체 추천 정책 기준이며, 모든 페이지에서 같은 값입니다. 페이지별 합계를 더하지 마세요. 신청 기간 전 정책은 제외했고, 중복 수혜 여부를 확인할 수 없는 정책은 합계에서 빼고 개별 지원금만 표시합니다."
    }
  },
  "excluded_count": {
    "ineligible": 3,
    "expired": 1
  },
  "unresolved_inputs": [],
  "data_sources": {
    "test": 4
  },
  "contains_test_data": true,
  "data_notice": "추천 결과에 테스트 데이터(실제 정책 아님)가 포함되어 있어요.",
  "explain_status": "disabled",
  "explain_error": null,
  "message": null,
  "notice": "추천 결과는 참고용이며, 최종 신청 자격은 신청 링크의 공고문에서 확인해야 합니다."
}
```

### 응답 최상위 필드

| 필드 | 타입 | 설명 |
|---|---|---|
| `total` | integer | 전체 추천 정책 수 (페이지와 무관, 신청 기간 전 정책 포함) |
| `upcoming_count` | integer | `total` 중 신청 기간 전 정책 수 (맨 뒤) |
| `limit`, `offset` | integer | 요청한 페이지 |
| `has_more` | boolean | 다음 페이지가 있는지 |
| `items` | RecommendedPolicy[] | 이번 페이지의 추천 정책 (추천 순서) |
| `benefit_summary` | object | **전체 추천 목록 기준** 지원금 합계 (아래 참고) |
| `excluded_count` | object | `ineligible`(자격 불일치로 제외), `expired`(마감으로 제외) |
| `unresolved_inputs` | object[] | 자동 반영하지 못한 `기타` 입력 (`question_id`, `text`, `message`) |
| `data_sources` | object | 전체 추천 정책의 출처별 개수 (예: `{"test": 4}`) |
| `contains_test_data` | boolean | 테스트 데이터(실제 정책 아님) 포함 여부 |
| `data_notice` | string \| null | 테스트 데이터 포함·공공 API 조회 실패 시 대체 안내 문구 |
| `explain_status`, `explain_error` | | AI 추천 이유 상태 (아래 참고) |
| `message` | string \| null | 추천 결과가 0건일 때만 값이 있는 안내 문구 |
| `notice` | string | 고정 안내 문구. 화면에 표시 권장 |

### RecommendedPolicy (`items`의 각 항목)
`/api/match`의 `MatchedPolicy` 필드(`reason`, `reason_source`, `policy`, `benefit_calc`, `match_status`, `interest_match`, `checks`, `needs_check_reasons`)에 아래가 추가됩니다.

| 필드 | 타입 | 설명 |
|---|---|---|
| `rank` | integer | 전체 추천 목록에서의 순위 (1부터, 페이지와 무관) |
| `score` | integer | 0~100 정렬용 점수 (화면 노출 비권장) |
| `application_state` | string | `open`(신청 기간 중) / `always`(상시) / `unknown`(기간 확인 필요) / `upcoming`(신청 기간 전) |
| `days_left` | integer \| null | 마감까지 남은 일수 (마감 당일 0) |
| `fit_reasons` | string[] | 일치한 조건 문구 |
| `matched_wants` | string[] | 사용자가 원한 지원 중 이 정책과 일치한 항목 |
| `exclusive_alternatives` | object[] | 이 정책과 **중복 수혜가 불가능한 정책** (`policy_id`, `name`, `match_status`, `benefit_calc`). 있으면 하나를 고르도록 나란히 비교해서 보여주세요 |

`checks[].item`은 `age`, `region`, `sub_region`, `status`, `education`, `graduation`, `housing`, `homeless`, `family`, `income`, `extra`, `verification`, `period` 중 해당하는 것이 들어갑니다 (`result`: `pass`/`unknown`).

### 페이지네이션과 지원금 합계
- 목록은 순위대로 정렬된 하나의 목록이며 `offset`/`limit`으로 잘라서 받습니다. 같은 입력이면 순서가 같으므로 스크롤할 때 `offset += limit`로 이어서 호출하면 중복·누락이 없습니다. `has_more`가 false면 끝입니다.
- **`benefit_summary`는 페이지가 아니라 전체 추천 목록 기준**이며 모든 페이지에서 **같은 값**입니다. `benefit_summary.scope`(`type`, `policy_count`, `excludes`, `note`)가 계산 범위를 알려줍니다. **페이지별 합계를 서로 더하면 중복 계산되니 더하지 마세요.** 화면에는 한 번만(예: 마지막 카드) 표시하세요.
- 합계 규칙은 `/api/match`와 같습니다(3-2): 월 지급(`monthly_sum`)과 1회 지급(`one_time_sum`)은 따로 표시, `confirmed`(신청 가능)와 `potential`(추가 확인 필요 포함 예상)은 구분, `period_total`이 `null`이면 "산정 불가". 신청 기간 전 정책(`upcoming`)은 합계에서 제외됩니다.
- **중복 수혜 가능 여부를 확인할 수 없는 정책**(`exclusive_with`가 null)은 합계에서 제외하고, 개별 `benefit_calc`(금액이 있으면)만 보여줍니다. 합계에서 빠진 정책과 사유는 `benefit_summary.excluded`에 있습니다.
- **중복 수혜가 불가능한 정책**은 합계에 더하지 않고 `benefit_summary.conflicts[].options`에 각 정책의 이름·금액·상태를 담아 비교할 수 있게 합니다.
- 지원금 금액이나 지급 개월 수가 정책 데이터에 없으면 **추정하지 않습니다**(`benefit_calc.amount`/`total_amount`가 null).

### AI 추천 이유
- 자격 판정과 지원금 계산은 서버 코드가 끝낸 뒤, AI는 `reason` 문장만 쉽게 풀어씁니다. AI는 신청 자격이나 금액을 만들지 않습니다.
- 정책 개수만큼 AI를 호출하지 않고 **이번 페이지(`limit` 이하)의 정책만** 대상으로 합니다. 같은 입력이면 서버가 결과를 재사용합니다.
- **AI에는 사용자 정보를 보내지 않습니다.** 보내는 것은 정책의 공개 정보(이름·분야·지원 문구·금액)와 일반화된 문구뿐이며, 소득·나이·학력·학적·거주 형태·가족 동거·희망 지원·`기타` 입력은 포함되지 않습니다.
- AI 문장이 **신청 가능/수령을 단정**하거나(특히 `needs_check`인 정책), 정책 데이터에 없는 숫자를 쓰거나, "반드시/무조건" 같은 보장 표현을 쓰면 **버리고 기본 설명(`reason_source="template"`)으로 대체**합니다.
- `explain_status`: `ok`(1건 이상 AI 사용) / `disabled`(`explain:false` 또는 결과 0건) / `unavailable`(서버에 AI 키 없음) / `failed`(호출 실패·시간 초과·검증 탈락). 어떤 상태여도 HTTP는 `200`이고 추천은 정상입니다.

### 추천 결과가 없을 때 (`200`, 오류 아님)
`POST /api/recommend` `{"age":60,"region":"제주"}`
```json
{
  "total": 0,
  "upcoming_count": 0,
  "limit": 10,
  "offset": 0,
  "has_more": false,
  "items": [],
  "benefit_summary": {
    "confirmed": {
      "policy_ids": [],
      "monthly_sum": 0,
      "one_time_sum": 0,
      "period_total": 0
    },
    "potential": {
      "policy_ids": [],
      "monthly_sum": 0,
      "one_time_sum": 0,
      "period_total": 0
    },
    "conflicts": [],
    "excluded": [],
    "includes_maximum_amounts": false,
    "notice": "금액은 정책 데이터에 있는 값만 합산했으며, 실제 수령액은 달라질 수 있습니다.",
    "scope": {
      "type": "all_recommended",
      "policy_count": 0,
      "excludes": [
        "upcoming"
      ],
      "note": "합계는 이번에 받은 페이지가 아니라 전체 추천 정책 기준이며, 모든 페이지에서 같은 값입니다. 페이지별 합계를 더하지 마세요. 신청 기간 전 정책은 제외했고, 중복 수혜 여부를 확인할 수 없는 정책은 합계에서 빼고 개별 지원금만 표시합니다."
    }
  },
  "excluded_count": {
    "ineligible": 7,
    "expired": 1
  },
  "unresolved_inputs": [],
  "data_sources": {},
  "contains_test_data": false,
  "data_notice": null,
  "explain_status": "disabled",
  "explain_error": null,
  "message": "입력하신 조건에 맞는 정책이 없어요. 거주지나 관심 분야를 바꿔 다시 확인해 보세요.",
  "notice": "추천 결과는 참고용이며, 최종 신청 자격은 신청 링크의 공고문에서 확인해야 합니다."
}
```

### `기타` 입력을 자동 반영하지 못한 경우 (응답 일부)
요청의 `answers.housing_type`를 `["other"]`, `others.housing_type`를 `"고시원"`으로 보냈을 때
```json
{
  "unresolved_inputs": [
    {
      "question_id": "housing_type",
      "text": "고시원",
      "message": "'기타'로 입력한 내용은 자동 반영하기 어려워 미확인으로 처리했어요."
    }
  ]
}
```

### 추천 오류 응답
모든 입력 오류는 `422`이며 `detail`은 **배열**입니다.

**필수값 누락** — `{"age": 25}`
`422`
```json
{
  "detail": [
    {
      "type": "missing",
      "loc": [
        "body",
        "region"
      ],
      "msg": "Field required",
      "input": {
        "age": 25
      }
    }
  ]
}
```

**학력에 없는 학적 상태** — `"education_level":"고등학교","enrollment_status":"휴학"`
`422`
```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": [
        "body"
      ],
      "msg": "Value error, '고등학교'에서 선택할 수 없는 학적 상태입니다. 가능한 값: ['재학', '졸업예정', '졸업', '중퇴']",
      "input": {
        "age": 25,
        "region": "서울",
        "education_level": "고등학교",
        "enrollment_status": "휴학"
      },
      "ctx": {
        "error": {}
      }
    }
  ]
}
```

**양립할 수 없는 선택** — `housing_type=own` + `housing_extra=homeless`
`422`
```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": [
        "body"
      ],
      "msg": "Value error, 함께 선택할 수 없는 항목입니다: housing_type=own, housing_extra=homeless",
      "input": {
        "age": 25,
        "region": "서울",
        "answers": {
          "housing_type": [
            "own"
          ],
          "housing_extra": [
            "homeless"
          ]
        }
      },
      "ctx": {
        "error": {}
      }
    }
  ]
}
```

**없는 선택지 코드** — `"housing_type": ["월세"]` (코드는 `monthly_rent`)
`422`
```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": [
        "body"
      ],
      "msg": "Value error, 'housing_type'에 없는 선택지입니다: ['월세']. 가능한 값: ['dorm', 'jeonse', 'monthly_rent', 'other', 'own']",
      "input": {
        "age": 25,
        "region": "서울",
        "answers": {
          "housing_type": [
            "월세"
          ]
        }
      },
      "ctx": {
        "error": {}
      }
    }
  ]
}
```

**`기타`를 선택하지 않고 직접 입력만 전송** — `"others": {"housing_type": "고시원"}`
`422`
```json
{
  "detail": [
    {
      "type": "value_error",
      "loc": [
        "body"
      ],
      "msg": "Value error, 'housing_type'에서 '기타'를 선택했을 때만 직접 입력을 보낼 수 있습니다.",
      "input": {
        "age": 25,
        "region": "서울",
        "others": {
          "housing_type": "고시원"
        }
      },
      "ctx": {
        "error": {}
      }
    }
  ]
}
```

**limit 범위 초과** — `"limit": 11`
`422`
```json
{
  "detail": [
    {
      "type": "less_than_equal",
      "loc": [
        "body",
        "limit"
      ],
      "msg": "Input should be less than or equal to 10",
      "input": 11,
      "ctx": {
        "le": 10
      }
    }
  ]
}
```

이 밖에 `answers`에서 모르는 질문 ID, 단일 선택 질문에 2개 이상 선택, 50자 초과 직접 입력, `education_level` 없이 `enrollment_status`만 보낸 경우도 모두 422입니다. 알 수 없는 `region`, 범위를 벗어난 `age`, 없는 `interests` 값은 3장의 오류와 같은 형식입니다.

---

## 6. TypeScript 호출 예시

타입 정의
```ts
export type PolicyCategory = "일자리" | "주거" | "교육" | "금융" | "복지문화" | "창업";
export type UserStatus = "학생" | "취업준비" | "재직" | "창업준비" | "기타";
export type BenefitType = "monthly" | "one_time";

export interface Policy {
  id: string;
  source: "test" | "public_api";
  name: string;
  target: string;
  min_age: number | null;
  max_age: number | null;
  region: string;
  category: PolicyCategory;
  benefit_amount: string;
  payment_method: string;
  apply_start: string | null; // YYYY-MM-DD
  apply_end: string | null; // YYYY-MM-DD
  apply_url: string;
  eligible_statuses: UserStatus[] | null;
  income_condition: string | null;
  benefit_type: BenefitType | null;
  benefit_value: number | null;
  benefit_months: number | null;
  benefit_is_maximum: boolean;
  exclusive_with: string[] | null;
}

export interface PolicyListResponse {
  total: number;
  page: number;
  size: number;
  items: Policy[];
}

export interface MatchRequest {
  age: number;
  region: string;
  status: UserStatus;
  interests?: PolicyCategory[];
  explain?: boolean;
}

export interface MatchCheck {
  item: "age" | "region" | "status" | "income" | "period";
  result: "pass" | "unknown";
  message: string;
}

export interface BenefitCalc {
  type: BenefitType | null;
  amount: number | null;
  months: number | null;
  total_amount: number | null;
  is_maximum: boolean;
  counted_in: "confirmed" | "potential" | "none";
  note: string | null;
}

export interface MatchedPolicy {
  reason: string;
  reason_source: "ai" | "template";
  policy: Policy;
  benefit_calc: BenefitCalc;
  match_status: "eligible" | "needs_check";
  interest_match: boolean;
  checks: MatchCheck[];
  needs_check_reasons: string[];
}

export interface BenefitTotals {
  policy_ids: string[];
  monthly_sum: number;
  one_time_sum: number;
  period_total: number | null; // null이면 "산정 불가"
}

export interface BenefitSummary {
  confirmed: BenefitTotals;
  potential: BenefitTotals;
  conflicts: { policy_ids: string[]; message: string }[];
  excluded: { policy_id: string; reason: string }[];
  includes_maximum_amounts: boolean;
  notice: string;
}

export interface MatchResponse {
  total: number;
  items: MatchedPolicy[];
  benefit_summary: BenefitSummary;
  explain_status: "ok" | "disabled" | "unavailable" | "failed";
  explain_error: string | null;
  message: string | null;
  notice: string;
}
```

API 클라이언트 (오류 처리 포함)
```ts
const BASE_URL = "http://localhost:8000"; // Vite 사용 시 import.meta.env.VITE_API_URL 등으로 분리 권장

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

// detail이 string(404, 잘못된 category) 또는 배열(그 외 422) 둘 다 올 수 있다.
async function toError(res: Response): Promise<ApiError> {
  let message = `요청 실패 (${res.status})`;
  try {
    const body = await res.json();
    if (typeof body.detail === "string") {
      message = body.detail;
    } else if (Array.isArray(body.detail)) {
      message = body.detail
        .map((d: { loc: (string | number)[]; msg: string }) => `${d.loc.slice(1).join(".")}: ${d.msg}`)
        .join("\n");
    }
  } catch {
    /* JSON이 아닌 응답이면 기본 메시지 사용 */
  }
  return new ApiError(res.status, message);
}

export async function fetchPolicies(params: {
  q?: string;
  category?: PolicyCategory;
  region?: string;
  age?: number;
  page?: number;
  size?: number;
} = {}): Promise<PolicyListResponse> {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== "") qs.set(k, String(v));
  });
  const res = await fetch(`${BASE_URL}/api/policies?${qs}`);
  if (!res.ok) throw await toError(res);
  return res.json();
}

export async function fetchPolicy(id: string): Promise<Policy> {
  const res = await fetch(`${BASE_URL}/api/policies/${encodeURIComponent(id)}`);
  if (!res.ok) throw await toError(res); // 없는 id면 status 404
  return res.json();
}

export async function matchPolicies(req: MatchRequest): Promise<MatchResponse> {
  const res = await fetch(`${BASE_URL}/api/match`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!res.ok) throw await toError(res);
  return res.json();
}
```

사용 예시
```ts
try {
  const result = await matchPolicies({
    age: 25,
    region: "서울",
    status: "취업준비",
    interests: ["일자리", "주거"],
    explain: true, // 빠른 응답이 필요하면 false
  });

  if (result.total === 0) {
    showEmpty(result.message); // 결과 없음 안내
  }

  for (const item of result.items) {
    // item.reason 표시, item.match_status === "needs_check"면 item.needs_check_reasons 안내
  }

  const { confirmed, potential } = result.benefit_summary;
  // 월 지급(monthly_sum)과 1회 지급(one_time_sum)은 따로 표시
  // confirmed = 확정, potential = 예상. period_total === null이면 "산정 불가"
} catch (e) {
  if (e instanceof ApiError && e.status === 422) {
    alert(e.message); // 입력값 오류
  }
}
```

---

### 신규 추천 API (`/api/form-options`, `/api/recommend`) 호출 예시

```ts
export type EducationLevel = "중학교 이하" | "고등학교" | "전문대학교" | "4년제 대학교" | "대학원 석사" | "대학원 박사" | "기타";
export type EnrollmentStatus = "재학" | "휴학" | "졸업예정" | "수료" | "졸업" | "중퇴";

export interface FormOption { code: string; label: string; show_for: PolicyCategory[] | null }
export interface FormQuestion {
  id: string; label: string; select: "single" | "multi";
  show_for: PolicyCategory[]; allow_other: boolean; options: FormOption[];
}
export interface FormOptions {
  categories: PolicyCategory[]; regions: string[];
  education_levels: EducationLevel[]; enrollment_by_level: Record<EducationLevel, EnrollmentStatus[]>;
  education_hint: string; other_code: string; other_max_length: number;
  questions: FormQuestion[];
  conflicts: { a: { question_id: string; code: string }; b: { question_id: string; code: string } }[];
}

export interface RecommendRequest {
  age: number; region: string;
  interests?: PolicyCategory[];
  education_level?: EducationLevel; enrollment_status?: EnrollmentStatus;
  answers?: Record<string, string[]>;   // { 질문ID: [선택지 코드] }, 선택하지 않은 질문은 생략
  others?: Record<string, string>;      // '기타'를 고른 질문만 { 질문ID: 직접 입력 }
  limit?: number; offset?: number; explain?: boolean;
}

export interface RecommendedPolicy extends MatchedPolicy {
  rank: number; score: number;
  application_state: "open" | "always" | "unknown" | "upcoming";
  days_left: number | null;
  fit_reasons: string[]; matched_wants: string[];
  exclusive_alternatives: { policy_id: string; name: string; match_status: "eligible" | "needs_check"; benefit_calc: BenefitCalc }[];
}

export interface RecommendResponse {
  total: number; upcoming_count: number; limit: number; offset: number; has_more: boolean;
  items: RecommendedPolicy[];
  benefit_summary: BenefitSummary & {
    scope: { type: "all_recommended"; policy_count: number; excludes: string[]; note: string };
    conflicts: { policy_ids: string[]; message: string;
                 options: { policy_id: string; name: string; match_status: string; benefit_calc: BenefitCalc }[] }[];
  };
  excluded_count: { ineligible: number; expired: number };
  unresolved_inputs: { question_id: string; text: string; message: string }[];
  data_sources: Record<string, number>; contains_test_data: boolean; data_notice: string | null;
  explain_status: "ok" | "disabled" | "unavailable" | "failed"; explain_error: string | null;
  message: string | null; notice: string;
}

export async function fetchFormOptions(): Promise<FormOptions> {
  const res = await fetch(`${BASE_URL}/api/form-options`);
  if (!res.ok) throw await toError(res);
  return res.json();
}

export async function recommend(req: RecommendRequest): Promise<RecommendResponse> {
  const res = await fetch(`${BASE_URL}/api/recommend`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!res.ok) throw await toError(res);
  return res.json();
}

// 선택한 관심 분야에 맞는 질문만, 같은 질문은 한 번만 표시
export function visibleQuestions(form: FormOptions, interests: PolicyCategory[]): FormQuestion[] {
  const hit = (cats: PolicyCategory[]) => cats.some((c) => interests.includes(c));
  return form.questions
    .filter((q) => hit(q.show_for))
    .map((q) => ({ ...q, options: q.options.filter((o) => !o.show_for || hit(o.show_for)) }));
}

// 스크롤 끝에서 다음 페이지 (benefit_summary는 모든 페이지에서 같은 값이므로 합치지 말고 마지막 응답 것만 사용)
export async function loadAll(base: RecommendRequest, onPage: (r: RecommendResponse) => void) {
  const limit = base.limit ?? 10;
  for (let offset = 0; ; offset += limit) {
    const page = await recommend({ ...base, limit, offset });
    onPage(page);
    if (!page.has_more) break;
  }
}
```

사용 예시
```ts
const form = await fetchFormOptions();               // 앱 시작 시 1회
const questions = visibleQuestions(form, ["주거", "교육"]);

const result = await recommend({
  age: 25, region: "서울", interests: ["주거", "교육"],
  education_level: "4년제 대학교", enrollment_status: "재학",
  answers: { housing_type: ["monthly_rent"], wants: ["scholarship"] },
});
if (result.contains_test_data) showBadge(result.data_notice);       // 테스트 데이터 표시
result.unresolved_inputs.forEach((u) => toast(u.message));          // '기타' 입력을 반영하지 못함
// result.items 를 rank 순서 그대로 쇼츠 카드로 렌더링하고,
// result.benefit_summary(전체 기준)는 한 번만 표시한다.
```


---

## 8. 화면 확정안 반영 API (최신 기준)

> 예시는 **테스트 데이터**(`test-*`, 가상 값)로 실제 서버를 호출해 얻은 응답입니다. 테스트 정책의 주거비 기준(`test-001` 환산월세 60만 원, 전환율 5.5%)은 **가상 값이며 실제 공고가 아닙니다**.
> 모든 새 요청 필드는 선택입니다. 미응답·`unknown`은 탈락이 아니라 **확인 필요**(`needs_check`)로 처리됩니다.

### 8-1. 입력 흐름과 요청 필드 (`/api/preview`, `/api/recommend`, `/api/policies/{id}/evaluate`, `simulate`의 `profile`이 모두 같은 모양)

| 화면 | 요청 필드 | 값 |
|---|---|---|
| 관심 분야 | `interests` | `form-options`의 `interest_groups[].categories`를 펼쳐서 전송 (`[]`=전체). 일자리 묶음=`["일자리","창업"]`, 참여·기반=`["참여기반"]` |
| 기본 정보 | `age`, `region` | 필수 |
| 시군구(선택) | `district`(표시용), `district_code`(5자리) | 정책의 시군구 코드와 **정확히 일치할 때만** 통과. 선택 안 했거나 일치하지 않으면 **세부 지역 확인 필요**(`checks[].item="sub_region"`) — 탈락·자격 확정 모두 하지 않음 |
| 5번 기본 학력 | `education_basic` | `high_or_below`(고졸 이하) / `univ_enrolled`(대학교 재학) / `univ_graduated`(대학교 졸업) / `other`(기타·대학원 포함) |
| 5번 기타 입력 | `others.education_basic` | `other`일 때만, 최대 50자. 보기 라벨과 **정확히 같을 때만** 해석, 아니면 미확인(`unresolved_inputs`) |
| 7번 학업 상태 | `enrollment_status` | 재학/휴학/졸업예정/졸업/중퇴. 기본 학력과 맞지 않으면 422 |
| 7번 전문대/4년제 | `education_level` | 필요한 정책이 있을 때만 질문(`follow_ups`) |
| 7번 근로 상태 | `work_state` | `unemployed`(미취업) / `parttime`(아르바이트) / `employed`(재직) / `freelancer`. `answers.work_state`도 계속 받음(둘 다 보내면 같아야 함) |
| 7번 주거 | `answers.housing_situation`, `answers.housing_extra=["homeless"]`(무주택, 선택) | `independent_plan`/`monthly_rent`/`jeonse`/`with_family` |
| 7번 보증금·월세 | `amounts.housing_deposit`, `amounts.housing_rent` | **원 단위 정수**. UI 단위는 500만 원/1만 원이며 `form-options`의 `step`. 독립 예정·월세·전세에서 보증금, 독립 예정·월세에서 월세 입력 |
| 7번 소득 | `answers.monthly_income` | `lt100`/`100_200`/`gte200`/`unknown`. 정책 소득 조건은 항상 확인 필요(소득만으로 자격 판정 안 함) |
| 7번 창업 | `answers.startup_status`(`prospective`/`operating`/`closed`), `answers.business_age`(`lt1`/`1_3`/`gte3`, 준비 중이면 생략) | |
| 복지문화 후보별 조건 | `attributes` | `{"sme":"yes"|"no"|"unknown"}`. `yes`는 일치 문구에만 반영, **`no`/`unknown`은 탈락시키지 않음** |
| (레거시) | `status` | 새 필드가 하나라도 있으면 무시. `status`만 보내면 기존처럼 엄격 적용. `/api/match`는 변경 없음(`status` 필수) |
| AI | `explain` | `/api/recommend` 기본값 **false** (비용 절감). true면 기존처럼 추천 이유를 AI로 생성 |

**질문 생략 규칙**: `form-options.questions[]`의 `show_when`/`options_by`를 따르면 중복 질문이 없습니다. 대학교 졸업이면 학업 상태를 묻지 않고(졸업 확정), 대학교 재학이면 재학/휴학/졸업예정만 보여줍니다. `questions[].type`이 `amount`인 항목은 `amounts[id]`(원)로 보냅니다. 5번을 바꾸면 호환되지 않는 7번 답은 지우세요(서버는 422).

**학력 판정 방식**: 5번 선택은 "가능한 값의 집합"입니다(예: 대학교 재학 = 재학·휴학·졸업예정 중 하나). 정책 조건 집합의 부분집합이면 통과, 일부만 겹치면 확인 필요, 전혀 겹치지 않아도 **공공 API 정책은 제외하지 않고** 확인 필요(공고로 검증된 정책만 제외). `profile_resolved`로 서버가 이해한 값을 확인할 수 있습니다.

### 8-2. `GET /api/form-options` 변경점

`interest_groups`(관심 분야 묶음), `education_basic`(5번 보기), `district`(시군구 안내), `attribute_questions`가 추가됐고 `questions[]`에 `type`(`choice`/`amount`), `allow_unknown`, `deprecated`(true면 새 화면에서 숨김), `request_field`, `show_when`, `options_by`, `unit`/`step`/`max`가 추가됐습니다. 기존 필드는 그대로입니다.

### 8-3. `POST /api/preview` — 예상 지원금 미리보기 (5번 직후 호출)

`/api/recommend`와 같은 요청/판정 엔진이고 **AI를 호출하지 않습니다**(`limit`/`offset`/`explain` 무시). 합계는 **순위 상위 10건**(신청 기간 전 제외)만 대상이며, **금액이 데이터로 확인된 정책만** 더합니다(`coverage`). 금액을 모르는 정책은 합계에서 빠지고 지원 내용 문구만 표시하세요. `follow_ups`는 답하면 확인 필요가 줄어드는 질문이며 영향 정책 수 내림차순입니다(0건 질문은 없음). 화면에는 `benefit_preview.notice`를 함께 보여주세요.

```json
{
  "total_candidates": 4,
  "counts_by_category": {
    "금융": 1,
    "주거": 2,
    "교육": 1
  },
  "highlights": [
    {
      "policy": {
        "id": "test-006",
        "source": "test",
        "name": "[테스트] 청년 도약 적금",
        "category": "금융",
        "region": "전국"
      },
      "match_status": "needs_check",
      "needs_check_reasons": [
        "소득·재산 조건은 공고에서 확인해야 해요: 총급여 6,000만원 이하 (테스트 조건)"
      ],
      "rank": 1,
      "application_state": "always"
    }
  ],
  "benefit_preview": {
    "confirmed": {
      "policy_ids": [],
      "monthly_sum": 0,
      "one_time_sum": 0,
      "period_total": 0
    },
    "potential": {
      "policy_ids": [
        "test-006"
      ],
      "monthly_sum": 24000,
      "one_time_sum": 0,
      "period_total": null
    },
    "conflicts": [
      {
        "policy_ids": [
          "test-001",
          "test-008"
        ],
        "message": "서로 중복 수혜가 불가능한 정책입니다. 합산하지 않았습니다."
      }
    ],
    "excluded": [
      {
        "policy_id": "test-008",
        "reason": "지원금 금액 정보가 없어 합산에서 제외"
      },
      {
        "policy_id": "test-004",
        "reason": "지원금 금액 정보가 없어 합산에서 제외"
      },
      {
        "policy_id": "test-001",
        "reason": "함께 추천된 정책과 중복 수혜 불가라 합산에서 제외 (하나를 선택해야 함)"
      }
    ],
    "includes_maximum_amounts": true,
    "notice": "금액은 정책 데이터에 있는 값만 합산했으며, 실제 수령액은 달라질 수 있습니다.",
    "scope": {
      "type": "top_n",
      "n": 10,
      "policy_count": 4,
      "note": "합계는 순위 상위 추천 정책(신청 기간 전 제외)만 대상으로 하며, 지원 금액이 데이터로 확인된 정책만 더했어요. 금액을 알 수 없는 정책은 합계에서 빠지고 지원 내용 문구만 보여줘요. 신청 자격은 확정이 아니에요."
    },
    "coverage": {
      "amount_known": 2,
      "amount_unknown": 2
    }
  },
  "follow_ups": [
    {
      "kind": "question",
      "id": "monthly_income",
      "label": "월 소득",
      "policy_count": 3
    },
    {
      "kind": "question",
      "id": "housing_extra",
      "label": "무주택 여부",
      "policy_count": 2
    },
    {
      "kind": "question",
      "id": "housing_situation",
      "label": "주거 상황",
      "policy_count": 2
    },
    {
      "kind": "question",
      "id": "enrollment_status",
      "label": "학업 상태",
      "policy_count": 1
    },
    {
      "kind": "question",
      "id": "work_state",
      "label": "근로 형태",
      "policy_count": 1
    }
  ],
  "profile_resolved": {
    "education_basic": "univ_enrolled",
    "education_levels": [
      "전문대학교",
      "4년제 대학교"
    ],
    "enrollment_candidates": [
      "재학",
      "휴학",
      "졸업예정"
    ],
    "work_state": null,
    "district": null,
    "district_code": null
  },
  "remaining_unknown": {
    "income": 3,
    "housing": 2,
    "homeless": 2,
    "housing_cost": 2,
    "status": 1,
    "education": 1,
    "family": 1
  },
  "unresolved_inputs": [],
  "contains_test_data": true,
  "data_notice": "미리보기에 테스트 데이터(실제 정책 아님)가 포함되어 있어요.",
  "notice": "예상 지원금은 금액이 확인된 정책만 합산한 참고용이며, 신청 자격은 확정이 아닙니다."
}
```

### 8-4. `POST /api/recommend` — 추가된 요청/응답 항목

요청은 8-1 표의 필드를 모두 받습니다(기존 필드·응답 구조는 그대로). 응답에 추가된 항목:
- `profile_resolved`: 서버가 이해한 학력 단계 후보·학업 상태 후보·근로 상태·시군구
- `remaining_unknown`: 아직 미확인인 조건 항목별 정책 수 (`education`, `status`, `sub_region`, `housing_cost`, `income`, `verification` 등) — "추가 조건을 입력하면 더 정확해져요" 안내용
- `items[].housing_cost`: 주거비 기준이 **공고로 확인된** 정책에서 금액을 입력했을 때만 (아래 8-5와 같은 객체)

```json
{
  "total": 4,
  "profile_resolved": {
    "education_basic": "univ_enrolled",
    "education_levels": [
      "전문대학교",
      "4년제 대학교"
    ],
    "enrollment_candidates": [
      "재학"
    ],
    "work_state": "unemployed",
    "district": null,
    "district_code": "11680"
  },
  "remaining_unknown": {
    "housing": 2,
    "income": 3,
    "family": 1
  },
  "items": [
    {
      "rank": 1,
      "match_status": "eligible",
      "needs_check_reasons": [],
      "fit_reasons": [
        "나이 조건에 맞아요",
        "현재 상태가 신청 대상에 포함돼요",
        "학력·학적 조건에 맞아요"
      ],
      "housing_cost": null,
      "policy": {
        "id": "test-004",
        "source": "test",
        "name": "[테스트] 청년 국가장학 보조",
        "category": "교육",
        "region": "전국",
        "housing_cost_rule": null
      }
    }
  ]
}
```

### 8-5. `POST /api/simulate/housing` — 월세 시뮬레이션

요청: `profile`(8-1과 같은 프로필) + `deposit`/`rent`(원, 생략 시 `profile.amounts`) + `policy_ids`(선택, 최대 10건. 생략하면 추천 후보 중 주거비 기준이 있는 정책 최대 10건). 호출은 가벼우므로 슬라이더 변경 시 디바운스(300ms)로 호출해도 됩니다.

**환산월세 공식**: `환산월세 = 월세 + 보증금 × 전환율(%) ÷ 100 ÷ 12`. 전환율과 상한은 **공고에 적힌 값만** 사용하며 기본 전환율은 없습니다. 계산은 정확한 소수(Decimal)로 하고, 비교는 반올림 없이 합니다. 화면 표시값 `converted_rent`는 원 단위 **올림**이고 정확값은 `converted_rent_exact`입니다. `limit_inclusive`가 true면 "상한 이하", false면 "상한 미만"이 충족입니다.

| 필드 | 의미 |
|---|---|
| `cost_check.meets` | 주거비 기준 충족 여부. `null`=금액 입력 부족(`missing`에 항목) |
| `cost_check.over_by` | 기준 초과분(원, 올림). 충족이면 0 |
| `cost_check.hint.reduce_rent_by` | **월세만** 줄일 때 필요한 금액 (`null`=월세만으로는 불가) |
| `cost_check.hint.reduce_deposit_by` | **보증금만** 줄일 때 필요한 금액 (`null`=보증금만으로는 불가) |
| `eligibility` | 주거비와 **별개인** 신청 자격 판정 (`match_status`, 주거비 외 확인 필요 사유) |
| `verdict` | `cost_exceeds`(기준 초과, 조건 변경 안내) / `cost_ok_other_unconfirmed`(주거비는 충족, **다른 조건 확인 필요**) / `cost_ok_pending_notice`(주거비는 충족, **최종 대상 여부는 공고 확인**) / `cost_unknown`(금액 입력 부족). **'확정' 값은 없습니다** |
| `no_rule_policies` | 공고로 확인된 주거비 기준이 없는 정책 → "주거비 기준은 공고에서 확인" 안내 |
| `excluded` | 나이·지역·마감 등으로 이미 제외된 정책 |

기준을 넘어도 추천에서 **제외하지 않고** 확인 필요로 둡니다(조건을 바꾸면 대상이 될 수 있음).

```json
{
  "results": [
    {
      "policy_id": "test-001",
      "name": "[테스트] 청년 월세 지원",
      "rule": {
        "type": "converted",
        "deposit_max": null,
        "rent_max": null,
        "converted_rent_max": 600000,
        "conversion_rate_pct": 5.5,
        "limit_inclusive": true,
        "source": "test",
        "notice_url": "https://example.com/test/001",
        "note": "[테스트] 가상 환산월세 기준"
      },
      "cost_check": {
        "meets": true,
        "converted_rent": 591667,
        "converted_rent_exact": "591666.67",
        "limit": 600000,
        "over_by": 0,
        "hint": null,
        "formula": "월세 + 보증금 × 전환율(%) ÷ 100 ÷ 12",
        "missing": null,
        "rule_type": "converted",
        "source": "test",
        "notice_url": "https://example.com/test/001"
      },
      "eligibility": {
        "match_status": "needs_check",
        "needs_check_reasons": [
          "주거 형태 조건은 확인이 필요해요 (대상: 월세)",
          "무주택 조건은 확인이 필요해요",
          "가족 동거 여부 조건은 확인이 필요해요 (가족과 따로 사는 경우만 해당)",
          "소득·재산 조건은 공고에서 확인해야 해요: 중위소득 150% 이하 (테스트 조건)"
        ]
      },
      "verdict": "cost_ok_other_unconfirmed"
    }
  ],
  "no_rule_policies": [
    {
      "policy_id": "test-002",
      "name": "[테스트] 청년 구직활동 수당",
      "message": "주거비 기준은 공고에서 확인해야 해요"
    }
  ],
  "excluded": [],
  "contains_test_data": true,
  "notice": "주거비 기준을 충족해도 다른 자격 조건과 최종 대상 여부는 공고에서 확인해야 합니다."
}
```

기준 초과 예시 (`rent`를 56만 원으로 올림) — 환산월세 651,666.67원, 상한 대비 51,666.67원 초과 → 올림 51,667원:

```json
{
  "meets": false,
  "converted_rent": 651667,
  "converted_rent_exact": "651666.67",
  "limit": 600000,
  "over_by": 51667,
  "hint": {
    "reduce_rent_by": 51667,
    "reduce_deposit_by": 11272728
  },
  "formula": "월세 + 보증금 × 전환율(%) ÷ 100 ÷ 12",
  "missing": null,
  "rule_type": "converted",
  "source": "test",
  "notice_url": "https://example.com/test/001"
}
```

### 8-6. 정책 상세 하위 API

**`GET /api/policies/{id}`** — `Policy`에 필드가 추가됐습니다(전부 선택): `summary`(정책 설명), `application_method`, `documents`(`items`=서류 목록, `text`=원문, `source`=`verified`|`public_api`; `null`이면 "공고에서 확인"), `reference_urls`, `sigungu_codes`, `required_attributes`, `housing_cost_rule`. 서류 목록은 줄바꿈·번호 기준으로 **코드가 나눈 것**(AI 미사용)이며 내용은 바꾸지 않습니다. 신청 준비물 체크리스트의 체크 상태와 저장 목록은 프론트 `localStorage`에서 관리합니다.

**`GET /api/policies/{id}/faq`** — 정책 데이터로 코드가 답하는 자주 묻는 질문(기간·지원 내용·신청 방법·필요 서류·링크·중복 수혜·신청 대상). 데이터가 없으면 `source="none"`이고 답은 "공식 공고에서 확인해 주세요"입니다. **AI 호출 없음.**

```json
{
  "policy_id": "test-001",
  "items": [
    {
      "id": "period",
      "question": "신청 기간은 언제인가요?",
      "answer": "신청 기간은 2026-01-01 ~ 2026-12-31예요.",
      "source": "policy_data"
    },
    {
      "id": "benefit",
      "question": "어떤 지원을 받나요?",
      "answer": "지원 내용: 월 20만원 (데이터상 월 200,000원)",
      "source": "policy_data"
    },
    {
      "id": "method",
      "question": "어떻게 신청하나요?",
      "answer": "신청 링크에서 신청해요: https://example.com/test/001",
      "source": "policy_data"
    },
    {
      "id": "documents",
      "question": "어떤 서류가 필요한가요?",
      "answer": "정책 데이터에 없는 내용이에요. 공식 공고에서 확인해 주세요.",
      "source": "none"
    },
    {
      "id": "link",
      "question": "신청 링크는 어디인가요?",
      "answer": "공식 링크: https://example.com/test/001",
      "source": "policy_data"
    },
    {
      "id": "duplicate",
      "question": "다른 정책과 중복으로 받을 수 있나요?",
      "answer": "다음 정책과는 중복 수혜가 불가능해요: [테스트] 서울 청년 전세보증금 이자 지원",
      "source": "policy_data"
    },
    {
      "id": "eligibility",
      "question": "누가 신청할 수 있나요?",
      "answer": "신청 대상: 무주택 청년 1인 가구 / 나이 19~34세 / 지역: 전국 / 소득 조건: 중위소득 150% 이하 (테스트 조건). 개인별 신청 자격 판정은 하지 않아요. 최종 자격은 공고에서 확인해 주세요.",
      "source": "policy_data"
    }
  ],
  "official_url": "https://example.com/test/001"
}
```

**`POST /api/policies/{id}/ask`** `{"question": "..."}` (1~200자) — 질문이 FAQ 의도(중복·서류·링크·기간·방법·지원 내용·대상)에 맞으면 코드가 답하고(`answer_source="faq"`), 아니면 AI가 **정책 데이터만 근거로** 답합니다(`"ai"`). 데이터에 없거나 AI를 쓸 수 없거나(키 없음·호출 상한·실패·검증 탈락) 하면 `"fallback"`으로 공식 공고 확인을 안내합니다. 신청 자격은 판정하지 않습니다. 화면에 "개인정보를 입력하지 마세요"를 안내하세요(질문 속 6자리 이상 숫자는 서버가 가리고 AI로 보내며, 사용자 프로필은 보내지 않습니다).

```json
{
  "answer": "다음 정책과는 중복 수혜가 불가능해요: [테스트] 서울 청년 전세보증금 이자 지원",
  "answer_source": "faq",
  "used_fields": [
    "duplicate"
  ],
  "official_url": "https://example.com/test/001"
}
```

**`GET /api/policies/{id}/easy-explanation`** — AI 쉬운 설명. 정책 데이터만으로 만들어 **정책 단위로 모든 사용자가 캐시를 공유**합니다. 실패·키 없음·상한 초과면 `source="template"`(정책 요약 기본 문구).

```json
{
  "policy_id": "test-001",
  "text": "[테스트] 청년 월세 지원: 무주택 청년 1인 가구. 지원 내용은 월 20만원 자세한 내용은 공식 공고에서 확인해 주세요.",
  "source": "template",
  "cached": false,
  "disclaimer": "정책 설명을 쉽게 풀어쓴 것이며 신청 자격은 공고에서 확인해야 합니다."
}
```

**`POST /api/policies/{id}/evaluate`** — 위 프로필 기준의 이 정책 판정(`match_status`, `checks`, `needs_check_reasons`, `benefit_calc`, `housing_cost`). 제외 사유가 있으면 `excluded`(`ineligible`/`expired`)만 채워집니다.

```json
{
  "policy_id": "test-001",
  "match_status": "needs_check",
  "application_state": "open",
  "housing_cost": null
}
```

### 8-7. AI 비용 통제 (서버 환경 변수)
- 추천 카드의 AI 이유는 기본 꺼짐(`explain=false`). 정책 상세의 쉬운 설명·자유 질문에서만 AI를 사용합니다.
- `AI_DAILY_CALL_LIMIT`(기본 300): 서버 전체 하루 AI 호출 수. `AI_IP_HOURLY_LIMIT`(기본 20): IP별 시간당 호출 수. **캐시 적중은 횟수에 포함되지 않으며**, 초과하면 AI 없이 기본 안내로 응답합니다(오류 아님).
- 답변 검증: 근거에 없는 숫자나 "반드시/무조건" 등 단정 표현이 있으면 버리고 기본 안내로 대체합니다.

### 8-8. 키 보안
`YOUTH_POLICY_API_KEY`, `OPENROUTER_API_KEY`는 **백엔드 환경변수(.env)에서만** 읽습니다. 응답·Swagger·로그·문서에 포함되지 않으며 프론트는 키를 보낼 필요가 없습니다.

### 8-9. 실제 공공 API 확인 결과 (2026-12 기준, 4,000건)
- 응답 구조 `result.youthPolicyList` / `result.pagging.totCount` 확인. `aplyYmd`는 `YYYYMMDD ~ YYYYMMDD` 형식(여러 기간이면 줄바꿈으로 이어짐 → 기간 미확인 처리), `zipCd`는 5자리 법정동 시군구 코드의 쉼표 목록.
- 분류명(`lclsfNm`)은 `금융･복지･문화`, `교육･직업훈련`, `참여･기반`처럼 **반각 가운뎃점(U+FF65)** 이 섞여 와서 구분 기호를 제거해 매핑합니다. 이전 구현은 이 값을 인식하지 못해 4,000건 중 1,329건(33%)을 버렸고, 지금은 3,999건이 `참여기반` 포함 7개 카테고리로 분류됩니다.
- `zipCd` 앞 두 자리 `12`(약 827건)는 등록 기관명이 `전남광주통합특별시`인 코드로 보이나 **공식 코드표로 확인하지 못해 지역을 "미확인"으로 두었습니다**(임의 매핑 안 함). 확인되면 매핑을 추가하세요.
- 지원 금액·개월 수·중복 수혜·주거비 기준은 API에 구조화돼 있지 않아 비어 있습니다 → 미리보기 `coverage.amount_known`이 0일 수 있습니다.

### 8-10. 주거비 규칙 확장과 모집 마감 정책 (서울시 청년월세지원 반영)

**`housing_cost_rule`(converted)에 선택 항목 추가** — 공고에 있을 때만 설정합니다.

| 필드 | 의미 |
|---|---|
| `deposit_max` | 보증금 상한. 항상 충족해야 함 (초과하면 `stage="deposit_cap"`) |
| `rent_max` | 월세가 이 금액 이하이면 환산 없이 충족 (`stage="basic_rent"`). 넘을 때만 환산월세 상한 적용 |
| `converted_rent_max` | 환산월세 합계(월세 + 보증금 × 전환율 ÷ 12) 상한 (`stage="converted"`) |
| `truncate_unit` | 공고가 정한 절사 단위(원). 입력 월세와 환산 합계액을 이 단위로 내림해서 비교 |

`cost_check`에 `rent_used`(절사 적용된 월세), `stage`(판정 단계)가 추가됐습니다. 서울시 청년월세지원(2026) 규칙: 보증금 8,000만 원 이하 필수 / 월세 60만 원 이하면 충족 / 60만 원 초과면 `월세 + 보증금 × 4.5% ÷ 12`가 90만 원 이하 / 월세와 합계액은 1만 원 미만 버림. 공식 FAQ 예시(보증금 5,000만 원, 월세 62만 원 → 807,500원 → 80만 원)는 `converted_rent=800000`, `converted_rent_exact="807500.00"`로 나옵니다. 월세 입력 절사(108,000원 → 100,000원)는 공식 FAQ에 따라 서버도 `rent_used`로 반영합니다.

**모집이 마감된 정책 (`closed_reference`)** — 마감된 정책은 `items`에 들어가지 않고 **현재 신청 가능한 지원금 합계에도 포함되지 않습니다**(기존 동작). 대신 공고로 확인한 보완 데이터(검증된 조건, 지원금, 주거비 기준, 서류)가 있는 정책만 `/api/recommend` 응답의 `closed_reference`(최대 10건)에 **"지난 공고 기준 비교"** 로 따로 내려갑니다. 나이·지역 등 명확한 조건이 맞지 않는 정책은 나오지 않습니다.
- 각 항목은 `application_state="closed"`, `reference_only=true`, `last_apply_start/end`(정책 데이터의 신청 날짜 **그대로**, 바꾸지 않음), `benefit_calc`(개별 표시용, `counted_in="none"`), `housing_cost`, `reference_note`를 가집니다.
- 화면에서는 "모집 마감 · 다음 모집 대비 참고" 영역으로 분리해 보여주세요. 신청 버튼이나 합계에 쓰면 안 됩니다.
- `POST /api/simulate/housing`은 마감된 정책도 지난 공고 기준으로 계산하며 항목에 `reference_only=true`, `application_state="closed"`가 붙고 `notice`에 안내가 추가됩니다. `POST /api/policies/{id}/evaluate`도 마감 정책에 `reference_only=true`를 돌려줍니다(`excluded`는 나이·지역 불일치일 때만).

### 8-11. 합계 0원 구분 (`coverage`), 연령 연장, 마감 정책 노출 (최종)

**`benefit_summary.coverage` (`/api/recommend`)와 `benefit_preview.coverage` (`/api/preview`) — 같은 구조**

| 필드 | 의미 |
|---|---|
| `amount_known` / `amount_unknown` | 신청 가능 후보(신청 기간 전 제외) 중 지원 금액이 데이터로 확인된 정책 수 / 금액을 몰라 합계에서 빠진 정책 수 |
| `status` | `confirmed`(모두 확인) / `partial`(일부만 확인) / `unconfirmed`(**확인된 금액이 없음 — 합계 0원은 "혜택 없음"이 아님**) / `none`(신청 가능 후보 없음) |
| `message` | 화면에 그대로 보여줄 안내 문구 (`confirmed`면 null) |

합계 0원을 표시할 때는 `status`가 `unconfirmed`/`partial`이면 반드시 `message`를 함께 보여주세요. 마감된 정책에 금액 데이터가 있으면 문구에 "지난 공고 기준 참고에서 확인할 수 있어요"가 덧붙습니다.

**연령 연장(`Policy.max_age_basic`)** — 기본 연령을 넘었지만 예외(병역 등)로 연장될 수 있는 나이(`max_age`) 이하이면 연령 조건은 "충족"이 아니라 **확인 필요**(`checks[].item="age"`, `result="unknown"`)로 표시됩니다. 예: 서울시 청년월세지원은 39세까지 충족, 40~42세는 제대군인 해당 여부 확인 필요, 43세부터 제외.

**`closed_reference`** — 공식 출처(`notice_url`)와 함께 공고로 확인한 보완 데이터가 있는 마감 정책은 모두 포함됩니다(나이·지역이 명확히 맞지 않는 정책은 제외, 최대 10건). 신청 가능 목록(`items`)·합계·`coverage`와 완전히 분리되며 `reference_only=true`입니다.

**내일배움카드 등 운영 여부가 불확실한 정책** — 상시로 단정하지 않고 `application_state="unknown"`, `match_status="needs_check"`로 내려갑니다. 공식 사업 범위가 전국인 정책은 `region="전국"`을 유지합니다.

---

## 9. 참고

- `docs/openapi.json`: FastAPI가 생성한 OpenAPI 3 명세 원본입니다. Swagger Editor, Postman import, `openapi-typescript` 같은 타입 생성 도구에 사용할 수 있습니다.
- 테스트 데이터의 신청 기간(`apply_start`/`apply_end`)은 2026년 상반기 위주라, `/api/recommend`에서는 **오늘 날짜에 따라 마감된 정책이 제외되어 결과가 적거나 없을 수 있습니다.** 실제 정책 데이터는 `POLICY_DATA_SOURCE=public_api`로 사용합니다.
- `/api/match`는 기존 동작(마감 정책도 `needs_check`로 표시, `status` 필수)을 그대로 유지합니다.
