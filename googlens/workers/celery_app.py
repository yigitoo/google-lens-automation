"""
Celery application configuration for Google Lens background tasks.

This module provides the Celery app instance and configuration
for handling asynchronous scraping and processing tasks.
"""

import os
from celery import Celery
from celery.schedules import crontab

from ..config.settings import Settings


def create_celery_app() -> Celery:
    """
    Create and configure Celery application.

    Returns:
        Configured Celery app instance
    """
    # Load settings
    settings = Settings()

    # Create Celery app
    app = Celery(
        'googlens',
        broker=settings.redis.url,
        backend=settings.redis.url,
        include=[
            'googlens.workers.celery_worker',
            'googlens.workers.tasks'
        ]
    )

    # Configure Celery
    app.conf.update(
        # Task routing
        task_routes={
            'googlens.workers.celery_worker.*': {'queue': 'scraping'},
            'googlens.workers.tasks.*': {'queue': 'processing'},
        },

        # Task serialization
        task_serializer='json',
        accept_content=['json'],
        result_serializer='json',
        timezone='UTC',
        enable_utc=True,

        # Task execution
        task_always_eager=False,
        task_eager_propagates=True,
        task_ignore_result=False,
        task_store_errors_even_if_ignored=True,

        # Worker settings
        worker_prefetch_multiplier=1,
        worker_max_tasks_per_child=1000,
        worker_disable_rate_limits=False,

        # Result backend settings
        result_expires=3600,  # 1 hour
        result_backend_transport_options={
            'master_name': "mymaster",
            'visibility_timeout': 3600,
        },

        # Beat schedule for periodic tasks
        beat_schedule={
            'cleanup-expired-cache': {
                'task': 'googlens.workers.tasks.cleanup_expired_cache',
                'schedule': crontab(hour=2, minute=0),  # Daily at 2 AM
            },
            'update-scraping-stats': {
                'task': 'googlens.workers.tasks.update_scraping_stats',
                'schedule': crontab(minute='*/15'),  # Every 15 minutes
            },
            'health-check': {
                'task': 'googlens.workers.tasks.health_check',
                'schedule': crontab(minute='*/5'),  # Every 5 minutes
            },
        },

        # Task time limits
        task_soft_time_limit=300,  # 5 minutes
        task_time_limit=600,  # 10 minutes

        # Retry settings
        task_acks_late=True,
        task_reject_on_worker_lost=True,

        # Logging
        worker_log_format='[%(asctime)s: %(levelname)s/%(processName)s] %(message)s',
        worker_task_log_format='[%(asctime)s: %(levelname)s/%(processName)s] [%(task_name)s(%(task_id)s)] %(message)s',
    )

    # Configure Redis broker
    app.conf.broker_transport_options = {
        'visibility_timeout': 3600,
        'fanout_prefix': True,
        'fanout_patterns': True,
        'socket_connect_timeout': 30,
        'socket_timeout': 30,
        'retry_on_timeout': True,
    }

    # Configure result backend
    app.conf.result_backend_transport_options = {
        'visibility_timeout': 3600,
        'retry_on_timeout': True,
    }

    return app


# Create the Celery app instance
celery_app = create_celery_app()


# Task routing
@celery_app.task(bind=True)
def debug_task(self):
    """Debug task for testing Celery setup."""
    print(f'Request: {self.request!r}')


# Error handling
@celery_app.task(bind=True)
def error_handler(self, exc, task_id, args, kwargs, einfo):
    """Global error handler for Celery tasks."""
    print(f'Task {task_id} raised exception: {exc}')
    print(f'Args: {args}')
    print(f'Kwargs: {kwargs}')
    print(f'Exception info: {einfo}')


# Task success handling
@celery_app.task(bind=True)
def success_handler(self, retval, task_id, args, kwargs):
    """Global success handler for Celery tasks."""
    print(f'Task {task_id} completed successfully')
    print(f'Return value: {retval}')


# Configure task routing
celery_app.conf.task_routes = {
    'googlens.workers.celery_worker.scrape_image': {'queue': 'scraping'},
    'googlens.workers.celery_worker.scrape_batch': {'queue': 'scraping'},
    'googlens.workers.celery_worker.process_image': {'queue': 'processing'},
    'googlens.workers.celery_worker.analyze_data': {'queue': 'processing'},
    'googlens.workers.tasks.*': {'queue': 'maintenance'},
}


