# app/security/tokens.py
from __future__ import annotations
from datetime import datetime, timedelta, timezone
import uuid
import jwt

from app.config.settings import settings


def _claims(
    sub: str,
    *,
    minutes: int | None = None,
    days: int | None = None,
    typ: str = "access",
) -> dict:
    """
    공통 클레임 구성:
    - 표준: sub, iat, nbf, exp
    - 운영 옵션: iss(jwt_issuer), aud(jwt_audience)
    - 식별자: jti (고유 토큰 ID, 추적/블랙리스트용)
    """
    now = datetime.now(timezone.utc)
    exp = now + (timedelta(minutes=minutes) if minutes is not None else timedelta(days=days or 7))

    payload = {
        "sub": sub,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "type": typ,              # 앱 내부용 (access | refresh)
        "jti": uuid.uuid4().hex,  # 선택: 감사/취소 리스트용
    }
    if settings.jwt_issuer:
        payload["iss"] = settings.jwt_issuer
    if settings.jwt_audience:
        payload["aud"] = settings.jwt_audience
    return payload

def create_access_token(sub: str) -> str:
    payload = _claims(sub, minutes=settings.access_minutes, typ="access")
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algo)

def create_refresh_token(sub: str) -> str:
    payload = _claims(sub, days=settings.refresh_days, typ="refresh")
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algo)
