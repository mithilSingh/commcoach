"""HTTP errors with stable status codes and safe user-facing messages."""

from fastapi import HTTPException


class APIError(HTTPException):
    def __init__(self, status_code: int, detail: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(status_code=status_code, detail=detail, headers=headers)


class BadRequestError(APIError):
    def __init__(self, detail: str) -> None:
        super().__init__(400, detail)


class UnauthorizedError(APIError):
    def __init__(self, detail: str = "Missing or invalid client id") -> None:
        super().__init__(401, detail)


class ForbiddenError(APIError):
    def __init__(self, detail: str = "Not allowed") -> None:
        super().__init__(403, detail)


class NotFoundError(APIError):
    def __init__(self, detail: str = "Not found") -> None:
        super().__init__(404, detail)


class ConflictError(APIError):
    def __init__(self, detail: str) -> None:
        super().__init__(409, detail)


class PayloadTooLargeError(APIError):
    def __init__(self, detail: str = "The uploaded chunk is too large") -> None:
        super().__init__(413, detail)
