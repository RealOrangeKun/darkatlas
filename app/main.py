from fastapi import FastAPI, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi_health import health
from app.db import engine, Base, get_db
from app.redis_client import redis_client
from app.routes.auth import router as auth_router
from app.routes.assets import router as assets_router
from app.routes.relationships import router as relationships_router



app = FastAPI(
    title="DarkAtlas Asset Management API",
    description="Internship Acceptance Task API for Asset Management",
    version="1.0.0"
)

app.include_router(auth_router)
app.include_router(assets_router)
app.include_router(relationships_router)

def check_database(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"database": "healthy"}
    except Exception:
        return False

def check_redis():
    if not redis_client:
        return False
    try:
        redis_client.ping()
        return {"redis": "healthy"}
    except Exception:
        return False

app.add_api_route("/health", health([check_database, check_redis]), tags=["System"])

@app.get("/", tags=["System"])
def root():
    return {
        "message": "Welcome to the DarkAtlas Asset Management API.",
        "docs_url": "/docs"
    }
