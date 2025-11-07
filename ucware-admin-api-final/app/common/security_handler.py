# app/common/security_headers.py
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send
from app.config.settings import settings

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp):
        super().__init__(app)

    async def dispatch(self, request, call_next):
        resp = await call_next(request)

        # 공통(DEV/PROD)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Permissions-Policy",
                                "camera=(), microphone=(), geolocation=()")
        # 간단한 CSP (필요 시 강화)
        resp.headers.setdefault("Content-Security-Policy",
                                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'")

        # PROD에서만 HSTS (반드시 HTTPS 배포 전용)
        if settings.env == "prod":
            resp.headers.setdefault("Strict-Transport-Security",
                                    "max-age=63072000; includeSubDomains; preload")
        return resp
