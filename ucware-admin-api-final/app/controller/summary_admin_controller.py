# app/controller/summary_admin_controller.py
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession
import os

from app.security.deps import get_db, require_admin
from app.domain.models import Summary, File, AccessLog
from app.infra.s3 import presign_get, local_abs_path, delete_object
from app.config.settings import settings
from app.security.rate_limit import limiter

router = APIRouter(prefix="/admin/summaries", tags=["admin:summaries"])


# ────────────────────────────── Response Schemas ──────────────────────────────
class DownloadOut(BaseModel):
    url: str
    expires_in: int


class DeleteOut(BaseModel):
    ok: bool
    deleted_files: int


# ────────────────────────────── List / Search ──────────────────────────────
@router.get("", response_model=dict)
async def search_summaries(
    owner: str | None = Query(default=None, description="소유자 사용자 ID"),
    query: str | None = Query(default=None, description="제목 키워드"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    관리자용 요약 목록 조회(페이지네이션).
    - owner: 필터용 사용자 ID
    - query: 제목 키워드(ILIKE)
    * Pydantic <-> datetime 변환 이슈 방지를 위해 dict로 직렬화(isoformat)
    """
    owner = (owner or "").strip() or None
    query = (query or "").strip() or None

    filters = []
    if owner:
        filters.append(Summary.owner_id == owner)
    if query:
        filters.append(Summary.title.ilike(f"%{query}%"))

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


# ────────────────────────────── Detail ──────────────────────────────
@router.get("/{sid}", response_model=dict)
async def admin_summary_detail(
    sid: str,
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    요약 상세 + 파일 리스트 조회
    """
    s = await db.scalar(select(Summary).where(Summary.id == sid))
    if not s:
        raise HTTPException(404, "Summary not found")

    files = (await db.execute(select(File).where(File.summary_id == sid))).scalars().all()
    return {
        "summary": {
            "id": s.id,
            "owner_id": s.owner_id,
            "title": s.title,
            "model": s.model,
            "tokens": s.tokens,
            "created_at": s.created_at.isoformat() if getattr(s, "created_at", None) else None,
        },
        "files": [
            {
                "id": f.id,
                "path": f.path,
                "format": f.format,
                "size_bytes": f.size_bytes,
                "created_at": f.created_at.isoformat() if getattr(f, "created_at", None) else None,
                "exists_local": (
                    settings.storage_mode == "local" and os.path.exists(local_abs_path(f.path))
                ),
            }
            for f in files
        ],
    }


# ────────────────────────────── Download (rate limited) ──────────────────────────────
@router.get("/{sid}/download", response_model=DownloadOut)
@limiter.limit("30/minute")  # 관리자라도 과호출 방지
async def admin_download(
    sid: str,
    request: Request,
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    관리자용 다운로드 URL 발급
    - dev(local): /debug/local-download?key=...
    - prod(s3): presigned URL
    - 접근로그 기록(AccessLog)
    """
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
            actor_id=admin.id,
            action="download",
            summary_id=sid,
            ip=request.client.host if request.client else "",
            ua=request.headers.get("user-agent", ""),
        )
    )
    await db.commit()

    return DownloadOut(url=url, expires_in=settings.presign_expires_sec)


# ────────────────────────────── Delete ──────────────────────────────
@router.delete("/{sid}", response_model=DeleteOut)
async def delete_summary(
    sid: str,
    admin=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    요약 및 연관 파일 삭제
    - 스토리지(object) 먼저 삭제 → 메타(files → summary) 삭제
    """
    files = (await db.execute(select(File).where(File.summary_id == sid))).scalars().all()

    for f in files:
        delete_object(f.path)  # local/S3 자동 분기

    await db.execute(delete(File).where(File.summary_id == sid))
    await db.execute(delete(Summary).where(Summary.id == sid))
    await db.commit()

    return DeleteOut(ok=True, deleted_files=len(files))
