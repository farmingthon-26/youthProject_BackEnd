"""지역명 정규화. '서울특별시', ' 서울 ', 'Seoul' 등을 정책 데이터의 약칭('서울')으로 통일한다.

광주·전남 개편: '전남광주'(지역코드 12, 전남광주통합특별시)가 신설됐다. 기존 '광주'·'전남' 값과 정책 데이터는 그대로 유지하며,
개편 전후 지역 사이의 자격 판정은 scoring 쪽에서 '확인 필요'로 처리한다 (is_reorg_pair 참고).
"""

REGIONS = [
    "서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종",
    "경기", "강원", "충북", "충남", "전북", "전남", "전남광주", "경북", "경남", "제주",
]

# 개편으로 합쳐진 지역 → 그 지역을 구성하던 기존 지역
MERGED_REGIONS = {"전남광주": ("광주", "전남")}

# 지역코드 입력 호환 (프론트 지역코드 기준). 현재는 신설 지역만 등록한다.
REGION_CODES = {"12": "전남광주"}

_ALIASES = {
    "서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천",
    "광주광역시": "광주", "대전광역시": "대전", "울산광역시": "울산",
    "세종특별자치시": "세종", "세종시": "세종",
    "경기도": "경기", "강원도": "강원", "강원특별자치도": "강원",
    "충청북도": "충북", "충청남도": "충남", "전라북도": "전북", "전북특별자치도": "전북",
    "전라남도": "전남", "경상북도": "경북", "경상남도": "경남",
    "제주도": "제주", "제주특별자치도": "제주",
    "전남광주통합특별시": "전남광주", "전남광주특별시": "전남광주", "광주전남": "전남광주",
    "seoul": "서울", "busan": "부산", "daegu": "대구", "incheon": "인천", "gwangju": "광주",
    "daejeon": "대전", "ulsan": "울산", "sejong": "세종", "gyeonggi": "경기", "gangwon": "강원",
    "chungbuk": "충북", "chungnam": "충남", "jeonbuk": "전북", "jeonnam": "전남",
    "gyeongbuk": "경북", "gyeongnam": "경남", "jeju": "제주",
}


def normalize_region(value: str) -> str | None:
    """알려진 지역이면 약칭을, 아니면 None을 반환 ('전국'은 그대로 허용)."""
    v = "".join(value.split())
    if not v:
        return None
    if v == "전국" or v in REGIONS:
        return v
    return REGION_CODES.get(v) or _ALIASES.get(v) or _ALIASES.get(v.lower())


def is_reorg_pair(resident: str, policy_regions: list[str]) -> bool:
    """거주 지역과 정책 지역이 광주·전남 개편 전후 관계인지 (예: 광주 ↔ 전남광주, 전남 ↔ 전남광주)."""
    for merged, parts in MERGED_REGIONS.items():
        if resident == merged and any(r in parts for r in policy_regions):
            return True
        if any(r == merged for r in policy_regions) and resident in parts:
            return True
    return False
