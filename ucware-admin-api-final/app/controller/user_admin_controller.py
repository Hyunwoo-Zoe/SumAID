from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.security.deps import get_db, require_admin
from app.domain.models import User, Status, Role
from app.schemas.users import UserOut

router = APIRouter(prefix="/admin/users", tags=["admin:users"])

class UsersPage(BaseModel):
    items: list[UserOut]
    page: int
    size: int
    total: int

class UserPatchIn(BaseModel):
    status: Status | None = None
    role: Role | None = None

@router.get("", response_model=UsersPage)
async def list_users(
    email: EmailStr | None = Query(default=None),
    status: Status | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    _=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    filters = []
    if email:
        filters.append(User.email.ilike(f"%{str(email)}%"))
    if status:
        filters.append(User.status == status)

    total = await db.scalar(select(func.count(User.id)).where(*filters))

    rows = (
        await db.execute(
            select(User)
            .where(*filters)
            .order_by(User.created_at.desc())
            .limit(size)
            .offset((page - 1) * size)
        )
    ).scalars().all()

    return UsersPage(
        items=[UserOut.model_validate(r) for r in rows],
        page=page,
        size=size,
        total=int(total or 0),
    )

@router.get("/{uid}", response_model=UserOut)
async def get_user(uid: str, _=Depends(require_admin), db: AsyncSession = Depends(get_db)):
    u = await db.scalar(select(User).where(User.id == uid))
    if not u:
        raise HTTPException(404, "User not found")
    return UserOut.model_validate(u)

@router.patch("/{uid}")
async def update_user(
    uid: str,
    body: UserPatchIn,
    _=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    if body.status is None and body.role is None:
        raise HTTPException(400, "Nothing to update")

    u = await db.scalar(select(User).where(User.id == uid))
    if not u:
        raise HTTPException(404, "User not found")

    if body.status is not None:
        u.status = body.status
    if body.role is not None:
        u.role = body.role

    await db.commit()
    return {"ok": True, "id": uid, "status": u.status.value, "role": u.role.value}
