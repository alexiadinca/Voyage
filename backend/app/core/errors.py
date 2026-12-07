import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.database import DatabaseNotConfiguredError
from app.repositories.admin_destination_repository import AdminDestinationValidationError
from app.repositories.ml_example_repository import MlExampleWriteError
from app.schemas.common import ErrorDetail, ErrorResponse
from app.services.destination_ratings import (
    DestinationRatingsProfileIncompleteError,
    DestinationRatingsValidationError,
    RatedDestinationNotFoundError,
)
from app.services.destination_recommender import RecommenderProfileIncompleteError
from app.services.place_tags import PlaceTagsProfileIncompleteError, PlaceTagsValidationError
from app.services.questionnaire import QuestionnaireValidationError
from app.services.trip_draft import TripValidationError
from app.services.weather.service import WeatherValidationError

logger = logging.getLogger(__name__)

_STATUS_ERROR_CODES: dict[int, str] = {
    status.HTTP_400_BAD_REQUEST: "bad_request",
    status.HTTP_401_UNAUTHORIZED: "unauthorized",
    status.HTTP_403_FORBIDDEN: "forbidden",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
    status.HTTP_409_CONFLICT: "conflict",
    status.HTTP_422_UNPROCESSABLE_CONTENT: "validation_error",
    status.HTTP_429_TOO_MANY_REQUESTS: "rate_limited",
    status.HTTP_500_INTERNAL_SERVER_ERROR: "internal_server_error",
    status.HTTP_503_SERVICE_UNAVAILABLE: "service_unavailable",
}


def _error_code_for_status(status_code: int) -> str:
    return _STATUS_ERROR_CODES.get(status_code, "http_error")


def register_exception_handlers(app: FastAPI) -> None:
    """Attach consistent JSON error handlers matching ErrorResponse."""

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        message = exc.detail if isinstance(exc.detail, str) else "Request failed."
        payload = ErrorResponse(
            error=_error_code_for_status(exc.status_code),
            message=message,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=payload.model_dump(),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        details = [
            ErrorDetail(
                field=".".join(str(part) for part in err.get("loc", ())) or None,
                message=str(err.get("msg", "Invalid value.")),
                type=str(err["type"]) if err.get("type") else None,
            )
            for err in exc.errors()
        ]
        payload = ErrorResponse(
            error="validation_error",
            message="Request validation failed.",
            details=details,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=payload.model_dump(),
        )

    @app.exception_handler(DatabaseNotConfiguredError)
    async def database_not_configured_handler(
        _request: Request,
        exc: DatabaseNotConfiguredError,
    ) -> JSONResponse:
        payload = ErrorResponse(
            error="service_unavailable",
            message=str(exc),
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    @app.exception_handler(QuestionnaireValidationError)
    async def questionnaire_validation_handler(
        _request: Request,
        exc: QuestionnaireValidationError,
    ) -> JSONResponse:
        payload = ErrorResponse(
            error="validation_error",
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=payload.model_dump(),
        )

    @app.exception_handler(PlaceTagsValidationError)
    async def place_tags_validation_handler(
        _request: Request,
        exc: PlaceTagsValidationError,
    ) -> JSONResponse:
        payload = ErrorResponse(
            error="validation_error",
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=payload.model_dump(),
        )

    @app.exception_handler(PlaceTagsProfileIncompleteError)
    async def place_tags_profile_incomplete_handler(
        _request: Request,
        exc: PlaceTagsProfileIncompleteError,
    ) -> JSONResponse:
        payload = ErrorResponse(error="conflict", message=str(exc))
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=payload.model_dump(),
        )

    @app.exception_handler(TripValidationError)
    async def trip_validation_handler(
        _request: Request,
        exc: TripValidationError,
    ) -> JSONResponse:
        payload = ErrorResponse(
            error="validation_error",
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=payload.model_dump(),
        )

    @app.exception_handler(WeatherValidationError)
    async def weather_validation_handler(
        _request: Request,
        exc: WeatherValidationError,
    ) -> JSONResponse:
        payload = ErrorResponse(
            error="validation_error",
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=payload.model_dump(),
        )

    @app.exception_handler(AdminDestinationValidationError)
    async def admin_destination_validation_handler(
        _request: Request,
        exc: AdminDestinationValidationError,
    ) -> JSONResponse:
        payload = ErrorResponse(
            error="validation_error",
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=payload.model_dump(),
        )

    @app.exception_handler(DestinationRatingsValidationError)
    async def destination_ratings_validation_handler(
        _request: Request,
        exc: DestinationRatingsValidationError,
    ) -> JSONResponse:
        payload = ErrorResponse(
            error="validation_error",
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=payload.model_dump(),
        )

    @app.exception_handler(DestinationRatingsProfileIncompleteError)
    async def destination_ratings_profile_incomplete_handler(
        _request: Request,
        exc: DestinationRatingsProfileIncompleteError,
    ) -> JSONResponse:
        payload = ErrorResponse(error="conflict", message=str(exc))
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=payload.model_dump(),
        )

    @app.exception_handler(RecommenderProfileIncompleteError)
    async def recommender_profile_incomplete_handler(
        _request: Request,
        exc: RecommenderProfileIncompleteError,
    ) -> JSONResponse:
        payload = ErrorResponse(error="conflict", message=str(exc))
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=payload.model_dump(),
        )

    @app.exception_handler(RatedDestinationNotFoundError)
    async def rated_destination_not_found_handler(
        _request: Request,
        exc: RatedDestinationNotFoundError,
    ) -> JSONResponse:
        payload = ErrorResponse(error="not_found", message=str(exc))
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=payload.model_dump(),
        )

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_exceeded_handler(
        _request: Request,
        _exc: RateLimitExceeded,
    ) -> JSONResponse:
        payload = ErrorResponse(
            error="rate_limited",
            message="Too many requests. Please try again shortly.",
        )
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content=payload.model_dump(),
        )

    @app.exception_handler(MlExampleWriteError)
    async def ml_example_write_handler(
        _request: Request,
        exc: MlExampleWriteError,
    ) -> JSONResponse:
        logger.error("Training example could not be written: %s", exc)
        payload = ErrorResponse(
            error="service_unavailable",
            message="Your change could not be saved right now.",
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )
