from datetime import datetime
from typing import List, Dict, Any, Optional
from uuid import UUID
from pydantic import BaseModel, Field, ConfigDict, AliasChoices
from app.models import AssetType, AssetStatus

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenPayload(BaseModel):
    tenant_id: str
    exp: Optional[int] = None

class TenantCreate(BaseModel):
    name: str = Field(..., example="Buguard Sec")
    client_id: str = Field(..., example="buguard_client")
    client_secret: str = Field(..., example="super-secret-password")
    role: str = Field("admin", example="admin")

class TenantResponse(BaseModel):
    id: UUID
    name: str
    client_id: str
    role: str

    model_config = ConfigDict(from_attributes=True)

class AssetBase(BaseModel):
    type: AssetType
    value: str = Field(..., example="api.example.com")
    status: AssetStatus = AssetStatus.ACTIVE
    source: str = Field(..., example="scan")
    tags: List[str] = Field(default_factory=list, example=["prod", "web"])
    metadata: Dict[str, Any] = Field(default_factory=dict, example={"issuer": "Let's Encrypt"})

class AssetCreate(AssetBase):
    pass

class AssetUpdate(BaseModel):
    status: Optional[AssetStatus] = None
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None

class AssetResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    type: AssetType
    value: str
    status: AssetStatus
    first_seen: datetime
    last_seen: datetime
    source: str
    tags: List[str]
    metadata: Dict[str, Any] = Field(validation_alias=AliasChoices("metadata_json", "metadata"))

    model_config = ConfigDict(from_attributes=True)

class RelationshipCreate(BaseModel):
    source_id: UUID
    target_id: UUID
    type: str = Field(..., example="subdomain_of")

class RelationshipResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    source_id: UUID
    target_id: UUID
    type: str

    model_config = ConfigDict(from_attributes=True)

class AssetWithRelationshipsResponse(BaseModel):
    asset: AssetResponse
    relationships_to: List[RelationshipResponse]
    relationships_from: List[RelationshipResponse]

    model_config = ConfigDict(from_attributes=True)

class BulkAssetImport(BaseModel):
    id: str
    type: AssetType
    value: str
    status: AssetStatus = AssetStatus.ACTIVE
    source: str
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    parent: Optional[str] = None
    covers: Optional[str] = None

class BulkImportResponse(BaseModel):
    message: str
    assets_imported: int
    relationships_created: int
    errors: Optional[List[Dict[str, Any]]] = None