# Task annotations for specific configurations
celery_app.conf.task_annotations = {
    'googlens.workers.celery_worker.scrape_image': {
        'rate_limit': '10/m',  # 10 tasks per minute
        'time_limit': 300,     # 5 minutes
        'soft_time_limit': 240,  # 4 minutes
    },
    'googlens.workers.celery_worker.scrape_batch': {
        'rate_limit': '2/m',   # 2 tasks per minute
        'time_limit': 1800,    # 30 minutes
        'soft_time_limit': 1500,  # 25 minutes
    },
    'googlens.workers.celery_worker.process_image': {
        'rate_limit': '20/m',  # 20 tasks per minute
        'time_limit': 120,     # 2 minutes
        'soft_time_limit': 90,   # 1.5 minutes
    },
    'googlens.workers.celery_worker.analyze_data': {
        'rate_limit': '30/m',  # 30 tasks per minute
        'time_limit': 60,      # 1 minute
        'soft_time_limit': 45,   # 45 seconds
    },
}


# Task result backend configuration
celery_app.conf.result_backend = 'redis://localhost:6379/1'
celery_app.conf.result_expires = 3600  # 1 hour


# Worker configuration
celery_app.conf.worker_prefetch_multiplier = 1
celery_app.conf.worker_max_tasks_per_child = 1000
celery_app.conf.worker_disable_rate_limits = False


# Beat schedule for periodic tasks
celery_app.conf.beat_schedule = {
    'cleanup-expired-cache': {
        'task': 'googlens.workers.tasks.cleanup_expired_cache',
        'schedule': crontab(hour=2, minute=0),  # Daily at 2 AM
        'args': (),
    },
    'update-scraping-stats': {
        'task': 'googlens.workers.tasks.update_scraping_stats',
        'schedule': crontab(minute='*/15'),  # Every 15 minutes
        'args': (),
    },
    'health-check': {
        'task': 'googlens.workers.tasks.health_check',
        'schedule': crontab(minute='*/5'),  # Every 5 minutes
        'args': (),
    },
    'backup-database': {
        'task': 'googlens.workers.tasks.backup_database',
        'schedule': crontab(hour=3, minute=0),  # Daily at 3 AM
        'args': (),
    },
    'optimize-database': {
        'task': 'googlens.workers.tasks.optimize_database',
        'schedule': crontab(hour=4, minute=0),  # Daily at 4 AM
        'args': (),
    },
}


# Task serialization
celery_app.conf.task_serializer = 'json'
celery_app.conf.accept_content = ['json']
celery_app.conf.result_serializer = 'json'


# Timezone configuration
celery_app.conf.timezone = 'UTC'
celery_app.conf.enable_utc = True


# Task execution settings
celery_app.conf.task_always_eager = False
celery_app.conf.task_eager_propagates = True
celery_app.conf.task_ignore_result = False
celery_app.conf.task_store_errors_even_if_ignored = True


# Task time limits
celery_app.conf.task_soft_time_limit = 300  # 5 minutes
celery_app.conf.task_time_limit = 600  # 10 minutes


# Retry settings
celery_app.conf.task_acks_late = True
celery_app.conf.task_reject_on_worker_lost = True


# Logging configuration
celery_app.conf.worker_log_format = '[%(asctime)s: %(levelname)s/%(processName)s] %(message)s'
celery_app.conf.worker_task_log_format = '[%(asctime)s: %(levelname)s/%(processName)s] [%(task_name)s(%(task_id)s)] %(message)s'


# Redis broker configuration
celery_app.conf.broker_transport_options = {
    'visibility_timeout': 3600,
    'fanout_prefix': True,
    'fanout_patterns': True,
    'socket_connect_timeout': 30,
    'socket_timeout': 30,
    'retry_on_timeout': True,
}


# Result backend configuration
celery_app.conf.result_backend_transport_options = {
    'visibility_timeout': 3600,
    'retry_on_timeout': True,
}


if __name__ == '__main__':
    celery_app.start()
