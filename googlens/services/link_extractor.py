"""
Link extraction and validation service for Google Lens data.

This module provides link processing functionality including:
- Link validation and filtering
- Domain analysis
- Link categorization
- Duplicate detection
- Link quality assessment
"""

import re
import time
import asyncio
from typing import Dict, List, Optional, Union, Any, Set
from urllib.parse import urlparse, parse_qs, urljoin, urlunparse
from collections import defaultdict
import aiohttp
import tldextract
from validators import url as url_validator

from ..models.scraped_data import Link
from ..utils.logging import get_logger


class LinkExtractor:
    """
    Link extraction and validation service.

    Provides methods for processing, validating, and analyzing links
    extracted from Google Lens results.
    """

    def __init__(self, max_concurrent_requests: int = 10, timeout: int = 10):
        """
        Initialize the link extractor.

        Args:
            max_concurrent_requests: Maximum concurrent HTTP requests
            timeout: Request timeout in seconds
        """
        self.max_concurrent_requests = max_concurrent_requests
        self.timeout = timeout
        self.logger = get_logger(__name__)
        self._session: Optional[aiohttp.ClientSession] = None
        self._semaphore = asyncio.Semaphore(max_concurrent_requests)

    async def __aenter__(self):
        """Async context manager entry."""
        await self._create_session()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self._close_session()

    async def _create_session(self) -> None:
        """Create aiohttp session."""
        if self._session is None:
            connector = aiohttp.TCPConnector(limit=self.max_concurrent_requests)
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._session = aiohttp.ClientSession(
                connector=connector,
                timeout=timeout,
                headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
                }
            )

    async def _close_session(self) -> None:
        """Close aiohttp session."""
        if self._session:
            await self._session.close()
            self._session = None

    def extract_links_from_text(self, text: str) -> List[Dict[str, str]]:
        """
        Extract links from text content.

        Args:
            text: Text content to extract links from

        Returns:
            List of extracted link dictionaries
        """
        # URL regex pattern
        url_pattern = r'https?://(?:[-\w.])+(?:[:\d]+)?(?:/(?:[\w/_.])*(?:\?(?:[\w&=%.])*)?(?:#(?:[\w.])*)?)?'

        links = []
        matches = re.finditer(url_pattern, text, re.IGNORECASE)

        for match in matches:
            url = match.group()
            if self._is_valid_url(url):
                parsed_url = urlparse(url)
                domain = parsed_url.netloc

                links.append({
                    'url': url,
                    'text': self._extract_link_text(text, match.start(), match.end()),
                    'domain': domain,
                    'type': self._categorize_link(url)
                })

        return links

    def _is_valid_url(self, url: str) -> bool:
        """
        Check if URL is valid.

        Args:
            url: URL to validate

        Returns:
            True if valid, False otherwise
        """
        try:
            return url_validator(url)
        except Exception:
            return False

    def _extract_link_text(self, text: str, start: int, end: int) -> str:
        """
        Extract descriptive text around a link.

        Args:
            text: Full text content
            start: Link start position
            end: Link end position

        Returns:
            Extracted link text
        """
        # Extract text around the link (50 characters before and after)
        context_start = max(0, start - 50)
        context_end = min(len(text), end + 50)
        context = text[context_start:context_end]

        # Clean up the context
        context = re.sub(r'\s+', ' ', context).strip()

        # If context is too long, truncate it
        if len(context) > 100:
            context = context[:97] + "..."

        return context or "Link"

    def _categorize_link(self, url: str) -> str:
        """
        Categorize link based on domain and path.

        Args:
            url: URL to categorize

        Returns:
            Link category
        """
        parsed_url = urlparse(url)
        domain = parsed_url.netloc.lower()
        path = parsed_url.path.lower()

        # Social media
        social_domains = {
            'facebook.com', 'fb.com', 'instagram.com', 'twitter.com', 'x.com',
            'linkedin.com', 'youtube.com', 'tiktok.com', 'snapchat.com'
        }
        if domain in social_domains or any(social in domain for social in social_domains):
            return 'social_media'

        # E-commerce
        ecommerce_domains = {
            'amazon.com', 'ebay.com', 'etsy.com', 'shopify.com', 'walmart.com',
            'target.com', 'bestbuy.com', 'newegg.com'
        }
        if domain in ecommerce_domains or any(ecom in domain for ecom in ecommerce_domains):
            return 'ecommerce'

        # News/media
        news_keywords = ['news', 'media', 'press', 'article', 'blog']
        if any(keyword in domain for keyword in news_keywords):
            return 'news_media'

        # Educational
        edu_keywords = ['edu', 'university', 'college', 'school', 'academy']
        if any(keyword in domain for keyword in edu_keywords):
            return 'educational'

        # Government
        gov_keywords = ['gov', 'government', 'official']
        if any(keyword in domain for keyword in gov_keywords):
            return 'government'

        # Default
        return 'web_result'

    def filter_links(self, links: List[Link], filters: Dict[str, Any]) -> List[Link]:
        """
        Filter links based on criteria.

        Args:
            links: List of links to filter
            filters: Filter criteria

        Returns:
            Filtered list of links
        """
        filtered_links = links

        # Filter by domain
        if 'domains' in filters:
            allowed_domains = set(filters['domains'])
            filtered_links = [link for link in filtered_links if link.domain in allowed_domains]

        # Filter by link type
        if 'link_types' in filters:
            allowed_types = set(filters['link_types'])
            filtered_links = [link for link in filtered_links if link.link_type in allowed_types]

        # Filter by URL pattern
        if 'url_pattern' in filters:
            pattern = re.compile(filters['url_pattern'], re.IGNORECASE)
            filtered_links = [link for link in filtered_links if pattern.search(link.url)]

        # Filter duplicates
        if filters.get('remove_duplicates', True):
            filtered_links = self._remove_duplicates(filtered_links)

        # Limit results
        if 'limit' in filters:
            filtered_links = filtered_links[:filters['limit']]

        return filtered_links

    def _remove_duplicates(self, links: List[Link]) -> List[Link]:
        """
        Remove duplicate links.

        Args:
            links: List of links

        Returns:
            List with duplicates removed
        """
        seen_urls = set()
        unique_links = []

        for link in links:
            # Normalize URL for comparison
            normalized_url = self._normalize_url(link.url)
            if normalized_url not in seen_urls:
                seen_urls.add(normalized_url)
                unique_links.append(link)

        return unique_links

    def _normalize_url(self, url: str) -> str:
        """
        Normalize URL for comparison.

        Args:
            url: URL to normalize

        Returns:
            Normalized URL
        """
        parsed = urlparse(url)

        # Remove common tracking parameters
        query_params = parse_qs(parsed.query)
        filtered_params = {}

        for key, values in query_params.items():
            # Keep important parameters, remove tracking ones
            if key.lower() not in ['utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content', 'ref', 'source']:
                filtered_params[key] = values

        # Rebuild query string
        new_query = '&'.join([f"{k}={v[0]}" for k, v in filtered_params.items() if v])

        # Rebuild URL
        normalized = urlunparse((
            parsed.scheme,
            parsed.netloc.lower(),
            parsed.path.rstrip('/'),
            parsed.params,
            new_query,
            ''  # Remove fragment
        ))

        return normalized

    async def validate_links(self, links: List[Link]) -> List[Dict[str, Any]]:
        """
        Validate links by checking if they are accessible.

        Args:
            links: List of links to validate

        Returns:
            List of validation results
        """
        if not self._session:
            await self._create_session()

        validation_tasks = []
        for link in links:
            task = self._validate_single_link(link)
            validation_tasks.append(task)

        results = await asyncio.gather(*validation_tasks, return_exceptions=True)

        # Process results
        validation_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                validation_results.append({
                    'link': links[i],
                    'valid': False,
                    'error': str(result),
                    'status_code': None,
                    'response_time': None
                })
            else:
                validation_results.append(result)

        return validation_results

    async def _validate_single_link(self, link: Link) -> Dict[str, Any]:
        """
        Validate a single link.

        Args:
            link: Link to validate

        Returns:
            Validation result
        """
        async with self._semaphore:
            start_time = time.time()

            try:
                async with self._session.head(link.url, allow_redirects=True) as response:
                    response_time = time.time() - start_time

                    return {
                        'link': link,
                        'valid': response.status < 400,
                        'status_code': response.status,
                        'response_time': response_time,
                        'error': None
                    }

            except asyncio.TimeoutError:
                return {
                    'link': link,
                    'valid': False,
                    'error': 'Timeout',
                    'status_code': None,
                    'response_time': time.time() - start_time
                }

            except Exception as e:
                return {
                    'link': link,
                    'valid': False,
                    'error': str(e),
                    'status_code': None,
                    'response_time': time.time() - start_time
                }

    def analyze_link_patterns(self, links: List[Link]) -> Dict[str, Any]:
        """
        Analyze patterns in link data.

        Args:
            links: List of links to analyze

        Returns:
            Analysis results
        """
        if not links:
            return {'error': 'No links to analyze'}

        # Domain analysis
        domains = [link.domain for link in links]
        domain_freq = defaultdict(int)
        for domain in domains:
            domain_freq[domain] += 1

        # Link type analysis
        link_types = [link.link_type for link in links]
        type_freq = defaultdict(int)
        for link_type in link_types:
            type_freq[link_type] += 1

        # URL structure analysis
        url_structures = []
        for link in links:
            parsed = urlparse(link.url)
            structure = {
                'scheme': parsed.scheme,
                'path_depth': len([p for p in parsed.path.split('/') if p]),
                'has_query': bool(parsed.query),
                'has_fragment': bool(parsed.fragment)
            }
            url_structures.append(structure)

        # Calculate averages
        avg_path_depth = sum(s['path_depth'] for s in url_structures) / len(url_structures)
        query_ratio = sum(1 for s in url_structures if s['has_query']) / len(url_structures)
        fragment_ratio = sum(1 for s in url_structures if s['has_fragment']) / len(url_structures)

        # Security analysis
        secure_links = sum(1 for link in links if link.url.startswith('https'))
        security_ratio = secure_links / len(links)

        return {
            'total_links': len(links),
            'unique_domains': len(set(domains)),
            'domain_distribution': dict(domain_freq),
            'link_type_distribution': dict(type_freq),
            'url_structure': {
                'average_path_depth': avg_path_depth,
                'query_parameter_ratio': query_ratio,
                'fragment_ratio': fragment_ratio
            },
            'security': {
                'secure_links': secure_links,
                'security_ratio': security_ratio
            },
            'top_domains': sorted(domain_freq.items(), key=lambda x: x[1], reverse=True)[:10],
            'top_link_types': sorted(type_freq.items(), key=lambda x: x[1], reverse=True)
        }

    def extract_domain_info(self, domain: str) -> Dict[str, Any]:
        """
        Extract information about a domain.

        Args:
            domain: Domain to analyze

        Returns:
            Domain information
        """
        try:
            extracted = tldextract.extract(domain)

            return {
                'full_domain': domain,
                'subdomain': extracted.subdomain,
                'domain': extracted.domain,
                'suffix': extracted.suffix,
                'registered_domain': extracted.registered_domain,
                'is_valid': bool(extracted.domain and extracted.suffix),
                'domain_type': self._classify_domain_type(extracted)
            }

        except Exception as e:
            self.logger.error(f"Error extracting domain info for {domain}: {e}")
            return {
                'full_domain': domain,
                'error': str(e)
            }

    def _classify_domain_type(self, extracted) -> str:
        """
        Classify domain type based on TLD and domain.

        Args:
            extracted: TLD extraction result

        Returns:
            Domain type classification
        """
        suffix = extracted.suffix.lower()
        domain = extracted.domain.lower()

        # Country codes
        if len(suffix) == 2 and suffix.isalpha():
            return 'country_specific'

        # Generic TLDs
        generic_tlds = {
            'com', 'org', 'net', 'edu', 'gov', 'mil', 'int',
            'info', 'biz', 'name', 'pro', 'museum', 'coop', 'aero'
        }

        if suffix in generic_tlds:
            if suffix == 'edu':
                return 'educational'
            elif suffix == 'gov':
                return 'government'
            elif suffix == 'mil':
                return 'military'
            elif suffix == 'org':
                return 'organization'
            else:
                return 'commercial'

        # New gTLDs
        new_gtlds = {
            'app', 'dev', 'io', 'ai', 'tech', 'digital', 'online',
            'site', 'web', 'blog', 'shop', 'store', 'cloud'
        }

        if suffix in new_gtlds:
            return 'modern_tech'

        return 'other'

    def get_link_quality_score(self, link: Link, validation_result: Optional[Dict[str, Any]] = None) -> float:
        """
        Calculate quality score for a link.

        Args:
            link: Link to score
            validation_result: Optional validation result

        Returns:
            Quality score (0-100)
        """
        score = 0.0

        # URL structure (20 points)
        parsed = urlparse(link.url)
        if parsed.scheme == 'https':
            score += 10
        if len(parsed.path) > 1:
            score += 5
        if not parsed.query:  # Clean URLs get bonus
            score += 5

        # Domain quality (30 points)
        domain_info = self.extract_domain_info(link.domain)
        if domain_info.get('is_valid', False):
            score += 15
        if domain_info.get('domain_type') in ['commercial', 'organization', 'educational']:
            score += 15

        # Link text quality (25 points)
        if link.text and len(link.text.strip()) > 10:
            score += 15
        if link.text and not link.text.startswith('http'):
            score += 10

        # Link type (15 points)
        good_types = ['web_result', 'news_media', 'educational']
        if link.link_type in good_types:
            score += 15
        elif link.link_type == 'social_media':
            score += 10
        else:
            score += 5

        # Validation result (10 points)
        if validation_result and validation_result.get('valid', False):
            score += 10
            # Bonus for fast response
            response_time = validation_result.get('response_time', 0)
            if response_time < 1.0:
                score += 5

        return min(score, 100.0)

    def sort_links_by_quality(self, links: List[Link], validation_results: Optional[List[Dict[str, Any]]] = None) -> List[Link]:
        """
        Sort links by quality score.

        Args:
            links: List of links to sort
            validation_results: Optional validation results

        Returns:
            Sorted list of links
        """
        if validation_results:
            # Create mapping for quick lookup
            validation_map = {result['link'].url: result for result in validation_results}
        else:
            validation_map = {}

        # Calculate scores and sort
        scored_links = []
        for link in links:
            validation_result = validation_map.get(link.url)
            score = self.get_link_quality_score(link, validation_result)
            scored_links.append((link, score))

        # Sort by score (descending)
        scored_links.sort(key=lambda x: x[1], reverse=True)

        return [link for link, score in scored_links]
