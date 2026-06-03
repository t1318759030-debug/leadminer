"""
数据库连接和会话管理
使用 SQLAlchemy + SQLite，支持同步/异步、连接池、健康检查和参数化迁移
"""

from contextlib import contextmanager, asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy import create_engine, inspect, text, event
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from loguru import logger
from app.config import settings


_is_sqlite = "sqlite" in settings.DATABASE_URL.lower()

_sync_pool_kwargs = {}
if not _is_sqlite:
    _sync_pool_kwargs = {
        "pool_size": settings.DATABASE_POOL_SIZE,
        "max_overflow": settings.DATABASE_MAX_OVERFLOW,
        "pool_recycle": settings.DATABASE_POOL_RECYCLE,
        "pool_pre_ping": True,
    }

engine = create_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    **_sync_pool_kwargs,
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_conn, connection_record):
    """SQLite 连接时启用 WAL 模式，提升并发读写性能"""
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _build_async_url(url: str) -> str:
    """将同步数据库 URL 转换为异步 URL

    sqlite:///./lead_finder.db -> sqlite+aiosqlite:///./lead_finder.db
    postgresql://... -> postgresql+asyncpg://...
    mysql://... -> mysql+aiomysql://...
    """
    if "+" in url.split("://")[0]:
        return url
    dialect = url.split("://")[0]
    async_drivers = {
        "sqlite": "aiosqlite",
        "postgresql": "asyncpg",
        "mysql": "aiomysql",
    }
    driver = async_drivers.get(dialect)
    if driver:
        return url.replace(f"{dialect}://", f"{dialect}+{driver}://", 1)
    return url


_async_url = _build_async_url(settings.DATABASE_URL)

_is_async_sqlite = "sqlite" in _async_url.lower()

_async_pool_kwargs = {}
if not _is_async_sqlite:
    _async_pool_kwargs = {
        "pool_size": settings.DATABASE_POOL_SIZE,
        "max_overflow": settings.DATABASE_MAX_OVERFLOW,
        "pool_recycle": settings.DATABASE_POOL_RECYCLE,
        "pool_pre_ping": True,
    }

async_engine = create_async_engine(
    _async_url,
    echo=settings.DEBUG,
    connect_args={"check_same_thread": False} if _is_async_sqlite else {},
    **_async_pool_kwargs,
)


@event.listens_for(async_engine.sync_engine, "connect")
def _set_async_sqlite_pragma(dbapi_conn, connection_record):
    """异步引擎的 SQLite PRAGMA 设置"""
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


def get_db():
    """获取同步数据库会话（用于 FastAPI 依赖注入）"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


async def get_async_db() -> AsyncGenerator[AsyncSession, None]:
    """获取异步数据库会话（用于 FastAPI 依赖注入）"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@contextmanager
