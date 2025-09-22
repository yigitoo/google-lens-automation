"""
FastAPI server for GoogleLens API.

This module provides a RESTful API server with comprehensive endpoints
for image scraping, data management, and analysis.
"""

import os
import time
from contextlib import asynccontextmanager
from typing import List, Optional, Dict, Any
from pathlib import Path

from fastapi import FastAPI, HTTPException, Depends, status, Request, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import uvicorn
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration

from ..config.settings import get_settings
from ..utils.logging import get_logger, log_async_execution_time
from ..core.database import get_database_manager, get_db
from ..models.scraped_data import (
    ScrapedData, ScrapedDataCreate, ScrapedDataUpdate, ScrapedDataResponse,
    Description, Link, SimilarImage, AnalysisResult
)
from ..services.image_processor import ImageProcessor
from ..services.text_extractor import TextExtractor
from ..services.link_extractor import LinkExtractor

# Initialize logging
logger = get_logger(__name__)

# Initialize settings
settings = get_settings()

# Initialize Sentry for error tracking
if settings.monitoring.sentry_dsn:
    sentry_sdk.init(
        dsn=settings.monitoring.sentry_dsn,
        integrations=[FastApiIntegration()],
        traces_sample_rate=0.1,
        environment=settings.environment,
    )

# Prometheus metrics
REQUEST_COUNT = Counter(
    'http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)

REQUEST_DURATION = Histogram(
    'http_request_duration_seconds',
    'HTTP request duration in seconds',
    ['method', 'endpoint']
)

SCRAPING_DURATION = Histogram(
    'scraping_duration_seconds',
    'Image scraping duration in seconds',
    ['status']
)

# Security
security = HTTPBearer(auto_error=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info("Starting GoogleLens API server")

    # Initialize database
    db_manager = get_database_manager()
    if not db_manager.check_connection():
        logger.error("Database connection failed")
        raise RuntimeError("Database connection failed")

    # Create tables if they don't exist
    db_manager.create_tables()

    logger.info("GoogleLens API server started successfully")

    yield

    # Shutdown
    logger.info("Shutting down GoogleLens API server")
    db_manager.close()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""

    app = FastAPI(
        title=settings.api.title,
        version=settings.api.version,
        description=settings.api.description,
        docs_url=settings.api.docs_url if not settings.is_production() else None,
        redoc_url=settings.api.redoc_url if not settings.is_production() else None,
        lifespan=lifespan,
    )

    # Add middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.security.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_middleware(GZipMiddleware, minimum_size=1000)

    # Add custom middleware for monitoring
    @app.middleware("http")
    async def monitoring_middleware(request: Request, call_next):
        start_time = time.time()

        response = await call_next(request)

        duration = time.time() - start_time

        # Record metrics
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=request.url.path,
            status=response.status_code
        ).inc()

        REQUEST_DURATION.labels(
            method=request.method,
            endpoint=request.url.path
        ).observe(duration)

        # Add custom headers
        response.headers["X-Process-Time"] = str(duration)

        return response

    # Mount static files
    static_dir = Path(__file__).parent.parent / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    return app


# Create the application
app = create_app()


# Dependency functions
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current user from JWT token."""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # TODO: Implement JWT token validation
    # For now, just check if token exists
    if not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {"user_id": "test_user", "username": "test"}


# Health check endpoint
@app.get("/health")
async def health_check():
    """Health check endpoint."""
    db_manager = get_database_manager()
    db_healthy = db_manager.check_connection()

    return {
        "status": "healthy" if db_healthy else "unhealthy",
        "database": "connected" if db_healthy else "disconnected",
        "timestamp": time.time(),
        "version": settings.api.version,
    }


# Metrics endpoint
@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return JSONResponse(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


# Image scraping endpoints
@app.post("/api/v1/scrape", response_model=ScrapedDataResponse)
@log_async_execution_time()
async def scrape_image(
    image_path: str,
    enhanced: bool = False,
    background_tasks: BackgroundTasks = None,
    current_user: Dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Scrape an image using Google Lens.

    Args:
        image_path: Path to the image file
        enhanced: Whether to use enhanced scraping features
        background_tasks: Background tasks for async processing
        current_user: Current authenticated user
        db: Database session

    Returns:
        Scraped data response
    """
    start_time = time.time()

    try:
        # Validate image path
        if not os.path.exists(image_path):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Image file not found: {image_path}"
            )

        # Check file size
        file_size = os.path.getsize(image_path)
        if file_size > settings.image_processing.max_image_size_mb * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Image file too large: {file_size} bytes"
            )

        # Create scraped data record
        scraped_data = ScrapedData(
            image_path=image_path,
            image_size=file_size,
            image_format=Path(image_path).suffix.lower().lstrip('.'),
        )

        db.add(scraped_data)
        db.commit()
        db.refresh(scraped_data)

        # Process image in background
        if background_tasks:
            background_tasks.add_task(
                process_image_scraping,
                scraped_data.id,
                image_path,
                enhanced
            )

        processing_time = time.time() - start_time
        SCRAPING_DURATION.labels(status="initiated").observe(processing_time)

        return ScrapedDataResponse.from_orm(scraped_data)

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error scraping image", error=str(e), image_path=image_path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


