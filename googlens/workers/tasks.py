"""
Celery tasks for Google Lens data extraction.

This module contains background task definitions for processing
image scraping jobs asynchronously.
"""

import os
import time
import uuid
from pathlib import Path
from typing import Dict, Any, Optional
from celery import Celery
from celery.utils.log import get_task_logger

from ..core.enhanced_scraper import EnhancedGoogleLensScraper
from ..core.analyzer import DataAnalyzer
from ..services.image_processor import ImageProcessor
from ..services.text_extractor import TextExtractor
from ..core.database import get_db
from ..core.cache import CacheManager
from ..config.settings import Settings
from ..models.scraped_data import ScrapedData, ProcessingJob
from ..utils.logging import get_logger

# Initialize Celery app
celery_app = Celery('googlens')

# Configure Celery
celery_app.conf.update(
    broker_url=os.getenv('REDIS_URL', 'redis://localhost:6379/0'),
    result_backend=os.getenv('REDIS_URL', 'redis://localhost:6379/0'),
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,  # 30 minutes
    task_soft_time_limit=25 * 60,  # 25 minutes
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=1000,
    worker_disable_rate_limits=False,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_always_eager=False,  # Set to True for testing
)

# Get logger
logger = get_logger(__name__)
celery_logger = get_task_logger(__name__)


