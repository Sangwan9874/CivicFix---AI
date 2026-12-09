
from contextlib import asynccontextmanager


from fastapi import FastAPI

from fastapi.middleware.cors import CORSMiddleware

from app.config import cors_origin_regex, cors_origins, vision_preload_model
from app.database import SessionLocal
from app.errors import register_error_handlers
from app.services.admin_seed import ensure_initial_admin
from app.services.india_seed import ensure_india_reference_data
from app.vision.authenticity.ai_classifier import get_classifier
from app.routers import (
    admin,
    analysis,
    auth,
    authenticity,
    authorities,
    drafts,
    events,
    evidence,
    human_review,
    institutions,
    jurisdictions,
    location,
    nearby,
    reports,
    submission,
    verifications,
    vision,
)

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Optionally preload the DDA authenticity model and seed initial admin at startup."""
    try:
        with SessionLocal() as db:
            ensure_initial_admin(db)
            ensure_india_reference_data(db)
    except Exception:  # noqa: BLE001
        pass
    if vision_preload_model():
        get_classifier().load()
    yield


API_PREFIX = "/api/v1"

app = FastAPI(
    title="CivicFix AI API",
    description="API for reporting and tracking civic issues.",
    version="0.1.0",
    lifespan=lifespan,
)

register_error_handlers(app)
# Let the frontend, served from another address or physical mobile device, call the API from a browser.
# Login uses a Bearer token header, not cookies, so credentials stay off.
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_origin_regex=cors_origin_regex(),
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(admin.router, prefix=API_PREFIX)
app.include_router(authorities.router, prefix=API_PREFIX)
app.include_router(reports.router, prefix=API_PREFIX)
app.include_router(drafts.router, prefix=API_PREFIX)
app.include_router(events.router, prefix=API_PREFIX)
app.include_router(evidence.router, prefix=API_PREFIX)
app.include_router(analysis.router, prefix=API_PREFIX)
app.include_router(submission.router, prefix=API_PREFIX)
app.include_router(verifications.router, prefix=API_PREFIX)
app.include_router(nearby.router, prefix=API_PREFIX)
app.include_router(vision.router, prefix=API_PREFIX)
app.include_router(authenticity.router, prefix=API_PREFIX)
app.include_router(human_review.router, prefix=API_PREFIX)
app.include_router(jurisdictions.router, prefix=API_PREFIX)
app.include_router(institutions.router, prefix=API_PREFIX)
app.include_router(location.router, prefix=API_PREFIX)
app.include_router(location.locations_router, prefix=API_PREFIX)


@app.get("/")
def home():
    return {"message": "Welcome to CivicFix AI API"}


@app.get("/health")
def health_check():
    return {"status": "ok"}
