from typing import Optional
from uuid import UUID
import jwt
from collections import defaultdict
import time
import redis
from fastapi import Request, HTTPException, status
from app.config import settings

redis_client: Optional[redis.Redis] = None
memory_store = defaultdict(list)

try:
    redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
    redis_client.ping()
except Exception:
    redis_client = None

def check_memory_rate_limit(key: str, limit: int, window_seconds: int) -> bool:
    now = time.time()
    cutoff = now - window_seconds
    timestamps = memory_store[key]
    
    timestamps = [ts for ts in timestamps if ts > cutoff]
    memory_store[key] = timestamps
    
    if len(timestamps) >= limit:
        return False
        
    timestamps.append(now)
    return True

def rate_limit(limit: int = 60, window_seconds: int = 60):
    def dependency(request: Request):
        identifier = None
        auth_header = request.headers.get("authorization")
        
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
            try:
                payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
                tenant_id = payload.get("tenant_id")
                if tenant_id:
                    identifier = f"tenant:{tenant_id}"
            except Exception:
                pass
                
        if not identifier:
            client_ip = request.client.host if request.client else "unknown_ip"
            identifier = f"ip:{client_ip}"
            
        endpoint = request.url.path
        key = f"rate_limit:{identifier}:{endpoint}"
        
        if not redis_client:
            if not check_memory_rate_limit(key, limit, window_seconds):
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded (local limit). Please try again later."
                )
            return
            
        try:
            current = redis_client.get(key)
            if current is not None and int(current) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please try again later."
                )
                
            pipe = redis_client.pipeline()
            pipe.incr(key)
            pipe.expire(key, window_seconds, nx=True)
            pipe.execute()
        except redis.RedisError:
            if not check_memory_rate_limit(key, limit, window_seconds):
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded (local limit backup). Please try again later."
                )
            
    return dependency

def get_cached_response(tenant_id: UUID, key_prefix: str, unique_key: str) -> Optional[str]:
    if not redis_client:
        return None
    key = f"cache:{str(tenant_id)}:{key_prefix}:{unique_key}"
    try:
        return redis_client.get(key)
    except redis.RedisError:
        return None

def set_cached_response(tenant_id: UUID, key_prefix: str, unique_key: str, data_str: str, expire: int = 300):
    if not redis_client:
        return
    key = f"cache:{str(tenant_id)}:{key_prefix}:{unique_key}"
    try:
        redis_client.set(key, data_str, ex=expire)
    except redis.RedisError:
        pass

def clear_tenant_cache(tenant_id: UUID, key_prefix: str):
    if not redis_client:
        return
    pattern = f"cache:{str(tenant_id)}:{key_prefix}:*"
    try:
        keys = list(redis_client.scan_iter(pattern))
        if keys:
            redis_client.delete(*keys)
    except redis.RedisError:
        pass
