"""Weather preview endpoints for the Voyage trip planner."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.repositories.weather_repository import SQLAlchemyWeatherRepository, WeatherRepository
from app.schemas.common import ErrorResponse
from app.schemas.weather import WeatherTripPreviewRequest, WeatherTripPreviewResponse
from app.services.weather.service import WeatherService, get_weather_service

router = APIRouter(prefix="/weather", tags=["weather"])


def get_weather_repository(
    db: Annotated[Session, Depends(get_db)],
) -> WeatherRepository:
    """Provide the weather repository implementation for request handlers."""
    return SQLAlchemyWeatherRepository(db)


WeatherRepo = Annotated[WeatherRepository, Depends(get_weather_repository)]
WeatherSvc = Annotated[WeatherService, Depends(get_weather_service)]


@router.post(
    "/trip-preview",
    response_model=WeatherTripPreviewResponse,
    responses={
        status.HTTP_401_UNAUTHORIZED: {"model": ErrorResponse},
        status.HTTP_422_UNPROCESSABLE_CONTENT: {"model": ErrorResponse},
        status.HTTP_429_TOO_MANY_REQUESTS: {"model": ErrorResponse},
        status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
    summary="Get batched weather previews and trip-aware scores for destinations",
)
@limiter.limit("60/minute")
async def preview_trip_weather(
    request: Request,
    payload: WeatherTripPreviewRequest,
    _user: CurrentUser,
    weather_repo: WeatherRepo,
    weather_service: WeatherSvc,
) -> WeatherTripPreviewResponse:
    """Return live forecasts or historical averages for candidate destinations in one request."""
    del request
    return await weather_service.preview_trip_weather(weather_repo, payload)
