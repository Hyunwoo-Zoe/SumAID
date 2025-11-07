# app/common/error_handlers.py
from fastapi import Request, HTTPException as FastAPIHTTPException
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
import logging

log = logging.getLogger("errors")

def _normalize_validation_errors(exc: RequestValidationError) -> list[dict]:
    items = []
    for e in exc.errors():
        loc = ".".join(str(x) for x in e.get("loc", []))
        items.append({
            "loc": loc,
            "msg": e.get("msg"),
            "type": e.get("type"),
        })
    return items

def setup_error_handlers(app):
    # FastAPI와 Starlette HTTPException 둘 다 핸들링
    @app.exception_handler(FastAPIHTTPException)
    async def fastapi_http_exc_handler(request: Request, exc: FastAPIHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.status_code, "message": str(exc.detail)}},
        )

    @app.exception_handler(StarletteHTTPException)
    async def starlette_http_exc_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.status_code, "message": exc.detail if isinstance(exc.detail, str) else "HTTP error"}},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exc_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": 422,
                    "message": "Validation error",
                    "details": _normalize_validation_errors(exc),
                }
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exc_handler(request: Request, exc: Exception):
        # 서버 에러는 로그에 스택 포함
        log.exception("unhandled_exception", extra={"extra": {"path": request.url.path}})
        return JSONResponse(
            status_code=500,
            content={"error": {"code": 500, "message": "Internal server error"}},
        )
