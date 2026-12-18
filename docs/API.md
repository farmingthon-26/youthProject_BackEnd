# 26청춘 백엔드 API 명세서 (프론트엔드 전달용)

> 기준: 현재 구현된 백엔드 코드(`app/`)와 FastAPI가 생성한 OpenAPI 명세(`docs/openapi.json`).
> 아래 응답 예시는 실제 앱을 호출해 얻은 값입니다. 예외로 **AI 설명이 성공한 예시(3-3)** 만 외부 API 호출을 모의(mock)해 만든 것이라 문장 내용은 샘플입니다.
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
| POST | `/api/match` | 맞춤 정책 추천 (+ 지원금 계산, AI 추천 이유) |

### 데이터 출처 안내 (중요)
- 현재 모든 데이터는 **개발용 테스트 데이터**(`source: "test"`, id가 `test-`로 시작, 링크는 `example.com`)입니다. 실제 정책이 아닙니다.
- 환경 변수 `POLICY_DATA_SOURCE=public_api`로 바꿔도 공공 API 연동은 **아직 구현되지 않아** 항상 테스트 데이터로 대체됩니다. 따라서 `source`는 현재 항상 `test`입니다.
- 정책 데이터는 8건(`test-001` ~ `test-008`)입니다.

### 공통 Enum 값

| 이름 | 값 |
|---|---|
| 카테고리 (`PolicyCategory`) | `일자리`, `주거`, `교육`, `금융`, `복지문화`, `창업` |
| 현재 상태 (`UserStatus`) | `학생`, `취업준비`, `재직`, `창업준비`, `기타` |
| 지역 | `서울`, `부산`, `대구`, `인천`, `광주`, `대전`, `울산`, `세종`, `경기`, `강원`, `충북`, `충남`, `전북`, `전남`, `경북`, `경남`, `제주` (정책 데이터에는 `전국`도 있음) |
| 데이터 출처 (`PolicySource`) | `test`, `public_api` |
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
  "exclusive_with": null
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

## 3. 맞춤 정책 추천 `POST /api/match`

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
  "interests": ["일자리", "주거"],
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
        "exclusive_with": []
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
    { "reason": "25세 서울 거주 취업준비 청년이라 신청 대상에 해당합니다.", "reason_source": "ai", "...": "..." },
    { "reason": "추가 확인이 필요합니다: 소득·재산 조건을 확인하세요.", "reason_source": "ai", "...": "..." }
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

## 4. TypeScript 호출 예시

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

## 5. 참고

- `docs/openapi.json`: FastAPI가 생성한 OpenAPI 3 명세 원본입니다. Swagger Editor, Postman import, `openapi-typescript` 같은 타입 생성 도구에 사용할 수 있습니다.
- 정책 데이터가 테스트 데이터인 동안에는 신청 기간(`apply_start`/`apply_end`)이 2026년 상반기 위주라, **오늘 날짜에 따라 `needs_check`가 많이 나올 수 있습니다.**
