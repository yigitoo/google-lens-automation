"""
Enhanced Google Lens scraper with advanced features.

This module provides an enhanced version of the core scraper with
additional features like batch processing, retry logic, proxy support,
and performance optimization.
"""

import asyncio
import time
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, List, Optional, Union, Any, Callable, Generator
from dataclasses import dataclass
from urllib.parse import urlparse

import aiohttp
import asyncio
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.common.exceptions import (
    TimeoutException,
    WebDriverException,
    SessionNotCreatedException
)
from webdriver_manager.chrome import ChromeDriverManager

from .scraper import GoogleLensScraper
from ..models.scraped_data import ScrapedData
from ..config.settings import ScrapingSettings
from ..utils.logging import get_logger


@dataclass
class ScrapingResult:
    """Result of a scraping operation."""
    success: bool
    data: Optional[ScrapedData] = None
    error: Optional[str] = None
    duration: float = 0.0
    retries: int = 0


@dataclass
class BatchResult:
    """Result of a batch scraping operation."""
    total_images: int
    successful: int
    failed: int
    results: List[ScrapingResult]
    total_duration: float
    average_duration: float


class EnhancedGoogleLensScraper(GoogleLensScraper):
    """
    Enhanced Google Lens scraper with advanced features.

    Features:
    - Batch processing with concurrency
    - Retry logic with exponential backoff
    - Proxy support
    - Performance monitoring
    - Rate limiting
    - Result caching
    - Custom user agents
    """

    def __init__(
        self,
        config: Optional[ScrapingSettings] = None,
        max_workers: int = 3,
        retry_attempts: int = 3,
        retry_delay: float = 1.0,
        rate_limit_delay: float = 2.0,
        use_proxies: bool = False,
        proxies: Optional[List[str]] = None,
        custom_user_agents: Optional[List[str]] = None
    ):
        """
        Initialize the enhanced scraper.

        Args:
            config: Scraping configuration
            max_workers: Maximum number of concurrent workers
            retry_attempts: Number of retry attempts for failed scrapes
            retry_delay: Base delay between retries (exponential backoff)
            rate_limit_delay: Delay between requests to avoid rate limiting
            use_proxies: Whether to use proxy rotation
            proxies: List of proxy URLs
            custom_user_agents: List of custom user agents for rotation
        """
        super().__init__(config)
        self.max_workers = max_workers
        self.retry_attempts = retry_attempts
        self.retry_delay = retry_delay
        self.rate_limit_delay = rate_limit_delay
        self.use_proxies = use_proxies
        self.proxies = proxies or []
        self.custom_user_agents = custom_user_agents or self._get_default_user_agents()
        self.logger = get_logger(__name__)
        self._current_proxy_index = 0
        self._current_user_agent_index = 0
        self._last_request_time = 0

    def _get_default_user_agents(self) -> List[str]:
        """Get default user agents for rotation."""
        return [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/121.0",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:109.0) Gecko/20100101 Firefox/121.0"
        ]

    def _get_next_proxy(self) -> Optional[str]:
        """Get the next proxy from the rotation."""
        if not self.proxies:
            return None
        proxy = self.proxies[self._current_proxy_index]
        self._current_proxy_index = (self._current_proxy_index + 1) % len(self.proxies)
        return proxy

    def _get_next_user_agent(self) -> str:
        """Get the next user agent from the rotation."""
        user_agent = self.custom_user_agents[self._current_user_agent_index]
        self._current_user_agent_index = (self._current_user_agent_index + 1) % len(self.custom_user_agents)
        return user_agent

    def _rate_limit(self) -> None:
        """Apply rate limiting between requests."""
        current_time = time.time()
        time_since_last = current_time - self._last_request_time
        if time_since_last < self.rate_limit_delay:
            sleep_time = self.rate_limit_delay - time_since_last
            time.sleep(sleep_time)
        self._last_request_time = time.time()

    def initialize(self) -> None:
        """Initialize the enhanced scraper with additional options."""
        if self._is_initialized:
            return

        try:
            self.logger.info("Initializing enhanced Google Lens scraper")

            # Set up Chrome options with enhanced features
            chrome_options = Options()

            if self.config.headless:
                chrome_options.add_argument("--headless")

            # Basic options
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--disable-gpu")
            chrome_options.add_argument("--window-size=1920,1080")
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)

            # Enhanced anti-detection
            chrome_options.add_argument("--disable-web-security")
            chrome_options.add_argument("--allow-running-insecure-content")
            chrome_options.add_argument("--disable-features=VizDisplayCompositor")

            # Performance optimizations
            chrome_options.add_argument("--disable-extensions")
            chrome_options.add_argument("--disable-plugins")
            chrome_options.add_argument("--disable-images")  # Optional: disable images for faster loading
            chrome_options.add_argument("--disable-javascript")  # Optional: disable JS if not needed

            # User agent rotation
            user_agent = self._get_next_user_agent()
            chrome_options.add_argument(f"user-agent={user_agent}")

            # Proxy support
            if self.use_proxies and self.proxies:
                proxy = self._get_next_proxy()
                if proxy:
                    chrome_options.add_argument(f"--proxy-server={proxy}")
                    self.logger.info(f"Using proxy: {proxy}")

            # Initialize Chrome driver
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)

            # Execute script to remove webdriver property
            self.driver.execute_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            )

            # Set up wait object
            self.wait = WebDriverWait(self.driver, self.config.timeout)

            # Navigate to Google Lens
            self.driver.get("https://lens.google.com/")

            # Wait for page to load
            self.wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "body"))
            )

            self._is_initialized = True
            self.logger.info("Enhanced Google Lens scraper initialized successfully")

        except Exception as e:
            self.logger.error(f"Failed to initialize enhanced scraper: {e}")
            self.cleanup()
            raise

    def scrape_image_with_retry(
        self,
        image_path: Union[str, Path],
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> ScrapingResult:
        """
        Scrape an image with retry logic and exponential backoff.

        Args:
            image_path: Path to the image file
            progress_callback: Optional callback for progress updates

        Returns:
            ScrapingResult object
        """
        start_time = time.time()
        last_error = None

        for attempt in range(self.retry_attempts + 1):
            try:
                self.logger.info(f"Scraping attempt {attempt + 1}/{self.retry_attempts + 1} for {image_path}")

                # Apply rate limiting
                self._rate_limit()

                # Initialize if needed
                if not self._is_initialized:
                    self.initialize()

                # Perform the scrape
                result = self.scrape_image(image_path)

                if result:
                    duration = time.time() - start_time
                    self.logger.info(f"Successfully scraped {image_path} in {duration:.2f}s")
                    return ScrapingResult(
                        success=True,
                        data=result,
                        duration=duration,
                        retries=attempt
                    )
                else:
                    raise Exception("No data extracted")

            except Exception as e:
                last_error = str(e)
                self.logger.warning(f"Attempt {attempt + 1} failed for {image_path}: {e}")

                # Clean up for retry
                self.cleanup()

                # Wait before retry (exponential backoff)
                if attempt < self.retry_attempts:
                    wait_time = self.retry_delay * (2 ** attempt) + random.uniform(0, 1)
                    self.logger.info(f"Waiting {wait_time:.2f}s before retry")
                    time.sleep(wait_time)

        # All attempts failed
        duration = time.time() - start_time
        self.logger.error(f"All scraping attempts failed for {image_path}: {last_error}")
        return ScrapingResult(
            success=False,
            error=last_error,
            duration=duration,
            retries=self.retry_attempts
        )

    def scrape_batch(
        self,
        image_paths: List[Union[str, Path]],
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> BatchResult:
        """
        Scrape multiple images concurrently.

        Args:
            image_paths: List of image paths to scrape
            progress_callback: Optional callback for progress updates

        Returns:
            BatchResult object
        """
        start_time = time.time()
        results = []
        successful = 0
        failed = 0

        self.logger.info(f"Starting batch scrape of {len(image_paths)} images")

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Submit all tasks
            future_to_path = {
                executor.submit(self.scrape_image_with_retry, path): path
                for path in image_paths
            }

            # Process completed tasks
            for i, future in enumerate(as_completed(future_to_path)):
                path = future_to_path[future]
                try:
                    result = future.result()
                    results.append(result)

                    if result.success:
                        successful += 1
                    else:
                        failed += 1

                    # Call progress callback
                    if progress_callback:
                        progress_callback(i + 1, len(image_paths))

                    self.logger.info(f"Completed {i + 1}/{len(image_paths)}: {path}")

                except Exception as e:
                    failed += 1
                    self.logger.error(f"Error processing {path}: {e}")
                    results.append(ScrapingResult(
                        success=False,
                        error=str(e),
                        retries=0
                    ))

        total_duration = time.time() - start_time
        average_duration = total_duration / len(image_paths) if image_paths else 0

        self.logger.info(f"Batch scrape completed: {successful} successful, {failed} failed, "
                        f"total time: {total_duration:.2f}s")

        return BatchResult(
            total_images=len(image_paths),
            successful=successful,
            failed=failed,
            results=results,
            total_duration=total_duration,
            average_duration=average_duration
        )

    def scrape_directory(
        self,
        directory_path: Union[str, Path],
        file_patterns: Optional[List[str]] = None,
        recursive: bool = True,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> BatchResult:
        """
        Scrape all images in a directory.

        Args:
            directory_path: Path to the directory
            file_patterns: List of file patterns to match (e.g., ["*.jpg", "*.png"])
            recursive: Whether to search recursively
            progress_callback: Optional callback for progress updates

        Returns:
            BatchResult object
        """
        directory_path = Path(directory_path)
        if not directory_path.exists():
            raise FileNotFoundError(f"Directory not found: {directory_path}")

        # Default file patterns
        if file_patterns is None:
            file_patterns = ["*.jpg", "*.jpeg", "*.png", "*.gif", "*.bmp", "*.webp"]

        # Find all matching files
        image_paths = []
        for pattern in file_patterns:
            if recursive:
                image_paths.extend(directory_path.rglob(pattern))
            else:
                image_paths.extend(directory_path.glob(pattern))

        # Convert to list and remove duplicates
        image_paths = list(set(image_paths))

        if not image_paths:
            self.logger.warning(f"No images found in {directory_path}")
            return BatchResult(
                total_images=0,
                successful=0,
                failed=0,
                results=[],
                total_duration=0,
                average_duration=0
            )

        self.logger.info(f"Found {len(image_paths)} images in {directory_path}")
        return self.scrape_batch(image_paths, progress_callback)

    def get_performance_stats(self) -> Dict[str, Any]:
        """Get performance statistics."""
        return {
            "max_workers": self.max_workers,
            "retry_attempts": self.retry_attempts,
            "retry_delay": self.retry_delay,
            "rate_limit_delay": self.rate_limit_delay,
            "use_proxies": self.use_proxies,
            "proxy_count": len(self.proxies),
            "user_agent_count": len(self.custom_user_agents),
            "is_initialized": self._is_initialized
        }

    def set_rate_limit(self, delay: float) -> None:
        """Set the rate limit delay between requests."""
        self.rate_limit_delay = delay
        self.logger.info(f"Rate limit delay set to {delay}s")

    def add_proxy(self, proxy: str) -> None:
        """Add a proxy to the rotation."""
        if proxy not in self.proxies:
            self.proxies.append(proxy)
            self.logger.info(f"Added proxy: {proxy}")

    def remove_proxy(self, proxy: str) -> None:
        """Remove a proxy from the rotation."""
        if proxy in self.proxies:
            self.proxies.remove(proxy)
            self.logger.info(f"Removed proxy: {proxy}")

    def add_user_agent(self, user_agent: str) -> None:
        """Add a custom user agent to the rotation."""
        if user_agent not in self.custom_user_agents:
            self.custom_user_agents.append(user_agent)
            self.logger.info(f"Added user agent: {user_agent}")

    def remove_user_agent(self, user_agent: str) -> None:
        """Remove a user agent from the rotation."""
        if user_agent in self.custom_user_agents:
            self.custom_user_agents.remove(user_agent)
            self.logger.info(f"Removed user agent: {user_agent}")


class AsyncEnhancedScraper:
    """
    Asynchronous version of the enhanced scraper for high-performance scenarios.
    """

    def __init__(
        self,
        config: Optional[ScrapingSettings] = None,
        max_concurrent: int = 5,
        retry_attempts: int = 3,
        retry_delay: float = 1.0,
        rate_limit_delay: float = 1.0
    ):
        """
        Initialize the async scraper.

        Args:
            config: Scraping configuration
            max_concurrent: Maximum number of concurrent scrapers
            retry_attempts: Number of retry attempts
            retry_delay: Base delay between retries
            rate_limit_delay: Delay between requests
        """
        self.config = config or ScrapingSettings()
        self.max_concurrent = max_concurrent
        self.retry_attempts = retry_attempts
        self.retry_delay = retry_delay
        self.rate_limit_delay = rate_limit_delay
        self.logger = get_logger(__name__)
        self._semaphore = asyncio.Semaphore(max_concurrent)

    async def scrape_image_async(
        self,
        image_path: Union[str, Path]
    ) -> ScrapingResult:
        """
        Scrape an image asynchronously.

        Args:
            image_path: Path to the image file

        Returns:
            ScrapingResult object
        """
        async with self._semaphore:
            # Run the synchronous scraper in a thread pool
            loop = asyncio.get_event_loop()
            scraper = EnhancedGoogleLensScraper(self.config)

            try:
                result = await loop.run_in_executor(
                    None,
                    scraper.scrape_image_with_retry,
                    image_path
                )
                return result
            finally:
                scraper.cleanup()

    async def scrape_batch_async(
        self,
        image_paths: List[Union[str, Path]]
    ) -> BatchResult:
        """
        Scrape multiple images asynchronously.

        Args:
            image_paths: List of image paths to scrape

        Returns:
            BatchResult object
        """
        start_time = time.time()

        # Create tasks for all images
        tasks = [
            self.scrape_image_async(path)
            for path in image_paths
        ]

        # Wait for all tasks to complete
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Process results
        successful = 0
        failed = 0
        processed_results = []

        for i, result in enumerate(results):
            if isinstance(result, Exception):
                failed += 1
                processed_results.append(ScrapingResult(
                    success=False,
                    error=str(result),
                    retries=0
                ))
            elif result.success:
                successful += 1
                processed_results.append(result)
            else:
                failed += 1
                processed_results.append(result)

        total_duration = time.time() - start_time
        average_duration = total_duration / len(image_paths) if image_paths else 0

        return BatchResult(
            total_images=len(image_paths),
            successful=successful,
            failed=failed,
            results=processed_results,
            total_duration=total_duration,
            average_duration=average_duration
        )