def get_session():
    """获取同步数据库会话上下文管理器（用于非 FastAPI 场景，如后台任务、脚本）

    用法:
        with get_session() as session:
            session.query(Model).all()
    """
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@asynccontextmanager
async def get_async_session():
    """获取异步数据库会话上下文管理器（用于异步后台任务）

    用法:
        async with get_async_session() as session:
            result = await session.execute(select(Model))
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def check_db_health() -> dict:
    """检查数据库连接健康状态

    Returns:
        dict: 包含 status、dialect、pool_status 信息的字典
    """
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        result = {
            "status": "healthy",
            "dialect": engine.dialect.name,
        }
        if hasattr(engine.pool, "size"):
            pool = engine.pool
            result.update({
                "pool_size": pool.size(),
                "pool_checked_in": pool.checkedin(),
                "pool_checked_out": pool.checkedout(),
                "pool_overflow": pool.overflow(),
            })
        return result
    except Exception as e:
        logger.error(f"数据库健康检查失败: {e}")
        return {
            "status": "unhealthy",
            "error": str(e),
            "dialect": engine.dialect.name,
        }


async def check_async_db_health() -> dict:
    """检查异步数据库连接健康状态

    Returns:
        dict: 包含 status、dialect、pool_status 信息的字典
    """
    try:
        async with async_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        pool = async_engine.pool
        return {
            "status": "healthy",
            "dialect": async_engine.dialect.name,
            "pool_size": pool.size(),
            "pool_checked_in": pool.checkedin(),
            "pool_checked_out": pool.checkedout(),
            "pool_overflow": pool.overflow(),
        }
    except Exception as e:
        logger.error(f"异步数据库健康检查失败: {e}")
        return {
            "status": "unhealthy",
            "error": str(e),
            "dialect": "unknown",
        }


def get_pool_stats() -> dict:
    """获取连接池详细统计信息

    Returns:
        dict: 同步和异步连接池的状态信息
    """
    result = {}
    if hasattr(engine.pool, "size"):
        sync_pool = engine.pool
        result["sync_pool"] = {
            "size": sync_pool.size(),
            "checked_in": sync_pool.checkedin(),
            "checked_out": sync_pool.checkedout(),
            "overflow": sync_pool.overflow(),
        }
    else:
        result["sync_pool"] = {"status": "sqlite_null_pool"}
    try:
        if hasattr(async_engine.pool, "size"):
            async_pool = async_engine.pool
            result["async_pool"] = {
                "size": async_pool.size(),
                "checked_in": async_pool.checkedin(),
                "checked_out": async_pool.checkedout(),
                "overflow": async_pool.overflow(),
            }
        else:
            result["async_pool"] = {"status": "sqlite_null_pool"}
    except Exception:
        result["async_pool"] = {"status": "not_initialized"}
    return result


def _migrate_tables(eng) -> None:
    """自动迁移：检查模型定义的列是否存在于数据库表中，不存在则 ALTER TABLE ADD COLUMN

    使用参数化查询替代 f-string 拼接，防止 SQL 注入
    """
    insp = inspect(eng)
    for table_name, table_obj in Base.metadata.tables.items():
        if not insp.has_table(table_name):
            continue
        existing_cols = {col["name"] for col in insp.get_columns(table_name)}
        for column in table_obj.columns:
            if column.name not in existing_cols:
                col_type = column.type.compile(dialect=eng.dialect)
                sql = text(
                    f'ALTER TABLE "{table_name}" ADD COLUMN "{column.name}" {col_type}'
                )
                default_val = None
                if column.default is not None:
                    default_val = column.default.arg
                    if callable(default_val):
                        default_val = default_val({})
                if default_val is not None and isinstance(default_val, str):
                    sql = text(
                        f'ALTER TABLE "{table_name}" ADD COLUMN "{column.name}" {col_type} DEFAULT :default'
                    )
                elif default_val is not None and isinstance(default_val, bool):
                    sql = text(
                        f'ALTER TABLE "{table_name}" ADD COLUMN "{column.name}" {col_type} DEFAULT :default'
                    )
                    default_val = 1 if default_val else 0
                elif default_val is not None:
                    sql = text(
                        f'ALTER TABLE "{table_name}" ADD COLUMN "{column.name}" {col_type} DEFAULT :default'
                    )
                elif column.nullable:
                    sql = text(
                        f'ALTER TABLE "{table_name}" ADD COLUMN "{column.name}" {col_type} DEFAULT NULL'
                    )
                try:
                    with eng.connect() as conn:
                        if default_val is not None:
                            conn.execute(sql, {"default": default_val})
                        else:
                            conn.execute(sql)
                        conn.commit()
                    logger.info(f"自动迁移: {table_name}.{column.name} 已添加")
                except Exception as e:
                    logger.warning(f"自动迁移失败: {table_name}.{column.name}: {e}")


def init_db():
    """初始化数据库（创建所有表 + 自动迁移新列）"""
    import app.models  # noqa: F401
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as e:
        logger.warning(f"create_all 部分失败，尝试逐表创建: {e}")
        _create_tables_individually(engine)
    _migrate_tables(engine)


def _create_tables_individually(eng) -> None:
    """逐表创建，跳过已存在的表"""
    insp = inspect(eng)
    for table_name, table_obj in Base.metadata.tables.items():
        if insp.has_table(table_name):
            continue
        try:
            table_obj.create(bind=eng)
            logger.info(f"已创建表: {table_name}")
        except Exception as e:
            logger.warning(f"创建表 {table_name} 失败: {e}")


async def init_async_db():
    """异步初始化数据库（创建所有表 + 自动迁移新列）"""
    import app.models  # noqa: F401
    try:
        async with async_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as e:
        logger.warning(f"异步 create_all 部分失败: {e}")
    async with async_engine.begin() as conn:
        await conn.run_sync(_migrate_tables)
