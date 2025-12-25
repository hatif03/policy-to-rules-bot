"""
Database connection management using SQLAlchemy async engine.
Provides connection pooling and session management.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
    AsyncEngine,
)
from sqlalchemy.pool import NullPool

from config import settings, get_logger

logger = get_logger(__name__)


class DatabaseSessionManager:
    """
    Manages database connections and sessions.
    Implements the singleton pattern for the async engine.
    """

    def __init__(self) -> None:
        self._engine: AsyncEngine | None = None
        self._sessionmaker: async_sessionmaker[AsyncSession] | None = None

    def init(self, database_url: str | None = None) -> None:
        """
        Initialize the database engine and session factory.

        Args:
            database_url: Optional database URL (defaults to settings)
        """
        if self._engine is not None:
            logger.warning("Database engine already initialized")
            return

        url = database_url or settings.database_url
        
        logger.info(
            "Initializing database connection",
            host=settings.database_host,
            port=settings.database_port,
            database=settings.database_name,
        )

        # Create async engine with connection pooling
        self._engine = create_async_engine(
            url,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
            pool_pre_ping=True,  # Verify connections before use
            pool_recycle=3600,  # Recycle connections after 1 hour
            echo=settings.debug and settings.log_level == "DEBUG",
        )

        # Create session factory
        self._sessionmaker = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )

        logger.info("Database connection initialized successfully")

    async def close(self) -> None:
        """
        Close the database engine and all connections.
        """
        if self._engine is None:
            logger.warning("Database engine not initialized")
            return

        logger.info("Closing database connections")
        await self._engine.dispose()
        self._engine = None
        self._sessionmaker = None
        logger.info("Database connections closed")

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        """
        Provide a transactional scope around a series of operations.

        Yields:
            AsyncSession instance

        Raises:
            RuntimeError: If database is not initialized
        """
        if self._sessionmaker is None:
            raise RuntimeError("Database not initialized. Call init() first.")

        session = self._sessionmaker()
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

    @asynccontextmanager
    async def readonly_session(self) -> AsyncGenerator[AsyncSession, None]:
        """
        Provide a read-only session (no commit).

        Yields:
            AsyncSession instance for read-only operations
        """
        if self._sessionmaker is None:
            raise RuntimeError("Database not initialized. Call init() first.")

        session = self._sessionmaker()
        try:
            yield session
        finally:
            await session.close()

    @property
    def engine(self) -> AsyncEngine:
        """Get the database engine."""
        if self._engine is None:
            raise RuntimeError("Database not initialized. Call init() first.")
        return self._engine

    @property
    def is_initialized(self) -> bool:
        """Check if the database is initialized."""
        return self._engine is not None


# Global database session manager instance
db_manager = DatabaseSessionManager()


async def init_db(database_url: str | None = None) -> None:
    """
    Initialize the database connection.

    Args:
        database_url: Optional database URL (defaults to settings)
    """
    db_manager.init(database_url)


async def close_db() -> None:
    """
    Close the database connection.
    """
    await db_manager.close()


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency for getting a database session.

    Yields:
        AsyncSession instance

    Example:
        @app.get("/items")
        async def get_items(db: AsyncSession = Depends(get_db_session)):
            result = await db.execute(select(Item))
            return result.scalars().all()
    """
    async with db_manager.session() as session:
        yield session


async def check_database_health() -> tuple[bool, str | None]:
    """
    Check database connectivity for health checks.

    Returns:
        Tuple of (is_healthy, error_message)
    """
    if not db_manager.is_initialized:
        return False, "Database not initialized"

    try:
        async with db_manager.readonly_session() as session:
            # Execute a simple query to check connectivity
            from sqlalchemy import text
            await session.execute(text("SELECT 1"))
        return True, None
    except Exception as e:
        logger.error("Database health check failed", error=str(e))
        return False, str(e)

