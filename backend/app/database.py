from sqlalchemy import event
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from app.config import get_database_connect_args, settings

is_sqlite = "sqlite" in settings.DATABASE_URL

engine_kwargs = {
    "echo": False,
    "future": True,
    "pool_pre_ping": True,
    "connect_args": get_database_connect_args(),
}
if not is_sqlite:
    engine_kwargs.update({
        "pool_size": 5,
        "max_overflow": 10,
        "pool_recycle": 300,
    })

engine = create_async_engine(settings.DATABASE_URL, **engine_kwargs)

if is_sqlite:
    @event.listens_for(engine.sync_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

Base = declarative_base()


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db(auto_create: bool | None = None):
    """
    Initialize database connection and optionally create missing tables in dev mode.
    In production PostgreSQL deployments, run `alembic upgrade head` instead of auto-create.
    """
    # Ensure ORM models are imported and registered on Base.metadata
    from app.models import db_models  # noqa: F401

    should_create = settings.AUTO_CREATE_SCHEMA if auto_create is None else auto_create
    if should_create:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    # Seed default organization/project and reference plasmids if tables are empty
    from app.services.db_service import DbService
    async with AsyncSessionLocal() as session:
        try:
            await DbService.seed_initial_data(session)
        except Exception as e:
            print(f"Database seed notice: {e}")
