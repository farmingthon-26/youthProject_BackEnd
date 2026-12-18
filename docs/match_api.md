# POST /api/match í”„ë¡ íŠ¸ ì „ë‹¬ìš©

## ìš”ì²­
```json
{"age": 25, "region": "ì„œìš¸", "status": "ì·¨ì—…ì¤€ë¹„", "interests": ["ì¼ìë¦¬", "ì£¼ê±°"]}
```
- `status`: í•™ìƒ / ì·¨ì—…ì¤€ë¹„ / ì¬ì§ / ì°½ì—…ì¤€ë¹„ / ê¸°íƒ€
- `interests`: ì¼ìë¦¬ / ì£¼ê±° / êµìœ¡ / ê¸ˆìœµ / ë³µì§€ë¬¸í™” / ì°½ì—… (ìƒëµ ë˜ëŠ” ë¹ˆ ë°°ì—´ì´ë©´ ì „ì²´)

## ì‘ë‹µ (itemsëŠ” 2ê±´ë§Œ ë°œì·Œ)
```json
{
  "total": "(ÀüÃ¼ °³¼ö)",
  "items": [
    {
      "policy": {
        "id": "test-002",
        "source": "test",
        "name": "[Å×½ºÆ®] Ã»³â ±¸Á÷È°µ¿ ¼ö´ç",
        "target": "¹ÌÃë¾÷ Ã»³â",
        "min_age": 18,
        "max_age": 34,
        "region": "¼­¿ï",
        "category": "ÀÏÀÚ¸®",
        "benefit_amount": "¿ù 50¸¸¿ø (ÃÖ´ë 6°³¿ù)",
        "payment_method": "Ã¼Å©Ä«µå Æ÷ÀÎÆ®",
        "apply_start": "2026-03-01",
        "apply_end": "2026-03-31",
        "apply_url": "https://example.com/test/002",
        "eligible_statuses": [
          "Ãë¾÷ÁØºñ"
        ],
        "income_condition": null
      },
      "match_status": "eligible",
      "interest_match": true,
      "checks": [
        {
          "item": "age",
          "result": "pass",
          "message": "³ªÀÌ Á¶°Ç ÃæÁ·"
        },
        {
          "item": "region",
          "result": "pass",
          "message": "Áö¿ª Á¶°Ç ÃæÁ·"
        },
        {
          "item": "status",
          "result": "pass",
          "message": "»óÅÂ Á¶°Ç ÃæÁ·"
        }
      ],
      "needs_check_reasons": []
    },
    {
      "policy": {
        "id": "test-001",
        "source": "test",
        "name": "[Å×½ºÆ®] Ã»³â ¿ù¼¼ Áö¿ø",
        "target": "¹«ÁÖÅÃ Ã»³â 1ÀÎ °¡±¸",
        "min_age": 19,
        "max_age": 34,
        "region": "Àü±¹",
        "category": "ÁÖ°Å",
        "benefit_amount": "¿ù 20¸¸¿ø",
        "payment_method": "Çö±İ",
        "apply_start": "2026-01-01",
        "apply_end": "2026-12-31",
        "apply_url": "https://example.com/test/001",
        "eligible_statuses": null,
        "income_condition": "ÁßÀ§¼Òµæ 150% ÀÌÇÏ (Å×½ºÆ® Á¶°Ç)"
      },
      "match_status": "needs_check",
      "interest_match": true,
      "checks": [
        {
          "item": "age",
          "result": "pass",
          "message": "³ªÀÌ Á¶°Ç ÃæÁ·"
        },
        {
          "item": "region",
          "result": "pass",
          "message": "Áö¿ª Á¶°Ç ÃæÁ·"
        },
        {
          "item": "status",
          "result": "pass",
          "message": "»óÅÂ Á¶°Ç ÃæÁ·"
        },
        {
          "item": "income",
          "result": "unknown",
          "message": "¼Òµæ¡¤Àç»ê Á¶°Ç È®ÀÎ ÇÊ¿ä: ÁßÀ§¼Òµæ 150% ÀÌÇÏ (Å×½ºÆ® Á¶°Ç)"
        }
      ],
      "needs_check_reasons": [
        "¼Òµæ¡¤Àç»ê Á¶°Ç È®ÀÎ ÇÊ¿ä: ÁßÀ§¼Òµæ 150% ÀÌÇÏ (Å×½ºÆ® Á¶°Ç)"
      ]
    }
  ],
  "notice": "ÃßÃµ °á°ú´Â Âü°í¿ëÀÌ¸ç, ÃÖÁ¾ ½ÅÃ» ÀÚ°İÀº ½ÅÃ» ¸µÅ©ÀÇ °ø°í¹®¿¡¼­ È®ÀÎÇØ¾ß ÇÕ´Ï´Ù."
}
```

