"""광주·전남 개편(전남광주, 지역코드 12): 지역명·코드 정규화와 개편 전후 지역 판별."""
import pytest

from app.regions import REGIONS, is_reorg_pair, normalize_region


@pytest.mark.parametrize("value,expected", [
    ("전남광주", "전남광주"), ("전남광주통합특별시", "전남광주"), ("광주전남", "전남광주"), ("12", "전남광주"),
    ("광주", "광주"), ("전남", "전남"), ("전라남도", "전남"), ("광주광역시", "광주"), ("전국", "전국"),
    ("Atlantis", None), ("13", None), ("", None),
])
def test_normalize_merged_region_and_code(value, expected):
    assert normalize_region(value) == expected


def test_legacy_regions_kept_in_list():
    assert {"광주", "전남", "전남광주"} <= set(REGIONS)


@pytest.mark.parametrize("resident,policies,expected", [
    ("전남광주", ["광주"], True), ("전남광주", ["전남"], True), ("광주", ["전남광주"], True), ("전남", ["전남광주"], True),
    ("전남광주", ["전남광주"], False), ("광주", ["광주"], False), ("광주", ["전남"], False),
    ("서울", ["전남광주"], False), ("전남광주", ["서울", "광주"], True), ("광주", ["서울", "전남광주"], True),
])
def test_is_reorg_pair(resident, policies, expected):
    assert is_reorg_pair(resident, policies) is expected
