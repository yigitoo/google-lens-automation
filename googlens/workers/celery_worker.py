"""
Celery worker implementation for Google Lens background tasks.

This module provides Celery tasks for:
- Asynchronous image scraping
- Batch processing
- Data analysis
- Image processing
- Link validation
"""

import time
import json
from typing import Dict, List, Optional, Any, Union
from pathlib import Path
from celery import current_task
from celery.utils.log import get_task_logger

from .celery_app import celery_app
from ..core.scraper import GoogleLensScraper
from ..core.enhanced_scraper import EnhancedGoogleLensScraper
from ..core.analyzer import DataAnalyzer
from ..core.cache import CacheManager
from ..services.image_processor import ImageProcessor
from ..services.text_extractor import TextExtractor
from ..services.link_extractor import LinkExtractor
from ..models.scraped_data import ScrapedData
from ..config.settings import Settings
from ..utils.logging import get_logger

logger = get_task_logger(__name__)


@celery_app.task(bind=True, name='googlens.workers.celery_worker.scrape_image')
def scrape_image(self, image_path: str, config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Scrape a single image using Google Lens.

    Args:
        image_path: Path to the image file
        config: Optional configuration overrides

    Returns:
        Dictionary with scraping results
    """
    try:
        logger.info(f"Starting image scraping task for: {image_path}")

        # Update task state
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Initializing scraper', 'progress': 0}
        )

        # Initialize scraper
        scraper = GoogleLensScraper()

        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Scraping image', 'progress': 25}
        )

        # Perform scraping
        result = scraper.scrape_image(image_path)

        if result:
            # Update progress
            self.update_state(
                state='PROGRESS',
                meta={'status': 'Processing results', 'progress': 75}
            )

            # Cache result
            cache_manager = CacheManager()
            if cache_manager.connect():
                cache_manager.set_scraped_data(image_path, result)

            # Update progress
            self.update_state(
                state='PROGRESS',
                meta={'status': 'Completed', 'progress': 100}
            )

            return {
                'success': True,
                'data': result.dict() if hasattr(result, 'dict') else result,
                'image_path': image_path,
                'task_id': self.request.id
            }
        else:
            return {
                'success': False,
                'error': 'No data extracted',
                'image_path': image_path,
                'task_id': self.request.id
            }

    except Exception as e:
        logger.error(f"Error in scrape_image task: {e}")
        return {
            'success': False,
            'error': str(e),
            'image_path': image_path,
            'task_id': self.request.id
        }


@celery_app.task(bind=True, name='googlens.workers.celery_worker.scrape_batch')
def scrape_batch(self, image_paths: List[str], config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Scrape multiple images in batch.

    Args:
        image_paths: List of image paths
        config: Optional configuration overrides

    Returns:
        Dictionary with batch scraping results
    """
    try:
        logger.info(f"Starting batch scraping task for {len(image_paths)} images")

        # Update task state
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Initializing batch scraper', 'progress': 0}
        )

        # Initialize enhanced scraper
        scraper = EnhancedGoogleLensScraper()

        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Processing batch', 'progress': 25}
        )

        # Perform batch scraping
        batch_result = scraper.scrape_batch(image_paths)

        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Processing results', 'progress': 75}
        )

        # Cache batch result
        cache_manager = CacheManager()
        if cache_manager.connect():
            batch_id = f"batch_{int(time.time())}"
            cache_manager.set_batch_result(batch_id, batch_result.__dict__)

        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Completed', 'progress': 100}
        )

        return {
            'success': True,
            'batch_result': batch_result.__dict__,
            'total_images': len(image_paths),
            'task_id': self.request.id
        }

    except Exception as e:
        logger.error(f"Error in scrape_batch task: {e}")
        return {
            'success': False,
            'error': str(e),
            'total_images': len(image_paths),
            'task_id': self.request.id
        }


@celery_app.task(bind=True, name='googlens.workers.celery_worker.process_image')
def process_image(self, image_path: str, operations: List[str]) -> Dict[str, Any]:
    """
    Process an image with various operations.

    Args:
        image_path: Path to the image file
        operations: List of operations to perform

    Returns:
        Dictionary with processing results
    """
    try:
        logger.info(f"Starting image processing task for: {image_path}")

        # Update task state
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Initializing processor', 'progress': 0}
        )

        # Initialize image processor
        processor = ImageProcessor()

        results = {}

        for i, operation in enumerate(operations):
            # Update progress
            progress = (i / len(operations)) * 100
            self.update_state(
                state='PROGRESS',
                meta={'status': f'Processing: {operation}', 'progress': progress}
            )

            if operation == 'enhance':
                results['enhancement'] = processor.enhance_image(image_path)
            elif operation == 'ocr':
                results['ocr'] = processor.extract_text_from_image(image_path)
            elif operation == 'quality':
                results['quality'] = processor.assess_image_quality(image_path)
            elif operation == 'metadata':
                results['metadata'] = processor.extract_image_metadata(image_path)
            elif operation == 'resize':
                results['resize'] = processor.resize_image(image_path, (800, 600))
            elif operation == 'thumbnail':
                results['thumbnail'] = processor.create_image_thumbnail(image_path)

        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Completed', 'progress': 100}
        )

        return {
            'success': True,
            'results': results,
            'image_path': image_path,
            'operations': operations,
            'task_id': self.request.id
        }

    except Exception as e:
        logger.error(f"Error in process_image task: {e}")
        return {
            'success': False,
            'error': str(e),
            'image_path': image_path,
            'task_id': self.request.id
        }