## í•„ë“œ ì„¤ëª…
- `match_status`: `eligible`(í™•ì¸ ê°€ëŠ¥í•œ ì¡°ê±´ ëª¨ë‘ ì¶©ì¡±) / `needs_check`(ì¶”ê°€ í™•ì¸ í•„ìš”, ì‹ ì²­ ê°€ëŠ¥ í™•ì • ì•„ë‹˜)
- `needs_check_reasons`: ì¶”ê°€ í™•ì¸ ì‚¬ìœ . í™”ë©´ì— ê·¸ëŒ€ë¡œ ì•ˆë‚´ ë¬¸êµ¬ë¡œ ì“°ë©´ ë¨
- `interest_match`: ê´€ì‹¬ ë¶„ì•¼ ì¼ì¹˜ ì—¬ë¶€. ì •ë ¬ì€ ê´€ì‹¬ ì¼ì¹˜ â†’ eligible ìˆœ
- `policy.source`ê°€ `test`ë©´ í…ŒìŠ¤íŠ¸ ë°ì´í„° (ì‹¤ì œ ì •ì±… ì•„ë‹˜)
- ë‚˜ì´/ì§€ì—­/ìƒíƒœê°€ ë§ì§€ ì•ŠëŠ” ì •ì±…ì€ ê²°ê³¼ì—ì„œ ì œì™¸ë¨
- ì˜ëª»ëœ ê°’(ì—†ëŠ” status ë“±)ì€ 422

## ì§€ì›ê¸ˆ ê³„ì‚° (ì‘ë‹µì— ì¶”ê°€ë¨)
- ê° í•­ëª©ì˜ `benefit_calc`: ì •ì±…ë³„ ê¸ˆì•¡. `type`ì€ `monthly`(ë§¤ì›”) / `one_time`(1íšŒ), `counted_in`ì€ `confirmed` / `potential` / `none`(í•©ì‚° ì œì™¸), ì œì™¸Â·ì£¼ì˜ ì‚¬ìœ ëŠ” `note`
- ìµœìƒìœ„ `benefit_summary`: í•©ê³„. **ì›” ì§€ê¸‰(`monthly_sum`)ê³¼ 1íšŒ ì§€ê¸‰(`one_time_sum`)ì€ í•­ìƒ ë”°ë¡œ** í‘œì‹œí•  ê²ƒ
  - `confirmed`: ì‹ ì²­ ê°€ëŠ¥(eligible) ì •ì±…ë§Œ / `potential`: ì¶”ê°€ í™•ì¸ í•„ìš”(needs_check) í¬í•¨ ì˜ˆìƒì¹˜ (í™”ë©´ì—ì„œ "í™•ì •"ê³¼ "ì˜ˆìƒ"ì„ êµ¬ë¶„í•´ í‘œì‹œ)
  - `period_total`: ì „ì²´ ê¸°ê°„ ì´ì•¡. ê°œì›” ìˆ˜ë¥¼ ëª¨ë¥´ëŠ” ì›” ì§€ê¸‰ ì •ì±…ì´ ìˆìœ¼ë©´ `null` â†’ "ì‚°ì • ë¶ˆê°€"ë¡œ í‘œì‹œ
  - `conflicts`: ì¤‘ë³µ ìˆ˜í˜œ ë¶ˆê°€ ì •ì±… ë¬¶ìŒ (í•©ì‚° ì œì™¸, ì‚¬ìš©ìê°€ í•˜ë‚˜ë¥¼ ì„ íƒí•´ì•¼ í•¨)
  - `excluded`: ê¸ˆì•¡ ì •ë³´ê°€ ì—†ê±°ë‚˜ ì¤‘ë³µ ì¡°ê±´ì„ í™•ì¸í•  ìˆ˜ ì—†ì–´ í•©ì‚°í•˜ì§€ ì•Šì€ ì •ì±…ê³¼ ì‚¬ìœ 
  - `includes_maximum_amounts`: trueë©´ "ìµœëŒ€" ê¸ˆì•¡ì´ í¬í•¨ëœ í•©ê³„ â†’ "ìµœëŒ€ ì•½ OOì›"ìœ¼ë¡œ í‘œì‹œ

`benefit_calc` ì˜ˆì‹œ (ì²« ë²ˆì§¸ í•­ëª©)
```json
{
  "type": "monthly",
  "amount": 500000,
  "months": 6,
  "total_amount": 3000000,
  "is_maximum": false,
  "counted_in": "confirmed",
  "note": null
}
```

`benefit_summary` ì˜ˆì‹œ
```json
{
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
      "message": "ì„œë¡œ ì¤‘ë³µ ìˆ˜í˜œê°€ ë¶ˆê°€ëŠ¥í•œ ì •ì±…ì…ë‹ˆë‹¤. í•©ì‚°í•˜ì§€ ì•Šì•˜ìŠµë‹ˆë‹¤."
    }
  ],
  "excluded": [
    {
      "policy_id": "test-001",
      "reason": "í•¨ê»˜ ì¶”ì²œëœ ì •ì±…ê³¼ ì¤‘ë³µ ìˆ˜í˜œ ë¶ˆê°€ë¼ í•©ì‚°ì—ì„œ ì œì™¸ (í•˜ë‚˜ë¥¼ ì„ íƒí•´ì•¼ í•¨)"
    },
    {
      "policy_id": "test-008",
      "reason": "ì§€ì›ê¸ˆ ê¸ˆì•¡ ì •ë³´ê°€ ì—†ì–´ í•©ì‚°ì—ì„œ ì œì™¸"
    }
  ],
  "includes_maximum_amounts": true,
  "notice": "ê¸ˆì•¡ì€ ì •ì±… ë°ì´í„°ì— ìˆëŠ” ê°’ë§Œ í•©ì‚°í–ˆìœ¼ë©°, ì‹¤ì œ ìˆ˜ë ¹ì•¡ì€ ë‹¬ë¼ì§ˆ ìˆ˜ ìˆìŠµë‹ˆë‹¤."
}
```
