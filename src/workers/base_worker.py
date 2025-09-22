#!/usr/bin/env python3
"""
Base Worker Class
Foundation for all specialized scraper workers
"""

import time
import random
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import logging

from models.business import BusinessContact

class BaseWorker(ABC):
    """
    Abstract base class for all scraper workers

    Provides common functionality:
    - Browser management
    - Error handling and retries
    - Rate limiting and delays
    - Basic parsing utilities
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger, browser: webdriver.Firefox):
        self.config = config
        self.logger = logger
        self.browser = browser

        # Worker configuration
        self.worker_name = self.__class__.__name__
        self.max_retries = config.get('error_handling', {}).get('max_retries', 3)
        self.retry_delay = config.get('error_handling', {}).get('retry_delay', 5.0)
        self.request_delay = config.get('rate_limiting', {}).get('base_delay', 2.0)

        # Statistics
        self.stats = {
            'searches_performed': 0,
            'businesses_found': 0,
            'errors_encountered': 0,
            'retries_performed': 0
        }

        self.logger.info(f"🔧 {self.worker_name} initialized")

    @abstractmethod
    def search_keyword(self, keyword: str, city: str, country: str,
                      max_results: int = 50, max_pages: int = 5,
                      deep_crawl: bool = False) -> List[BusinessContact]:
        """
        Search for businesses using a specific keyword

        Args:
            keyword: Search keyword
            city: City to search in
            country: Country to search in
            max_results: Maximum number of results to return
            max_pages: Maximum pages to crawl
            deep_crawl: Whether to perform deep crawling

        Returns:
            List of BusinessContact objects
        """
        pass

    def execute_with_retry(self, operation, *args, **kwargs):
        """Execute operation with automatic retry logic"""

        for attempt in range(self.max_retries + 1):
            try:
                return operation(*args, **kwargs)

            except Exception as e:
                self.stats['errors_encountered'] += 1

                if attempt < self.max_retries:
                    self.stats['retries_performed'] += 1
                    delay = self.retry_delay * (2 ** attempt)  # Exponential backoff
                    self.logger.warning(f"🔄 {self.worker_name} retry {attempt + 1}/{self.max_retries} after {delay}s: {e}")
                    time.sleep(delay)
                else:
                    self.logger.error(f"❌ {self.worker_name} failed after {self.max_retries} retries: {e}")
                    raise

    def safe_navigate(self, url: str, timeout: int = 30) -> bool:
        """
        Safely navigate to URL with error handling

        Args:
            url: URL to navigate to
            timeout: Timeout in seconds

        Returns:
            True if navigation successful, False otherwise
        """

        try:
            self.browser.get(url)

            # Wait for page load
            WebDriverWait(self.browser, timeout).until(
                lambda driver: driver.execute_script("return document.readyState") == "complete"
            )

            # Check for blocking pages
            page_text = self.browser.page_source.lower()

            # Common blocking indicators
            blocking_patterns = [
                'captcha',
                'blocked',
                'access denied',
                'rate limit',
                'too many requests'
            ]

            for pattern in blocking_patterns:
                if pattern in page_text:
                    self.logger.warning(f"🚫 {self.worker_name} detected blocking: {pattern}")
                    return False

            return True

        except Exception as e:
            self.logger.error(f"❌ {self.worker_name} navigation failed to {url}: {e}")
            return False

    def wait_for_element(self, selector: str, timeout: int = 10, by: By = By.CSS_SELECTOR):
        """Wait for element to be present and return it"""
        try:
            element = WebDriverWait(self.browser, timeout).until(
                EC.presence_of_element_located((by, selector))
            )
            return element
        except:
            return None

    def wait_for_elements(self, selector: str, timeout: int = 10, by: By = By.CSS_SELECTOR):
        """Wait for elements to be present and return them"""
        try:
            elements = WebDriverWait(self.browser, timeout).until(
                EC.presence_of_all_elements_located((by, selector))
            )
            return elements
        except:
            return []

    def click_element_safely(self, element) -> bool:
        """Safely click element with error handling"""
        try:
            # Scroll into view
            self.browser.execute_script("arguments[0].scrollIntoView(true);", element)
            time.sleep(0.5)

            # Try regular click first
            element.click()
            return True

        except:
            try:
                # Fallback: JavaScript click
                self.browser.execute_script("arguments[0].click();", element)
                return True
            except:
                return False

    def extract_text_safely(self, element, attribute: str = None) -> str:
        """Safely extract text from element"""
        try:
            if attribute:
                return element.get_attribute(attribute) or ""
            else:
                return element.text or ""
        except:
            return ""

    def random_delay(self, base_delay: Optional[float] = None):
        """Add random delay between requests"""
        delay = base_delay or self.request_delay
        actual_delay = delay + random.uniform(0, delay * 0.5)
        time.sleep(actual_delay)

    def extract_businesses_from_listings(self, listings, max_results: int) -> List[BusinessContact]:
        """
        Extract businesses from listing elements
        Common functionality for all workers
        """

        businesses = []

        for i, listing in enumerate(listings[:max_results]):
            try:
                business = self.parse_listing_element(listing)
                if business and self.validate_business(business):
                    business.source = self.worker_name.lower().replace('worker', '')
                    businesses.append(business)

                    self.logger.debug(f"✅ {self.worker_name} extracted: {business.business_name}")

                    if len(businesses) >= max_results:
                        break

            except Exception as e:
                self.logger.debug(f"❌ {self.worker_name} failed to parse listing {i}: {e}")
                continue

        self.stats['businesses_found'] += len(businesses)
        return businesses

    @abstractmethod
    def parse_listing_element(self, element) -> Optional[BusinessContact]:
        """
        Parse a single listing element into BusinessContact
        Must be implemented by each worker
        """
        pass

    def validate_business(self, business: BusinessContact) -> bool:
        """Validate business data quality"""

        # Must have business name
        if not business.business_name or len(business.business_name.strip()) < 2:
            return False

        # Must have some contact information
        has_contact = any([
            business.phone,
            business.email,
            business.website,
            business.address
        ])

        return has_contact

    def paginate_search(self, search_function, max_pages: int, max_results: int):
        """
        Handle pagination for search results

        Args:
            search_function: Function to call for each page
            max_pages: Maximum pages to process
            max_results: Maximum total results

        Returns:
            List of all businesses found
        """

        all_businesses = []

        for page in range(max_pages):
            try:
                self.logger.info(f"🔍 {self.worker_name} processing page {page + 1}/{max_pages}")

                # Search this page
                page_businesses = search_function(page)

                if not page_businesses:
                    self.logger.info(f"📭 {self.worker_name} no results on page {page + 1}, stopping pagination")
                    break

                all_businesses.extend(page_businesses)

                self.logger.info(f"✅ {self.worker_name} found {len(page_businesses)} businesses on page {page + 1}")

                # Check if we have enough results
                if len(all_businesses) >= max_results:
                    self.logger.info(f"🎯 {self.worker_name} reached target of {max_results} results")
                    break

                # Delay between pages
                self.random_delay()

            except Exception as e:
                self.logger.error(f"❌ {self.worker_name} error on page {page + 1}: {e}")
                break

        return all_businesses[:max_results]

    def cleanup(self):
        """Cleanup worker resources"""
        try:
            if self.browser:
                self.browser.quit()
        except:
            pass

        self.logger.info(f"🧹 {self.worker_name} cleaned up - Stats: {self.stats}")

    def get_statistics(self) -> Dict[str, Any]:
        """Get worker statistics"""
        return {
            'worker_name': self.worker_name,
            **self.stats
        }