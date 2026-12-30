"""Domain exceptions and FastAPI exception handlers."""

from fastapi import FastAPI, HTTPException, Request, status

from fastapi.exceptions import RequestValidationError

from fastapi.responses import JSONResponse

class PaymentServiceError(Exception):

    """Base domain error mapped to an HTTP status code."""

    def __init__(

        self,

        message: str,

        *,

        status_code: int = status.HTTP_400_BAD_REQUEST,

        error_code: str = "payment_error",

        details: dict | list | None = None,

    ) -> None:

        super().__init__(message)

        self.message = message

        self.status_code = status_code

        self.error_code = error_code

        self.details = details

class NotFoundError(PaymentServiceError):

    def __init__(self, message: str = "Resource not found") -> None:

        super().__init__(

            message,

            status_code=status.HTTP_404_NOT_FOUND,

            error_code="not_found",

        )

class ConflictError(PaymentServiceError):

    def __init__(self, message: str = "Operation conflicts with current state") -> None:

        super().__init__(

            message,

            status_code=status.HTTP_409_CONFLICT,

            error_code="conflict",

        )

class ExternalGatewayError(PaymentServiceError):

    def __init__(

        self,

        message: str,

        *,

        status_code: int = status.HTTP_502_BAD_GATEWAY,

        error_code: str = "gateway_error",

        details: dict | list | None = None,

    ) -> None:

        super().__init__(

            message,

            status_code=status_code,

            error_code=error_code,

            details=details,

        )

class RateLimitExceededError(PaymentServiceError):

    def __init__(self, message: str, *, details: dict | None = None) -> None:

        super().__init__(

            message,

            status_code=status.HTTP_429_TOO_MANY_REQUESTS,

            error_code="rate_limit_exceeded",

            details=details,

        )

class KHQRValidationError(PaymentServiceError):

    def __init__(self, message: str) -> None:

        super().__init__(

            message,

            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,

            error_code="khqr_validation_error",

        )

class WebhookVerificationError(PaymentServiceError):

    def __init__(self, message: str = "Invalid webhook signature") -> None:

        super().__init__(

            message,

            status_code=status.HTTP_400_BAD_REQUEST,

            error_code="invalid_webhook_signature",

        )

def register_exception_handlers(app: FastAPI) -> None:

    """Attach consistent JSON error responses to the FastAPI application."""

    @app.exception_handler(PaymentServiceError)

    async def handle_domain_error(

        _request: Request, exc: PaymentServiceError

    ) -> JSONResponse:

        payload: dict = {

            "error": exc.error_code,

            "message": exc.message,

        }

        if exc.details is not None:

            payload["details"] = exc.details

        return JSONResponse(status_code=exc.status_code, content=payload)

    @app.exception_handler(RequestValidationError)

    async def handle_validation_error(

        _request: Request, exc: RequestValidationError

    ) -> JSONResponse:

        return JSONResponse(

            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,

            content={

                "error": "validation_error",

                "message": "Request validation failed.",

                "details": exc.errors(),

            },

        )

    @app.exception_handler(HTTPException)

    async def handle_http_error(

        _request: Request, exc: HTTPException

    ) -> JSONResponse:

        return JSONResponse(

            status_code=exc.status_code,

            content={

                "error": "http_error",

                "message": str(exc.detail),

            },

        )
