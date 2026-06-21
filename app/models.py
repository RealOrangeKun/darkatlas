import enum
import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID, ARRAY, JSONB
from sqlalchemy.orm import relationship
from app.db import Base

class AssetType(str, enum.Enum):
    DOMAIN = "domain"
    SUBDOMAIN = "subdomain"
    IP_ADDRESS = "ip_address"
    SERVICE = "service"
    CERTIFICATE = "certificate"
    TECHNOLOGY = "technology"

class AssetStatus(str, enum.Enum):
    ACTIVE = "active"
    STALE = "stale"
    ARCHIVED = "archived"

class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    client_id = Column(String, unique=True, nullable=False, index=True)
    client_secret = Column(String, nullable=False)
    role = Column(String, nullable=False, default="admin")

    assets = relationship("Asset", back_populates="tenant", cascade="all, delete-orphan")
    relationships = relationship("AssetRelationship", back_populates="tenant", cascade="all, delete-orphan")

class Asset(Base):
    __tablename__ = "assets"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    type = Column(String, nullable=False)
    value = Column(String, nullable=False, index=True)
    status = Column(String, nullable=False, default=AssetStatus.ACTIVE.value)
    first_seen = Column(DateTime, nullable=False, default=func.now())
    last_seen = Column(DateTime, nullable=False, default=func.now(), onupdate=func.now())
    source = Column(String, nullable=False)
    tags = Column(ARRAY(String), nullable=False, default=list)
    metadata_json = Column("metadata", JSONB, nullable=False, default=dict)

    tenant = relationship("Tenant", back_populates="assets")

    __table_args__ = (
        UniqueConstraint("tenant_id", "type", "value", name="uq_tenant_asset_type_value"),
    )

class AssetRelationship(Base):
    __tablename__ = "asset_relationships"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id = Column(UUID(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, index=True)
    target_id = Column(UUID(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, index=True)
    type = Column(String, nullable=False)

    tenant = relationship("Tenant", back_populates="relationships")
    source_asset = relationship("Asset", foreign_keys=[source_id])
    target_asset = relationship("Asset", foreign_keys=[target_id])

    __table_args__ = (
        UniqueConstraint("tenant_id", "source_id", "target_id", "type", name="uq_tenant_relationship"),
    )
