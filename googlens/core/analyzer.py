"""
Data analyzer for Google Lens scraped data.

This module provides analysis and insights for scraped data,
including text analysis, link analysis, and trend detection.
"""

import re
import json
import time
from collections import Counter, defaultdict
from typing import Dict, List, Optional, Union, Any, Tuple
from pathlib import Path
from datetime import datetime, timedelta
from urllib.parse import urlparse, parse_qs

import numpy as np
from textblob import TextBlob
import nltk
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize
from nltk.stem import WordNetLemmatizer

from ..models.scraped_data import ScrapedData, Description, Link, SimilarImage
from ..utils.logging import get_logger

# Download required NLTK data
try:
    nltk.data.find('tokenizers/punkt')
except LookupError:
    nltk.download('punkt')

try:
    nltk.data.find('corpora/stopwords')
except LookupError:
    nltk.download('stopwords')

try:
    nltk.data.find('corpora/wordnet')
except LookupError:
    nltk.download('wordnet')


class DataAnalyzer:
    """
    Analyzer for Google Lens scraped data.

    Provides various analysis methods including:
    - Text sentiment analysis
    - Keyword extraction
    - Link analysis
    - Trend detection
    - Data quality assessment
    """

    def __init__(self):
        """Initialize the data analyzer."""
        self.logger = get_logger(__name__)
        self.stop_words = set(stopwords.words('english'))
        self.lemmatizer = WordNetLemmatizer()

    def analyze_single_data(self, scraped_data: ScrapedData) -> Dict[str, Any]:
        """
        Analyze a single scraped data object.

        Args:
            scraped_data: ScrapedData object to analyze

        Returns:
            Dictionary containing analysis results
        """
        self.logger.info(f"Analyzing scraped data for {scraped_data.image_path}")

        analysis = {
            "basic_stats": self._get_basic_stats(scraped_data),
            "text_analysis": self._analyze_text(scraped_data),
            "link_analysis": self._analyze_links(scraped_data),
            "image_analysis": self._analyze_images(scraped_data),
            "quality_score": self._calculate_quality_score(scraped_data),
            "metadata_analysis": self._analyze_metadata(scraped_data)
        }

        return analysis

    def analyze_batch_data(self, scraped_data_list: List[ScrapedData]) -> Dict[str, Any]:
        """
        Analyze multiple scraped data objects.

        Args:
            scraped_data_list: List of ScrapedData objects

        Returns:
            Dictionary containing batch analysis results
        """
        self.logger.info(f"Analyzing batch of {len(scraped_data_list)} scraped data objects")

        if not scraped_data_list:
            return {"error": "No data to analyze"}

        # Individual analyses
        individual_analyses = [
            self.analyze_single_data(data) for data in scraped_data_list
        ]

        # Aggregate analysis
        batch_analysis = {
            "summary": self._get_batch_summary(scraped_data_list),
            "trends": self._detect_trends(scraped_data_list),
            "correlations": self._find_correlations(scraped_data_list),
            "quality_distribution": self._analyze_quality_distribution(individual_analyses),
            "text_patterns": self._analyze_text_patterns(scraped_data_list),
            "link_patterns": self._analyze_link_patterns(scraped_data_list),
            "domain_analysis": self._analyze_domains(scraped_data_list)
        }

        return batch_analysis

    def _get_basic_stats(self, scraped_data: ScrapedData) -> Dict[str, Any]:
        """Get basic statistics for scraped data."""
        return {
            "total_descriptions": len(scraped_data.descriptions),
            "total_links": len(scraped_data.links),
            "total_similar_images": len(scraped_data.similar_images),
            "total_text_length": sum(len(desc.text) for desc in scraped_data.descriptions),
            "average_description_length": np.mean([len(desc.text) for desc in scraped_data.descriptions]) if scraped_data.descriptions else 0,
            "unique_domains": len(set(link.domain for link in scraped_data.links)),
            "has_metadata": bool(scraped_data.metadata)
        }

    def _analyze_text(self, scraped_data: ScrapedData) -> Dict[str, Any]:
        """Analyze text content from descriptions."""
        if not scraped_data.descriptions:
            return {"error": "No descriptions to analyze"}

        all_text = " ".join(desc.text for desc in scraped_data.descriptions)

        # Tokenize and clean
        tokens = word_tokenize(all_text.lower())
        tokens = [token for token in tokens if token.isalnum() and token not in self.stop_words]

        # Lemmatize
        lemmatized_tokens = [self.lemmatizer.lemmatize(token) for token in tokens]

        # Keyword frequency
        keyword_freq = Counter(lemmatized_tokens)
        top_keywords = keyword_freq.most_common(10)

        # Sentiment analysis
        sentiment_scores = []
        for desc in scraped_data.descriptions:
            blob = TextBlob(desc.text)
            sentiment_scores.append(blob.sentiment.polarity)

        avg_sentiment = np.mean(sentiment_scores) if sentiment_scores else 0

        # Text complexity
        avg_sentence_length = np.mean([
            len(sent.split()) for desc in scraped_data.descriptions
            for sent in desc.text.split('.') if sent.strip()
        ]) if scraped_data.descriptions else 0

        return {
            "total_words": len(tokens),
            "unique_words": len(set(lemmatized_tokens)),
            "top_keywords": top_keywords,
            "sentiment_score": avg_sentiment,
            "sentiment_category": self._categorize_sentiment(avg_sentiment),
            "average_sentence_length": avg_sentence_length,
            "text_complexity": self._calculate_text_complexity(all_text),
            "language_detection": self._detect_language(all_text)
        }

    def _analyze_links(self, scraped_data: ScrapedData) -> Dict[str, Any]:
        """Analyze link data."""
        if not scraped_data.links:
            return {"error": "No links to analyze"}

        # Domain analysis
        domains = [link.domain for link in scraped_data.links]
        domain_freq = Counter(domains)

        # Link types
        link_types = [link.link_type for link in scraped_data.links]
        type_freq = Counter(link_types)

        # URL patterns
        url_patterns = []
        for link in scraped_data.links:
            parsed_url = urlparse(link.url)
            url_patterns.append({
                "scheme": parsed_url.scheme,
                "netloc": parsed_url.netloc,
                "path_depth": len([p for p in parsed_url.path.split('/') if p]),
                "has_query": bool(parsed_url.query),
                "has_fragment": bool(parsed_url.fragment)
            })

        # Average path depth
        avg_path_depth = np.mean([p["path_depth"] for p in url_patterns])

        return {
            "total_links": len(scraped_data.links),
            "unique_domains": len(set(domains)),
            "top_domains": domain_freq.most_common(5),
            "link_type_distribution": dict(type_freq),
            "average_path_depth": avg_path_depth,
            "url_patterns": url_patterns,
            "secure_links": len([link for link in scraped_data.links if link.url.startswith('https')]),
            "link_diversity_score": self._calculate_link_diversity(scraped_data.links)
        }

    def _analyze_images(self, scraped_data: ScrapedData) -> Dict[str, Any]:
        """Analyze similar images data."""
        if not scraped_data.similar_images:
            return {"error": "No similar images to analyze"}

        # Image types
        image_types = [img.image_type for img in scraped_data.similar_images]
        type_freq = Counter(image_types)

        # Alt text analysis
        alt_texts = [img.alt_text for img in scraped_data.similar_images if img.alt_text]
        avg_alt_length = np.mean([len(alt) for alt in alt_texts]) if alt_texts else 0

        return {
            "total_similar_images": len(scraped_data.similar_images),
            "image_type_distribution": dict(type_freq),
            "images_with_alt_text": len(alt_texts),
            "average_alt_text_length": avg_alt_length,
            "image_diversity_score": self._calculate_image_diversity(scraped_data.similar_images)
        }

    def _analyze_metadata(self, scraped_data: ScrapedData) -> Dict[str, Any]:
        """Analyze metadata if available."""
        if not scraped_data.metadata:
            return {"error": "No metadata available"}

        metadata = scraped_data.metadata

        analysis = {
            "metadata_keys": list(metadata.keys()),
            "has_shopping_results": "shopping_results" in metadata,
            "has_text_results": "text_results" in metadata,
            "scraped_at": metadata.get("scraped_at"),
            "scraper_version": metadata.get("scraper_version")
        }

        # Analyze shopping results if available
        if "shopping_results" in metadata:
            shopping_results = metadata["shopping_results"]
            analysis["shopping_results_count"] = len(shopping_results)
            analysis["shopping_result_types"] = list(set(
                result.get("type", "unknown") for result in shopping_results
            ))

        # Analyze text results if available
        if "text_results" in metadata:
            text_results = metadata["text_results"]
            analysis["text_results_count"] = len(text_results)
            analysis["text_result_types"] = list(set(
                result.get("type", "unknown") for result in text_results
            ))

        return analysis

    def _calculate_quality_score(self, scraped_data: ScrapedData) -> float:
        """Calculate overall quality score for scraped data."""
        score = 0.0
        max_score = 100.0

        # Description quality (30 points)
        if scraped_data.descriptions:
            desc_lengths = [len(desc.text) for desc in scraped_data.descriptions]
            avg_length = np.mean(desc_lengths)
            if avg_length > 50:
                score += 30
            elif avg_length > 20:
                score += 20
            elif avg_length > 10:
                score += 10

        # Link quality (25 points)
        if scraped_data.links:
            unique_domains = len(set(link.domain for link in scraped_data.links))
            if unique_domains >= 5:
                score += 25
            elif unique_domains >= 3:
                score += 20
            elif unique_domains >= 1:
                score += 15

        # Image quality (20 points)
        if scraped_data.similar_images:
            images_with_alt = len([img for img in scraped_data.similar_images if img.alt_text])
            alt_ratio = images_with_alt / len(scraped_data.similar_images)
            score += 20 * alt_ratio

        # Metadata quality (15 points)
        if scraped_data.metadata:
            metadata_keys = len(scraped_data.metadata.keys())
            if metadata_keys >= 3:
                score += 15
            elif metadata_keys >= 1:
                score += 10

        # Data completeness (10 points)
        completeness = 0
        if scraped_data.descriptions:
            completeness += 1
        if scraped_data.links:
            completeness += 1
        if scraped_data.similar_images:
            completeness += 1
        if scraped_data.metadata:
            completeness += 1
        score += (completeness / 4) * 10

        return min(score, max_score)

    def _get_batch_summary(self, scraped_data_list: List[ScrapedData]) -> Dict[str, Any]:
        """Get summary statistics for batch data."""
        total_items = len(scraped_data_list)

        if total_items == 0:
            return {"error": "No data to summarize"}

        # Calculate averages
        total_descriptions = sum(len(data.descriptions) for data in scraped_data_list)
        total_links = sum(len(data.links) for data in scraped_data_list)
        total_images = sum(len(data.similar_images) for data in scraped_data_list)

        quality_scores = [self._calculate_quality_score(data) for data in scraped_data_list]

        return {
            "total_items": total_items,
            "average_descriptions_per_item": total_descriptions / total_items,
            "average_links_per_item": total_links / total_items,
            "average_images_per_item": total_images / total_items,
            "average_quality_score": np.mean(quality_scores),
            "quality_score_std": np.std(quality_scores),
            "min_quality_score": min(quality_scores),
            "max_quality_score": max(quality_scores),
            "items_with_descriptions": len([data for data in scraped_data_list if data.descriptions]),
            "items_with_links": len([data for data in scraped_data_list if data.links]),
            "items_with_images": len([data for data in scraped_data_list if data.similar_images])
        }

    def _detect_trends(self, scraped_data_list: List[ScrapedData]) -> Dict[str, Any]:
        """Detect trends in batch data."""
        if len(scraped_data_list) < 2:
            return {"error": "Insufficient data for trend detection"}

        # Analyze quality trends
        quality_scores = [self._calculate_quality_score(data) for data in scraped_data_list]

        # Simple trend detection (increasing/decreasing)
        if len(quality_scores) >= 2:
            trend = "increasing" if quality_scores[-1] > quality_scores[0] else "decreasing"
        else:
            trend = "stable"

        # Domain frequency trends
        all_domains = []
        for data in scraped_data_list:
            all_domains.extend([link.domain for link in data.links])

        domain_freq = Counter(all_domains)

        return {
            "quality_trend": trend,
            "quality_correlation": np.corrcoef(range(len(quality_scores)), quality_scores)[0, 1] if len(quality_scores) > 1 else 0,
            "top_domains": domain_freq.most_common(10),
            "domain_diversity": len(set(all_domains))
        }

    def _find_correlations(self, scraped_data_list: List[ScrapedData]) -> Dict[str, Any]:
        """Find correlations between different metrics."""
        if len(scraped_data_list) < 2:
            return {"error": "Insufficient data for correlation analysis"}

        # Extract metrics
        desc_counts = [len(data.descriptions) for data in scraped_data_list]
        link_counts = [len(data.links) for data in scraped_data_list]
        image_counts = [len(data.similar_images) for data in scraped_data_list]
        quality_scores = [self._calculate_quality_score(data) for data in scraped_data_list]

        correlations = {}

        # Calculate correlations
        if len(desc_counts) > 1:
            correlations["desc_quality_correlation"] = np.corrcoef(desc_counts, quality_scores)[0, 1]
            correlations["desc_link_correlation"] = np.corrcoef(desc_counts, link_counts)[0, 1]
            correlations["desc_image_correlation"] = np.corrcoef(desc_counts, image_counts)[0, 1]

        if len(link_counts) > 1:
            correlations["link_quality_correlation"] = np.corrcoef(link_counts, quality_scores)[0, 1]
            correlations["link_image_correlation"] = np.corrcoef(link_counts, image_counts)[0, 1]

        if len(image_counts) > 1:
            correlations["image_quality_correlation"] = np.corrcoef(image_counts, quality_scores)[0, 1]

        return correlations

    def _analyze_quality_distribution(self, individual_analyses: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Analyze the distribution of quality scores."""
        quality_scores = []
        for analysis in individual_analyses:
            if "quality_score" in analysis:
                quality_scores.append(analysis["quality_score"])

        if not quality_scores:
            return {"error": "No quality scores available"}

        # Calculate percentiles
        percentiles = np.percentile(quality_scores, [25, 50, 75, 90, 95])

        return {
            "mean": np.mean(quality_scores),
            "median": np.median(quality_scores),
            "std": np.std(quality_scores),
            "min": min(quality_scores),
            "max": max(quality_scores),
            "percentiles": {
                "25th": percentiles[0],
                "50th": percentiles[1],
                "75th": percentiles[2],
                "90th": percentiles[3],
                "95th": percentiles[4]
            },
            "quality_categories": {
                "excellent": len([s for s in quality_scores if s >= 80]),
                "good": len([s for s in quality_scores if 60 <= s < 80]),
                "fair": len([s for s in quality_scores if 40 <= s < 60]),
                "poor": len([s for s in quality_scores if s < 40])
            }
        }

    def _analyze_text_patterns(self, scraped_data_list: List[ScrapedData]) -> Dict[str, Any]:
        """Analyze text patterns across multiple data points."""
        all_keywords = []
        all_sentiments = []

        for data in scraped_data_list:
            if data.descriptions:
                # Collect keywords
                all_text = " ".join(desc.text for desc in data.descriptions)
                tokens = word_tokenize(all_text.lower())
                tokens = [token for token in tokens if token.isalnum() and token not in self.stop_words]
                all_keywords.extend(tokens)

                # Collect sentiments
                for desc in data.descriptions:
                    blob = TextBlob(desc.text)
                    all_sentiments.append(blob.sentiment.polarity)

        if not all_keywords:
            return {"error": "No text data available"}

        keyword_freq = Counter(all_keywords)

        return {
            "total_keywords": len(all_keywords),
            "unique_keywords": len(set(all_keywords)),
            "top_keywords": keyword_freq.most_common(20),
            "average_sentiment": np.mean(all_sentiments) if all_sentiments else 0,
            "sentiment_distribution": {
                "positive": len([s for s in all_sentiments if s > 0.1]),
                "neutral": len([s for s in all_sentiments if -0.1 <= s <= 0.1]),
                "negative": len([s for s in all_sentiments if s < -0.1])
            }
        }

    def _analyze_link_patterns(self, scraped_data_list: List[ScrapedData]) -> Dict[str, Any]:
        """Analyze link patterns across multiple data points."""
        all_domains = []
        all_link_types = []

        for data in scraped_data_list:
            all_domains.extend([link.domain for link in data.links])
            all_link_types.extend([link.link_type for link in data.links])

        if not all_domains:
            return {"error": "No link data available"}

        domain_freq = Counter(all_domains)
        type_freq = Counter(all_link_types)

        return {
            "total_links": len(all_domains),
            "unique_domains": len(set(all_domains)),
            "top_domains": domain_freq.most_common(15),
            "link_type_distribution": dict(type_freq),
            "domain_diversity_index": len(set(all_domains)) / len(all_domains) if all_domains else 0
        }

    def _analyze_domains(self, scraped_data_list: List[ScrapedData]) -> Dict[str, Any]:
        """Analyze domain patterns and characteristics."""
        domain_data = defaultdict(lambda: {"count": 0, "link_types": [], "text_lengths": []})

        for data in scraped_data_list:
            for link in data.links:
                domain_data[link.domain]["count"] += 1
                domain_data[link.domain]["link_types"].append(link.link_type)

            # Associate text length with domains
            if data.descriptions:
                total_text_length = sum(len(desc.text) for desc in data.descriptions)
                for link in data.links:
                    domain_data[link.domain]["text_lengths"].append(total_text_length)

        # Calculate domain statistics
        domain_stats = {}
        for domain, data in domain_data.items():
            domain_stats[domain] = {
                "link_count": data["count"],
                "unique_link_types": len(set(data["link_types"])),
                "average_text_length": np.mean(data["text_lengths"]) if data["text_lengths"] else 0
            }

        return {
            "total_domains": len(domain_stats),
            "domain_statistics": domain_stats,
            "most_frequent_domains": sorted(domain_stats.items(), key=lambda x: x[1]["link_count"], reverse=True)[:10]
        }

    def _categorize_sentiment(self, sentiment_score: float) -> str:
        """Categorize sentiment score."""
        if sentiment_score > 0.1:
            return "positive"
        elif sentiment_score < -0.1:
            return "negative"
        else:
            return "neutral"

    def _calculate_text_complexity(self, text: str) -> float:
        """Calculate text complexity score."""
        sentences = text.split('.')
        words = text.split()

        if not sentences or not words:
            return 0.0

        avg_sentence_length = len(words) / len(sentences)
        unique_words = len(set(words))
        lexical_diversity = unique_words / len(words) if words else 0

        # Simple complexity formula
        complexity = (avg_sentence_length * 0.5) + (lexical_diversity * 50)
        return min(complexity, 100.0)

    def _detect_language(self, text: str) -> str:
        """Detect language of text (simplified)."""
        # Simple language detection based on common words
        english_words = {'the', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by'}
        words = set(text.lower().split())

        english_ratio = len(words.intersection(english_words)) / len(words) if words else 0

        if english_ratio > 0.1:
            return "english"
        else:
            return "unknown"

    def _calculate_link_diversity(self, links: List[Link]) -> float:
        """Calculate link diversity score."""
        if not links:
            return 0.0

        unique_domains = len(set(link.domain for link in links))
        total_links = len(links)

        return (unique_domains / total_links) * 100

    def _calculate_image_diversity(self, images: List[SimilarImage]) -> float:
        """Calculate image diversity score."""
        if not images:
            return 0.0

        unique_types = len(set(img.image_type for img in images))
        total_images = len(images)

        return (unique_types / total_images) * 100
