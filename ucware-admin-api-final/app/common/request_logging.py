# app/common/request_logging.py
import time
import uuid
import logging
import jwt

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.config.settings import settings

log = logging.getLogger("request")

def _extract_user_id_from_auth(request: Request) -> str | None:
    auth = request.headers.get("authorization") or request.headers.get("Authorization")
    if not auth or not auth.lower().startswith("bearer "):
        return None
    token = auth.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algo])
        return payload.get("sub")
    except Exception:
        return None

class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        req_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        user_id = _extract_user_id_from_auth(request)
        client_ip = request.client.host if request.client else None

        start = time.perf_counter()
        try:
            response: Response = await call_next(request)
        except Exception as e:
            duration_ms = int((time.perf_counter() - start) * 1000)
            # 예외도 로깅 (에러 핸들러가 500 응답 만들기 전에 기록)
            log.error(
                "request_error",
                extra={
                    "extra": {
                        "requestId": req_id,
                        "method": request.method,
                        "path": request.url.path,
                        "query": str(request.url.query),
                        "ip": client_ip,
                        "userId": user_id,
                        "durationMs": duration_ms,
                        "error": str(e),
                    }
                },
            )
            raise

        duration_ms = int((time.perf_counter() - start) * 1000)
        # 응답 헤더에 요청 ID 노출
        response.headers.setdefault("X-Request-ID", req_id)

        log.info(
            "request_done",
            extra={
                "extra": {
                    "requestId": req_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "ip": client_ip,
                    "userId": user_id,
                    "durationMs": duration_ms,
                }
            },
        )
        return response
