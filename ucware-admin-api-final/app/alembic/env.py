from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool
from alembic import context

# 이 프로젝트의 모델 메타데이터
from app.domain.models import Base  # noqa: F401
from app.config.settings import settings

# Alembic Config 객체
config = context.config

# 로깅 설정
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


# ─── async URL → sync URL 변환 (중요) ───
def to_sync_url(url: str) -> str:
    """
    Alembic은 동기 DB 드라이버만 사용한다.
    - dev(SQLite):  sqlite+aiosqlite  -> sqlite
    - prod(Postgres): postgresql+asyncpg -> postgresql
    """
    if url.startswith("sqlite+aiosqlite"):
        return url.replace("sqlite+aiosqlite", "sqlite", 1)
    if url.startswith("postgresql+asyncpg"):
        return url.replace("postgresql+asyncpg", "postgresql", 1)
    return url


def run_migrations_offline() -> None:
    url = to_sync_url(settings.db_url)  # ← 변경
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # ini의 sqlalchemy.url 대신 settings.db_url 사용
    configuration = config.get_section(config.config_ini_section) or {}
    configuration["sqlalchemy.url"] = to_sync_url(settings.db_url)  # ← 변경

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        future=True,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
