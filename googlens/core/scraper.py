"""
Core Google Lens scraper implementation.

This module provides the main scraping functionality for Google Lens,
including image upload, result extraction, and data processing.
"""

import asyncio
import time
from pathlib import Path
from typing import Dict, List, Optional, Union, Any
from urllib.parse import urlparse

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    WebDriverException,
    ElementClickInterceptedException
)
from webdriver_manager.chrome import ChromeDriverManager

from ..models.scraped_data import ScrapedData, Description, Link, SimilarImage
from ..config.settings import ScrapingSettings
from ..utils.logging import LoggerMixin, get_logger


class GoogleLensScraper(LoggerMixin):
    """
    Core Google Lens scraper for extracting visual search results.

    This class handles the main scraping operations including:
    - Browser automation with Selenium
    - Image upload to Google Lens
    - Result extraction and parsing
    - Error handling and retry logic
    """

    def __init__(self, config: Optional[ScrapingSettings] = None):
        """
        Initialize the Google Lens scraper.

        Args:
            config: Scraping configuration settings
        """
        self.config = config or ScrapingSettings()
        self.logger = get_logger(__name__)
        self.driver: Optional[webdriver.Chrome] = None
        self.wait: Optional[WebDriverWait] = None
        self._is_initialized = False

    def __enter__(self):
        """Context manager entry."""
        self.initialize()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.cleanup()

    def initialize(self) -> None:
        """Initialize the web driver and set up the scraper."""
        if self._is_initialized:
            return

        try:
            self.logger.info("Initializing Google Lens scraper")

            # Set up Chrome options
            chrome_options = Options()

            if self.config.headless:
                chrome_options.add_argument("--headless")

            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--disable-gpu")
            chrome_options.add_argument("--window-size=1920,1080")
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)

            # User agent to avoid detection
            chrome_options.add_argument(
                "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )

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
            self.logger.info("Google Lens scraper initialized successfully")

        except Exception as e:
            self.logger.error(f"Failed to initialize scraper: {e}")
            self.cleanup()
            raise

    def cleanup(self) -> None:
        """Clean up resources and close the web driver."""
        if self.driver:
            try:
                self.driver.quit()
            except Exception as e:
                self.logger.warning(f"Error closing driver: {e}")
            finally:
                self.driver = None
                self.wait = None
                self._is_initialized = False

    def upload_image(self, image_path: Union[str, Path]) -> bool:
        """
        Upload an image to Google Lens.

        Args:
            image_path: Path to the image file

        Returns:
            True if upload successful, False otherwise
        """
        if not self._is_initialized:
            raise RuntimeError("Scraper not initialized. Call initialize() first.")

        image_path = Path(image_path)
        if not image_path.exists():
            raise FileNotFoundError(f"Image file not found: {image_path}")

        try:
            self.logger.info(f"Uploading image: {image_path}")

            # Find and click the upload button
            upload_button = self.wait.until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "[aria-label='Upload an image']"))
            )
            upload_button.click()

            # Find the file input element
            file_input = self.wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "input[type='file']"))
            )

            # Upload the image
            file_input.send_keys(str(image_path.absolute()))

            # Wait for upload to complete and results to load
            self.wait.until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "[data-ved]"))
            )

            # Additional wait for results to fully load
            time.sleep(self.config.result_wait_time)

            self.logger.info("Image uploaded successfully")
            return True

        except TimeoutException:
            self.logger.error("Timeout while uploading image")
            return False
        except Exception as e:
            self.logger.error(f"Error uploading image: {e}")
            return False

    def extract_results(self) -> Dict[str, Any]:
        """
        Extract all results from the current Google Lens page.

        Returns:
            Dictionary containing extracted data
        """
        if not self._is_initialized:
            raise RuntimeError("Scraper not initialized. Call initialize() first.")

        try:
            self.logger.info("Extracting results from Google Lens")

            results = {
                "descriptions": [],
                "links": [],
                "similar_images": [],
                "shopping_results": [],
                "text_results": []
            }

            # Extract descriptions
            results["descriptions"] = self._extract_descriptions()

            # Extract links
            results["links"] = self._extract_links()

            # Extract similar images
            results["similar_images"] = self._extract_similar_images()

            # Extract shopping results
            results["shopping_results"] = self._extract_shopping_results()

            # Extract text results
            results["text_results"] = self._extract_text_results()

            self.logger.info(f"Extracted {len(results['descriptions'])} descriptions, "
                           f"{len(results['links'])} links, "
                           f"{len(results['similar_images'])} similar images")

            return results

        except Exception as e:
            self.logger.error(f"Error extracting results: {e}")
            return {}

    def _extract_descriptions(self) -> List[Dict[str, str]]:
        """Extract description elements from the page."""
        descriptions = []

        try:
            # Look for description elements
            description_elements = self.driver.find_elements(
                By.CSS_SELECTOR,
                "[data-ved] [role='main'] [data-ved]"
            )

            for element in description_elements[:self.config.max_descriptions]:
                try:
                    text = element.text.strip()
                    if text and len(text) > 10:  # Filter out very short descriptions
                        descriptions.append({
                            "text": text,
                            "source": "google_lens"
                        })
                except Exception as e:
                    self.logger.debug(f"Error extracting description: {e}")

        except Exception as e:
            self.logger.warning(f"Error extracting descriptions: {e}")

        return descriptions

    def _extract_links(self) -> List[Dict[str, str]]:
        """Extract link elements from the page."""
        links = []

        try:
            # Look for link elements
            link_elements = self.driver.find_elements(
                By.CSS_SELECTOR,
                "a[href]"
            )

            for element in link_elements[:self.config.max_links]:
                try:
                    href = element.get_attribute("href")
                    text = element.text.strip()

                    if href and href.startswith("http"):
                        # Parse URL to get domain
                        parsed_url = urlparse(href)
                        domain = parsed_url.netloc

                        links.append({
                            "url": href,
                            "text": text or domain,
                            "domain": domain,
                            "type": "web_result"
                        })
                except Exception as e:
                    self.logger.debug(f"Error extracting link: {e}")

        except Exception as e:
            self.logger.warning(f"Error extracting links: {e}")

        return links

    def _extract_similar_images(self) -> List[Dict[str, str]]:
        """Extract similar image elements from the page."""
        similar_images = []

        try:
            # Look for image elements
            image_elements = self.driver.find_elements(
                By.CSS_SELECTOR,
                "img[src]"
            )

            for element in image_elements[:self.config.max_similar_images]:
                try:
                    src = element.get_attribute("src")
                    alt = element.get_attribute("alt") or ""

                    if src and src.startswith("http"):
                        similar_images.append({
                            "url": src,
                            "alt_text": alt,
                            "type": "similar_image"
                        })
                except Exception as e:
                    self.logger.debug(f"Error extracting similar image: {e}")

        except Exception as e:
            self.logger.warning(f"Error extracting similar images: {e}")

        return similar_images

    def _extract_shopping_results(self) -> List[Dict[str, Any]]:
        """Extract shopping result elements from the page."""
        shopping_results = []

        try:
            # Look for shopping result elements
            shopping_elements = self.driver.find_elements(
                By.CSS_SELECTOR,
                "[data-ved] [role='main'] [data-ved]"
            )

            for element in shopping_elements[:self.config.max_shopping_results]:
                try:
                    # This is a simplified extraction - in practice, you'd need
                    # more specific selectors for shopping results
                    text = element.text.strip()
                    if text and any(keyword in text.lower() for keyword in
                                  ["price", "buy", "shop", "sale", "$"]):
                        shopping_results.append({
                            "text": text,
                            "type": "shopping_result"
                        })
                except Exception as e:
                    self.logger.debug(f"Error extracting shopping result: {e}")

        except Exception as e:
            self.logger.warning(f"Error extracting shopping results: {e}")

        return shopping_results

    def _extract_text_results(self) -> List[Dict[str, str]]:
        """Extract text result elements from the page."""
        text_results = []

        try:
            # Look for text result elements
            text_elements = self.driver.find_elements(
                By.CSS_SELECTOR,
                "[data-ved] [role='main'] [data-ved]"
            )

            for element in text_elements[:self.config.max_text_results]:
                try:
                    text = element.text.strip()
                    if text and len(text) > 5:
                        text_results.append({
                            "text": text,
                            "type": "text_result"
                        })
                except Exception as e:
                    self.logger.debug(f"Error extracting text result: {e}")

        except Exception as e:
            self.logger.warning(f"Error extracting text results: {e}")

        return text_results

    def scrape_image(self, image_path: Union[str, Path]) -> Optional[ScrapedData]:
        """
        Complete scraping workflow for a single image.

        Args:
            image_path: Path to the image file

        Returns:
            ScrapedData object or None if failed
        """
        try:
            self.logger.info(f"Starting scrape for image: {image_path}")

            # Upload the image
            if not self.upload_image(image_path):
                return None

            # Extract results
            results = self.extract_results()

            if not results:
                self.logger.warning("No results extracted")
                return None

            # Create ScrapedData object
            scraped_data = ScrapedData(
                image_path=str(image_path),
                descriptions=[
                    Description(text=desc["text"], source=desc["source"])
                    for desc in results["descriptions"]
                ],
                links=[
                    Link(
                        url=link["url"],
                        text=link["text"],
                        domain=link["domain"],
                        link_type=link["type"]
                    )
                    for link in results["links"]
                ],
                similar_images=[
                    SimilarImage(
                        url=img["url"],
                        alt_text=img["alt_text"],
                        image_type=img["type"]
                    )
                    for img in results["similar_images"]
                ],
                metadata={
                    "shopping_results": results["shopping_results"],
                    "text_results": results["text_results"],
                    "scraped_at": time.time(),
                    "scraper_version": "2.0.0"
                }
            )

            self.logger.info(f"Successfully scraped image: {image_path}")
            return scraped_data

        except Exception as e:
            self.logger.error(f"Error scraping image {image_path}: {e}")
            return None

    def get_page_source(self) -> str:
        """Get the current page source for debugging."""
        if not self._is_initialized:
            raise RuntimeError("Scraper not initialized. Call initialize() first.")
        return self.driver.page_source

    def take_screenshot(self, path: Union[str, Path]) -> bool:
        """
        Take a screenshot of the current page.

        Args:
            path: Path to save the screenshot

        Returns:
            True if successful, False otherwise
        """
        if not self._is_initialized:
            raise RuntimeError("Scraper not initialized. Call initialize() first.")

        try:
            self.driver.save_screenshot(str(path))
            self.logger.info(f"Screenshot saved to: {path}")
            return True
        except Exception as e:
            self.logger.error(f"Error taking screenshot: {e}")
            return False
