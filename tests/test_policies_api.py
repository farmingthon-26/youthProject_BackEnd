import pytest


def test_list_all(client):
    j = client.get("/api/policies").json()
    assert j["total"] == 8 and j["page"] == 1 and len(j["items"]) == 8


def test_detail_and_404(client):
    assert client.get("/api/policies/test-001").json()["id"] == "test-001"
    assert client.get("/api/policies/nope").status_code == 404


@pytest.mark.parametrize("cat,n", [("주거", 2), ("창업", 1), ("교육", 1)])
def test_category_filter(client, cat, n):
    assert client.get("/api/policies", params={"category": cat}).json()["total"] == n


def test_category_invalid_422(client):
    assert client.get("/api/policies", params={"category": "없음"}).status_code == 422


def test_region_filter_includes_nationwide(client):
    items = client.get("/api/policies", params={"region": "제주"}).json()["items"]
    assert items and all(p["region"] == "전국" for p in items)
    seoul = {p["region"] for p in client.get("/api/policies", params={"region": "서울"}).json()["items"]}
    assert seoul == {"서울", "전국"}


def test_region_filter_normalized(client):
    a = client.get("/api/policies", params={"region": "서울특별시"}).json()["total"]
    b = client.get("/api/policies", params={"region": "서울"}).json()["total"]
    assert a == b


def test_age_filter_boundaries(client):
    def has(age, pid):
        return pid in [p["id"] for p in client.get("/api/policies", params={"age": age}).json()["items"]]
    assert has(19, "test-001") and has(34, "test-001") and not has(35, "test-001") and not has(18, "test-001")


def test_search(client):
    assert client.get("/api/policies", params={"q": "월세"}).json()["total"] == 1
    assert client.get("/api/policies", params={"q": "zzzz"}).json()["total"] == 0


def test_source_filter(client):
    assert client.get("/api/policies", params={"source": "test"}).json()["total"] == 8
    assert client.get("/api/policies", params={"source": "public_api"}).json()["total"] == 0
    assert client.get("/api/policies", params={"source": "x"}).status_code == 422


def test_pagination(client):
    j = client.get("/api/policies", params={"page": 2, "size": 3}).json()
    assert j["total"] == 8 and len(j["items"]) == 3
    assert client.get("/api/policies", params={"page": 99}).json()["items"] == []


@pytest.mark.parametrize("params", [{"age": -1}, {"age": 101}, {"age": "abc"}, {"page": 0}, {"size": 0}, {"size": 101}])
def test_invalid_query_422(client, params):
    assert client.get("/api/policies", params=params).status_code == 422
