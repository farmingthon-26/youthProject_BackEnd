# 보완 데이터(`app/data/overrides.json`) 작성 가이드

공공 청년정책 API에는 **지원 금액·지급 개월 수·중복 수혜·주거비 기준·확정된 자격 조건·서류 목록**이 구조화되어 있지 않습니다.
이 값들은 **공식 공고문을 직접 읽고 확인한 것만** `app/data/overrides.json`에 추가합니다. 추정·생성·AI 요약값은 넣지 마세요.
파일이 없거나 비어 있어도 서버는 정상 동작하며(해당 정책은 `needs_check`), 키·개인정보는 이 파일에 쓰지 않습니다.

## 형식

키는 공공 API의 정책 ID(`plcyNo`, 예: `20250123005400110001`)이고 값은 덮어쓸 필드입니다. `_`로 시작하는 키는 주석으로 무시됩니다.

```jsonc
{
  "_comment": "공고로 확인한 값만 추가",
  "정책ID": {
    "notice_url": "https://...공식 공고 링크",       // 확인에 쓴 공고. 아래 verified 항목에 필수
    "conditions_verified": true,                    // 공고로 모든 자격 조건을 확인했을 때만 (notice_url 필수)

    // --- 지원금 (공고에 명시된 값만) ---
    "benefit_type": "monthly",                      // monthly | one_time
    "benefit_value": 200000,                        // 원. monthly면 월 금액
    "benefit_months": 12,                           // monthly일 때 지급 개월 수 (공고에 있을 때만)
    "benefit_is_maximum": false,                    // 공고가 '최대 OO원'이면 true
    "exclusive_with": [],                           // 중복 수혜 불가 정책 ID. []=제한 없음 확인됨, 생략=확인 불가

    // --- 주거비 기준 (월세 시뮬레이션) ---
    "housing_cost_rule": {
      "type": "converted",                          // separate(보증금·월세 각각) | converted(환산월세)
      "converted_rent_max": 600000,                 // converted: 공고의 환산월세 상한(원)
      "conversion_rate_pct": 5.5,                   // converted: 공고에 적힌 연 전환율(%) — 공고에 없으면 이 규칙을 넣지 마세요
      "limit_inclusive": true,                      // '이하'면 true, '미만'이면 false
      "verified": true,
      "note": "공고 O쪽 '월세 환산' 기준"
    },
    // type=separate 예: {"type":"separate","deposit_max":50000000,"rent_max":500000,"verified":true}
    // type=converted 에는 공고에 있을 때만 다음을 함께 쓸 수 있음:
    //   "deposit_max": 보증금 상한(항상 충족 필수), "rent_max": 월세가 이 이하면 환산 없이 충족(넘을 때만 converted_rent_max 적용),
    //   "truncate_unit": 절사 단위(원) - 입력 월세와 환산 합계액을 이 단위로 내림해서 비교 (공고에 절사 규칙이 있을 때만)

    // --- 서류 (문자열 목록, notice_url 필수) ---
    "documents": ["신분증", "주민등록등본"],

    // --- 구조화된 자격 조건 (공고로 확인한 것만) ---
    "education_levels": ["전문대학교", "4년제 대학교"], "enrollment_statuses": ["재학"],
    "housing_required": ["월세"], "homeless_required": true, "cohabiting_with_family": false,
    "eligible_statuses": ["취업준비"], "support_tags": ["living_cost"]
  }
}
```

## 규칙
1. **공고에 없는 값은 쓰지 않습니다.** 전환율·개월 수·금액을 추정하거나 평균값으로 채우지 마세요. 모르면 필드를 생략합니다.
2. `conditions_verified`, `housing_cost_rule.verified`, `documents`는 **`notice_url`(근거 공고)이 있어야** 반영됩니다. 없으면 서버가 무시하고 로그에 경고만 남깁니다.
3. 허용 필드는 `app/data/public_api.py`의 `OVERRIDE_FIELDS`입니다. 그 밖의 필드는 무시됩니다. 형식이 틀리면 해당 정책의 보완 전체가 무시됩니다(서버는 계속 동작).
4. `conditions_verified=true`로 바꾸면 **null인 조건은 "제한 없음"** 으로 간주되고 불일치 조건은 추천에서 **제외**됩니다. 공고의 모든 조건을 확인했을 때만 true로 두세요. 일부만 확인했다면 해당 필드만 추가하고 `conditions_verified`는 생략합니다(나머지는 계속 "공고에서 확인").
5. 규칙 검증: `converted`는 `converted_rent_max`와 `conversion_rate_pct`가 모두 필요하고, `separate`는 `deposit_max` 또는 `rent_max`가 필요합니다. `tests/test_housing_cost.py`가 이 규칙을 검증합니다.
6. 수정 후 `python -m pytest -q`와 서버 재시작(캐시 TTL 6시간 또는 재시작)으로 반영을 확인하세요.

