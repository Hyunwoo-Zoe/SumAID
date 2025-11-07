# app/domain/models.py
from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    String,
    Enum,
    ForeignKey,
    BigInteger,
    TIMESTAMP,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

# (선택) 외부에서 직접 세션/엔진이 필요하면 아래 임포트 유지 가능
from app.infra.db import engine  # optional
from app.infra.db import AsyncSessionLocal  # optional

# ❌ 잘못된 import 블록 제거
# from app.infra.db import (
#     # Base는 이 파일에서 선언
# )

def now_utc() -> datetime:
    return datetime.now(timezone.utc)

class Role(str, enum.Enum):
    user = "user"
    admin = "admin"

class Status(str, enum.Enum):
    active = "active"
    suspended = "suspended"

from sqlalchemy.orm import DeclarativeBase
class Base(DeclarativeBase):
    pass

class IdTimestampMixin:
    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: uuid.uuid4().hex)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), default=now_utc, onupdate=now_utc)

class User(Base, IdTimestampMixin):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role, name="role_enum"), default=Role.user)
    status: Mapped[Status] = mapped_column(Enum(Status, name="status_enum"), default=Status.active)

    summaries: Mapped[list["Summary"]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
    )

class Summary(Base, IdTimestampMixin):
    __tablename__ = "summaries"

    owner_id: Mapped[str] = mapped_column(String, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    source_doc_id: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(255))
    model: Mapped[str] = mapped_column(String(128))
    tokens: Mapped[int] = mapped_column(BigInteger)

    owner: Mapped["User"] = relationship(back_populates="summaries")
    files: Mapped[list["File"]] = relationship(
        back_populates="summary",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("uq_summ_owner_doc_title", "owner_id", "source_doc_id", "title", unique=True),
    )

class File(Base):
    __tablename__ = "files"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: uuid.uuid4().hex)
    summary_id: Mapped[str] = mapped_column(String, ForeignKey("summaries.id", ondelete="CASCADE"), index=True)
    path: Mapped[str] = mapped_column(String(512))
    format: Mapped[str] = mapped_column(String(32), default="markdown")
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    checksum: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), default=now_utc)

    summary: Mapped["Summary"] = relationship(back_populates="files")

class AccessLog(Base):
    __tablename__ = "access_logs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: uuid.uuid4().hex)
    actor_id: Mapped[str | None] = mapped_column(String, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(32))
    summary_id: Mapped[str | None] = mapped_column(String, ForeignKey("summaries.id", ondelete="SET NULL"), nullable=True)
    ip: Mapped[str] = mapped_column(String(64))
    ua: Mapped[str] = mapped_column(String(255))
    ts: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), default=now_utc)

    __table_args__ = (
        Index("ix_access_logs_summary", "summary_id"),
        Index("ix_access_logs_actor", "actor_id"),
    )
