import pytest
import jwt
from uuid import uuid4
from datetime import timedelta
from app.auth import create_access_token
from app.config import settings

def test_create_access_token_payload():
    tenant_id = uuid4()
    token = create_access_token(tenant_id=tenant_id, expires_delta=timedelta(minutes=15))
    payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    assert payload["tenant_id"] == str(tenant_id)
    assert "exp" in payload

def test_invalid_token_decoding():
    tenant_id = uuid4()
    bad_token = jwt.encode({"tenant_id": str(tenant_id)}, "wrong-secret-key", algorithm="HS256")
    with pytest.raises(jwt.InvalidTokenError):
        jwt.decode(bad_token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
