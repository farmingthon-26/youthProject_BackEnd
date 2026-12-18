def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_openapi_documents_all_endpoints(client):
    spec = client.get("/openapi.json").json()
    assert set(spec["paths"]) == {
        "/health", "/api/policies", "/api/policies/{policy_id}", "/api/match", "/api/form-options", "/api/recommend",
        "/api/preview", "/api/simulate/housing", "/api/policies/{policy_id}/faq", "/api/policies/{policy_id}/evaluate",
        "/api/policies/{policy_id}/easy-explanation", "/api/policies/{policy_id}/ask",
    }
    assert set(spec["components"]["schemas"]["MatchRequest"]["required"]) == {"age", "region", "status"}  # 기존 API는 그대로
    assert set(spec["components"]["schemas"]["RecommendRequest"]["required"]) == {"age", "region"}  # status는 선택
    assert client.get("/docs").status_code == 200


def test_cors_allows_only_frontend_origin(client):
    ok = client.options("/api/match", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    bad = client.options("/api/match", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in bad.headers
