from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.security.passwords import verify_password, hash_password
from app.security.tokens import create_access_token
from app.security.deps import get_db, get_current_user
from app.domain.models import User, Status
from app.security.rate_limit import limiter


router = APIRouter(prefix="/auth", tags=["auth"])


# ===== Schemas =====
class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128, description="8~128자")

class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"

class MeOut(BaseModel):
    id: str
    email: EmailStr
    role: str
    status: str


# ===== Helpers =====
def _canon_email(e: str) -> str:
    """이메일 공백 제거 + 소문자 정규화(대소문자/공백 이슈 방지)."""
    return e.strip().lower()


# ===== Handlers =====
@router.post("/signup", response_model=TokenOut, status_code=201)
@limiter.limit("5/minute")  # IP당 분당 5회
async def signup(request: Request, body: SignupIn, db: AsyncSession = Depends(get_db)):
    """
    이메일 중복 체크 → bcrypt 해시 저장 → Access 토큰 반환
    기본 role=user, status=active
    """
    email = _canon_email(body.email)

    # 동시성 상황에서 unique 충돌을 확실히 처리하기 위해 try/except 추가
    try:
        exists = await db.scalar(select(User).where(User.email == email))
        if exists:
            raise HTTPException(409, "Email already registered")

        u = User(email=email, password_hash=hash_password(body.password))
        db.add(u)
        await db.commit()  # u.id 확정
    except IntegrityError:
        # race condition으로 unique 충돌 시
        await db.rollback()
        raise HTTPException(409, "Email already registered")

    token = create_access_token(u.id)
    return TokenOut(access_token=token)


@router.post("/login", response_model=TokenOut)
@limiter.limit("10/minute")  # IP당 분당 10회
async def login(request: Request, body: LoginIn, db: AsyncSession = Depends(get_db)):
    """
    이메일로 조회 → bcrypt 검증 → status=active만 로그인 허용
    Access 토큰 반환
    """
    email = _canon_email(body.email)

    u = await db.scalar(select(User).where(User.email == email))
    if not u or not verify_password(body.password, u.password_hash) or u.status != Status.active:
        # (의도적으로) 정보노출 최소화: 같은 메시지로 응답
        raise HTTPException(401, "Invalid credentials or suspended")

    token = create_access_token(u.id)
    return TokenOut(access_token=token)


@router.get("/me", response_model=MeOut)
async def me(user=Depends(get_current_user)):
    return MeOut(id=user.id, email=user.email, role=user.role.value, status=user.status.value)
