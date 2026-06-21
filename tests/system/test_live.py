import requests
import uuid

LIVE_API_URL = "http://localhost:8000"

def test_live_health_check():
    response = requests.get(f"{LIVE_API_URL}/health")
    assert response.status_code == 200
    data = response.json()
    assert data["database"] == "healthy"
    assert data["redis"] == "healthy"

def test_live_tenant_and_assets_flow():
    unique_id = f"system_client_{uuid.uuid4().hex[:8]}"
    
    register_payload = {
        "name": "Live Test Tenant",
        "client_id": unique_id,
        "client_secret": "system_secret"
    }
    reg_response = requests.post(f"{LIVE_API_URL}/auth/register", json=register_payload)
    assert reg_response.status_code == 201
    
    token_payload = {
        "client_id": unique_id,
        "client_secret": "system_secret"
    }
    tok_response = requests.post(f"{LIVE_API_URL}/auth/token", json=token_payload)
    assert tok_response.status_code == 200
    token = tok_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    
    asset_payload = {
        "type": "domain",
        "value": f"live-sys-{uuid.uuid4().hex[:6]}.com",
        "source": "system_test",
        "tags": ["live"]
    }
    create_res = requests.post(f"{LIVE_API_URL}/assets/", json=asset_payload, headers=headers)
    assert create_res.status_code == 201
    created_id = create_res.json()["id"]
    
    list_res = requests.get(f"{LIVE_API_URL}/assets/", headers=headers)
    assert list_res.status_code == 200
    assets_list = list_res.json()
    assert len(assets_list) >= 1
    assert assets_list[0]["id"] == created_id
    
    requests.delete(f"{LIVE_API_URL}/assets/{created_id}", headers=headers)
