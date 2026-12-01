import uuid

from fastapi import Request
from fastapi.responses import JSONResponse


def new_request_id() -> str:
    return uuid.uuid4().hex


def ok(data, request_id: str) -> dict:
    return {"ok": True, "data": data, "request_id": request_id}


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details=None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(message)


def error_response(request: Request, exc: ApiError, request_id: str) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "ok": False,
            "error": {
                "code": exc.code,
                "message": exc.message,
                "request_id": request_id,
                "details": exc.details,
            },
        },
    )
