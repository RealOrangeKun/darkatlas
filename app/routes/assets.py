from typing import List, Optional
from uuid import UUID
import json
from fastapi import APIRouter, Depends, HTTPException, status, Query, Response
from sqlalchemy.orm import Session
from app.db import get_db
from app.models import Tenant, AssetStatus, AssetType
from app.schemas import AssetCreate, AssetUpdate, AssetResponse, BulkAssetImport, BulkImportResponse
from app.auth import get_current_tenant, require_role
from app.redis_client import rate_limit, get_cached_response, set_cached_response, clear_tenant_cache
import app.crud as crud

router = APIRouter(prefix="/assets", tags=["Assets"])

@router.post("/", response_model=AssetResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit(30, 60))])
def create_asset(
    asset_in: AssetCreate,
    current_tenant: Tenant = Depends(require_role(["admin"])),
    db: Session = Depends(get_db)
):
    asset = crud.create_asset(db, tenant_id=current_tenant.id, asset_in=asset_in)
    clear_tenant_cache(current_tenant.id, "assets")
    return asset

@router.get("/", response_model=List[AssetResponse], dependencies=[Depends(rate_limit(100, 60))])
def list_assets(
    asset_type: Optional[AssetType] = Query(None),
    status: Optional[AssetStatus] = Query(None),
    tag: Optional[str] = Query(None),
    value_contains: Optional[str] = Query(None),
    sort_by: str = Query("last_seen", enum=["first_seen", "last_seen", "value", "type", "status"]),
    sort_order: str = Query("desc", enum=["asc", "desc"]),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    type_str = asset_type.value if asset_type else ""
    status_str = status.value if status else ""
    tag_str = tag or ""
    val_str = value_contains or ""
    
    query_key = f"list:{type_str}:{status_str}:{tag_str}:{val_str}:{sort_by}:{sort_order}:{limit}:{offset}"
    cached = get_cached_response(current_tenant.id, "assets", query_key)
    if cached:
        return Response(content=cached, media_type="application/json")
        
    db_assets = crud.get_assets(
        db,
        tenant_id=current_tenant.id,
        asset_type=asset_type.value if asset_type else None,
        status=status.value if status else None,
        tag=tag,
        value_contains=value_contains,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset
    )
    
    serialized = json.dumps([AssetResponse.model_validate(a).model_dump(mode="json") for a in db_assets])
    set_cached_response(current_tenant.id, "assets", query_key, serialized)
    return Response(content=serialized, media_type="application/json")

@router.get("/{asset_id}", response_model=AssetResponse, dependencies=[Depends(rate_limit(100, 60))])
def get_asset(
    asset_id: UUID,
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    query_key = f"get:{str(asset_id)}"
    cached = get_cached_response(current_tenant.id, "assets", query_key)
    if cached:
        return Response(content=cached, media_type="application/json")
        
    asset = crud.get_asset(db, tenant_id=current_tenant.id, asset_id=asset_id)
    if not asset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found or access denied"
        )
        
    serialized = AssetResponse.model_validate(asset).model_dump_json()
    set_cached_response(current_tenant.id, "assets", query_key, serialized)
    return Response(content=serialized, media_type="application/json")

@router.put("/{asset_id}", response_model=AssetResponse, dependencies=[Depends(rate_limit(30, 60))])
def update_asset(
    asset_id: UUID,
    asset_in: AssetUpdate,
    current_tenant: Tenant = Depends(require_role(["admin"])),
    db: Session = Depends(get_db)
):
    updated = crud.update_asset(db, tenant_id=current_tenant.id, asset_id=asset_id, asset_in=asset_in)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found or access denied"
        )
    clear_tenant_cache(current_tenant.id, "assets")
    return updated

@router.post("/{asset_id}/stale", response_model=AssetResponse, dependencies=[Depends(rate_limit(30, 60))])
def mark_asset_stale(
    asset_id: UUID,
    current_tenant: Tenant = Depends(require_role(["admin"])),
    db: Session = Depends(get_db)
):
    asset_update = AssetUpdate(status=AssetStatus.STALE)
    updated = crud.update_asset(db, tenant_id=current_tenant.id, asset_id=asset_id, asset_in=asset_update)
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found or access denied"
        )
    clear_tenant_cache(current_tenant.id, "assets")
    return updated

@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(rate_limit(30, 60))])
def delete_asset(
    asset_id: UUID,
    current_tenant: Tenant = Depends(require_role(["admin"])),
    db: Session = Depends(get_db)
):
    deleted = crud.delete_asset(db, tenant_id=current_tenant.id, asset_id=asset_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found or access denied"
        )
    clear_tenant_cache(current_tenant.id, "assets")
    return

@router.post("/import", response_model=BulkImportResponse, dependencies=[Depends(rate_limit(10, 60))])
def bulk_import(
    import_items: List[dict],
    current_tenant: Tenant = Depends(require_role(["admin"])),
    db: Session = Depends(get_db)
):
    if not import_items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty import list"
        )
        
    valid_items = []
    errors = []
    
    for idx, raw_item in enumerate(import_items):
        try:
            valid_item = BulkAssetImport.model_validate(raw_item)
            valid_items.append(valid_item)
        except Exception as e:
            errors.append({
                "index": idx,
                "error": str(e),
                "item_value": raw_item.get("value") if isinstance(raw_item, dict) else "malformed"
            })
            
    if not valid_items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="All items in the batch are malformed"
        )
        
    try:
        results = crud.bulk_import_assets(db, tenant_id=current_tenant.id, items=valid_items)
        clear_tenant_cache(current_tenant.id, "assets")
        return {
            "message": "Bulk import completed successfully.",
            "assets_imported": results["assets_imported"],
            "relationships_created": results["relationships_created"],
            "errors": errors if errors else None
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process bulk import: {str(e)}"
        )
