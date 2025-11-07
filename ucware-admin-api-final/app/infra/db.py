# app/infra/db.py
from __future__ import annotations

from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
    AsyncSession,
)
from app.config.settings import settings


# ── Async Engine & Session ─────────────────────────────────────────────
engine = create_async_engine(
    settings.db_url,
    echo=False,          # 필요시 True로 바꿔 SQL 로그 보기
    pool_pre_ping=True,  # 죽은 커넥션 자동 감지
    future=True,
)

AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
    autoflush=False,
)


# ── Dev 편의: 첫 기동 시 테이블 자동 생성 ─────────────────────────────
async def init_db_if_needed() -> None:
    """
    dev 환경(SQLite)에서만 자동 create_all.
    운영(Postgres)은 Alembic 마이그레이션으로 관리.
    """
    if settings.env != "dev":
        return

    # 순환 import 방지: 함수 내부에서 Base import
    from app.domain.models import Base as ModelBase

    async with engine.begin() as conn:
        await conn.run_sync(ModelBase.metadata.create_all)
