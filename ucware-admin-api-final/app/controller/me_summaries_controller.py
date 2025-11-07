from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
import os

from app.security.deps import get_db, get_current_user
from app.domain.models import Summary, File, AccessLog
from app.infra.s3 import presign_get, local_abs_path
from app.config.settings import settings

router = APIRouter(prefix="/me/summaries", tags=["me:summaries"])


@router.get("", response_model=dict)
async def list_my_summaries(
    q: str | None = Query(default=None, description="제목 키워드"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    filters = [Summary.owner_id == user.id]
    if q:
        filters.append(Summary.title.ilike(f"%{q}%"))

    total = await db.scalar(select(func.count(Summary.id)).where(*filters)) or 0

    rows = (
        await db.execute(
            select(Summary)
            .where(*filters)
            .order_by(Summary.created_at.desc())
            .limit(size)
            .offset((page - 1) * size)
        )
    ).scalars().all()

    # ✅ 순수 dict로 직렬화 (datetime → isoformat)
    items = [
        {
            "id": r.id,
            "title": r.title,
            "model": r.model,
            "tokens": int(r.tokens or 0),
            "created_at": r.created_at.isoformat() if getattr(r, "created_at", None) else None,
        }
        for r in rows
    ]

    return {"items": items, "page": page, "size": size, "total": int(total)}


@router.get("/{sid}", response_model=dict)
async def get_my_summary_detail(
    sid: str,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    s = await db.scalar(select(Summary).where(Summary.id == sid))
    if not s or s.owner_id != user.id:
        raise HTTPException(404, "Not found")

    files = (await db.execute(select(File).where(File.summary_id == sid))).scalars().all()
    return {
        "summary": {
            "id": s.id,
            "title": s.title,
            "model": s.model,
            "tokens": int(s.tokens or 0),
            "created_at": s.created_at.isoformat() if getattr(s, "created_at", None) else None,
        },
        "files": [
            {
                "id": f.id,
                "path": f.path,
                "format": f.format,
                "size_bytes": int(f.size_bytes or 0),
                "created_at": f.created_at.isoformat() if getattr(f, "created_at", None) else None,
                "exists_local": (
                    settings.storage_mode == "local" and os.path.exists(local_abs_path(f.path))
                ),
            }
            for f in files
        ],
    }


@router.get("/{sid}/download", response_model=dict)
async def download_my_summary_md(
    sid: str,
    request: Request,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    s = await db.scalar(select(Summary).where(Summary.id == sid))
    if not s or s.owner_id != user.id:
        raise HTTPException(404, "Not found")

    f = await db.scalar(select(File).where(File.summary_id == sid, File.format == "markdown"))
    if not f:
        raise HTTPException(404, "No markdown file")

    if settings.storage_mode == "local":
        path = local_abs_path(f.path)
        if not os.path.exists(path):
            raise HTTPException(404, f"Local file not found: {path}")

    url = presign_get(f.path)

    db.add(
        AccessLog(
            actor_id=user.id,
            action="download",
            summary_id=sid,
            ip=request.client.host if request.client else "",
            ua=request.headers.get("user-agent", ""),
        )
    )
    await db.commit()

    return {"url": url, "expires_in": settings.presign_expires_sec}
