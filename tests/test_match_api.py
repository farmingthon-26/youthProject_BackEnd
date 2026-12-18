import pytest

from tests.conftest import ids


# ---------- 정상 ----------
def test_normal_response_shape(match):
    r = match()
    assert r.status_code == 200
    j = r.json()
    assert j["total"] == len(j["items"]) == 4
    assert set(ids(r)) == {"test-001", "test-002", "test-006", "test-008"}
    assert j["message"] is None
    for it in j["items"]:
        assert it["reason"] and it["reason_source"] == "template"
        assert it["match_status"] in ("eligible", "needs_check")
        assert {c["item"] for c in it["checks"]} >= {"age", "region", "status"}


def test_eligible_vs_needs_check(match):
    items = {i["policy"]["id"]: i for i in match().json()["items"]}
    assert items["test-001"]["match_status"] == "needs_check"  # 소득 조건
    assert any(c["item"] == "income" for c in items["test-001"]["checks"])
    assert items["test-002"]["match_status"] == "needs_check"  # 6/15 기준 마감(3/31)
    assert any(c["item"] == "period" for c in items["test-002"]["checks"])


def test_benefit_summary_conflict(match):
    s = match().json()["benefit_summary"]
    assert s["conflicts"] == [{"policy_ids": ["test-001", "test-008"], "message": s["conflicts"][0]["message"]}]
    assert {e["policy_id"] for e in s["excluded"]} == {"test-001", "test-008"}
    assert s["potential"]["policy_ids"] == ["test-002", "test-006"]
    assert s["potential"]["monthly_sum"] == 524000
    assert s["potential"]["period_total"] is None  # test-006 개월수 불명
    assert s["confirmed"]["policy_ids"] == []
    assert s["includes_maximum_amounts"] is True


# ---------- 나이 ----------
@pytest.mark.parametrize("age,present,absent", [
    (18, "test-002", "test-001"),   # 18세: 구직수당 O, 월세 X
    (19, "test-001", None),
    (34, "test-001", None),
    (35, "test-008", "test-001"),   # 35세: 월세/구직 종료, 전세이자(~39) 유지
    (40, None, "test-008"),
])
def test_age_changes_results(match, age, present, absent):
    r = match(age=age)
    assert r.status_code == 200
    if present:
        assert present in ids(r)
    if absent:
        assert absent not in ids(r)


def test_age_19_to_24_gets_culture_pass(match):
    assert "test-005" in ids(match(age=24)) and "test-005" not in ids(match(age=25))


@pytest.mark.parametrize("age", [-1, 101, 1000, "스물", 25.5, None, True])
def test_invalid_age_422(match, age):
    assert match(age=age).status_code == 422


@pytest.mark.parametrize("age", [0, 100])
def test_age_bounds_ok(match, age):
    assert match(age=age).status_code == 200


# ---------- 지역 ----------
def test_region_changes_results(match):
    seoul, busan, jeju = ids(match(region="서울")), ids(match(region="부산")), ids(match(region="제주"))
    assert "test-002" in seoul and "test-008" in seoul and "test-007" not in seoul
    assert "test-007" in busan and "test-002" not in busan
    assert set(jeju) == {"test-001", "test-006"}  # 전국만


def test_gyeonggi_startup(match):
    assert "test-003" in ids(match(region="경기", status="창업준비"))


@pytest.mark.parametrize("alias", ["서울특별시", " 서울 ", "Seoul", "서 울"])
def test_region_aliases(match, alias):
    assert ids(match(region=alias)) == ids(match(region="서울"))


@pytest.mark.parametrize("region", ["", "   ", "ㅁㄴㅇ", "Atlantis"])
def test_invalid_region_422(match, region):
    assert match(region=region).status_code == 422


# ---------- 현재 상태 ----------
def test_status_changes_results(match):
    assert "test-002" in ids(match(status="취업준비")) and "test-002" not in ids(match(status="재직"))
    assert "test-004" in ids(match(age=22, status="학생"))
    assert "test-004" not in ids(match(age=22, status="재직"))


# ---------- 관심 분야 ----------
def test_interest_sorting(match):
    items = match(interests=["주거"]).json()["items"]
    flags = [i["interest_match"] for i in items]
    assert flags == sorted(flags, reverse=True) and flags[0] is True
    assert {i["policy"]["category"] for i in items if i["interest_match"]} == {"주거"}


def test_interest_does_not_filter(match):
    assert set(ids(match(interests=["창업"]))) == set(ids(match()))


def test_no_interest_means_all_match(match):
    assert all(i["interest_match"] for i in match(interests=[]).json()["items"])


def test_invalid_interest_422(match):
    assert match(interests=["없는분야"]).status_code == 422
    assert match(interests=None).status_code == 422


def test_interests_omitted_ok(client):
    r = client.post("/api/match", json={"age": 25, "region": "서울", "status": "재직", "explain": False})
    assert r.status_code == 200


# ---------- 필수 정보 누락 ----------
@pytest.mark.parametrize("missing", ["age", "region", "status"])
def test_missing_required_422(client, missing):
    body = {"age": 25, "region": "서울", "status": "재직"}
    del body[missing]
    r = client.post("/api/match", json=body)
    assert r.status_code == 422 and missing in str(r.json()["detail"])


def test_empty_and_malformed_body_422(client):
    assert client.post("/api/match", json={}).status_code == 422
    assert client.post("/api/match").status_code == 422
    assert client.post("/api/match", content="{bad", headers={"content-type": "application/json"}).status_code == 422


def test_invalid_status_422(match):
    assert match(status="외계인").status_code == 422


# ---------- 추천 정책 없음 ----------
def test_no_recommendations(match):
    r = match(age=60, region="제주", status="기타")
    j = r.json()
    assert r.status_code == 200 and j["total"] == 0 and j["items"] == []
    assert j["message"]
    s = j["benefit_summary"]
    assert s["confirmed"]["monthly_sum"] == s["potential"]["monthly_sum"] == 0
    assert s["confirmed"]["period_total"] == 0 and s["conflicts"] == [] and s["excluded"] == []


def test_no_recommendations_does_not_call_ai(match, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", "k")  # httpx.post는 차단 상태 → 호출되면 실패
    j = match(age=60, region="제주", status="기타", explain=True).json()
    assert j["explain_status"] == "disabled"


# ---------- 신청 기간 ----------
def test_period_before_start_needs_check(match, monkeypatch):
    import datetime as dt
    class D(dt.date):
        @classmethod
        def today(cls): return cls(2026, 1, 1)
    monkeypatch.setattr("app.routers.match.date", D)
    it = [i for i in match(region="부산").json()["items"] if i["policy"]["id"] == "test-007"][0]
    assert any("신청 기간 전" in r for r in it["needs_check_reasons"])


def test_always_open_policy_no_period_check(match):
    it = [i for i in match().json()["items"] if i["policy"]["id"] == "test-006"][0]
    assert all(c["item"] != "period" for c in it["checks"])
