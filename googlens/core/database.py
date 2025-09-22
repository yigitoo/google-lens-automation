"""
Database management and connection handling for GoogleLens.

This module provides database connection management, session handling,
and utility functions for database operations.
"""

import os
from contextlib import contextmanager
from typing import Optional, Generator, Any, Dict, List
from sqlalchemy import create_engine, text, event
from sqlalchemy.orm import sessionmaker, Session, scoped_session
from sqlalchemy.pool import QueuePool
from sqlalchemy.exc import SQLAlchemyError, OperationalError
import alembic
from alembic.config import Config
from alembic import command
import logging

from ..config.settings import get_settings
from ..utils.logging import get_logger, LoggerMixin
from ..models.scraped_data import Base


class DatabaseManager(LoggerMixin):
    """
    Database manager for handling connections, sessions, and migrations.

    This class provides a centralized way to manage database connections,
    handle sessions, and perform database operations with proper error handling
    and connection pooling.
    """

    def __init__(self, database_url: Optional[str] = None):
        """
        Initialize the database manager.

        Args:
            database_url: Database connection URL (optional, uses settings if not provided)
        """
        self.settings = get_settings()
        self.database_url = database_url or self.settings.database.url
        self.engine = None
        self.SessionLocal = None
        self._setup_engine()
        self._setup_session_factory()

    def _setup_engine(self) -> None:
        """Setup the SQLAlchemy engine with connection pooling."""
        try:
            # Engine configuration
            engine_kwargs = {
                'poolclass': QueuePool,
                'pool_size': self.settings.database.pool_size,
                'max_overflow': self.settings.database.max_overflow,
                'pool_timeout': self.settings.database.pool_timeout,
                'pool_recycle': self.settings.database.pool_recycle,
                'echo': self.settings.database.echo,
            }

            # Add SSL configuration for PostgreSQL
            if 'postgresql' in self.database_url:
                engine_kwargs.update({
                    'connect_args': {
                        'sslmode': 'require' if self.settings.is_production() else 'prefer'
                    }
                })

            self.engine = create_engine(self.database_url, **engine_kwargs)

            # Add event listeners for connection management
            self._setup_engine_events()

            self.logger.info(
                "Database engine created successfully",
                database_url=self._mask_database_url(),
                pool_size=self.settings.database.pool_size,
                max_overflow=self.settings.database.max_overflow
            )

        except Exception as e:
            self.logger.error(
                "Failed to create database engine",
                error=str(e),
                database_url=self._mask_database_url()
            )
            raise

    def _setup_engine_events(self) -> None:
        """Setup engine event listeners for monitoring and debugging."""

        @event.listens_for(self.engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            """Set SQLite pragmas for better performance."""
            if 'sqlite' in self.database_url:
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA synchronous=NORMAL")
                cursor.execute("PRAGMA cache_size=10000")
                cursor.execute("PRAGMA temp_store=MEMORY")
                cursor.close()

        @event.listens_for(self.engine, "checkout")
        def receive_checkout(dbapi_connection, connection_record, connection_proxy):
            """Log connection checkout events."""
            self.logger.debug("Database connection checked out")

        @event.listens_for(self.engine, "checkin")
        def receive_checkin(dbapi_connection, connection_record):
            """Log connection checkin events."""
            self.logger.debug("Database connection checked in")

    def _setup_session_factory(self) -> None:
        """Setup the session factory for database sessions."""
        try:
            self.SessionLocal = sessionmaker(
                autocommit=False,
                autoflush=False,
                bind=self.engine
            )

            # Create scoped session for thread safety
            self.Session = scoped_session(self.SessionLocal)

            self.logger.info("Database session factory created successfully")

        except Exception as e:
            self.logger.error("Failed to create session factory", error=str(e))
            raise

    def _mask_database_url(self) -> str:
        """Mask sensitive information in database URL for logging."""
        if not self.database_url:
            return "None"

        # Mask passwords in database URLs
        if '@' in self.database_url:
            parts = self.database_url.split('@')
            if len(parts) == 2:
                auth_part = parts[0]
                if ':' in auth_part:
                    protocol_user = auth_part.split(':')[0]
                    return f"{protocol_user}:***@{parts[1]}"

        return self.database_url

    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """
        Get a database session with automatic cleanup.

        Yields:
            Database session

        Example:
            with db_manager.get_session() as session:
                result = session.query(ScrapedData).all()
        """
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            self.logger.error("Database session error", error=str(e))
            raise
        finally:
            session.close()

    def create_tables(self) -> None:
        """Create all database tables."""
        try:
            Base.metadata.create_all(bind=self.engine)
            self.logger.info("Database tables created successfully")
        except Exception as e:
            self.logger.error("Failed to create database tables", error=str(e))
            raise

    def drop_tables(self) -> None:
        """Drop all database tables."""
        try:
            Base.metadata.drop_all(bind=self.engine)
            self.logger.info("Database tables dropped successfully")
        except Exception as e:
            self.logger.error("Failed to drop database tables", error=str(e))
            raise

    def check_connection(self) -> bool:
        """
        Check if database connection is working.

        Returns:
            True if connection is successful, False otherwise
        """
        try:
            with self.get_session() as session:
                session.execute(text("SELECT 1"))
            return True
        except Exception as e:
            self.logger.error("Database connection check failed", error=str(e))
            return False

    def get_database_info(self) -> Dict[str, Any]:
        """
        Get database information and statistics.

        Returns:
            Dictionary containing database information
        """
        try:
            with self.get_session() as session:
                # Get database version
                if 'sqlite' in self.database_url:
                    version_result = session.execute(text("SELECT sqlite_version()"))
                    version = version_result.scalar()
                elif 'postgresql' in self.database_url:
                    version_result = session.execute(text("SELECT version()"))
                    version = version_result.scalar()
                else:
                    version = "Unknown"

                # Get table counts
                table_counts = {}
                for table_name in Base.metadata.tables.keys():
                    count_result = session.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
                    table_counts[table_name] = count_result.scalar()

                # Get database size (PostgreSQL only)
                db_size = None
                if 'postgresql' in self.database_url:
                    size_result = session.execute(text(
                        "SELECT pg_size_pretty(pg_database_size(current_database()))"
                    ))
                    db_size = size_result.scalar()

                return {
                    'version': version,
                    'table_counts': table_counts,
                    'database_size': db_size,
                    'connection_pool_size': self.engine.pool.size(),
                    'checked_in_connections': self.engine.pool.checkedin(),
                    'checked_out_connections': self.engine.pool.checkedout(),
                    'overflow_connections': self.engine.pool.overflow(),
                }

        except Exception as e:
            self.logger.error("Failed to get database info", error=str(e))
            return {'error': str(e)}

    def run_migrations(self, revision: str = "head") -> bool:
        """
        Run database migrations using Alembic.

        Args:
            revision: Migration revision to run (default: "head")

        Returns:
            True if migrations were successful, False otherwise
        """
        try:
            # Create Alembic configuration
            alembic_cfg = Config()
            alembic_cfg.set_main_option("script_location", "alembic")
            alembic_cfg.set_main_option("sqlalchemy.url", self.database_url)

            # Run migration
            command.upgrade(alembic_cfg, revision)

            self.logger.info(f"Database migrations completed successfully to revision: {revision}")
            return True

        except Exception as e:
            self.logger.error("Failed to run database migrations", error=str(e))
            return False

    def create_migration(self, message: str) -> bool:
        """
        Create a new migration using Alembic.

        Args:
            message: Migration message

        Returns:
            True if migration was created successfully, False otherwise
        """
        try:
            # Create Alembic configuration
            alembic_cfg = Config()
            alembic_cfg.set_main_option("script_location", "alembic")
            alembic_cfg.set_main_option("sqlalchemy.url", self.database_url)

            # Create migration
            command.revision(alembic_cfg, message=message, autogenerate=True)

            self.logger.info(f"Migration created successfully: {message}")
            return True

        except Exception as e:
            self.logger.error("Failed to create migration", error=str(e))
            return False

    def backup_database(self, backup_path: str) -> bool:
        """
        Create a database backup.

        Args:
            backup_path: Path where to save the backup

        Returns:
            True if backup was successful, False otherwise
        """
        try:
            if 'sqlite' in self.database_url:
                import shutil
                shutil.copy2(self.database_url.replace('sqlite:///', ''), backup_path)
            elif 'postgresql' in self.database_url:
                import subprocess
                # Extract connection details from URL
                # This is a simplified version - in production, use proper parsing
                subprocess.run([
                    'pg_dump', '-f', backup_path, self.database_url
                ], check=True)

            self.logger.info(f"Database backup created successfully: {backup_path}")
            return True

        except Exception as e:
            self.logger.error("Failed to create database backup", error=str(e))
            return False

    def optimize_database(self) -> bool:
        """
        Optimize database performance.

        Returns:
            True if optimization was successful, False otherwise
        """
        try:
            with self.get_session() as session:
                if 'sqlite' in self.database_url:
                    # SQLite optimization
                    session.execute(text("VACUUM"))
                    session.execute(text("ANALYZE"))
                elif 'postgresql' in self.database_url:
                    # PostgreSQL optimization
                    session.execute(text("VACUUM ANALYZE"))

            self.logger.info("Database optimization completed successfully")
            return True

        except Exception as e:
            self.logger.error("Failed to optimize database", error=str(e))
            return False

    def close(self) -> None:
        """Close database connections and cleanup resources."""
        try:
            if self.engine:
                self.engine.dispose()
            self.logger.info("Database connections closed successfully")
        except Exception as e:
            self.logger.error("Error closing database connections", error=str(e))

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()


# Global database manager instance
_db_manager: Optional[DatabaseManager] = None


def get_database_manager() -> DatabaseManager:
    """
    Get the global database manager instance.

    Returns:
        Database manager instance
    """
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager()
    return _db_manager


def close_database_manager() -> None:
    """Close the global database manager."""
    global _db_manager
    if _db_manager:
        _db_manager.close()
        _db_manager = None


# Database session dependency for FastAPI
def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency for database sessions.

    Yields:
        Database session
    """
    db_manager = get_database_manager()
    with db_manager.get_session() as session:
        yield session
