"""Health check endpoints."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok", "service": "rental-agent-v2"}


@router.get("/")
async def root():
    """Root API endpoint."""
    return {
        "service": "Rental Agent V2 API",
        "version": "0.1.0",
        "status": "running",
    }
