"""Run database migrations."""
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from config import settings
from database.models import Base

async def run_migrations():
    """Create all database tables."""
    engine = create_async_engine(settings.database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
    print("✅ Database tables created!")

if __name__ == "__main__":
    asyncio.run(run_migrations())











