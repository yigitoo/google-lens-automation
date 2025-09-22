"""
GoogleLens - Enterprise-grade Google Lens data extraction and analysis platform.

A comprehensive solution for extracting, analyzing, and processing visual data
from Google Lens with advanced AI capabilities and enterprise features.
"""

__version__ = "2.0.0"
__author__ = "GoogleLens Team"
__email__ = "support@googlens.com"
__license__ = "MIT"
__url__ = "https://github.com/googlens/googlens"

# Core imports
from .core.scraper import GoogleLensScraper
from .core.enhanced_scraper import EnhancedGoogleLensScraper
from .core.database import DatabaseManager
from .core.cache import CacheManager
from .core.analyzer import DataAnalyzer

# Models
from .models.scraped_data import ScrapedData
from .models.config import ScrapingConfig

# Services
from .services.image_processor import ImageProcessor
from .services.text_extractor import TextExtractor
from .services.link_extractor import LinkExtractor

# CLI
from .cli.main import main as cli_main

# API
from .api.server import create_app

__all__ = [
    # Core
    "GoogleLensScraper",
    "EnhancedGoogleLensScraper",
    "DatabaseManager",
    "CacheManager",
    "DataAnalyzer",

    # Models
    "ScrapedData",
    "ScrapingConfig",

    # Services
    "ImageProcessor",
    "TextExtractor",
    "LinkExtractor",

    # Entry points
    "cli_main",
    "create_app",

    # Metadata
    "__version__",
    "__author__",
    "__email__",
    "__license__",
    "__url__",
]
