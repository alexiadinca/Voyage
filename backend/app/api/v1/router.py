from fastapi import APIRouter

from app.api.v1 import auth

api_router = APIRouter()
api_router.include_router(auth.router)


@api_router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Liveness check used by the frontend and deployment platform."""
    return {"status": "ok"}
