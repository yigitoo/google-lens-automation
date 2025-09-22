"""
Configuration settings for GoogleLens application.

This module provides centralized configuration management using Pydantic settings
with environment variable support, validation, and type safety.
"""

import os
from pathlib import Path
from typing import List, Optional, Dict, Any
from pydantic import Field, validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """Database configuration settings."""

    model_config = SettingsConfigDict(env_prefix="DB_")

    url: str = Field(default="sqlite:///./google_lens_data.db", description="Database connection URL")
    echo: bool = Field(default=False, description="Enable SQLAlchemy echo mode")
    pool_size: int = Field(default=10, description="Database connection pool size")
    max_overflow: int = Field(default=20, description="Maximum database connection overflow")
    pool_timeout: int = Field(default=30, description="Database connection pool timeout")
    pool_recycle: int = Field(default=3600, description="Database connection pool recycle time")


class RedisSettings(BaseSettings):
    """Redis configuration settings."""

    model_config = SettingsConfigDict(env_prefix="REDIS_")

    url: str = Field(default="redis://localhost:6379/0", description="Redis connection URL")
    password: Optional[str] = Field(default=None, description="Redis password")
    db: int = Field(default=0, description="Redis database number")
    max_connections: int = Field(default=20, description="Maximum Redis connections")
    socket_timeout: int = Field(default=5, description="Redis socket timeout")
    socket_connect_timeout: int = Field(default=5, description="Redis socket connect timeout")


class ScrapingSettings(BaseSettings):
    """Scraping configuration settings."""

    model_config = SettingsConfigDict(env_prefix="SCRAPING_")

    headless: bool = Field(default=True, description="Run browser in headless mode")
    window_size: str = Field(default="1920,1080", description="Browser window size")
    user_agent: str = Field(
        default="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        description="Browser user agent"
    )
    timeout: int = Field(default=30, description="Request timeout in seconds")
    retry_attempts: int = Field(default=3, description="Number of retry attempts")
    retry_delay: float = Field(default=1.0, description="Delay between retries in seconds")
    rate_limit_requests: int = Field(default=10, description="Requests per rate limit window")
    rate_limit_window: int = Field(default=60, description="Rate limit window in seconds")
    max_workers: int = Field(default=3, description="Maximum concurrent workers")

    @validator('window_size')
    def validate_window_size(cls, v):
        if not v or ',' not in v:
            raise ValueError("Window size must be in format 'width,height'")
        try:
            width, height = map(int, v.split(','))
            if width <= 0 or height <= 0:
                raise ValueError("Window dimensions must be positive")
        except ValueError:
            raise ValueError("Window size must be valid integers")
        return v


class ImageProcessingSettings(BaseSettings):
    """Image processing configuration settings."""

    model_config = SettingsConfigDict(env_prefix="IMAGE_")

    enhance_images: bool = Field(default=True, description="Enable image enhancement")
    max_image_size_mb: int = Field(default=10, description="Maximum image size in MB")
    supported_formats: List[str] = Field(
        default=["jpg", "jpeg", "png", "webp", "bmp", "tiff"],
        description="Supported image formats"
    )
    quality: int = Field(default=85, description="Image quality (1-100)")
    resize_threshold: int = Field(default=2048, description="Image resize threshold in pixels")
    enable_ocr: bool = Field(default=True, description="Enable OCR processing")
    ocr_languages: List[str] = Field(
        default=["en", "tr"],
        description="OCR supported languages"
    )

    @validator('quality')
    def validate_quality(cls, v):
        if not 1 <= v <= 100:
            raise ValueError("Quality must be between 1 and 100")
        return v


class LoggingSettings(BaseSettings):
    """Logging configuration settings."""

    model_config = SettingsConfigDict(env_prefix="LOG_")

    level: str = Field(default="INFO", description="Logging level")
    format: str = Field(
        default="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        description="Log message format"
    )
    file: Optional[str] = Field(default=None, description="Log file path")
    max_size: int = Field(default=10, description="Maximum log file size in MB")
    backup_count: int = Field(default=5, description="Number of log file backups")
    enable_json: bool = Field(default=False, description="Enable JSON logging format")

    @validator('level')
    def validate_level(cls, v):
        valid_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        if v.upper() not in valid_levels:
            raise ValueError(f"Log level must be one of {valid_levels}")
        return v.upper()


