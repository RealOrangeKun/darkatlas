from fastapi import APIRouter, Depends, HTTPException, status, Response
from fastapi.responses import HTMLResponse
from typing import Any, Dict
from sqlalchemy.orm import Session
from uuid import UUID
import json
import os
from app.db import get_db
from app.models import Tenant
from app.schemas import RelationshipCreate, RelationshipResponse, AssetWithRelationshipsResponse
from app.auth import get_current_tenant, require_role
from app.redis_client import rate_limit, get_cached_response, set_cached_response, clear_tenant_cache
import app.crud as crud

router = APIRouter(tags=["Relationships"])

@router.post("/relationships", response_model=RelationshipResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit(30, 60))])
def create_relationship(
    rel_in: RelationshipCreate,
    current_tenant: Tenant = Depends(require_role(["admin"])),
    db: Session = Depends(get_db)
):
    db_rel = crud.create_relationship(db, tenant_id=current_tenant.id, rel_in=rel_in)
    if not db_rel:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both assets not found, or access denied."
        )
    clear_tenant_cache(current_tenant.id, "assets")
    return db_rel

@router.get("/assets/{asset_id}/relationships", response_model=AssetWithRelationshipsResponse, dependencies=[Depends(rate_limit(100, 60))])
def get_asset_relationships(
    asset_id: UUID,
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    query_key = f"graph:{str(asset_id)}"
    cached = get_cached_response(current_tenant.id, "assets", query_key)
    if cached:
        return Response(content=cached, media_type="application/json")

    asset = crud.get_asset(db, tenant_id=current_tenant.id, asset_id=asset_id)
    if not asset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found or access denied."
        )
        
    rels = crud.get_relationships_for_asset(db, tenant_id=current_tenant.id, asset_id=asset_id)
    
    response_data = {
        "asset": asset,
        "relationships_to": rels["relationships_to"],
        "relationships_from": rels["relationships_from"]
    }
    
    serialized = AssetWithRelationshipsResponse.model_validate(response_data).model_dump_json()
    set_cached_response(current_tenant.id, "assets", query_key, serialized)
    
    return Response(content=serialized, media_type="application/json")

@router.get("/graph", dependencies=[Depends(rate_limit(100, 60))])
def get_graph(
    current_tenant: Tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    data = crud.get_all_assets_and_relationships(db, tenant_id=current_tenant.id)
    return {
        "nodes": [
            {
                "id": str(asset.id),
                "label": asset.value,
                "type": asset.type,
                "status": asset.status,
                "first_seen": asset.first_seen.isoformat() if asset.first_seen else None,
                "last_seen": asset.last_seen.isoformat() if asset.last_seen else None,
                "tags": asset.tags,
                "metadata": asset.metadata_json
            }
            for asset in data["assets"]
        ],
        "edges": [
            {
                "id": str(rel.id),
                "source": str(rel.source_id),
                "target": str(rel.target_id),
                "type": rel.type
            }
            for rel in data["relationships"]
        ]
    }

@router.get("/viz", response_class=HTMLResponse)
def get_visualization():
    templates_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates")
    with open(os.path.join(templates_dir, "viz.html"), "r", encoding="utf-8") as f:
        html_content = f.read()
    return HTMLResponse(content=html_content)


