"""
Unit tests for Google Lens scraper functionality.

This module contains comprehensive tests for the core scraper,
enhanced scraper, and related components.
"""

import pytest
import tempfile
import os
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
from typing import Dict, Any

from ..core.scraper import GoogleLensScraper
from ..core.enhanced_scraper import EnhancedGoogleLensScraper, ScrapingResult, BatchResult
from ..config.settings import ScrapingSettings
from ..models.scraped_data import ScrapedData, Description, Link, SimilarImage


class TestGoogleLensScraper:
    """Test cases for the core GoogleLensScraper class."""

    @pytest.fixture
    def scraper(self):
        """Create a scraper instance for testing."""
        config = ScrapingSettings(
            headless=True,
            timeout=10,
            result_wait_time=1
        )
        return GoogleLensScraper(config)

    @pytest.fixture
    def mock_driver(self):
        """Create a mock WebDriver."""
        driver = Mock()
        driver.page_source = "<html><body>Test page</body></html>"
        driver.find_elements.return_value = []
        driver.save_screenshot.return_value = True
        return driver

    @pytest.fixture
    def sample_image_path(self):
        """Create a temporary sample image file."""
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as f:
            f.write(b'fake image data')
            return f.name

    def test_scraper_initialization(self, scraper):
        """Test scraper initialization."""
        assert scraper.config is not None
        assert scraper.driver is None
        assert scraper.wait is None
        assert scraper._is_initialized is False

    @patch('googlens.core.scraper.webdriver.Chrome')
    @patch('googlens.core.scraper.ChromeDriverManager')
    def test_initialize_success(self, mock_driver_manager, mock_chrome, scraper):
        """Test successful scraper initialization."""
        mock_driver_manager.return_value.install.return_value = "/path/to/chromedriver"
        mock_driver = Mock()
        mock_chrome.return_value = mock_driver

        scraper.initialize()

        assert scraper._is_initialized is True
        assert scraper.driver is not None
        assert scraper.wait is not None

    @patch('googlens.core.scraper.webdriver.Chrome')
    @patch('googlens.core.scraper.ChromeDriverManager')
    def test_initialize_failure(self, mock_driver_manager, mock_chrome, scraper):
        """Test scraper initialization failure."""
        mock_driver_manager.return_value.install.return_value = "/path/to/chromedriver"
        mock_chrome.side_effect = Exception("Driver initialization failed")

        with pytest.raises(Exception):
            scraper.initialize()

        assert scraper._is_initialized is False
        assert scraper.driver is None

    def test_cleanup(self, scraper, mock_driver):
        """Test scraper cleanup."""
        scraper.driver = mock_driver
        scraper._is_initialized = True

        scraper.cleanup()

        mock_driver.quit.assert_called_once()
        assert scraper.driver is None
        assert scraper._is_initialized is False

    def test_context_manager(self, scraper):
        """Test scraper as context manager."""
        with patch.object(scraper, 'initialize') as mock_init:
            with patch.object(scraper, 'cleanup') as mock_cleanup:
                with scraper:
                    pass

                mock_init.assert_called_once()
                mock_cleanup.assert_called_once()

    def test_upload_image_file_not_found(self, scraper):
        """Test upload_image with non-existent file."""
        scraper._is_initialized = True

        with pytest.raises(FileNotFoundError):
            scraper.upload_image("/nonexistent/image.jpg")

    def test_upload_image_not_initialized(self, scraper):
        """Test upload_image without initialization."""
        with pytest.raises(RuntimeError):
            scraper.upload_image("test.jpg")

    @patch('googlens.core.scraper.webdriver.Chrome')
    @patch('googlens.core.scraper.ChromeDriverManager')
    def test_extract_results(self, mock_driver_manager, mock_chrome, scraper):
        """Test result extraction."""
        mock_driver_manager.return_value.install.return_value = "/path/to/chromedriver"
        mock_driver = Mock()
        mock_driver.find_elements.return_value = []
        mock_chrome.return_value = mock_driver

        scraper.initialize()
        results = scraper.extract_results()

        assert isinstance(results, dict)
        assert 'descriptions' in results
        assert 'links' in results
        assert 'similar_images' in results
        assert 'shopping_results' in results
        assert 'text_results' in results

    def test_get_page_source_not_initialized(self, scraper):
        """Test get_page_source without initialization."""
        with pytest.raises(RuntimeError):
            scraper.get_page_source()

    def test_take_screenshot_not_initialized(self, scraper):
        """Test take_screenshot without initialization."""
        with pytest.raises(RuntimeError):
            scraper.take_screenshot("test.png")

    def test_take_screenshot_success(self, scraper, mock_driver):
        """Test successful screenshot capture."""
        scraper.driver = mock_driver
        scraper._is_initialized = True

        result = scraper.take_screenshot("test.png")
        assert result is True
        mock_driver.save_screenshot.assert_called_once_with("test.png")


