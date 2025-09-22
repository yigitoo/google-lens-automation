"""
Logging configuration and utilities for GoogleLens.

This module provides structured logging with JSON support, file rotation,
and integration with monitoring systems.
"""

import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Any, Dict, Optional
import structlog
from structlog.stdlib import LoggerFactory
from structlog.processors import JSONRenderer, TimeStamper, add_log_level
from structlog.types import Processor

from ..config.settings import get_settings


def setup_logging(
    level: Optional[str] = None,
    log_file: Optional[str] = None,
    enable_json: Optional[bool] = None,
    enable_console: bool = True,
    enable_file: bool = True,
) -> None:
    """
    Setup structured logging for the application.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Path to log file
        enable_json: Enable JSON logging format
        enable_console: Enable console logging
        enable_file: Enable file logging
    """
    settings = get_settings()

    # Use settings defaults if not provided
    level = level or settings.logging.level
    log_file = log_file or settings.logging.file
    enable_json = enable_json if enable_json is not None else settings.logging.enable_json

    # Configure structlog
    processors: list[Processor] = [
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
    ]

    if enable_json:
        processors.append(JSONRenderer())
    else:
        processors.append(
            structlog.dev.ConsoleRenderer(colors=True)
        )

    structlog.configure(
        processors=processors,
        context_class=dict,
        logger_factory=LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Configure standard library logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper()),
    )

    # Get the root logger
    root_logger = logging.getLogger()
    root_logger.handlers.clear()

    # Console handler
    if enable_console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(getattr(logging, level.upper()))
        root_logger.addHandler(console_handler)

    # File handler with rotation
    if enable_file and log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=settings.logging.max_size * 1024 * 1024,  # Convert MB to bytes
            backupCount=settings.logging.backup_count,
            encoding='utf-8'
        )
        file_handler.setLevel(getattr(logging, level.upper()))
        root_logger.addHandler(file_handler)

    # Set loggers for external libraries
    logging.getLogger("selenium").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)
    logging.getLogger("aiohttp").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """
    Get a structured logger instance.

    Args:
        name: Logger name (usually __name__)

    Returns:
        Structured logger instance
    """
    return structlog.get_logger(name)


class LoggerMixin:
    """Mixin class to add logging capabilities to any class."""

    @property
    def logger(self) -> structlog.stdlib.BoundLogger:
        """Get logger for this class."""
        return get_logger(self.__class__.__name__)


def log_execution_time(logger: Optional[structlog.stdlib.BoundLogger] = None):
    """
    Decorator to log function execution time.

    Args:
        logger: Logger instance to use (optional)
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            import time
            from functools import wraps

            @wraps(func)
            def inner(*args, **kwargs):
                start_time = time.time()
                try:
                    result = func(*args, **kwargs)
                    execution_time = time.time() - start_time

                    log = logger or get_logger(func.__module__)
                    log.info(
                        "Function executed successfully",
                        function=func.__name__,
                        execution_time=execution_time,
                        status="success"
                    )
                    return result
                except Exception as e:
                    execution_time = time.time() - start_time

                    log = logger or get_logger(func.__module__)
                    log.error(
                        "Function execution failed",
                        function=func.__name__,
                        execution_time=execution_time,
                        error=str(e),
                        error_type=type(e).__name__,
                        status="error"
                    )
                    raise
            return inner(*args, **kwargs)
        return wrapper
    return decorator


def log_async_execution_time(logger: Optional[structlog.stdlib.BoundLogger] = None):
    """
    Decorator to log async function execution time.

    Args:
        logger: Logger instance to use (optional)
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            import time
            from functools import wraps

            @wraps(func)
            async def inner(*args, **kwargs):
                start_time = time.time()
                try:
                    result = await func(*args, **kwargs)
                    execution_time = time.time() - start_time

                    log = logger or get_logger(func.__module__)
                    log.info(
                        "Async function executed successfully",
                        function=func.__name__,
                        execution_time=execution_time,
                        status="success"
                    )
                    return result
                except Exception as e:
                    execution_time = time.time() - start_time

                    log = logger or get_logger(func.__module__)
                    log.error(
                        "Async function execution failed",
                        function=func.__name__,
                        execution_time=execution_time,
                        error=str(e),
                        error_type=type(e).__name__,
                        status="error"
                    )
                    raise
            return await inner(*args, **kwargs)
        return wrapper
    return decorator


class PerformanceLogger:
    """Performance logging utility for tracking metrics."""

    def __init__(self, logger: Optional[structlog.stdlib.BoundLogger] = None):
        self.logger = logger or get_logger(__name__)
        self.metrics: Dict[str, Any] = {}

    def start_timer(self, name: str) -> None:
        """Start a performance timer."""
        import time
        self.metrics[name] = {"start": time.time()}

    def end_timer(self, name: str, additional_data: Optional[Dict[str, Any]] = None) -> float:
        """End a performance timer and log the result."""
        import time

        if name not in self.metrics:
            self.logger.warning(f"Timer '{name}' was not started")
            return 0.0

        end_time = time.time()
        start_time = self.metrics[name]["start"]
        duration = end_time - start_time

        log_data = {
            "timer_name": name,
            "duration": duration,
            "start_time": start_time,
            "end_time": end_time
        }

        if additional_data:
            log_data.update(additional_data)

        self.logger.info("Performance metric", **log_data)

        # Clean up
        del self.metrics[name]

        return duration

    def log_metric(self, name: str, value: Any, unit: Optional[str] = None) -> None:
        """Log a custom metric."""
        log_data = {"metric_name": name, "value": value}
        if unit:
            log_data["unit"] = unit

        self.logger.info("Custom metric", **log_data)


# Initialize logging on module import
setup_logging()
