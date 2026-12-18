def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_openapi_documents_all_endpoints(client):
    spec = client.get("/openapi.json").json()
    assert set(spec["paths"]) == {"/health", "/api/policies", "/api/policies/{policy_id}", "/api/match"}
    assert set(spec["components"]["schemas"]["MatchRequest"]["required"]) == {"age", "region", "status"}
    assert client.get("/docs").status_code == 200


def test_cors_allows_only_frontend_origin(client):
    ok = client.options("/api/match", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    bad = client.options("/api/match", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in bad.headers
