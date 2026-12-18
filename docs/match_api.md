# POST /api/match 프론트 전달용 (기존 API · 유지)

> 입력을 모두 받은 뒤 추천하는 새 흐름은 `POST /api/recommend`(+ `GET /api/form-options`)입니다. 자세한 내용은 [`API.md`](API.md)를 참고하세요. 이 문서의 `/api/match`는 기존 동작 그대로입니다.

> 아래 예시는 실제 API 응답입니다 (테스트 데이터, 오늘 날짜가 2026-03-15라고 가정, AI 키 미설정). 필드 정의의 기준은 `app/schemas.py`이고, 최신 스펙은 서버 실행 후 `/docs`에서 확인할 수 있습니다.

## 요청
```json
{
  "age": 25,
  "region": "서울",
  "status": "취업준비",
  "interests": [
    "일자리",
    "주거"
  ]
}
```
- `age`: 만 나이 (0~100, 숫자)
- `region`: 서울 / 부산 / 대구 / 인천 / 광주 / 대전 / 울산 / 세종 / 경기 / 강원 / 충북 / 충남 / 전북 / 전남 / 경북 / 경남 / 제주 (`서울특별시`, `Seoul` 같은 표기도 자동 변환, 그 외는 422)
- `status`: 학생 / 취업준비 / 재직 / 창업준비 / 기타
- `interests`: 일자리 / 주거 / 교육 / 금융 / 복지문화 / 창업 (생략 또는 빈 배열이면 전체)
- `explain`: (선택, 기본 true) false면 AI 추천 이유 없이 기본 설명만 사용

## 응답 (items는 4건 중 2건만 발췌)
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
      "reason": "25세, 서울 거주 조건에 맞습니다. 관심 분야(주거)와 일치합니다. 다만 추가 확인이 필요합니다: 소득·재산 조건 확인 필요: 중위소득 150% 이하 (테스트 조건)",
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
  "explain_status": "unavailable",
  "explain_error": "OPENROUTER_API_KEY가 설정되지 않아 기본 설명만 제공합니다.",
  "message": null,
  "notice": "추천 결과는 참고용이며, 최종 신청 자격은 신청 링크의 공고문에서 확인해야 합니다."
}
```

## 필드 설명
- `total`: 추천된 정책 전체 개수 (`items`에는 전부 들어옴, 위 예시만 2건으로 줄임)
- `reason` / `reason_source`: 화면에 표시할 추천 이유. `ai`(AI가 풀어쓴 설명) 또는 `template`(기본 설명). 항상 채워져 있음
- `explain_status`: `ok` / `disabled`(요청에서 끔·결과 없음) / `unavailable`(AI 키 미설정) / `failed`(호출 실패 → 기본 설명으로 대체). 어떤 값이든 추천 결과는 정상
- `match_status`: `eligible`(확인 가능한 조건 모두 충족) / `needs_check`(추가 확인 필요, 신청 가능 확정 아님)
- `needs_check_reasons`: 추가 확인 사유. 화면에 그대로 안내 문구로 쓰면 됨
- `checks`: 항목별 검사 결과. `item`은 age / region / status / income / period, `result`는 pass / unknown
- `interest_match`: 관심 분야 일치 여부. 정렬은 관심 일치 → eligible 순
- `message`: 추천 결과가 0건일 때만 값이 있음 (사용자에게 보여줄 안내)
- `policy.source`가 `test`면 테스트 데이터 (실제 정책 아님)
- 나이/지역/상태가 맞지 않는 정책은 결과에서 제외됨
- 신청 기간이 지났거나 아직 시작 전이면 제외되지 않고 `needs_check` (`period` 항목)
- 잘못된 값(없는 status, 알 수 없는 지역 등)은 422

## 지원금 계산
- 각 항목의 `benefit_calc`: 정책별 금액. `type`은 `monthly`(매월) / `one_time`(1회), `counted_in`은 `confirmed` / `potential` / `none`(합산 제외), 제외·주의 사유는 `note`
- 최상위 `benefit_summary`: 합계. **월 지급(`monthly_sum`)과 1회 지급(`one_time_sum`)은 항상 따로** 표시할 것
  - `confirmed`: 신청 가능(eligible) 정책만 / `potential`: 추가 확인 필요(needs_check) 포함 예상치 (화면에서 "확정"과 "예상"을 구분해 표시)
  - `period_total`: 전체 기간 총액. 개월 수를 모르는 월 지급 정책이 있으면 `null` → "산정 불가"로 표시
  - `conflicts`: 중복 수혜 불가 정책 묶음 (합산 제외, 사용자가 하나를 선택해야 함)
  - `excluded`: 금액 정보가 없거나 중복 조건을 확인할 수 없어 합산하지 않은 정책과 사유
  - `includes_maximum_amounts`: true면 "최대" 금액이 포함된 합계 → "최대 약 OO원"으로 표시
