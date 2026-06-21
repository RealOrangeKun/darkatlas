from typing import List, Dict, Any, Optional
from uuid import UUID
import datetime
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.models import Tenant, Asset, AssetRelationship, AssetStatus
from app.schemas import TenantCreate, AssetCreate, AssetUpdate, RelationshipCreate, BulkAssetImport

def enrich_certificate_metadata(metadata: dict) -> dict:
    expires_str = metadata.get("expires")
    if not expires_str:
        return metadata
    try:
        expiry_date = datetime.datetime.strptime(expires_str, "%Y-%m-%d").date()
        today = datetime.date.today()
        if expiry_date < today:
            metadata["expired"] = True
            metadata["expiring_soon"] = False
        elif (expiry_date - today).days <= 30:
            metadata["expired"] = False
            metadata["expiring_soon"] = True
        else:
            metadata["expired"] = False
            metadata["expiring_soon"] = False
    except Exception:
        pass
    return metadata

def create_tenant(db: Session, tenant_in: TenantCreate) -> Tenant:
    db_tenant = Tenant(
        name=tenant_in.name,
        client_id=tenant_in.client_id,
        client_secret=tenant_in.client_secret,
        role=tenant_in.role
    )
    db.add(db_tenant)
    db.commit()
    db.refresh(db_tenant)
    return db_tenant

def get_tenant_by_client_id(db: Session, client_id: str) -> Optional[Tenant]:
    return db.query(Tenant).filter(Tenant.client_id == client_id).first()

def get_tenant_by_id(db: Session, tenant_id: UUID) -> Optional[Tenant]:
    return db.query(Tenant).filter(Tenant.id == tenant_id).first()

def get_asset_by_type_value(db: Session, tenant_id: UUID, asset_type: str, value: str) -> Optional[Asset]:
    return db.query(Asset).filter(
        Asset.tenant_id == tenant_id,
        Asset.type == asset_type,
        Asset.value == value
    ).first()

def create_asset(db: Session, tenant_id: UUID, asset_in: AssetCreate) -> Asset:
    existing_asset = get_asset_by_type_value(db, tenant_id, asset_in.type.value, asset_in.value)
    
    if existing_asset:
        existing_asset.last_seen = func.now()
        
        if existing_asset.status != AssetStatus.ACTIVE.value:
            existing_asset.status = AssetStatus.ACTIVE.value
            
        existing_tags = set(existing_asset.tags or [])
        new_tags = set(asset_in.tags or [])
        existing_asset.tags = list(existing_tags.union(new_tags))
        
        existing_meta = dict(existing_asset.metadata_json or {})
        new_meta = asset_in.metadata or {}
        if existing_asset.type == "certificate":
            new_meta = enrich_certificate_metadata(new_meta)
        existing_meta.update(new_meta)
        existing_asset.metadata_json = existing_meta
        
        db.commit()
        db.refresh(existing_asset)
        return existing_asset
    
    meta = asset_in.metadata or {}
    if asset_in.type.value == "certificate":
        meta = enrich_certificate_metadata(meta)

    db_asset = Asset(
        tenant_id=tenant_id,
        type=asset_in.type.value,
        value=asset_in.value,
        status=asset_in.status.value,
        first_seen=func.now(),
        last_seen=func.now(),
        source=asset_in.source,
        tags=asset_in.tags,
        metadata_json=meta
    )
    db.add(db_asset)
    db.commit()
    db.refresh(db_asset)
    return db_asset

def get_asset(db: Session, tenant_id: UUID, asset_id: UUID) -> Optional[Asset]:
    return db.query(Asset).filter(Asset.tenant_id == tenant_id, Asset.id == asset_id).first()

def get_assets(
    db: Session,
    tenant_id: UUID,
    asset_type: Optional[str] = None,
    status: Optional[str] = None,
    tag: Optional[str] = None,
    value_contains: Optional[str] = None,
    sort_by: str = "last_seen",
    sort_order: str = "desc",
    limit: int = 100,
    offset: int = 0
) -> List[Asset]:
    query = db.query(Asset).filter(Asset.tenant_id == tenant_id)
    
    if asset_type:
        query = query.filter(Asset.type == asset_type)
    if status:
        query = query.filter(Asset.status == status)
    if tag:
        query = query.filter(Asset.tags.any(tag))
    if value_contains:
        query = query.filter(Asset.value.ilike(f"%{value_contains}%"))
        
    sort_attr = getattr(Asset, sort_by, Asset.last_seen)
    if sort_order.lower() == "asc":
        query = query.order_by(sort_attr.asc())
    else:
        query = query.order_by(sort_attr.desc())
        
    return query.offset(offset).limit(limit).all()

def update_asset(db: Session, tenant_id: UUID, asset_id: UUID, asset_in: AssetUpdate) -> Optional[Asset]:
    db_asset = get_asset(db, tenant_id, asset_id)
    if not db_asset:
        return None
        
    update_data = asset_in.model_dump(exclude_unset=True)
    
    if "status" in update_data and update_data["status"]:
        db_asset.status = update_data["status"].value
    if "tags" in update_data and update_data["tags"] is not None:
        db_asset.tags = update_data["tags"]
    if "metadata" in update_data and update_data["metadata"] is not None:
        db_asset.metadata_json = update_data["metadata"]
        
    db_asset.last_seen = func.now()
    db.commit()
    db.refresh(db_asset)
    return db_asset