## 모집이 마감된 정책
- `apply_end`가 지났거나 `apply_closed: true`이면 추천 목록과 **지원금 합계에서는 제외**됩니다. 날짜를 임의로 바꾸지 마세요(지난 모집 날짜 그대로 둡니다).
- 공식 출처(`notice_url`)와 함께 보완 데이터를 입력한 정책(또는 `conditions_verified`, `benefit_value`, `housing_cost_rule`, 검증된 서류 중 하나라도 있는 정책)은 `closed_reference`에 "지난 공고 기준 비교"로 따로 표시됩니다. 보완 데이터가 없는 마감 정책은 표시되지 않습니다.
- 다음 모집이 공고되면 `apply_start`/`apply_end`를 새 날짜로 바꾸세요. 그때부터 일반 추천에 포함됩니다.
- 공공 API의 신청 기간과 공고가 다르면(예: API는 연중, 공고는 5월 2주) 공고 날짜를 `apply_start`/`apply_end`에 직접 입력하세요.

## 연령 예외가 있는 정책
공고의 기본 연령과 예외로 연장되는 최대 연령이 다르면 `max_age`에 연장 한도를, `max_age_basic`에 기본 연령을 넣으세요. 기본 연령을 넘는 사용자는 "충족"이 아니라 "확인 필요"로 표시되고 `max_age`를 넘으면 제외됩니다. 예외 한도 숫자를 모르면 `max_age`를 바꾸지 말고 `extra_conditions`에 문구만 적으세요.

## 운영 여부가 불확실한 정책
공공 API 기록이 오래됐거나 마감 표시이지만 공식 안내는 상시인 경우, 현재 운영 중인 같은 사업이라는 확인이 없으면 `apply_always: true`로 단정하지 마세요. `apply_always: false`, `apply_closed: false`로 명시하면 "신청 기간 확인 필요"로 남습니다(`extra_conditions`에 이유를 적으세요).

## 우선 확인할 정책 선정 기준 (효과 순)
1. 주거(월세·전월세) 정책 중 **신청 가능 기간이 열려 있고** 지역이 `전국`이거나 인구가 많은 시도인 것 — 월세 시뮬레이션 데모에 필요(`housing_cost_rule`).
2. **금액이 공고에 명확히 적힌** 정책(월 N만원, 1회 N만원) — 예상 지원금 합계 데모(`benefit_*`).
3. 상시 모집이거나 마감이 먼 정책.
4. 서로 중복 수혜가 안 되는 정책 쌍(주거급여 vs 월세지원 등) — `exclusive_with`로 비교 화면 데모.

공공 API 응답으로 현재 열린 정책 후보를 뽑으려면 `GET /api/policies?category=주거&source=public_api`를 사용하세요(서버를 `POLICY_DATA_SOURCE=public_api`로 실행).

## 반영 현황 (확인 기준일 2026-12-19)
`overrides.json`에 공고 확인 데이터를 반영한 정책 12건: 서울시 청년월세지원, 국토부 청년월세지원(`20260319005400112218`), 서울 청년 중개보수·이사비(`20260618005400213241`), 서울 청년수당, 국민취업지원제도, 국민내일배움카드, 서울시 학자금대출 이자지원, 희망두배 청년통장, 청년내일저축계좌(`20260430005400113009`), 서울청년문화패스, 청년 국가기술자격 응시료, 청년창업사관학교(창업성공패키지). 각 항목의 `_verified_on`, `_sources`, `_note`(코드는 `_`로 시작하는 키를 읽지 않음)에 근거를 남겼습니다.
- 금액을 `benefit_value`로 입력한 정책은 공고에 고정 금액이 있는 4건(서울·국토부 월세, 중개보수·이사비, 청년수당)뿐입니다. 자산형성(희망두배, 청년내일저축), 문화이용권, 훈련비, 사업화 자금, 응시료 50%, 학자금 이자, 구직촉진수당은 문구로만 표시하며 합계에 들어가지 않습니다.
- `conditions_verified`는 모든 항목에서 켜지 않았습니다. `exclusive_with`는 희망두배↔청년내일저축계좌 한 건만 입력했습니다.
- 서류 목록(`documents`)은 서울시 청년월세지원만 입력했습니다.
- 2027 서울청년정책네트워크는 공공 API에 항목이 없어 반영하지 않았습니다.