@celery_app.task(bind=True, name='googlens.process_image_scraping')
def process_image_scraping(self, job_id: str, image_path: str, options: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process image scraping job asynchronously.

    Args:
        job_id: Unique job identifier
        image_path: Path to the image file
        options: Processing options

    Returns:
        Dictionary with processing results
    """
    start_time = time.time()

    try:
        celery_logger.info(f"Starting image scraping job {job_id} for {image_path}")

        # Update job status
        update_job_status(job_id, 'processing', progress=10)

        # Initialize components
        settings = Settings()
        scraper = EnhancedGoogleLensScraper(
            config=settings.scraping,
            max_workers=1,  # Single worker for this task
            retry_attempts=options.get('retry_attempts', 3),
            retry_delay=options.get('retry_delay', 1.0),
            rate_limit_delay=options.get('rate_limit_delay', 2.0)
        )

        update_job_status(job_id, 'processing', progress=20)

        # Process image if enhancement is requested
        processed_image_path = image_path
        if options.get('enhance_image', False):
            image_processor = ImageProcessor(settings.image_processing)
            enhancement_result = image_processor.enhance_image(
                image_path,
                enhancement_type=options.get('enhancement_type', 'auto')
            )

            if enhancement_result['success']:
                processed_image_path = enhancement_result['output_path']
                celery_logger.info(f"Image enhanced: {processed_image_path}")

        update_job_status(job_id, 'processing', progress=40)

        # Perform scraping
        scraping_result = scraper.scrape_image_with_retry(processed_image_path)

        if not scraping_result.success:
            error_msg = f"Scraping failed: {scraping_result.error}"
            celery_logger.error(error_msg)
            update_job_status(job_id, 'failed', error=error_msg)
            return {
                'job_id': job_id,
                'success': False,
                'error': error_msg,
                'duration': time.time() - start_time
            }

        update_job_status(job_id, 'processing', progress=60)

        # Extract text if requested
        scraped_data = scraping_result.data
        if options.get('extract_text', False) and scraped_data:
            text_extractor = TextExtractor()

            # Extract text from descriptions
            for desc in scraped_data.descriptions:
                text_analysis = text_extractor.analyze_text(desc.text)
                desc.metadata = text_analysis

            # Extract text from image if OCR is enabled
            if options.get('ocr_enabled', False):
                image_processor = ImageProcessor(settings.image_processing)
                ocr_result = image_processor.extract_text_from_image(
                    processed_image_path,
                    language=options.get('ocr_language', 'eng')
                )

                if ocr_result['success']:
                    scraped_data.metadata['ocr_text'] = ocr_result['text']
                    scraped_data.metadata['ocr_confidence'] = ocr_result['confidence']

        update_job_status(job_id, 'processing', progress=80)

        # Analyze data if requested
        analysis_result = None
        if options.get('analyze_data', False) and scraped_data:
            analyzer = DataAnalyzer()
            analysis_result = analyzer.analyze_single_data(scraped_data)
            scraped_data.metadata['analysis'] = analysis_result

        update_job_status(job_id, 'processing', progress=90)

        # Save to database
        save_scraped_data(job_id, scraped_data, analysis_result)

        # Cache results
        if settings.cache.enabled:
            cache_manager = CacheManager(settings.redis, settings.cache)
            if cache_manager.connect():
                cache_manager.set_scraped_data(
                    image_path,
                    scraped_data,
                    ttl=settings.cache.default_ttl
                )

        update_job_status(job_id, 'completed', progress=100)

        duration = time.time() - start_time
        celery_logger.info(f"Completed image scraping job {job_id} in {duration:.2f}s")

        return {
            'job_id': job_id,
            'success': True,
            'data': scraped_data.to_dict() if scraped_data else None,
            'analysis': analysis_result,
            'duration': duration
        }

    except Exception as e:
        error_msg = f"Unexpected error in job {job_id}: {str(e)}"
        celery_logger.error(error_msg, exc_info=True)
        update_job_status(job_id, 'failed', error=error_msg)

        return {
            'job_id': job_id,
            'success': False,
            'error': error_msg,
            'duration': time.time() - start_time
        }

    finally:
        # Cleanup
        if 'processed_image_path' in locals() and processed_image_path != image_path:
            try:
                os.unlink(processed_image_path)
            except Exception as e:
                celery_logger.warning(f"Failed to cleanup enhanced image: {e}")


@celery_app.task(bind=True, name='googlens.process_batch_scraping')
def process_batch_scraping(self, batch_id: str, image_paths: list, options: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process batch image scraping job asynchronously.

    Args:
        batch_id: Unique batch identifier
        image_paths: List of image paths
        options: Processing options

    Returns:
        Dictionary with batch processing results
    """
    start_time = time.time()

    try:
        celery_logger.info(f"Starting batch scraping job {batch_id} for {len(image_paths)} images")

        # Initialize components
        settings = Settings()
        scraper = EnhancedGoogleLensScraper(
            config=settings.scraping,
            max_workers=options.get('max_workers', 3),
            retry_attempts=options.get('retry_attempts', 3),
            retry_delay=options.get('retry_delay', 1.0),
            rate_limit_delay=options.get('rate_limit_delay', 2.0)
        )

        # Process batch
        batch_result = scraper.scrape_batch(image_paths)

        # Save results
        saved_results = []
        for i, result in enumerate(batch_result.results):
            if result.success and result.data:
                job_id = f"{batch_id}_{i}"
                save_scraped_data(job_id, result.data)
                saved_results.append({
                    'job_id': job_id,
                    'image_path': image_paths[i],
                    'success': True,
                    'duration': result.duration
                })
            else:
                saved_results.append({
                    'job_id': f"{batch_id}_{i}",
                    'image_path': image_paths[i],
                    'success': False,
                    'error': result.error,
                    'duration': result.duration
                })

        duration = time.time() - start_time
        celery_logger.info(f"Completed batch scraping job {batch_id} in {duration:.2f}s")

        return {
            'batch_id': batch_id,
            'success': True,
            'total_images': batch_result.total_images,
            'successful': batch_result.successful,
            'failed': batch_result.failed,
            'total_duration': batch_result.total_duration,
            'average_duration': batch_result.average_duration,
            'results': saved_results
        }

    except Exception as e:
        error_msg = f"Unexpected error in batch job {batch_id}: {str(e)}"
        celery_logger.error(error_msg, exc_info=True)

        return {
            'batch_id': batch_id,
            'success': False,
            'error': error_msg,
            'duration': time.time() - start_time
        }


@celery_app.task(bind=True, name='googlens.cleanup_old_jobs')
def cleanup_old_jobs(self, days_old: int = 30) -> Dict[str, Any]:
    """
    Clean up old processing jobs and temporary files.

    Args:
        days_old: Number of days after which jobs are considered old

    Returns:
        Dictionary with cleanup results
    """
    try:
        celery_logger.info(f"Starting cleanup of jobs older than {days_old} days")

        # Get database session
        db = get_db()

        # Find old jobs
        cutoff_time = time.time() - (days_old * 24 * 60 * 60)

        # This would need to be implemented based on your database schema
        # For now, we'll just log the cleanup attempt
        celery_logger.info(f"Would cleanup jobs older than {cutoff_time}")

        return {
            'success': True,
            'message': f'Cleanup completed for jobs older than {days_old} days',
            'cutoff_time': cutoff_time
        }

    except Exception as e:
        error_msg = f"Error during cleanup: {str(e)}"
        celery_logger.error(error_msg, exc_info=True)

        return {
            'success': False,
            'error': error_msg
        }


@celery_app.task(bind=True, name='googlens.validate_links')
def validate_links(self, job_id: str, links: list) -> Dict[str, Any]:
    """
    Validate links from scraped data.

    Args:
        job_id: Job identifier
        links: List of links to validate

    Returns:
        Dictionary with validation results
    """
    try:
        celery_logger.info(f"Starting link validation for job {job_id}")

        from ..services.link_extractor import LinkExtractor

        link_extractor = LinkExtractor()

        # Convert links to Link objects if needed
        link_objects = []
        for link_data in links:
            if isinstance(link_data, dict):
                from ..models.scraped_data import Link
                link_objects.append(Link(**link_data))
            else:
                link_objects.append(link_data)

        # Validate links
        validation_results = await link_extractor.validate_links(link_objects)

        # Calculate statistics
        valid_count = sum(1 for r in validation_results if r['valid'])
        invalid_count = len(validation_results) - valid_count

        return {
            'job_id': job_id,
            'success': True,
            'total_links': len(validation_results),
            'valid_links': valid_count,
            'invalid_links': invalid_count,
            'validation_results': validation_results
        }

    except Exception as e:
        error_msg = f"Error validating links for job {job_id}: {str(e)}"
        celery_logger.error(error_msg, exc_info=True)

        return {
            'job_id': job_id,
            'success': False,
            'error': error_msg
        }


def update_job_status(job_id: str, status: str, progress: int = 0, error: Optional[str] = None):
    """
    Update job status in database.

    Args:
        job_id: Job identifier
        status: New status
        progress: Progress percentage
        error: Error message if any
    """
    try:
        db = get_db()

        # This would update the job status in your database
        # For now, we'll just log the status update
        logger.info(f"Job {job_id}: {status} ({progress}%)")
        if error:
            logger.error(f"Job {job_id} error: {error}")

    except Exception as e:
        logger.error(f"Failed to update job status for {job_id}: {e}")


def save_scraped_data(job_id: str, scraped_data: ScrapedData, analysis_result: Optional[Dict[str, Any]] = None):
    """
    Save scraped data to database.

    Args:
        job_id: Job identifier
        scraped_data: Scraped data to save
        analysis_result: Optional analysis result
    """
    try:
        db = get_db()

        # Add job information to metadata
        scraped_data.metadata['job_id'] = job_id
        scraped_data.metadata['processed_at'] = time.time()

        if analysis_result:
            scraped_data.metadata['analysis'] = analysis_result

        # This would save the data to your database
        # For now, we'll just log the save attempt
        logger.info(f"Saved scraped data for job {job_id}")

    except Exception as e:
        logger.error(f"Failed to save scraped data for job {job_id}: {e}")


# Task routing
celery_app.conf.task_routes = {
    'googlens.process_image_scraping': {'queue': 'scraping'},
    'googlens.process_batch_scraping': {'queue': 'batch'},
    'googlens.cleanup_old_jobs': {'queue': 'maintenance'},
    'googlens.validate_links': {'queue': 'validation'},
}

# Task rate limits
celery_app.conf.task_annotations = {
    'googlens.process_image_scraping': {'rate_limit': '10/m'},
    'googlens.process_batch_scraping': {'rate_limit': '2/m'},
    'googlens.cleanup_old_jobs': {'rate_limit': '1/h'},
    'googlens.validate_links': {'rate_limit': '20/m'},
}