def delete_asset(db: Session, tenant_id: UUID, asset_id: UUID) -> bool:
    db_asset = get_asset(db, tenant_id, asset_id)
    if not db_asset:
        return False
    db.delete(db_asset)
    db.commit()
    return True

def create_relationship(db: Session, tenant_id: UUID, rel_in: RelationshipCreate) -> Optional[AssetRelationship]:
    source = get_asset(db, tenant_id, rel_in.source_id)
    target = get_asset(db, tenant_id, rel_in.target_id)
    if not source or not target:
        return None
        
    existing = db.query(AssetRelationship).filter(
        AssetRelationship.tenant_id == tenant_id,
        AssetRelationship.source_id == rel_in.source_id,
        AssetRelationship.target_id == rel_in.target_id,
        AssetRelationship.type == rel_in.type
    ).first()
    
    if existing:
        return existing
        
    db_rel = AssetRelationship(
        tenant_id=tenant_id,
        source_id=rel_in.source_id,
        target_id=rel_in.target_id,
        type=rel_in.type
    )
    db.add(db_rel)
    db.commit()
    db.refresh(db_rel)
    return db_rel

def get_relationships_for_asset(db: Session, tenant_id: UUID, asset_id: UUID) -> Dict[str, List[AssetRelationship]]:
    to_rels = db.query(AssetRelationship).filter(
        AssetRelationship.tenant_id == tenant_id,
        AssetRelationship.source_id == asset_id
    ).all()
    
    from_rels = db.query(AssetRelationship).filter(
        AssetRelationship.tenant_id == tenant_id,
        AssetRelationship.target_id == asset_id
    ).all()
    
    return {
        "relationships_to": to_rels,
        "relationships_from": from_rels
    }

def bulk_import_assets(db: Session, tenant_id: UUID, items: List[BulkAssetImport]) -> Dict[str, int]:
    existing_db_assets = db.query(Asset).filter(Asset.tenant_id == tenant_id).all()
    existing_map = {(a.type, a.value): a for a in existing_db_assets}
    temp_id_to_db_uuid: Dict[str, UUID] = {}
    assets_imported_count = 0
    relationships_created_count = 0
    
    for item in items:
        key = (item.type.value, item.value)
        
        if key in existing_map:
            db_asset = existing_map[key]
            db_asset.last_seen = func.now()
            if db_asset.status != AssetStatus.ACTIVE.value:
                db_asset.status = AssetStatus.ACTIVE.value
            
            db_asset.tags = list(set(db_asset.tags or []).union(set(item.tags or [])))
            meta = dict(db_asset.metadata_json or {})
            new_meta = item.metadata or {}
            if db_asset.type == "certificate":
                new_meta = enrich_certificate_metadata(new_meta)
            meta.update(new_meta)
            db_asset.metadata_json = meta
            assets_imported_count += 1
        else:
            meta = item.metadata or {}
            if item.type.value == "certificate":
                meta = enrich_certificate_metadata(meta)
            db_asset = Asset(
                tenant_id=tenant_id,
                type=item.type.value,
                value=item.value,
                status=item.status.value,
                first_seen=func.now(),
                last_seen=func.now(),
                source=item.source,
                tags=item.tags,
                metadata_json=meta
            )
            db.add(db_asset)
            db.flush()
            existing_map[key] = db_asset
            assets_imported_count += 1
            
        temp_id_to_db_uuid[item.id] = db_asset.id

    for item in items:
        source_uuid = temp_id_to_db_uuid.get(item.id)
        if not source_uuid:
            continue
            
        if item.parent:
            target_uuid = temp_id_to_db_uuid.get(item.parent)
            if target_uuid:
                exists = db.query(AssetRelationship).filter(
                    AssetRelationship.tenant_id == tenant_id,
                    AssetRelationship.source_id == source_uuid,
                    AssetRelationship.target_id == target_uuid,
                    AssetRelationship.type == "subdomain_of"
                ).first()
                if not exists:
                    db_rel = AssetRelationship(
                        tenant_id=tenant_id,
                        source_id=source_uuid,
                        target_id=target_uuid,
                        type="subdomain_of"
                    )
                    db.add(db_rel)
                    relationships_created_count += 1

        if item.covers:
            target_uuid = temp_id_to_db_uuid.get(item.covers)
            if target_uuid:
                exists = db.query(AssetRelationship).filter(
                    AssetRelationship.tenant_id == tenant_id,
                    AssetRelationship.source_id == source_uuid,
                    AssetRelationship.target_id == target_uuid,
                    AssetRelationship.type == "covers"
                ).first()
                if not exists:
                    db_rel = AssetRelationship(
                        tenant_id=tenant_id,
                        source_id=source_uuid,
                        target_id=target_uuid,
                        type="covers"
                    )
                    db.add(db_rel)
                    relationships_created_count += 1

    db.commit()
    return {
        "assets_imported": assets_imported_count,
        "relationships_created": relationships_created_count
    }

def get_all_assets_and_relationships(db: Session, tenant_id: UUID) -> Dict[str, Any]:
    assets = db.query(Asset).filter(Asset.tenant_id == tenant_id).all()
    relationships = db.query(AssetRelationship).filter(AssetRelationship.tenant_id == tenant_id).all()
    return {"assets": assets, "relationships": relationships}
