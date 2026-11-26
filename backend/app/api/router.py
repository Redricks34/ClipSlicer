from fastapi import APIRouter

from app.api.banners import router as banners_router
from app.api.clips import router as clips_router
from app.api.health import router as health_router
from app.api.projects import router as projects_router
from app.api.settings import router as settings_router
from app.api.social import router as social_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health_router)
api_router.include_router(banners_router)
api_router.include_router(projects_router)
api_router.include_router(clips_router)
api_router.include_router(social_router)
api_router.include_router(settings_router)
