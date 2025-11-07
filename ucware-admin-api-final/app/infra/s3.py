# app/infra/s3.py
from __future__ import annotations
import os
import io
import mimetypes
from urllib.parse import quote
from typing import Optional

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.config.settings import settings


# ───────────────────── 공통 헬퍼 ─────────────────────
def _s3_client():
    # MinIO 등 호환 S3도 동작하도록 signature 버전 명시
    session = boto3.session.Session(
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name=settings.s3_region,
    )
    return session.client(
        "s3",
        endpoint_url=settings.s3_endpoint,
        config=Config(signature_version="s3v4"),
    )


def _safe_local_path(key: str) -> str:
    """
    로컬 스토리지에서 Path Traversal 방지.
    root 하위만 허용.
    """
    root = os.path.normpath(settings.local_storage_root)
    abs_path = os.path.normpath(os.path.join(root, key))
    if os.path.commonpath([root, abs_path]) != root:
        raise ValueError("Invalid local storage key (path traversal)")
    return abs_path


def local_abs_path(key: str) -> str:
    """local 모드에서 실제 파일 경로 계산 (보안 포함)"""
    return _safe_local_path(key)


def _ensure_local_dir(path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)


# ───────────────────── Presign/URL ─────────────────────
def presign_get(key: str, expires: Optional[int] = None) -> str:
    """
    - local 모드: 디버그 라우트(/debug/local-download?key=...)로 돌려보냄
    - s3 모드: S3 presigned URL 반환
    """
    if settings.storage_mode == "local":
        return f"/debug/local-download?key={quote(key)}"

    s3 = _s3_client()
    return s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.s3_bucket, "Key": key},
        ExpiresIn=expires or settings.presign_expires_sec,
    )


# ───────────────────── Write ─────────────────────
def put_object_from_bytes(
    key: str,
    data: bytes,
    *,
    content_type: Optional[str] = None,
) -> None:
    """
    키에 바이트를 저장.
    local: 안전 경로 + 원자적 쓰기
    s3: PutObject (ContentType 세팅)
    """
    if content_type is None:
        content_type = mimetypes.guess_type(key)[0] or "application/octet-stream"

    if settings.storage_mode == "local":
        path = _safe_local_path(key)
        _ensure_local_dir(path)
        # 원자적 쓰기: temp → rename
        tmp = f"{path}.part"
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    else:
        s3 = _s3_client()
        s3.put_object(
            Bucket=settings.s3_bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )


def put_object_from_file(
    key: str,
    file_path: str,
    *,
    content_type: Optional[str] = None,
) -> None:
    """
    로컬 파일을 읽어 저장.
    """
    with open(file_path, "rb") as f:
        data = f.read()
    put_object_from_bytes(key, data, content_type=content_type)


# ───────────────────── Read (optional helper) ─────────────────────
def get_object_to_file(key: str, dest_path: str) -> None:
    """
    객체를 로컬 파일로 다운로드.
    (운영 도중 디버깅용/백업용)
    """
    if settings.storage_mode == "local":
        src = _safe_local_path(key)
        _ensure_local_dir(dest_path)
        with open(src, "rb") as s, open(dest_path, "wb") as d:
            d.write(s.read())
    else:
        s3 = _s3_client()
        _ensure_local_dir(dest_path)
        s3.download_file(settings.s3_bucket, key, dest_path)


# ───────────────────── Delete ─────────────────────
def delete_object(key: str) -> None:
    """
    객체 삭제. (local/S3 자동 분기)
    """
    if settings.storage_mode == "local":
        path = _safe_local_path(key)
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
    else:
        s3 = _s3_client()
        try:
            s3.delete_object(Bucket=settings.s3_bucket, Key=key)
        except ClientError as e:
            # 존재하지 않아도 무시 (NoSuchKey 등)
            code = e.response.get("Error", {}).get("Code")
            if code not in ("NoSuchKey",):
                raise
