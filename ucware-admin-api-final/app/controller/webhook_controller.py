from fastapi import APIRouter, Header, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import settings
from app.infra.db import AsyncSessionLocal
from app.domain.models import Summary, File

router = APIRouter(prefix="/webhook", tags=["webhook"])

# ─────────────── DB DI ───────────────
async def get_db():
    async with AsyncSessionLocal() as s:
        yield s

# ─────────────── 스키마 ───────────────
class FileIn(BaseModel):
    path: str = Field(..., description="스토리지 키 (예: user/<uid>/summaries/<sid>/main.md)")
    format: str = Field(default="markdown")
    size_bytes: int = 0
    checksum: str = "na"

class SummaryUpsertIn(BaseModel):
    owner_id: str
    source_doc_id: str
    title: str
    model: str = "qwen3-30b"
    tokens: int = 0
    file: FileIn

# ─────────────── 헬퍼 ───────────────
def _auth_or_403(secret: str | None):
    if not secret or secret != settings.webhook_secret:
        raise HTTPException(403, "Forbidden")

# ─────────────── 핸들러 ───────────────
@router.post("/summary-created")
async def summary_created(
    body: SummaryUpsertIn,
    x_webhook_secret: str | None = Header(default=None, alias="X-Webhook-Secret"),
    db: AsyncSession = Depends(get_db),
):
    """
    요약 메타 업서트(멱등):
    - 고유키: (owner_id, source_doc_id, title)
    - 있으면 갱신(model/tokens, 파일 메타 교체), 없으면 생성
    - 파일 '내용' 업로드는 백엔드가 이미 수행했다고 가정(여긴 '메타'만 저장)
    """
    _auth_or_403(x_webhook_secret)

    # 1) 존재 여부 확인
    q = select(Summary).where(
        Summary.owner_id == body.owner_id,
        Summary.source_doc_id == body.source_doc_id,
        Summary.title == body.title,
    )
    existing = await db.scalar(q)

    if not existing:
        # 새 Summary
        s = Summary(
            owner_id=body.owner_id,
            source_doc_id=body.source_doc_id,
            title=body.title,
            model=body.model,
            tokens=body.tokens,
        )
        db.add(s)
        await db.flush()  # s.id 생성

        f = File(
            summary_id=s.id,
            path=body.file.path,
            format=body.file.format,
            size_bytes=body.file.size_bytes,
            checksum=body.file.checksum,
        )
        db.add(f)
        await db.commit()
        return {"ok": True, "created": True, "summary_id": s.id}
    else:
        # 갱신: model/tokens 업데이트 + 파일 메타 교체(한 개 가정)
        existing.model = body.model
        existing.tokens = body.tokens

        # 기존 파일 메타 제거 후 재삽입(단순/안전)
        await db.execute(delete(File).where(File.summary_id == existing.id))
        db.add(
            File(
                summary_id=existing.id,
                path=body.file.path,
                format=body.file.format,
                size_bytes=body.file.size_bytes,
                checksum=body.file.checksum,
            )
        )
        await db.commit()
        return {"ok": True, "created": False, "summary_id": existing.id}