class TestEnhancedGoogleLensScraper:
    """Test cases for the EnhancedGoogleLensScraper class."""

    @pytest.fixture
    def enhanced_scraper(self):
        """Create an enhanced scraper instance for testing."""
        config = ScrapingSettings(
            headless=True,
            timeout=10,
            result_wait_time=1
        )
        return EnhancedGoogleLensScraper(
            config=config,
            max_workers=2,
            retry_attempts=2,
            retry_delay=0.1,
            rate_limit_delay=0.1
        )

    @pytest.fixture
    def sample_image_paths(self):
        """Create temporary sample image files."""
        paths = []
        for i in range(3):
            with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as f:
                f.write(f'fake image data {i}'.encode())
                paths.append(f.name)
        return paths

    def test_enhanced_scraper_initialization(self, enhanced_scraper):
        """Test enhanced scraper initialization."""
        assert enhanced_scraper.max_workers == 2
        assert enhanced_scraper.retry_attempts == 2
        assert enhanced_scraper.retry_delay == 0.1
        assert enhanced_scraper.rate_limit_delay == 0.1
        assert len(enhanced_scraper.custom_user_agents) > 0
        assert enhanced_scraper.proxies == []

    def test_get_default_user_agents(self, enhanced_scraper):
        """Test default user agents generation."""
        user_agents = enhanced_scraper._get_default_user_agents()
        assert len(user_agents) > 0
        assert all('Mozilla' in ua for ua in user_agents)

    def test_get_next_proxy(self, enhanced_scraper):
        """Test proxy rotation."""
        enhanced_scraper.proxies = ['proxy1', 'proxy2', 'proxy3']

        proxy1 = enhanced_scraper._get_next_proxy()
        proxy2 = enhanced_scraper._get_next_proxy()
        proxy3 = enhanced_scraper._get_next_proxy()
        proxy4 = enhanced_scraper._get_next_proxy()  # Should wrap around

        assert proxy1 == 'proxy1'
        assert proxy2 == 'proxy2'
        assert proxy3 == 'proxy3'
        assert proxy4 == 'proxy1'

    def test_get_next_user_agent(self, enhanced_scraper):
        """Test user agent rotation."""
        ua1 = enhanced_scraper._get_next_user_agent()
        ua2 = enhanced_scraper._get_next_user_agent()

        assert ua1 in enhanced_scraper.custom_user_agents
        assert ua2 in enhanced_scraper.custom_user_agents

    @patch('time.sleep')
    def test_rate_limit(self, mock_sleep, enhanced_scraper):
        """Test rate limiting functionality."""
        enhanced_scraper._last_request_time = 0
        enhanced_scraper.rate_limit_delay = 1.0

        enhanced_scraper._rate_limit()

        # Should not sleep if enough time has passed
        mock_sleep.assert_not_called()

    @patch.object(EnhancedGoogleLensScraper, 'scrape_image')
    @patch.object(EnhancedGoogleLensScraper, 'initialize')
    def test_scrape_image_with_retry_success(self, mock_init, mock_scrape, enhanced_scraper, sample_image_paths):
        """Test successful scraping with retry."""
        mock_scrape.return_value = Mock(spec=ScrapedData)

        result = enhanced_scraper.scrape_image_with_retry(sample_image_paths[0])

        assert result.success is True
        assert result.data is not None
        assert result.retries == 0

    @patch.object(EnhancedGoogleLensScraper, 'scrape_image')
    @patch.object(EnhancedGoogleLensScraper, 'initialize')
    @patch('time.sleep')
    def test_scrape_image_with_retry_failure(self, mock_sleep, mock_init, mock_scrape, enhanced_scraper, sample_image_paths):
        """Test scraping with retry on failure."""
        mock_scrape.side_effect = Exception("Scraping failed")

        result = enhanced_scraper.scrape_image_with_retry(sample_image_paths[0])

        assert result.success is False
        assert result.error is not None
        assert result.retries == 2

    @patch.object(EnhancedGoogleLensScraper, 'scrape_image_with_retry')
    def test_scrape_batch(self, mock_scrape_with_retry, enhanced_scraper, sample_image_paths):
        """Test batch scraping functionality."""
        # Mock successful results
        mock_results = []
        for i, path in enumerate(sample_image_paths):
            mock_result = ScrapingResult(
                success=True,
                data=Mock(spec=ScrapedData),
                duration=1.0,
                retries=0
            )
            mock_results.append(mock_result)

        mock_scrape_with_retry.side_effect = mock_results

        result = enhanced_scraper.scrape_batch(sample_image_paths)

        assert isinstance(result, BatchResult)
        assert result.total_images == 3
        assert result.successful == 3
        assert result.failed == 0
        assert len(result.results) == 3

    def test_scrape_directory(self, enhanced_scraper, tmp_path):
        """Test directory scraping."""
        # Create test images in directory
        for i in range(3):
            (tmp_path / f"image_{i}.jpg").write_bytes(b"fake image data")

        with patch.object(enhanced_scraper, 'scrape_batch') as mock_batch:
            mock_batch.return_value = Mock(spec=BatchResult)

            result = enhanced_scraper.scrape_directory(tmp_path)

            mock_batch.assert_called_once()
            assert len(mock_batch.call_args[0][0]) == 3

    def test_scrape_directory_no_images(self, enhanced_scraper, tmp_path):
        """Test directory scraping with no images."""
        result = enhanced_scraper.scrape_directory(tmp_path)

        assert result.total_images == 0
        assert result.successful == 0
        assert result.failed == 0

    def test_get_performance_stats(self, enhanced_scraper):
        """Test performance statistics."""
        stats = enhanced_scraper.get_performance_stats()

        assert stats['max_workers'] == 2
        assert stats['retry_attempts'] == 2
        assert stats['use_proxies'] is False
        assert stats['proxy_count'] == 0
        assert stats['user_agent_count'] > 0

    def test_add_remove_proxy(self, enhanced_scraper):
        """Test proxy management."""
        assert len(enhanced_scraper.proxies) == 0

        enhanced_scraper.add_proxy("proxy1")
        assert len(enhanced_scraper.proxies) == 1
        assert "proxy1" in enhanced_scraper.proxies

        enhanced_scraper.remove_proxy("proxy1")
        assert len(enhanced_scraper.proxies) == 0

    def test_add_remove_user_agent(self, enhanced_scraper):
        """Test user agent management."""
        initial_count = len(enhanced_scraper.custom_user_agents)

        enhanced_scraper.add_user_agent("Custom UA")
        assert len(enhanced_scraper.custom_user_agents) == initial_count + 1

        enhanced_scraper.remove_user_agent("Custom UA")
        assert len(enhanced_scraper.custom_user_agents) == initial_count


