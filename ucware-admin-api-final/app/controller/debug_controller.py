# app/controller/debug_controller.py
from fastapi import APIRouter, HTTPException, Query
from starlette.responses import FileResponse
import os
import mimetypes

from app.config.settings import settings
from app.infra.s3 import local_abs_path

router = APIRouter(prefix="/debug", tags=["debug"])

@router.get("/local-download")
async def local_download(
    key: str = Query(..., description="스토리지 키 (예: user/<uid>/summaries/<sid>/main.md)")
):
    """
    dev(local)에서만 동작하는 파일 다운로드 엔드포인트.
    - settings.storage_mode != 'local'이면 404
    - path traversal 방지: infra.s3.local_abs_path 재사용
    - Content-Disposition 설정
    """
    if settings.storage_mode != "local":
        raise HTTPException(404, "Not available in this mode")

    abs_path = local_abs_path(key)  # ✅ 보안 포함된 안전 경로 계산
    if not os.path.exists(abs_path) or not os.path.isfile(abs_path):
        raise HTTPException(404, "File not found")

    mime, _ = mimetypes.guess_type(abs_path)
    if not mime:
        mime = "application/octet-stream"  # 더 일반적인 기본값

    filename = os.path.basename(abs_path)
    return FileResponse(
        abs_path,
        media_type=mime,
        filename=filename,
    )
