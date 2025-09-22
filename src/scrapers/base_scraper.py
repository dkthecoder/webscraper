from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
import time
import random
import logging
from datetime import datetime

from models.business import BusinessContact
from utils.config_loader import ConfigLoader

class BaseScraper(ABC):
    """
    Abstract base class for all scrapers
    Provides common functionality like rate limiting, error handling, and logging
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger = None):
        self.config = config
        self.logger = logger or logging.getLogger(self.__class__.__name__)
        self.rate_limiter = self._setup_rate_limiter()
        self.error_count = 0
        self.success_count = 0
        self.session_start_time = datetime.now()

    def _setup_rate_limiter(self) -> Dict[str, float]:
        """Initialize rate limiting configuration"""
        rate_config = self.config.get('global_settings', {}).get('rate_limiting', {})
        return {
            'google_maps_delay': rate_config.get('google_maps_delay', 2.0),
            'website_crawl_delay': rate_config.get('website_crawl_delay', 1.5),
            'social_media_delay': rate_config.get('social_media_delay', 3.0),
            'auto_adjust': rate_config.get('auto_adjust', True),
            'max_delay': rate_config.get('max_delay', 10.0)
        }

    @abstractmethod
    def search_businesses(self, search_params: Dict[str, Any]) -> List[BusinessContact]:
        """
        Main search method that each scraper must implement

        Args:
            search_params: Dictionary containing search parameters like city, keywords, etc.

        Returns:
            List of BusinessContact objects
        """
        pass

    @abstractmethod
    def get_business_details(self, business_identifier: str) -> Optional[BusinessContact]:
        """
        Get detailed information for a specific business

        Args:
            business_identifier: Unique identifier for the business (URL, ID, etc.)

        Returns:
            BusinessContact object with detailed information
        """
        pass

    def wait_with_rate_limit(self, source_type: str = 'default'):
        """
        Apply rate limiting with optional adaptive delays

        Args:
            source_type: Type of source being scraped (google_maps, website_crawl, etc.)
        """
        delay_key = f"{source_type}_delay"
        base_delay = self.rate_limiter.get(delay_key, 1.5)

        # Add some randomization to appear more human-like
        jitter = random.uniform(0.5, 1.5)
        actual_delay = base_delay * jitter

        # Auto-adjust delays if getting blocked frequently
        if self.rate_limiter['auto_adjust'] and self.error_count > 3:
            auto_adjust_factor = min(1.5, (self.error_count / 10) + 1)
            actual_delay *= auto_adjust_factor
            actual_delay = min(actual_delay, self.rate_limiter['max_delay'])

        self.logger.debug(f"Rate limiting: waiting {actual_delay:.2f}s for {source_type}")
        time.sleep(actual_delay)

    def handle_error(self, error: Exception, context: str = "") -> bool:
        """
        Centralized error handling with retry logic

        Args:
            error: The exception that occurred
            context: Additional context about where the error occurred

        Returns:
            True if should retry, False if should skip
        """
        self.error_count += 1
        error_config = self.config.get('global_settings', {}).get('error_handling', {})

        # Log the error
        self.logger.error(f"Error in {context}: {str(error)}")

        # Check if we should skip based on error type
        if "captcha" in str(error).lower() and error_config.get('skip_on_captcha', True):
            self.logger.warning("CAPTCHA detected, skipping...")
            return False

        if "blocked" in str(error).lower() and error_config.get('skip_on_block', True):
            self.logger.warning("IP appears blocked, skipping...")
            return False

        # Check retry limits
        max_retries = error_config.get('max_retries', 3)
        if self.error_count >= max_retries:
            if error_config.get('continue_on_error', True):
                self.logger.warning(f"Max retries ({max_retries}) reached, skipping...")
                return False
            else:
                raise error

        # Wait before retry
        retry_delay = error_config.get('retry_delay', 5.0)
        self.logger.info(f"Retrying in {retry_delay}s... (attempt {self.error_count}/{max_retries})")
        time.sleep(retry_delay)

        return True

    def validate_business_data(self, business: BusinessContact) -> bool:
        """
        Validate business data meets minimum quality requirements

        Args:
            business: BusinessContact object to validate

        Returns:
            True if data meets minimum requirements, False otherwise
        """
        global_settings = self.config.get('global_settings', {})

        # Check minimum confidence score
        min_confidence = global_settings.get('minimum_confidence_score', 0.5)
        if business.confidence_score < min_confidence:
            self.logger.debug(f"Business {business.business_name} rejected: low confidence ({business.confidence_score})")
            return False

        # Check required fields
        if global_settings.get('require_email', False) and not business.email:
            self.logger.debug(f"Business {business.business_name} rejected: no email")
            return False

        if global_settings.get('require_phone', False) and not business.phone:
            self.logger.debug(f"Business {business.business_name} rejected: no phone")
            return False

        if global_settings.get('require_website', False) and not business.website:
            self.logger.debug(f"Business {business.business_name} rejected: no website")
            return False

        # Check minimum rating if specified
        min_rating = global_settings.get('min_rating', 0.0)
        if business.google_rating and business.google_rating < min_rating:
            self.logger.debug(f"Business {business.business_name} rejected: low rating ({business.google_rating})")
            return False

        return True

    def filter_excluded_terms(self, business_name: str, exclude_terms: List[str]) -> bool:
        """
        Check if business name contains any excluded terms

        Args:
            business_name: Name of the business to check
            exclude_terms: List of terms to exclude

        Returns:
            True if business should be excluded, False if it's OK
        """
        business_name_lower = business_name.lower()

        for term in exclude_terms:
            if term.lower() in business_name_lower:
                self.logger.debug(f"Business {business_name} excluded: contains '{term}'")
                return True

        return False

    def check_chain_exclusion(self, business: BusinessContact) -> bool:
        """
        Check if business appears to be a chain and should be excluded

        Args:
            business: BusinessContact object to check

        Returns:
            True if business should be excluded as a chain, False otherwise
        """
        if not self.config.get('global_settings', {}).get('exclude_chains', True):
            return False

        # Common chain indicators
        chain_indicators = [
            "franchise", "chain", "corporate", "inc.", "corp.", "llc",
            "ltd.", "limited", "group", "brands", "holdings"
        ]

        business_name_lower = business.business_name.lower()

        for indicator in chain_indicators:
            if indicator in business_name_lower:
                # Additional checks to avoid false positives
                if business.review_count and business.review_count > 1000:
                    self.logger.debug(f"Business {business.business_name} excluded: appears to be chain (high review count)")
                    return True

        return False

    def enrich_business_data(self, business: BusinessContact, search_params: Dict[str, Any]) -> BusinessContact:
        """
        Add additional metadata to business object

        Args:
            business: BusinessContact object to enrich
            search_params: Original search parameters

        Returns:
            Enriched BusinessContact object
        """
        # Add search context
        business.keywords_matched = search_params.get('keywords', [])

        # Set data source
        business.source = self.get_source_name()

        # Calculate confidence score
        business.calculate_overall_confidence()

        # Set search metadata
        business.industry = search_params.get('category', 'unknown')

        return business

    @abstractmethod
    def get_source_name(self) -> str:
        """Return the name of this scraper source"""
        pass

    def get_performance_stats(self) -> Dict[str, Any]:
        """
        Get performance statistics for this scraper session

        Returns:
            Dictionary with performance metrics
        """
        duration = (datetime.now() - self.session_start_time).total_seconds()

        return {
            'source': self.get_source_name(),
            'success_count': self.success_count,
            'error_count': self.error_count,
            'success_rate': self.success_count / (self.success_count + self.error_count) if (self.success_count + self.error_count) > 0 else 0,
            'duration_seconds': duration,
            'businesses_per_minute': (self.success_count / duration) * 60 if duration > 0 else 0
        }

    def log_progress(self, current: int, total: int, message: str = "Processing"):
        """
        Log progress for long-running operations

        Args:
            current: Current item number
            total: Total items to process
            message: Custom message to display
        """
        percentage = (current / total) * 100 if total > 0 else 0

        self.logger.info(f"{message}: {current}/{total} ({percentage:.1f}%)")

        # Show progress in console if enabled
        if self.config.get('global_settings', {}).get('logging', {}).get('show_progress', True):
            print(f"  ↳ {message}: {current}/{total} ({percentage:.1f}%)")

    def cleanup(self):
        """
        Cleanup method called when scraper is done
        Override in subclasses if needed
        """
        self.logger.info(f"Scraper {self.get_source_name()} completed")
        stats = self.get_performance_stats()
        self.logger.info(f"Performance stats: {stats}")

    def __enter__(self):
        """Context manager entry"""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.cleanup()