class TestScrapingResult:
    """Test cases for ScrapingResult dataclass."""

    def test_scraping_result_creation(self):
        """Test ScrapingResult creation."""
        result = ScrapingResult(
            success=True,
            data=Mock(spec=ScrapedData),
            duration=1.5,
            retries=1
        )

        assert result.success is True
        assert result.data is not None
        assert result.duration == 1.5
        assert result.retries == 1
        assert result.error is None

    def test_scraping_result_failure(self):
        """Test ScrapingResult for failed scraping."""
        result = ScrapingResult(
            success=False,
            error="Test error",
            duration=2.0,
            retries=3
        )

        assert result.success is False
        assert result.error == "Test error"
        assert result.duration == 2.0
        assert result.retries == 3
        assert result.data is None


class TestBatchResult:
    """Test cases for BatchResult dataclass."""

    def test_batch_result_creation(self):
        """Test BatchResult creation."""
        results = [Mock(spec=ScrapingResult) for _ in range(3)]

        batch_result = BatchResult(
            total_images=3,
            successful=2,
            failed=1,
            results=results,
            total_duration=5.0,
            average_duration=1.67
        )

        assert batch_result.total_images == 3
        assert batch_result.successful == 2
        assert batch_result.failed == 1
        assert len(batch_result.results) == 3
        assert batch_result.total_duration == 5.0
        assert batch_result.average_duration == 1.67


class TestAsyncEnhancedScraper:
    """Test cases for AsyncEnhancedScraper class."""

    @pytest.fixture
    def async_scraper(self):
        """Create an async scraper instance for testing."""
        config = ScrapingSettings(
            headless=True,
            timeout=10,
            result_wait_time=1
        )
        return AsyncEnhancedScraper(
            config=config,
            max_concurrent=3,
            retry_attempts=2,
            retry_delay=0.1,
            rate_limit_delay=0.1
        )

    @pytest.mark.asyncio
    async def test_async_scraper_initialization(self, async_scraper):
        """Test async scraper initialization."""
        assert async_scraper.max_concurrent == 3
        assert async_scraper.retry_attempts == 2
        assert async_scraper._semaphore._value == 3

    @pytest.mark.asyncio
    async def test_scrape_image_async(self, async_scraper, sample_image_paths):
        """Test async image scraping."""
        with patch('asyncio.get_event_loop') as mock_loop:
            mock_loop.return_value.run_in_executor.return_value = ScrapingResult(
                success=True,
                data=Mock(spec=ScrapedData),
                duration=1.0,
                retries=0
            )

            result = await async_scraper.scrape_image_async(sample_image_paths[0])

            assert result.success is True
            assert result.data is not None

    @pytest.mark.asyncio
    async def test_scrape_batch_async(self, async_scraper, sample_image_paths):
        """Test async batch scraping."""
        with patch.object(async_scraper, 'scrape_image_async') as mock_async_scrape:
            mock_async_scrape.return_value = ScrapingResult(
                success=True,
                data=Mock(spec=ScrapedData),
                duration=1.0,
                retries=0
            )

            result = await async_scraper.scrape_batch_async(sample_image_paths)

            assert isinstance(result, BatchResult)
            assert result.total_images == 3
            assert result.successful == 3
            assert result.failed == 0


# Cleanup function for temporary files
def cleanup_temp_files(file_paths):
    """Clean up temporary test files."""
    for path in file_paths:
        try:
            if os.path.exists(path):
                os.unlink(path)
        except Exception:
            pass


@pytest.fixture(autouse=True)
def cleanup_after_tests(sample_image_paths):
    """Automatically clean up after tests."""
    yield
    cleanup_temp_files(sample_image_paths)
