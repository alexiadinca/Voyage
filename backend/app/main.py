from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.rate_limit import limiter
from app.schemas.common import ErrorResponse
from app.services.place_tags import load_place_tags

OPENAPI_TAGS = [
    {
        "name": "system",
        "description": "Service liveness and database readiness endpoints.",
    },
    {
        "name": "auth",
        "description": "Authenticated user context and session verification.",
    },
    {
        "name": "profiles",
        "description": "Traveler questionnaire preferences and profile settings.",
    },
    {
        "name": "destinations",
        "description": "Destination catalog, ML recommendations, and points of interest.",
    },
    {
        "name": "trips",
        "description": "Trip setup, itineraries, budgets, and saved trip history.",
    },
    {
        "name": "weather",
        "description": "Weather forecasts and indoor alternative suggestions.",
    },
    {
        "name": "assistant",
        "description": "Conversational travel planning assistant.",
    },
    {
        "name": "admin",
        "description": "Internal review and catalog moderation endpoints.",
    },
]

# Refuse to start with a broken tag file.
load_place_tags()

app = FastAPI(
    title="Voyage API",
    version="0.1.0",
    description="Backend API for Voyage – AI Travel Planner.",
    openapi_url="/api/v1/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_tags=OPENAPI_TAGS,
    responses={
        422: {"model": ErrorResponse, "description": "Request validation error."},
        500: {"model": ErrorResponse, "description": "Unexpected server error."},
    },
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)
app.state.limiter = limiter
app.include_router(api_router, prefix="/api/v1")