async def process_image_scraping(scraped_data_id: str, image_path: str, enhanced: bool):
    """Process image scraping in background."""
    start_time = time.time()

    try:
        # TODO: Implement actual scraping logic
        # This is a placeholder for the actual scraping implementation

        # Update scraped data
        db_manager = get_database_manager()
        with db_manager.get_session() as db:
            scraped_data = db.query(ScrapedData).filter(ScrapedData.id == scraped_data_id).first()
            if scraped_data:
                scraped_data.processing_time = time.time() - start_time
                scraped_data.success = True
                scraped_data.detected_text = "Sample detected text"
                db.commit()

        processing_time = time.time() - start_time
        SCRAPING_DURATION.labels(status="success").observe(processing_time)

        logger.info(
            "Image scraping completed successfully",
            scraped_data_id=scraped_data_id,
            processing_time=processing_time
        )

    except Exception as e:
        processing_time = time.time() - start_time
        SCRAPING_DURATION.labels(status="error").observe(processing_time)

        logger.error(
            "Error processing image scraping",
            error=str(e),
            scraped_data_id=scraped_data_id
        )

        # Update scraped data with error
        db_manager = get_database_manager()
        with db_manager.get_session() as db:
            scraped_data = db.query(ScrapedData).filter(ScrapedData.id == scraped_data_id).first()
            if scraped_data:
                scraped_data.processing_time = processing_time
                scraped_data.success = False
                scraped_data.error_message = str(e)
                db.commit()


# Data management endpoints
@app.get("/api/v1/data", response_model=List[ScrapedDataResponse])
async def get_scraped_data(
    skip: int = 0,
    limit: int = 100,
    success: Optional[bool] = None,
    current_user: Dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get scraped data with pagination and filtering.

    Args:
        skip: Number of records to skip
        limit: Maximum number of records to return
        success: Filter by success status
        current_user: Current authenticated user
        db: Database session

    Returns:
        List of scraped data responses
    """
    try:
        query = db.query(ScrapedData)

        if success is not None:
            query = query.filter(ScrapedData.success == success)

        scraped_data = query.offset(skip).limit(limit).all()

        return [ScrapedDataResponse.from_orm(item) for item in scraped_data]

    except Exception as e:
        logger.error("Error retrieving scraped data", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@app.get("/api/v1/data/{scraped_data_id}", response_model=ScrapedDataResponse)
async def get_scraped_data_by_id(
    scraped_data_id: str,
    current_user: Dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get scraped data by ID.

    Args:
        scraped_data_id: ID of the scraped data
        current_user: Current authenticated user
        db: Database session

    Returns:
        Scraped data response
    """
    try:
        scraped_data = db.query(ScrapedData).filter(ScrapedData.id == scraped_data_id).first()

        if not scraped_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Scraped data not found"
            )

        return ScrapedDataResponse.from_orm(scraped_data)

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error retrieving scraped data", error=str(e), scraped_data_id=scraped_data_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@app.put("/api/v1/data/{scraped_data_id}", response_model=ScrapedDataResponse)
async def update_scraped_data(
    scraped_data_id: str,
    update_data: ScrapedDataUpdate,
    current_user: Dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update scraped data.

    Args:
        scraped_data_id: ID of the scraped data
        update_data: Data to update
        current_user: Current authenticated user
        db: Database session

    Returns:
        Updated scraped data response
    """
    try:
        scraped_data = db.query(ScrapedData).filter(ScrapedData.id == scraped_data_id).first()

        if not scraped_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Scraped data not found"
            )

        # Update fields
        for field, value in update_data.dict(exclude_unset=True).items():
            setattr(scraped_data, field, value)

        db.commit()
        db.refresh(scraped_data)

        return ScrapedDataResponse.from_orm(scraped_data)

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error updating scraped data", error=str(e), scraped_data_id=scraped_data_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@app.delete("/api/v1/data/{scraped_data_id}")
async def delete_scraped_data(
    scraped_data_id: str,
    current_user: Dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete scraped data.

    Args:
        scraped_data_id: ID of the scraped data
        current_user: Current authenticated user
        db: Database session

    Returns:
        Success message
    """
    try:
        scraped_data = db.query(ScrapedData).filter(ScrapedData.id == scraped_data_id).first()

        if not scraped_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Scraped data not found"
            )

        db.delete(scraped_data)
        db.commit()

        return {"message": "Scraped data deleted successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error deleting scraped data", error=str(e), scraped_data_id=scraped_data_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


# Statistics endpoints
@app.get("/api/v1/stats")
async def get_statistics(
    current_user: Dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get application statistics.

    Args:
        current_user: Current authenticated user
        db: Database session

    Returns:
        Statistics data
    """
    try:
        # Get basic statistics
        total_records = db.query(ScrapedData).count()
        successful_records = db.query(ScrapedData).filter(ScrapedData.success == True).count()
        failed_records = db.query(ScrapedData).filter(ScrapedData.success == False).count()

        # Get recent activity
        recent_records = db.query(ScrapedData).order_by(ScrapedData.timestamp.desc()).limit(10).all()

        return {
            "total_records": total_records,
            "successful_records": successful_records,
            "failed_records": failed_records,
            "success_rate": (successful_records / total_records * 100) if total_records > 0 else 0,
            "recent_activity": [
                {
                    "id": record.id,
                    "image_path": record.image_path,
                    "timestamp": record.timestamp.isoformat(),
                    "success": record.success
                }
                for record in recent_records
            ]
        }

    except Exception as e:
        logger.error("Error retrieving statistics", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


# Error handlers
@app.exception_handler(404)
async def not_found_handler(request: Request, exc: HTTPException):
    """Handle 404 errors."""
    return JSONResponse(
        status_code=404,
        content={"detail": "Resource not found", "path": request.url.path}
    )


@app.exception_handler(500)
async def internal_error_handler(request: Request, exc: HTTPException):
    """Handle 500 errors."""
    logger.error("Internal server error", path=request.url.path, error=str(exc))
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}
    )


def main():
    """Main function to run the server."""
    uvicorn.run(
        "googlens.api.server:app",
        host=settings.api.host,
        port=settings.api.port,
        reload=settings.api.reload,
        workers=settings.api.workers,
        log_level=settings.logging.level.lower(),
    )


if __name__ == "__main__":
    main()
