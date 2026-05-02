"""
SQLAlchemy ORM models for persistent data storage.
Supports async operations with aiosqlite backend.
"""

from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, create_engine
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

Base = declarative_base()


class User(Base):
    """User model."""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    measurements = relationship("MeasurementRecord", back_populates="user", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<User(id={self.id}, name={self.name})>"


class MeasurementRecord(Base):
    """PPG measurement record metadata."""
    __tablename__ = "measurement_records"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    start_ts_ms = Column(Integer, nullable=False)  # Unix timestamp in ms
    end_ts_ms = Column(Integer, nullable=False)    # Unix timestamp in ms
    sample_rate = Column(Integer, default=50)       # Sampling rate in Hz
    point_count = Column(Integer, nullable=False)   # Number of data points
    file_path = Column(String, nullable=False)      # Path to CSV file
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="measurements")
    
    def __repr__(self):
        return (f"<MeasurementRecord(id={self.id}, user_id={self.user_id}, "
                f"points={self.point_count}, created_at={self.created_at})>")
    
    @property
    def duration_ms(self):
        """Calculate measurement duration in milliseconds."""
        return self.end_ts_ms - self.start_ts_ms
    
    @property
    def duration_sec(self):
        """Calculate measurement duration in seconds."""
        return self.duration_ms / 1000.0


# Async database session setup
async_engine = None
async_session_local = None


async def init_db(database_url: str) -> None:
    """
    Initialize database and create tables.
    
    Args:
        database_url: Async database URL (e.g., 'sqlite+aiosqlite:///./data/heart_rate.db')
    """
    global async_engine, async_session_local
    
    async_engine = create_async_engine(
        database_url,
        echo=False,  # Set to True for SQL logging
        future=True
    )
    
    async_session_local = async_sessionmaker(
        async_engine,
        class_=AsyncSession,
        expire_on_commit=False
    )
    
    # Create all tables
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    logger.info(f"Database initialized: {database_url}")


async def get_session() -> AsyncSession:
    """
    Get an async database session.
    
    Yields:
        AsyncSession: Database session for querying/mutation
    """
    if async_session_local is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    
    async with async_session_local() as session:
        yield session


async def close_db() -> None:
    """Close database connections."""
    global async_engine
    if async_engine:
        await async_engine.dispose()
        logger.info("Database connections closed")
