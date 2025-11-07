# app/security/deps.py
from __future__ import annotations

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import jwt
from jwt import ExpiredSignatureError, InvalidTokenError

from app.config.settings import settings
from app.domain.models import User, Status, Role
from app.infra.db import AsyncSessionLocal

# Bearer 토큰만 허용(스킴 체크 위해 auto_error=False)
bearer = HTTPBearer(auto_error=False)


# ───────────────────────────── DB Session ─────────────────────────────
async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as s:
        yield s


# ───────────────────────────── Helpers ─────────────────────────────
def _decode_jwt(token: str) -> dict:
    """
    공통 JWT 디코드:
    - alg: settings.jwt_algo
    - leeway: settings.jwt_leeway_sec (기본 30s)
    - (선택) iss/aud 검증: settings.jwt_issuer / jwt_audience 지정 시
    """
    options = {"require": ["exp", "sub"]}  # exp, sub 필수
    kwargs = {
        "key": settings.jwt_secret,
        "algorithms": [settings.jwt_algo],
        "leeway": getattr(settings, "jwt_leeway_sec", 30),
        "options": options,
    }
    issuer = getattr(settings, "jwt_issuer", None)
    audience = getattr(settings, "jwt_audience", None)
    if issuer:
        kwargs["issuer"] = issuer
    if audience:
        kwargs["audience"] = audience

    return jwt.decode(token, **kwargs)


# ───────────────────────────── Dependencies ─────────────────────────────
async def get_current_user(
    cred: HTTPAuthorizationCredentials = Depends(bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    # 헤더 부재 또는 스킴 불일치
    if not cred or (cred.scheme or "").lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = _decode_jwt(cred.credentials)
    except ExpiredSignatureError:
        raise HTTPException(401, "Token expired", headers={"WWW-Authenticate": "Bearer"})
    except InvalidTokenError:
        raise HTTPException(401, "Invalid token", headers={"WWW-Authenticate": "Bearer"})

    uid = payload.get("sub")
    if not uid:
        raise HTTPException(401, "Invalid token payload", headers={"WWW-Authenticate": "Bearer"})

    user = await db.scalar(select(User).where(User.id == uid))
    if not user or user.status != Status.active:
        # 존재하지 않거나 정지된 계정
        raise HTTPException(401, "Inactive or not found", headers={"WWW-Authenticate": "Bearer"})
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.admin:
        raise HTTPException(403, "Admin only")
    return user


async def get_optional_user(
    cred: HTTPAuthorizationCredentials = Depends(bearer),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """
    인증이 있어도 되고 없어도 되는 라우트에서 사용.
    토큰이 유효하면 User 반환, 아니면 None.
    """
    if not cred or (cred.scheme or "").lower() != "bearer":
        return None
    try:
        payload = _decode_jwt(cred.credentials)
        uid = payload.get("sub")
        if not uid:
            return None
        return await db.scalar(select(User).where(User.id == uid))
    except Exception:
        return None

