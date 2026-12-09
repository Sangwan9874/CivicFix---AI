"""Standardized JSON error types and FastAPI exception handlers for CivicFix AI.

Implements the ``{"error": {"code": "...", "message": "...", "details": [...]}}``
response contract across domain errors (``ApiError``), HTTP exceptions, Pydantic
request validation errors, and unhandled server exceptions.
"""

# --- Section: Imports ---
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

# --- Section: Logger & Status Mapping ---
logger = logging.getLogger(__name__)

# Codes for errors raised by FastAPI itself, such as an unknown URL.
HTTP_STATUS_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
}


# --- Section: Exception Class & Response Builder ---
class ApiError(Exception):
    """Domain-level API exception serialized to the standard JSON error envelope.

    Example: ``raise ApiError(409, "REPORT_LOCKED", "The report is locked.")``
    """

    def __init__(
        self, status_code: int, code: str, message: str, details: list[dict] | None = None
    ):
        """Initialize an ApiError with HTTP status, machine code, and message.

        Args:
            status_code: HTTP status code to return.
            code: Machine-readable uppercase error code.
            message: Human-readable error description.
            details: Optional list of field-level error dictionaries.
        """
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or []


def error_response(
    status_code: int, code: str, message: str, details: list[dict] | None = None
) -> JSONResponse:
    """Build a JSONResponse matching the standard CivicFix AI error envelope.

    Args:
        status_code: HTTP status code.
        code: Machine-readable error code.
        message: Human-readable summary.
        details: Optional list of structured error detail objects.

    Returns:
        FastAPI ``JSONResponse`` with ``{"error": ...}`` payload.
    """
    content = {"error": {"code": code, "message": message, "details": details or []}}
    return JSONResponse(status_code=status_code, content=content)


# --- Section: Exception Handlers ---
async def handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
    """Convert an ``ApiError`` into a structured JSON error response.

    Args:
        request: Incoming FastAPI request.
        exc: Raised ``ApiError`` instance.

    Returns:
        Formatted ``JSONResponse``.
    """
    return error_response(exc.status_code, exc.code, exc.message, exc.details)


async def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Convert Starlette/FastAPI HTTP exceptions into the standard error envelope.

    Args:
        request: Incoming FastAPI request.
        exc: Raised ``StarletteHTTPException``.

    Returns:
        Formatted ``JSONResponse`` mapped via ``HTTP_STATUS_CODES``.
    """
    code = HTTP_STATUS_CODES.get(exc.status_code, "HTTP_ERROR")
    return error_response(exc.status_code, code, str(exc.detail))


async def handle_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Convert Pydantic request validation failures into a 422 ``VALIDATION_ERROR``.

    Args:
        request: Incoming FastAPI request.
        exc: Raised ``RequestValidationError`` containing field error dicts.

    Returns:
        422 ``JSONResponse`` listing each invalid field and message.
    """
    details = []
    for error in exc.errors():
        # loc looks like ("query", "category") or ("body", "title").
        field = ".".join(str(part) for part in error["loc"][1:]) or str(error["loc"][0])
        details.append({"field": field, "message": error["msg"]})
    return error_response(
        422, "VALIDATION_ERROR", "The request contains invalid fields.", details
    )


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """Log unhandled exceptions server-side and return a safe 500 JSON response.

    Args:
        request: Incoming FastAPI request.
        exc: Unhandled exception instance.

    Returns:
        500 ``JSONResponse`` with generic message so internals are never leaked.
    """
    # Log the real cause for the developer; never send it to the client.
    logger.exception("Unexpected error on %s %s", request.method, request.url.path)
    return error_response(500, "INTERNAL_ERROR", "An unexpected error occurred.")


# --- Section: Registration ---
def register_error_handlers(app: FastAPI) -> None:
    """Register all CivicFix AI exception handlers on the FastAPI application.

    Args:
        app: The ``FastAPI`` application instance.
    """
    app.add_exception_handler(ApiError, handle_api_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