class SecuritySettings(BaseSettings):
    """Security configuration settings."""

    model_config = SettingsConfigDict(env_prefix="SECURITY_")

    secret_key: str = Field(default="your-secret-key-change-in-production", description="Application secret key")
    algorithm: str = Field(default="HS256", description="JWT algorithm")
    access_token_expire_minutes: int = Field(default=30, description="Access token expiration time")
    refresh_token_expire_days: int = Field(default=7, description="Refresh token expiration time")
    bcrypt_rounds: int = Field(default=12, description="BCrypt rounds for password hashing")
    cors_origins: List[str] = Field(
        default=["http://localhost:3000", "http://localhost:8080"],
        description="Allowed CORS origins"
    )

    @validator('secret_key')
    def validate_secret_key(cls, v):
        if len(v) < 32:
            raise ValueError("Secret key must be at least 32 characters long")
        return v


class APISettings(BaseSettings):
    """API configuration settings."""

    model_config = SettingsConfigDict(env_prefix="API_")

    host: str = Field(default="0.0.0.0", description="API server host")
    port: int = Field(default=8000, description="API server port")
    workers: int = Field(default=1, description="Number of API workers")
    reload: bool = Field(default=False, description="Enable auto-reload")
    title: str = Field(default="GoogleLens API", description="API title")
    version: str = Field(default="2.0.0", description="API version")
    description: str = Field(default="Enterprise Google Lens API", description="API description")
    docs_url: str = Field(default="/docs", description="API documentation URL")
    redoc_url: str = Field(default="/redoc", description="API ReDoc URL")

    @validator('port')
    def validate_port(cls, v):
        if not 1 <= v <= 65535:
            raise ValueError("Port must be between 1 and 65535")
        return v


class CacheSettings(BaseSettings):
    """Cache configuration settings."""

    model_config = SettingsConfigDict(env_prefix="CACHE_")

    enabled: bool = Field(default=True, description="Enable caching")
    ttl: int = Field(default=3600, description="Cache TTL in seconds")
    max_size: int = Field(default=1000, description="Maximum cache entries")
    cleanup_interval: int = Field(default=300, description="Cache cleanup interval in seconds")
    directory: str = Field(default="./cache", description="Cache directory path")

    @validator('directory')
    def validate_directory(cls, v):
        path = Path(v)
        path.mkdir(parents=True, exist_ok=True)
        return str(path.absolute())


class MonitoringSettings(BaseSettings):
    """Monitoring configuration settings."""

    model_config = SettingsConfigDict(env_prefix="MONITORING_")

    enabled: bool = Field(default=True, description="Enable monitoring")
    metrics_port: int = Field(default=9090, description="Metrics server port")
    sentry_dsn: Optional[str] = Field(default=None, description="Sentry DSN for error tracking")
    health_check_interval: int = Field(default=30, description="Health check interval in seconds")
    enable_profiling: bool = Field(default=False, description="Enable performance profiling")


class Settings(BaseSettings):
    """Main application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )

    # Environment
    environment: str = Field(default="development", description="Application environment")
    debug: bool = Field(default=False, description="Enable debug mode")

    # Base paths
    base_dir: Path = Field(default=Path(__file__).parent.parent.parent, description="Base directory")
    data_dir: Path = Field(default=Path("./data"), description="Data directory")
    logs_dir: Path = Field(default=Path("./logs"), description="Logs directory")
    temp_dir: Path = Field(default=Path("./temp"), description="Temporary directory")

    # Sub-settings
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    scraping: ScrapingSettings = Field(default_factory=ScrapingSettings)
    image_processing: ImageProcessingSettings = Field(default_factory=ImageProcessingSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    api: APISettings = Field(default_factory=APISettings)
    cache: CacheSettings = Field(default_factory=CacheSettings)
    monitoring: MonitoringSettings = Field(default_factory=MonitoringSettings)

    @validator('environment')
    def validate_environment(cls, v):
        valid_envs = ['development', 'testing', 'staging', 'production']
        if v not in valid_envs:
            raise ValueError(f"Environment must be one of {valid_envs}")
        return v

    @validator('base_dir', 'data_dir', 'logs_dir', 'temp_dir', pre=True)
    def create_directories(cls, v):
        path = Path(v)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.environment == "production"

    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.environment == "development"

    def is_testing(self) -> bool:
        """Check if running in testing environment."""
        return self.environment == "testing"


# Global settings instance
settings = Settings()


def get_settings() -> Settings:
    """Get the global settings instance."""
    return settings


def reload_settings() -> Settings:
    """Reload settings from environment."""
    global settings
    settings = Settings()
    return settings