@celery_app.task(bind=True, name='googlens.workers.celery_worker.analyze_data')
def analyze_data(self, data_id: str, analysis_types: List[str]) -> Dict[str, Any]:
    """
    Analyze scraped data.

    Args:
        data_id: ID of the data to analyze
        analysis_types: List of analysis types to perform

    Returns:
        Dictionary with analysis results
    """
    try:
        logger.info(f"Starting data analysis task for: {data_id}")

        # Update task state
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Loading data', 'progress': 0}
        )

        # Load data from cache or database
        cache_manager = CacheManager()
        if cache_manager.connect():
            data = cache_manager.get_scraped_data(data_id)
        else:
            return {
                'success': False,
                'error': 'Could not connect to cache',
                'data_id': data_id,
                'task_id': self.request.id
            }

        if not data:
            return {
                'success': False,
                'error': 'Data not found',
                'data_id': data_id,
                'task_id': self.request.id
            }

        # Initialize analyzers
        analyzer = DataAnalyzer()
        text_extractor = TextExtractor()
        link_extractor = LinkExtractor()

        results = {}

        for i, analysis_type in enumerate(analysis_types):
            # Update progress
            progress = (i / len(analysis_types)) * 100
            self.update_state(
                state='PROGRESS',
                meta={'status': f'Analyzing: {analysis_type}', 'progress': progress}
            )

            if analysis_type == 'basic':
                results['basic_analysis'] = analyzer.analyze_single_data(data)
            elif analysis_type == 'text':
                results['text_analysis'] = text_extractor.extract_text_from_data(data)
            elif analysis_type == 'links':
                results['link_analysis'] = link_extractor.extract_links_from_data(data)
            elif analysis_type == 'sentiment':
                if hasattr(data, 'descriptions'):
                    text = " ".join([desc.text for desc in data.descriptions])
                    results['sentiment'] = text_extractor.analyze_sentiment(text)
            elif analysis_type == 'keywords':
                if hasattr(data, 'descriptions'):
                    text = " ".join([desc.text for desc in data.descriptions])
                    results['keywords'] = text_extractor.extract_keywords(text)

        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Completed', 'progress': 100}
        )

        return {
            'success': True,
            'results': results,
            'data_id': data_id,
            'analysis_types': analysis_types,
            'task_id': self.request.id
        }

    except Exception as e:
        logger.error(f"Error in analyze_data task: {e}")
        return {
            'success': False,
            'error': str(e),
            'data_id': data_id,
            'task_id': self.request.id
        }


@celery_app.task(bind=True, name='googlens.workers.celery_worker.validate_links')
def validate_links(self, urls: List[str]) -> Dict[str, Any]:
    """
    Validate a list of URLs.

    Args:
        urls: List of URLs to validate

    Returns:
        Dictionary with validation results
    """
    try:
        logger.info(f"Starting link validation task for {len(urls)} URLs")

        # Update task state
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Initializing validator', 'progress': 0}
        )

        # Initialize link extractor
        link_extractor = LinkExtractor()

        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Validating links', 'progress': 50}
        )

        # Validate links
        validation_results = link_extractor.validate_links(urls)

        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Completed', 'progress': 100}
        )

        return {
            'success': True,
            'validation_results': validation_results,
            'total_urls': len(urls),
            'task_id': self.request.id
        }

    except Exception as e:
        logger.error(f"Error in validate_links task: {e}")
        return {
            'success': False,
            'error': str(e),
            'total_urls': len(urls),
            'task_id': self.request.id
        }


@celery_app.task(bind=True, name='googlens.workers.celery_worker.enhance_and_scrape')
def enhance_and_scrape(self, image_path: str) -> Dict[str, Any]:
    """
    Enhance image and then scrape it.

    Args:
        image_path: Path to the image file

    Returns:
        Dictionary with enhancement and scraping results
    """
    try:
        logger.info(f"Starting enhance and scrape task for: {image_path}")

        # Update task state
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Enhancing image', 'progress': 0}
        )

        # Initialize processors
        image_processor = ImageProcessor()
        scraper = GoogleLensScraper()

        # Enhance image
        enhancement_result = image_processor.enhance_image(image_path)

        if not enhancement_result.get('success'):
            return {
                'success': False,
                'error': 'Image enhancement failed',
                'image_path': image_path,
                'task_id': self.request.id
            }

        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Scraping enhanced image', 'progress': 50}
        )

        # Scrape enhanced image
        enhanced_image_path = enhancement_result.get('output_path', image_path)
        scraping_result = scraper.scrape_image(enhanced_image_path)

        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Completed', 'progress': 100}
        )

        return {
            'success': True,
            'enhancement': enhancement_result,
            'scraping': scraping_result.dict() if scraping_result else None,
            'image_path': image_path,
            'task_id': self.request.id
        }

    except Exception as e:
        logger.error(f"Error in enhance_and_scrape task: {e}")
        return {
            'success': False,
            'error': str(e),
            'image_path': image_path,
            'task_id': self.request.id
        }


