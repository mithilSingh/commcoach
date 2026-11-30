"""Consistent JSON responses for known application errors."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from server.core.exceptions import APIError


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(APIError)
    async def handle_api_error(_request: Request, exc: APIError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=exc.headers,
        )
