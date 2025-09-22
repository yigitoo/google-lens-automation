"""
Database models for scraped data and related entities.

This module defines SQLAlchemy models for storing and managing scraped data
from Google Lens with proper relationships, indexing, and validation.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Boolean, Float,
    ForeignKey, Index, JSON, LargeBinary, UniqueConstraint
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID, ARRAY
import uuid
from pydantic import BaseModel, Field, validator

Base = declarative_base()


class ScrapedData(Base):
    """Main model for scraped data from Google Lens."""

    __tablename__ = "scraped_data"

    # Primary key
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    # Basic information
    image_path: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    image_hash: Mapped[str] = mapped_column(String(64), nullable=True, index=True)
    image_size: Mapped[int] = mapped_column(Integer, nullable=True)
    image_format: Mapped[str] = mapped_column(String(10), nullable=True)

    # Scraping metadata
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    processing_time: Mapped[float] = mapped_column(Float, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Extracted data
    detected_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    text_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    language: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    # Metadata
    metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    tags: Mapped[Optional[List[str]]] = mapped_column(ARRAY(String), nullable=True)

    # Relationships
    descriptions: Mapped[List["Description"]] = relationship("Description", back_populates="scraped_data", cascade="all, delete-orphan")
    links: Mapped[List["Link"]] = relationship("Link", back_populates="scraped_data", cascade="all, delete-orphan")
    similar_images: Mapped[List["SimilarImage"]] = relationship("SimilarImage", back_populates="scraped_data", cascade="all, delete-orphan")
    analysis_results: Mapped[List["AnalysisResult"]] = relationship("AnalysisResult", back_populates="scraped_data", cascade="all, delete-orphan")

    # Indexes
    __table_args__ = (
        Index('idx_scraped_data_timestamp', 'timestamp'),
        Index('idx_scraped_data_success', 'success'),
        Index('idx_scraped_data_image_hash', 'image_hash'),
        Index('idx_scraped_data_language', 'language'),
    )

    def __repr__(self):
        return f"<ScrapedData(id={self.id}, image_path='{self.image_path}', success={self.success})>"


class Description(Base):
    """Model for storing descriptions extracted from Google Lens."""

    __tablename__ = "descriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scraped_data_id: Mapped[str] = mapped_column(String(36), ForeignKey("scraped_data.id"), nullable=False)

    # Description data
    text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    language: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    source: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    scraped_data: Mapped["ScrapedData"] = relationship("ScrapedData", back_populates="descriptions")

    # Indexes
    __table_args__ = (
        Index('idx_descriptions_scraped_data_id', 'scraped_data_id'),
        Index('idx_descriptions_language', 'language'),
        Index('idx_descriptions_confidence', 'confidence'),
    )

    def __repr__(self):
        return f"<Description(id={self.id}, text='{self.text[:50]}...', confidence={self.confidence})>"


class Link(Base):
    """Model for storing links extracted from Google Lens."""

    __tablename__ = "links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scraped_data_id: Mapped[str] = mapped_column(String(36), ForeignKey("scraped_data.id"), nullable=False)

    # Link data
    url: Mapped[str] = mapped_column(String(2000), nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    domain: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)

    # Link metadata
    link_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # shopping, educational, etc.
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    position: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    scraped_data: Mapped["ScrapedData"] = relationship("ScrapedData", back_populates="links")

    # Indexes
    __table_args__ = (
        Index('idx_links_scraped_data_id', 'scraped_data_id'),
        Index('idx_links_domain', 'domain'),
        Index('idx_links_type', 'link_type'),
        Index('idx_links_confidence', 'confidence'),
    )

    def __repr__(self):
        return f"<Link(id={self.id}, url='{self.url[:50]}...', domain='{self.domain}')>"


class SimilarImage(Base):
    """Model for storing similar images found by Google Lens."""

    __tablename__ = "similar_images"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scraped_data_id: Mapped[str] = mapped_column(String(36), ForeignKey("scraped_data.id"), nullable=False)

    # Image data
    image_url: Mapped[str] = mapped_column(String(2000), nullable=False)
    thumbnail_url: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    title: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Similarity metrics
    similarity_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    position: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Source information
    source_url: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)
    source_domain: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    scraped_data: Mapped["ScrapedData"] = relationship("ScrapedData", back_populates="similar_images")

    # Indexes
    __table_args__ = (
        Index('idx_similar_images_scraped_data_id', 'scraped_data_id'),
        Index('idx_similar_images_similarity_score', 'similarity_score'),
        Index('idx_similar_images_source_domain', 'source_domain'),
    )

    def __repr__(self):
        return f"<SimilarImage(id={self.id}, image_url='{self.image_url[:50]}...', similarity_score={self.similarity_score})>"


class AnalysisResult(Base):
    """Model for storing analysis results and insights."""

    __tablename__ = "analysis_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    scraped_data_id: Mapped[str] = mapped_column(String(36), ForeignKey("scraped_data.id"), nullable=False)

    # Analysis data
    analysis_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)  # sentiment, object_detection, etc.
    result_data: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Processing metadata
    processing_time: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    model_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Metadata
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    scraped_data: Mapped["ScrapedData"] = relationship("ScrapedData", back_populates="analysis_results")

    # Indexes
    __table_args__ = (
        Index('idx_analysis_results_scraped_data_id', 'scraped_data_id'),
        Index('idx_analysis_results_type', 'analysis_type'),
        Index('idx_analysis_results_confidence', 'confidence'),
    )

    def __repr__(self):
        return f"<AnalysisResult(id={self.id}, type='{self.analysis_type}', confidence={self.confidence})>"


class ProcessingJob(Base):
    """Model for tracking processing jobs and their status."""

    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))

    # Job information
    job_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)  # scraping, analysis, etc.
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending", index=True)
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Job data
    input_data: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    output_data: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Timing
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Worker information
    worker_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=3, nullable=False)

    # Indexes
    __table_args__ = (
        Index('idx_processing_jobs_status', 'status'),
        Index('idx_processing_jobs_type', 'job_type'),
        Index('idx_processing_jobs_priority', 'priority'),
        Index('idx_processing_jobs_created_at', 'created_at'),
    )

    def __repr__(self):
        return f"<ProcessingJob(id={self.id}, type='{self.job_type}', status='{self.status}')>"


# Pydantic models for API serialization
class ScrapedDataCreate(BaseModel):
    """Pydantic model for creating scraped data."""

    image_path: str = Field(..., description="Path to the image file")
    image_hash: Optional[str] = Field(None, description="Hash of the image file")
    image_size: Optional[int] = Field(None, description="Size of the image file in bytes")
    image_format: Optional[str] = Field(None, description="Format of the image file")
    detected_text: Optional[str] = Field(None, description="Text detected in the image")
    text_confidence: Optional[float] = Field(None, ge=0.0, le=1.0, description="Confidence score for text detection")
    language: Optional[str] = Field(None, description="Detected language")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")
    tags: Optional[List[str]] = Field(None, description="Tags associated with the image")

    @validator('image_path')
    def validate_image_path(cls, v):
        if not v or len(v) > 500:
            raise ValueError("Image path must be provided and less than 500 characters")
        return v

    @validator('text_confidence')
    def validate_confidence(cls, v):
        if v is not None and (v < 0.0 or v > 1.0):
            raise ValueError("Confidence must be between 0.0 and 1.0")
        return v


class ScrapedDataUpdate(BaseModel):
    """Pydantic model for updating scraped data."""

    detected_text: Optional[str] = Field(None, description="Text detected in the image")
    text_confidence: Optional[float] = Field(None, ge=0.0, le=1.0, description="Confidence score for text detection")
    language: Optional[str] = Field(None, description="Detected language")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")
    tags: Optional[List[str]] = Field(None, description="Tags associated with the image")
    success: Optional[bool] = Field(None, description="Whether scraping was successful")
    error_message: Optional[str] = Field(None, description="Error message if scraping failed")


class ScrapedDataResponse(BaseModel):
    """Pydantic model for API responses."""

    id: str
    image_path: str
    image_hash: Optional[str]
    image_size: Optional[int]
    image_format: Optional[str]
    timestamp: datetime
    processing_time: Optional[float]
    success: bool
    error_message: Optional[str]
    detected_text: Optional[str]
    text_confidence: Optional[float]
    language: Optional[str]
    metadata: Optional[Dict[str, Any]]
    tags: Optional[List[str]]

    class Config:
        from_attributes = True
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


# Utility functions
def create_scraped_data_id() -> str:
    """Generate a unique ID for scraped data."""
    return str(uuid.uuid4())


def validate_image_format(format_str: str) -> bool:
    """Validate image format."""
    valid_formats = {'jpg', 'jpeg', 'png', 'webp', 'bmp', 'tiff', 'gif'}
    return format_str.lower() in valid_formats


def calculate_image_hash(image_data: bytes) -> str:
    """Calculate SHA-256 hash of image data."""
    import hashlib
    return hashlib.sha256(image_data).hexdigest()
