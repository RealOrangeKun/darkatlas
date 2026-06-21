def get_auth_headers(client):
    tenant_payload = {
        "name": "Integration Org",
        "client_id": "integration_client",
        "client_secret": "integration_secret"
    }
    client.post("/auth/register", json=tenant_payload)
    
    token_response = client.post("/auth/token", json={
        "client_id": "integration_client",
        "client_secret": "integration_secret"
    })
    token = token_response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

def test_tenant_registration_and_token(client):
    tenant_payload = {
        "name": "Integration Org 2",
        "client_id": "integration_client_2",
        "client_secret": "secret"
    }
    response = client.post("/auth/register", json=tenant_payload)
    assert response.status_code == 201
    
    token_response = client.post("/auth/token", json={
        "client_id": "integration_client_2",
        "client_secret": "secret"
    })
    assert token_response.status_code == 200
    assert "access_token" in token_response.json()


def test_asset_lifecycle_and_deduplication(client):
    headers = get_auth_headers(client)

    asset_payload = {
        "type": "subdomain",
        "value": "dev.example.com",
        "status": "active",
        "source": "scan",
        "tags": ["testing"],
        "metadata": {"env": "dev"}
    }
    r1 = client.post("/assets/", json=asset_payload, headers=headers)
    assert r1.status_code == 201
    asset_id = r1.json()["id"]

    r_stale = client.post(f"/assets/{asset_id}/stale", headers=headers)
    assert r_stale.status_code == 200
    assert r_stale.json()["status"] == "stale"

    dup_payload = {
        "type": "subdomain",
        "value": "dev.example.com",
        "status": "active",
        "source": "manual",
        "tags": ["dev", "testing"],
        "metadata": {"env": "dev", "ip": "10.0.0.1"}
    }
    r2 = client.post("/assets/", json=dup_payload, headers=headers)
    assert r2.status_code == 201
    
    updated = r2.json()
    assert updated["id"] == asset_id
    assert updated["status"] == "active"
    assert set(updated["tags"]) == {"dev", "testing"}
    assert updated["metadata"] == {"env": "dev", "ip": "10.0.0.1"}


def test_asset_relationships_query(client):
    headers = get_auth_headers(client)

    domain = client.post("/assets/", json={"type": "domain", "value": "domain.com", "source": "manual"}, headers=headers).json()
    subdomain = client.post("/assets/", json={"type": "subdomain", "value": "sub.domain.com", "source": "manual"}, headers=headers).json()

    rel_response = client.post("/relationships", json={
        "source_id": subdomain["id"],
        "target_id": domain["id"],
        "type": "subdomain_of"
    }, headers=headers)
    assert rel_response.status_code == 201

    graph = client.get(f"/assets/{subdomain['id']}/relationships", headers=headers).json()
    assert graph["asset"]["id"] == subdomain["id"]
    assert len(graph["relationships_to"]) == 1
    assert graph["relationships_to"][0]["target_id"] == domain["id"]

def test_partial_bulk_import_graceful_failure(client):
    headers = get_auth_headers(client)

    bulk_payload = [
        {
            "id": "b1",
            "type": "domain",
            "value": "valid.com",
            "source": "import"
        },
        {
            "id": "b2",
            "type": "invalid_type_here",
            "value": "invalid.com",
            "source": "import"
        }
    ]
    response = client.post("/assets/import", json=bulk_payload, headers=headers)
    assert response.status_code == 200
    res_data = response.json()
    
    assert res_data["assets_imported"] == 1
    assert len(res_data["errors"]) == 1
    assert res_data["errors"][0]["index"] == 1
    assert "validation" in res_data["errors"][0]["error"].lower()

def test_certificate_expiry_lifecycle(client):
    headers = get_auth_headers(client)
    
    cert_expired = {
        "type": "certificate",
        "value": "CN=expired.com",
        "source": "manual",
        "metadata": {
            "expires": "2020-01-01"
        }
    }
    r1 = client.post("/assets/", json=cert_expired, headers=headers).json()
    assert r1["metadata"]["expired"] is True
    assert r1["metadata"]["expiring_soon"] is False
    
    import datetime
    soon_date = (datetime.date.today() + datetime.timedelta(days=5)).strftime("%Y-%m-%d")
    
    cert_soon = {
        "type": "certificate",
        "value": "CN=soon.com",
        "source": "manual",
        "metadata": {
            "expires": soon_date
        }
    }
    r2 = client.post("/assets/", json=cert_soon, headers=headers).json()
    assert r2["metadata"]["expired"] is False
    assert r2["metadata"]["expiring_soon"] is True

def test_rate_limiting(client):
    from app.redis_client import redis_client
    headers = get_auth_headers(client)
    
    if redis_client:
        redis_client.flushdb()
        
    for _ in range(100):
        res = client.get("/assets/", headers=headers)
        assert res.status_code == 200
        
    blocked_res = client.get("/assets/", headers=headers)
    assert blocked_res.status_code == 429
    
    if redis_client:
        redis_client.flushdb()

def test_cache_and_invalidation(client):
    from app.redis_client import redis_client
    headers = get_auth_headers(client)
    
    if redis_client:
        redis_client.flushdb()
        
    client.post("/assets/", json={"type": "domain", "value": "cached.com", "source": "manual"}, headers=headers)
    
    r1 = client.get("/assets/", headers=headers)
    assert r1.status_code == 200
    
    client.post("/assets/", json={"type": "domain", "value": "new.com", "source": "manual"}, headers=headers)
    
    r2 = client.get("/assets/", headers=headers)
    assert r2.status_code == 200
    assert len(r2.json()) == 2
    
    if redis_client:
        redis_client.flushdb()

def test_visualization_endpoints(client):
    headers = get_auth_headers(client)
    
    a1 = client.post("/assets/", json={"type": "domain", "value": "parent.com", "source": "manual"}, headers=headers).json()
    a2 = client.post("/assets/", json={"type": "subdomain", "value": "child.parent.com", "source": "manual"}, headers=headers).json()
    
    rel_payload = {
        "source_id": a2["id"],
        "target_id": a1["id"],
        "type": "subdomain_of"
    }
    client.post("/relationships", json=rel_payload, headers=headers)
    
    graph_res = client.get("/graph", headers=headers)
    assert graph_res.status_code == 200
    graph_data = graph_res.json()
    assert "nodes" in graph_data
    assert "edges" in graph_data
    assert len(graph_data["nodes"]) >= 2
    assert len(graph_data["edges"]) >= 1
    
    viz_res = client.get("/viz")
    assert viz_res.status_code == 200
    assert "text/html" in viz_res.headers["content-type"]
    assert "DarkAtlas Asset Visualization Hub" in viz_res.text

def test_rbac(client):
    viewer_payload = {
        "name": "Viewer Org",
        "client_id": "viewer_client",
        "client_secret": "viewer_secret",
        "role": "viewer"
    }
    client.post("/auth/register", json=viewer_payload)
    
    token_response = client.post("/auth/token", json={
        "client_id": "viewer_client",
        "client_secret": "viewer_secret"
    })
    token = token_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    
    get_res = client.get("/assets/", headers=headers)
    assert get_res.status_code == 200
    
    post_res = client.post("/assets/", json={"type": "domain", "value": "read-only.com", "source": "manual"}, headers=headers)
    assert post_res.status_code == 403
    assert "Insufficient permissions" in post_res.json()["detail"]
    
    import_res = client.post("/assets/import", json=[{"id": "d1", "type": "domain", "value": "test.com", "source": "scan"}], headers=headers)
    assert import_res.status_code == 403


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["database"] == "healthy"
    assert data["redis"] == "healthy"



