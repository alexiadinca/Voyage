from pydantic import BaseModel, ConfigDict, Field


class APIModel(BaseModel):
    """Base Pydantic schema shared across all /api/v1 request and response contracts."""

    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
    )


class ErrorDetail(APIModel):
    """Field-level validation or domain error detail."""

    field: str | None = Field(
        default=None,
        description="Dot-separated field path associated with the error, if applicable.",
    )
    message: str = Field(description="Human-readable explanation of the error.")
    type: str | None = Field(
        default=None,
        description="Machine-readable error type code.",
    )


class ErrorResponse(APIModel):
    """Consistent error envelope returned by all /api/v1 endpoints."""

    error: str = Field(description="Stable machine-readable error identifier.")
    message: str = Field(description="Human-readable error summary.")
    details: list[ErrorDetail] = Field(
        default_factory=list,
        description="Optional list of field-level validation or domain details.",
    )


class PaginatedResponse[T](APIModel):
    """Generic pagination wrapper for collection endpoints under /api/v1."""

    items: list[T] = Field(description="Page of result items.")
    total: int = Field(ge=0, description="Total number of matching items.")
    limit: int = Field(ge=1, description="Maximum number of items requested.")
    offset: int = Field(ge=0, description="Zero-based offset of the first item.")