@celery_app.task(bind=True, name='googlens.workers.celery_worker.full_analysis')
def full_analysis(self, image_path: str) -> Dict[str, Any]:
    """
    Perform full analysis pipeline: enhance, scrape, and analyze.

    Args:
        image_path: Path to the image file

    Returns:
        Dictionary with full analysis results
    """
    try:
        logger.info(f"Starting full analysis task for: {image_path}")

        # Update task state
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Starting full analysis', 'progress': 0}
        )

        # Step 1: Enhance image
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Enhancing image', 'progress': 10}
        )

        image_processor = ImageProcessor()
        enhancement_result = image_processor.enhance_image(image_path)

        # Step 2: Scrape enhanced image
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Scraping image', 'progress': 30}
        )

        scraper = GoogleLensScraper()
        enhanced_image_path = enhancement_result.get('output_path', image_path)
        scraping_result = scraper.scrape_image(enhanced_image_path)

        if not scraping_result:
            return {
                'success': False,
                'error': 'Scraping failed',
                'image_path': image_path,
                'task_id': self.request.id
            }

        # Step 3: Analyze scraped data
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Analyzing data', 'progress': 60}
        )

        analyzer = DataAnalyzer()
        text_extractor = TextExtractor()
        link_extractor = LinkExtractor()

        analysis_results = {
            'basic_analysis': analyzer.analyze_single_data(scraping_result),
            'text_analysis': text_extractor.extract_text_from_data(scraping_result),
            'link_analysis': link_extractor.extract_links_from_data(scraping_result)
        }

        # Step 4: Cache results
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Caching results', 'progress': 90}
        )

        cache_manager = CacheManager()
        if cache_manager.connect():
            cache_manager.set_scraped_data(image_path, scraping_result)

        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'status': 'Completed', 'progress': 100}
        )

        return {
            'success': True,
            'enhancement': enhancement_result,
            'scraping': scraping_result.dict(),
            'analysis': analysis_results,
            'image_path': image_path,
            'task_id': self.request.id
        }

    except Exception as e:
        logger.error(f"Error in full_analysis task: {e}")
        return {
            'success': False,
            'error': str(e),
            'image_path': image_path,
            'task_id': self.request.id
        }


# Task error handlers
@celery_app.task(bind=True)
def handle_scraping_error(self, exc, task_id, args, kwargs, einfo):
    """Handle errors in scraping tasks."""
    logger.error(f"Scraping task {task_id} failed: {exc}")
    logger.error(f"Args: {args}")
    logger.error(f"Kwargs: {kwargs}")
    logger.error(f"Exception info: {einfo}")


@celery_app.task(bind=True)
def handle_processing_error(self, exc, task_id, args, kwargs, einfo):
    """Handle errors in processing tasks."""
    logger.error(f"Processing task {task_id} failed: {exc}")
    logger.error(f"Args: {args}")
    logger.error(f"Kwargs: {kwargs}")
    logger.error(f"Exception info: {einfo}")


# Task success handlers
@celery_app.task(bind=True)
def handle_scraping_success(self, retval, task_id, args, kwargs):
    """Handle successful scraping tasks."""
    logger.info(f"Scraping task {task_id} completed successfully")
    logger.info(f"Return value: {retval}")


@celery_app.task(bind=True)
def handle_processing_success(self, retval, task_id, args, kwargs):
    """Handle successful processing tasks."""
    logger.info(f"Processing task {task_id} completed successfully")
    logger.info(f"Return value: {retval}")


# Register error and success handlers
celery_app.conf.task_annotations.update({
    'googlens.workers.celery_worker.scrape_image': {
        'on_failure': handle_scraping_error.s(),
        'on_success': handle_scraping_success.s(),
    },
    'googlens.workers.celery_worker.scrape_batch': {
        'on_failure': handle_scraping_error.s(),
        'on_success': handle_scraping_success.s(),
    },
    'googlens.workers.celery_worker.process_image': {
        'on_failure': handle_processing_error.s(),
        'on_success': handle_processing_success.s(),
    },
    'googlens.workers.celery_worker.analyze_data': {
        'on_failure': handle_processing_error.s(),
        'on_success': handle_processing_success.s(),
    },
})
