"""
UCWARE Admin API 진입점.
"""
from contextlib import asynccontextmanager
import asyncio
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware
from fastapi.responses import JSONResponse

from slowapi.middleware import SlowAPIMiddleware
from slowapi.errors import RateLimitExceeded

from app.config.settings import settings

from app.common.security_handler import SecurityHeadersMiddleware
from app.common.error_handler import setup_error_handlers
from app.common.json_logger import configure_root_logger
from app.common.request_logging import RequestLoggingMiddleware

from app.security.rate_limit import limiter
from app.infra.db import init_db_if_needed
from app.background.cleanup_scheduler import cleanup_job

from app.controller import (
    cache_management_controller,
    vector_management_controller,
    system_management_controller,
)
from app.controller.user_admin_controller import router as user_admin_router
from app.controller.summary_admin_controller import router as summary_admin_router
from app.controller.logs_controller import router as logs_router
from app.controller.auth_controller import router as auth_router
from app.controller.me_summaries_controller import router as me_summaries_router
from app.controller.health_controller import router as health_router
from app.controller.debug_controller import router as debug_router
from app.controller.webhook_controller import router as webhook_router


# ────────────────────────────── Lifespan ──────────────────────────────
# app/main.py
@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db_if_needed()
    if settings.storage_mode == "local":
        os.makedirs(settings.local_storage_root, exist_ok=True)

    task = None
    try:
        # ✅ 스위치로 제어
        if settings.enable_cleanup:
            task = asyncio.create_task(cleanup_job())
            print("[lifespan] cleanup_job started", flush=True)
        else:
            print("[lifespan] cleanup_job disabled by settings", flush=True)
    except Exception as e:
        print(f"[lifespan] failed to start cleanup_job: {e}", flush=True)

    try:
        yield
    finally:
        if task:
            task.cancel()
            print("[lifespan] cleanup_job cancelled", flush=True)

# ────────────────────────────── FastAPI 앱 ─────────────────────────────
# 초기 로그부터 JSON으로
configure_root_logger()

app = FastAPI(title=settings.app_name, lifespan=lifespan)

# 요청 로깅(전체 지연시간 기록용, 가장 앞)
app.add_middleware(RequestLoggingMiddleware)

# 보안 헤더
app.add_middleware(SecurityHeadersMiddleware)

# PROD에서만 HTTP→HTTPS 리다이렉트
if settings.env == "prod":
    app.add_middleware(HTTPSRedirectMiddleware)

# CORS: dev=*, prod=화이트리스트
allow_origins = settings.allow_origins_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    max_age=600,
)


# 전역 에러 핸들러
setup_error_handlers(app)

# 레이트리밋
app.state.limiter = limiter
app.add_exception_handler(
    RateLimitExceeded,
    lambda request, exc: JSONResponse(
        status_code=429,
        content={"detail": "Too many requests. Please try again later."},
    ),
)
app.add_middleware(SlowAPIMiddleware)

# ────────────────────────────── Router 등록 ─────────────────────────────
app.include_router(cache_management_controller.router)
app.include_router(vector_management_controller.router)
app.include_router(system_management_controller.router)
app.include_router(user_admin_router)
app.include_router(summary_admin_router)
app.include_router(logs_router)
app.include_router(auth_router)
app.include_router(me_summaries_router)
app.include_router(health_router)
app.include_router(debug_router)
app.include_router(webhook_router)

# 헬스체크
@app.get("/system/ping")
async def ping():
    return {"ok": True, "env": settings.env}
