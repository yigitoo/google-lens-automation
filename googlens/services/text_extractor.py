"""
Text extraction and processing service for Google Lens data.

This module provides text processing functionality including:
- Text cleaning and normalization
- Keyword extraction
- Sentiment analysis
- Text classification
- Language detection
"""

import re
import string
from typing import Dict, List, Optional, Union, Any, Tuple
from collections import Counter, defaultdict
import json
import time

import numpy as np
from textblob import TextBlob
import nltk
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize, sent_tokenize
from nltk.stem import WordNetLemmatizer
from nltk.tag import pos_tag
from nltk.chunk import ne_chunk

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

try:
    nltk.data.find('taggers/averaged_perceptron_tagger')
except LookupError:
    nltk.download('averaged_perceptron_tagger')

try:
    nltk.data.find('chunkers/maxent_ne_chunker')
except LookupError:
    nltk.download('maxent_ne_chunker')


class TextExtractor:
    """
    Text extraction and processing service.

    Provides comprehensive text analysis capabilities including:
    - Text cleaning and normalization
    - Keyword extraction and analysis
    - Sentiment analysis
    - Text classification
    - Language detection
    - Named entity recognition
    - Readability metrics
    """

    def __init__(self):
        """Initialize the text extractor."""
        self.logger = get_logger(__name__)
        self.stop_words = set(stopwords.words('english'))
        self.lemmatizer = WordNetLemmatizer()

        # Common text patterns
        self.url_pattern = re.compile(r'https?://[^\s<>"{}|\\^`\[\]]+')
        self.email_pattern = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')
        self.phone_pattern = re.compile(r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b')
        self.hashtag_pattern = re.compile(r'#\w+')
        self.mention_pattern = re.compile(r'@\w+')

    def clean_text(self, text: str, remove_urls: bool = True, remove_emails: bool = True,
                   remove_phones: bool = True, remove_hashtags: bool = False,
                   remove_mentions: bool = False, normalize_whitespace: bool = True) -> str:
        """
        Clean and normalize text.

        Args:
            text: Input text to clean
            remove_urls: Whether to remove URLs
            remove_emails: Whether to remove email addresses
            remove_phones: Whether to remove phone numbers
            remove_hashtags: Whether to remove hashtags
            remove_mentions: Whether to remove mentions
            normalize_whitespace: Whether to normalize whitespace

        Returns:
            Cleaned text
        """
        if not text:
            return ""

        cleaned_text = text

        # Remove URLs
        if remove_urls:
            cleaned_text = self.url_pattern.sub('', cleaned_text)

        # Remove email addresses
        if remove_emails:
            cleaned_text = self.email_pattern.sub('', cleaned_text)

        # Remove phone numbers
        if remove_phones:
            cleaned_text = self.phone_pattern.sub('', cleaned_text)

        # Remove hashtags
        if remove_hashtags:
            cleaned_text = self.hashtag_pattern.sub('', cleaned_text)

        # Remove mentions
        if remove_mentions:
            cleaned_text = self.mention_pattern.sub('', cleaned_text)

        # Normalize whitespace
        if normalize_whitespace:
            cleaned_text = re.sub(r'\s+', ' ', cleaned_text).strip()

        return cleaned_text

    def analyze_text(self, text: str, include_entities: bool = True,
                    include_readability: bool = True) -> Dict[str, Any]:
        """
        Perform comprehensive text analysis.

        Args:
            text: Text to analyze
            include_entities: Whether to include named entity recognition
            include_readability: Whether to include readability metrics

        Returns:
            Dictionary with analysis results
        """
        if not text or not text.strip():
            return {"error": "Empty or invalid text"}

        try:
            self.logger.info(f"Analyzing text of length {len(text)}")

            # Clean text for analysis
            cleaned_text = self.clean_text(text)

            # Basic text statistics
            basic_stats = self._get_basic_stats(cleaned_text)

            # Sentiment analysis
            sentiment_analysis = self._analyze_sentiment(cleaned_text)

            # Keyword extraction
            keyword_analysis = self._extract_keywords(cleaned_text)

            # Language detection
            language_info = self._detect_language(cleaned_text)

            # Text classification
            classification = self._classify_text(cleaned_text)

            # Named entity recognition
            entities = {}
            if include_entities:
                entities = self._extract_entities(cleaned_text)

            # Readability metrics
            readability = {}
            if include_readability:
                readability = self._calculate_readability(cleaned_text)

            # Compile results
            analysis = {
                "basic_stats": basic_stats,
                "sentiment": sentiment_analysis,
                "keywords": keyword_analysis,
                "language": language_info,
                "classification": classification,
                "readability": readability
            }

            if entities:
                analysis["entities"] = entities

            return analysis

        except Exception as e:
            self.logger.error(f"Error analyzing text: {e}")
            return {"error": str(e)}

    def _get_basic_stats(self, text: str) -> Dict[str, Any]:
        """Get basic text statistics."""
        sentences = sent_tokenize(text)
        words = word_tokenize(text.lower())
        words = [word for word in words if word.isalnum()]

        return {
            "character_count": len(text),
            "word_count": len(words),
            "sentence_count": len(sentences),
            "unique_words": len(set(words)),
            "average_word_length": np.mean([len(word) for word in words]) if words else 0,
            "average_sentence_length": len(words) / len(sentences) if sentences else 0,
            "lexical_diversity": len(set(words)) / len(words) if words else 0
        }

    def _analyze_sentiment(self, text: str) -> Dict[str, Any]:
        """Analyze text sentiment."""
        blob = TextBlob(text)

        # Polarity ranges from -1 (negative) to 1 (positive)
        polarity = blob.sentiment.polarity

        # Subjectivity ranges from 0 (objective) to 1 (subjective)
        subjectivity = blob.sentiment.subjectivity

        # Categorize sentiment
        if polarity > 0.1:
            sentiment_category = "positive"
        elif polarity < -0.1:
            sentiment_category = "negative"
        else:
            sentiment_category = "neutral"

        # Categorize subjectivity
        if subjectivity > 0.5:
            subjectivity_category = "subjective"
        else:
            subjectivity_category = "objective"

        return {
            "polarity": polarity,
            "subjectivity": subjectivity,
            "sentiment_category": sentiment_category,
            "subjectivity_category": subjectivity_category,
            "confidence": abs(polarity)  # Higher absolute polarity = more confident
        }

    def _extract_keywords(self, text: str, max_keywords: int = 20) -> Dict[str, Any]:
        """Extract keywords from text."""
        # Tokenize and clean
        words = word_tokenize(text.lower())
        words = [word for word in words if word.isalnum() and word not in self.stop_words and len(word) > 2]

        # Lemmatize
        lemmatized_words = [self.lemmatizer.lemmatize(word) for word in words]

        # Count frequencies
        word_freq = Counter(lemmatized_words)

        # Get top keywords
        top_keywords = word_freq.most_common(max_keywords)

        # Calculate keyword density
        total_words = len(lemmatized_words)
        keyword_density = {word: (count / total_words) * 100 for word, count in top_keywords}

        return {
            "top_keywords": top_keywords,
            "keyword_density": keyword_density,
            "total_keywords": len(word_freq),
            "unique_keywords": len(set(lemmatized_words))
        }

    def _detect_language(self, text: str) -> Dict[str, Any]:
        """Detect language of text."""
        try:
            # Simple language detection based on common words
            english_words = {'the', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by'}
            spanish_words = {'el', 'la', 'de', 'que', 'y', 'en', 'un', 'es', 'se', 'no', 'te', 'lo'}
            french_words = {'le', 'la', 'de', 'et', 'en', 'un', 'est', 'se', 'ne', 'pas', 'du', 'que'}

            words = set(word_tokenize(text.lower()))

            # Calculate language scores
            english_score = len(words.intersection(english_words)) / len(words) if words else 0
            spanish_score = len(words.intersection(spanish_words)) / len(words) if words else 0
            french_score = len(words.intersection(french_words)) / len(words) if words else 0

            # Determine primary language
            scores = {
                'english': english_score,
                'spanish': spanish_score,
                'french': french_score
            }

            primary_language = max(scores, key=scores.get) if any(scores.values()) else 'unknown'
            confidence = max(scores.values()) if any(scores.values()) else 0

            return {
                "primary_language": primary_language,
                "confidence": confidence,
                "language_scores": scores
            }

        except Exception as e:
            self.logger.warning(f"Language detection failed: {e}")
            return {
                "primary_language": "unknown",
                "confidence": 0,
                "language_scores": {}
            }

    def _classify_text(self, text: str) -> Dict[str, Any]:
        """Classify text content type."""
        text_lower = text.lower()

        # Content type classification
        content_type = "general"
        if any(word in text_lower for word in ['price', 'cost', 'buy', 'purchase', 'sale']):
            content_type = "commercial"
        elif any(word in text_lower for word in ['news', 'report', 'announcement', 'update']):
            content_type = "news"
        elif any(word in text_lower for word in ['review', 'rating', 'opinion', 'feedback']):
            content_type = "review"
        elif any(word in text_lower for word in ['tutorial', 'guide', 'how to', 'instructions']):
            content_type = "instructional"

        # Topic classification
        topics = []
        topic_keywords = {
            'technology': ['computer', 'software', 'hardware', 'digital', 'tech'],
            'health': ['medical', 'health', 'medicine', 'treatment', 'symptoms'],
            'finance': ['money', 'financial', 'investment', 'bank', 'economy'],
            'education': ['learn', 'study', 'education', 'course', 'training'],
            'entertainment': ['movie', 'music', 'game', 'entertainment', 'fun']
        }

        for topic, keywords in topic_keywords.items():
            if any(keyword in text_lower for keyword in keywords):
                topics.append(topic)

        # Formality classification
        formal_words = ['therefore', 'consequently', 'furthermore', 'moreover', 'thus']
        informal_words = ['hey', 'cool', 'awesome', 'gonna', 'wanna']

        formal_count = sum(1 for word in formal_words if word in text_lower)
        informal_count = sum(1 for word in informal_words if word in text_lower)

        if formal_count > informal_count:
            formality = "formal"
        elif informal_count > formal_count:
            formality = "informal"
        else:
            formality = "neutral"

        return {
            "content_type": content_type,
            "topics": topics,
            "formality": formality,
            "intent": self._detect_intent(text_lower)
        }

    def _detect_intent(self, text: str) -> str:
        """Detect text intent."""
        if any(word in text for word in ['buy', 'purchase', 'order', 'shop']):
            return "purchase"
        elif any(word in text for word in ['learn', 'understand', 'explain', 'how']):
            return "informational"
        elif any(word in text for word in ['review', 'rate', 'opinion', 'feedback']):
            return "evaluative"
        elif any(word in text for word in ['help', 'support', 'assist', 'guide']):
            return "supportive"
        else:
            return "descriptive"

    def _extract_entities(self, text: str) -> Dict[str, Any]:
        """Extract named entities from text."""
        try:
            # Tokenize and tag
            tokens = word_tokenize(text)
            pos_tags = pos_tag(tokens)

            # Extract named entities
            named_entities = ne_chunk(pos_tags)

            # Categorize entities
            entities = defaultdict(list)
            for chunk in named_entities:
                if hasattr(chunk, 'label'):
                    entity_text = ' '.join(c[0] for c in chunk.leaves())
                    entities[chunk.label()].append(entity_text)

            return {
                "person": entities.get('PERSON', []),
                "organization": entities.get('ORGANIZATION', []),
                "location": entities.get('GPE', []) + entities.get('LOCATION', []),
                "date": entities.get('DATE', []),
                "money": entities.get('MONEY', []),
                "percent": entities.get('PERCENT', []),
                "time": entities.get('TIME', []),
                "facility": entities.get('FACILITY', []),
                "product": entities.get('PRODUCT', [])
            }

        except Exception as e:
            self.logger.warning(f"Entity extraction failed: {e}")
            return {}

    def _calculate_readability(self, text: str) -> Dict[str, Any]:
        """Calculate readability metrics."""
        try:
            sentences = sent_tokenize(text)
            words = word_tokenize(text.lower())
            words = [word for word in words if word.isalnum()]

            # Count syllables (simplified)
            syllable_count = sum(self._count_syllables(word) for word in words)

            # Flesch Reading Ease
            if len(sentences) > 0 and len(words) > 0:
                flesch_ease = 206.835 - (1.015 * (len(words) / len(sentences))) - (84.6 * (syllable_count / len(words)))
                flesch_ease = max(0, min(100, flesch_ease))
            else:
                flesch_ease = 0

            # Flesch-Kincaid Grade Level
            if len(sentences) > 0 and len(words) > 0:
                flesch_grade = (0.39 * (len(words) / len(sentences))) + (11.8 * (syllable_count / len(words))) - 15.59
                flesch_grade = max(0, flesch_grade)
            else:
                flesch_grade = 0

            # Gunning Fog Index
            complex_words = sum(1 for word in words if self._count_syllables(word) > 2)
            if len(sentences) > 0:
                fog_index = 0.4 * ((len(words) / len(sentences)) + (100 * (complex_words / len(words))))
            else:
                fog_index = 0

            # Categorize readability
            if flesch_ease >= 90:
                readability_level = "very_easy"
            elif flesch_ease >= 80:
                readability_level = "easy"
            elif flesch_ease >= 70:
                readability_level = "fairly_easy"
            elif flesch_ease >= 60:
                readability_level = "standard"
            elif flesch_ease >= 50:
                readability_level = "fairly_difficult"
            elif flesch_ease >= 30:
                readability_level = "difficult"
            else:
                readability_level = "very_difficult"

            return {
                "flesch_reading_ease": flesch_ease,
                "flesch_kincaid_grade": flesch_grade,
                "gunning_fog_index": fog_index,
                "readability_level": readability_level,
                "syllable_count": syllable_count,
                "complex_word_count": complex_words,
                "complex_word_ratio": complex_words / len(words) if words else 0
            }

        except Exception as e:
            self.logger.warning(f"Readability calculation failed: {e}")
            return {}

    def _count_syllables(self, word: str) -> int:
        """Count syllables in a word (simplified)."""
        word = word.lower()
        count = 0
        vowels = "aeiouy"
        on_vowel = False

        for char in word:
            is_vowel = char in vowels
            if is_vowel and not on_vowel:
                count += 1
            on_vowel = is_vowel

        # Handle edge cases
        if word.endswith('e'):
            count -= 1
        if count == 0:
            count = 1

        return count

    def extract_hashtags(self, text: str) -> List[str]:
        """Extract hashtags from text."""
        hashtags = self.hashtag_pattern.findall(text)
        return [tag.lower() for tag in hashtags]

    def extract_mentions(self, text: str) -> List[str]:
        """Extract mentions from text."""
        mentions = self.mention_pattern.findall(text)
        return [mention.lower() for mention in mentions]

    def extract_urls(self, text: str) -> List[str]:
        """Extract URLs from text."""
        urls = self.url_pattern.findall(text)
        return urls

    def extract_emails(self, text: str) -> List[str]:
        """Extract email addresses from text."""
        emails = self.email_pattern.findall(text)
        return emails

    def get_text_summary(self, text: str, max_sentences: int = 3) -> str:
        """Generate a text summary."""
        try:
            sentences = sent_tokenize(text)

            if len(sentences) <= max_sentences:
                return text

            # Simple extractive summarization (first few sentences)
            summary_sentences = sentences[:max_sentences]
            return ' '.join(summary_sentences)

        except Exception as e:
            self.logger.warning(f"Text summarization failed: {e}")
            return text[:200] + "..." if len(text) > 200 else text
