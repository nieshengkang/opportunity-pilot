"""Error contract for the versioned API. Keep the original probe protocol intact."""

import logging
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint

from pilot.application.errors import Problem, unavailable


def failure(request: Request, error: Problem, fields: list[str] | None = None) -> JSONResponse:
    headers = {"WWW-Authenticate": "Bearer"} if error.status == 401 else {}
    return JSONResponse(
        status_code=error.status,
        content={
            "code": error.code,
            "message": error.message,
            "trace_id": request.state.trace_id,
            "retryable": error.retryable,
            "field_errors": fields or [],
        },
        headers=headers,
    )


def install_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def trace(request: Request, call_next: RequestResponseEndpoint) -> Response:
        request.state.trace_id = uuid4().hex
        try:
            response = await call_next(request)
        except Exception as exc:
            # Avoid returning or logging raw input, connection parameters or SQL arguments.
            logging.getLogger(__name__).error(
                "trace_id=%s failure=%s", request.state.trace_id, type(exc).__name__
            )
            response = failure(request, Problem(500, "internal_error", "请求处理失败。"))
        response.headers["X-Trace-ID"] = request.state.trace_id
        return response

    @app.exception_handler(Problem)
    async def business(request: Request, exc: Problem) -> JSONResponse:
        return failure(request, exc)

    @app.exception_handler(SQLAlchemyError)
    async def database(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        return failure(request, unavailable())

    @app.exception_handler(RequestValidationError)
    async def validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Do not echo user-controlled field names, raw inputs, headers or parser errors.
        known = {
            "title",
            "account_id",
            "budget_incl_tax",
            "currency",
            "limit",
            "offset",
            "idempotency-key",
        }
        fields = set()
        for err in exc.errors():
            loc = err.get("loc", ())
            name = str(loc[-1]).lower() if loc else ""
            fields.add(name if name in known else "request")
        return failure(request, Problem(422, "invalid_request", "请检查请求字段。"), sorted(fields))

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        if request.url.path.startswith("/health/"):
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
        return failure(request, Problem(exc.status_code, "http_error", "请求路径或方法不可用。"))
