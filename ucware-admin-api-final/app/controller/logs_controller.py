from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.security.deps import get_db, require_admin
from app.domain.models import AccessLog

router = APIRouter(prefix="/admin/logs", tags=["admin:logs"])

class AccessLogOut(BaseModel):
    id: str
    actor_id: str | None
    action: str
    summary_id: str | None
    ip: str
    ua: str
    ts: str

@router.get("/access", response_model=list[AccessLogOut])
async def list_access_logs(
    actor: str | None = Query(default=None),
    summary: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    _=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    q = select(AccessLog)
    if actor:
        q = q.where(AccessLog.actor_id == actor)
    if summary:
        q = q.where(AccessLog.summary_id == summary)
    q = q.order_by(AccessLog.ts.desc()).limit(size).offset((page - 1) * size)

    rows = (await db.execute(q)).scalars().all()
    return [
        AccessLogOut(
            id=r.id,
            actor_id=r.actor_id,
            action=r.action,
            summary_id=r.summary_id,
            ip=r.ip,
            ua=r.ua,
            ts=str(r.ts),
        )
        for r in rows
    ]
