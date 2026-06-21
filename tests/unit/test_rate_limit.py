import pytest
import time
from app.redis_client import check_memory_rate_limit, memory_store

def test_memory_rate_limiter_limit_exceeded():
    key = "test_tenant_key"
    limit = 3
    window = 10
    
    memory_store.clear()
    
    assert check_memory_rate_limit(key, limit, window) is True
    assert check_memory_rate_limit(key, limit, window) is True
    assert check_memory_rate_limit(key, limit, window) is True
    assert check_memory_rate_limit(key, limit, window) is False

def test_memory_rate_limiter_window_expiry():
    key = "test_tenant_expiry_key"
    limit = 2
    window = 1
    
    memory_store.clear()
    
    assert check_memory_rate_limit(key, limit, window) is True
    assert check_memory_rate_limit(key, limit, window) is True
    assert check_memory_rate_limit(key, limit, window) is False
    
    time.sleep(1.1)
    
    assert check_memory_rate_limit(key, limit, window) is True
