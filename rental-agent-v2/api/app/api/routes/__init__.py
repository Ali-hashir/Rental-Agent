"""API routes package."""

from fastapi import APIRouter

from .health import router as health_router
from .properties import router as properties_router
from .bookings import router as bookings_router
from .voice import router as voice_router
from .chat import router as chat_router
from .admin import router as admin_router

router = APIRouter()

router.include_router(health_router, tags=["health"])
router.include_router(properties_router, prefix="/properties", tags=["properties"])
router.include_router(bookings_router, prefix="/bookings", tags=["bookings"])
router.include_router(voice_router, prefix="/voice", tags=["voice"])
router.include_router(chat_router, prefix="/chat", tags=["chat"])
router.include_router(admin_router, prefix="/admin", tags=["admin"])
