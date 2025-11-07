# scripts/bootstrap_admin.py
import asyncio
import sys
from sqlalchemy import select
from app.infra.db import AsyncSessionLocal, engine
from app.domain.models import Base, User, Role, Status

USAGE = "Usage: python scripts/bootstrap_admin.py <email>"

async def main():
    if len(sys.argv) != 2:
        print(USAGE)
        sys.exit(1)
    email = sys.argv[1]

    # dev에서 테이블이 없다면 생성 보장
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        user = await session.scalar(select(User).where(User.email == email))
        if not user:
            print(f"[!] No such user: {email}")
            sys.exit(2)

        user.role = Role.admin
        user.status = Status.active
        await session.commit()
        print(f"[OK] Promoted to admin: {email} (id={user.id})")

if __name__ == "__main__":
    asyncio.run(main())
