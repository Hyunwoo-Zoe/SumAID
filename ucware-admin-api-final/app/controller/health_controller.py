from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
import os, uuid, boto3, botocore
from botocore.client import Config

from app.infra.db import AsyncSessionLocal
from app.config.settings import settings
from app.infra.s3 import local_abs_path

router = APIRouter(prefix="/system", tags=["system"])

@router.get("/health")
async def health():
    details = {
        "db": False,
        "storage": False,
        "env": settings.env,
        "storage_mode": settings.storage_mode,
    }

    # 1) DB 체크
    try:
        async with AsyncSessionLocal() as s:  # type: AsyncSession
            await s.execute(text("SELECT 1"))
        details["db"] = True
    except Exception as e:
        details["db_error"] = str(e)

    # 2) 스토리지 체크
    try:
        if settings.storage_mode == "local":
            key = f"health/{uuid.uuid4().hex}.txt"
            path = local_abs_path(key)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write("ok")
            os.remove(path)
            details["storage"] = True
        else:
            s3 = boto3.client(
                "s3",
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
                region_name=settings.s3_region,
                endpoint_url=settings.s3_endpoint,
                config=Config(signature_version="s3v4"),   # ✅ 명시
            )
            s3.head_bucket(Bucket=settings.s3_bucket)
            details["storage"] = True
    except botocore.exceptions.ClientError as e:
        err = e.response.get("Error", {})
        details["storage_error"] = f'{err.get("Code")}: {err.get("Message")}'
    except Exception as e:
        details["storage_error"] = str(e)

    details["ok"] = bool(details["db"] and details["storage"])
    return details
