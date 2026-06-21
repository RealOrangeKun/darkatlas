from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.db import get_db
from app.schemas import TenantCreate, TenantResponse, Token
from app.crud import create_tenant, get_tenant_by_client_id
from app.auth import create_access_token
from pydantic import BaseModel

router = APIRouter(prefix="/auth", tags=["Authentication"])

class TokenRequest(BaseModel):
    client_id: str
    client_secret: str

@router.post("/register", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
def register_tenant(tenant_in: TenantCreate, db: Session = Depends(get_db)):
    existing = get_tenant_by_client_id(db, tenant_in.client_id)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Client ID already registered"
        )
    return create_tenant(db, tenant_in)

@router.post("/token", response_model=Token)
def get_token(req: TokenRequest, db: Session = Depends(get_db)):
    tenant = get_tenant_by_client_id(db, req.client_id)
    if not tenant or tenant.client_secret != req.client_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid client ID or client secret"
        )
    
    access_token = create_access_token(tenant_id=tenant.id)
    
    return {
        "access_token": access_token,
        "token_type": "bearer"
    }
