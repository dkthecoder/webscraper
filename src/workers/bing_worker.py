#!/usr/bin/env python3
"""
Bing Search Worker
Specialized worker for Bing search results
"""

import time
import random
import re
from typing import List, Dict, Any, Optional
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from urllib.parse import quote_plus

from workers.base_worker import BaseWorker
from workers.unified_navigation import UnifiedNavigationMixin
from models.business import BusinessContact

class BingWorker(BaseWorker, UnifiedNavigationMixin):
    """
    Bing Search specialized scraper worker

    Features:
    - Bing search for businesses
    - Less restrictive than Google
    - Deep crawl capabilities
    - Contact page discovery
    """

    def __init__(self, config: Dict[str, Any], logger, browser: webdriver.Firefox):
        super().__init__(config, logger, browser)

        self.base_url = "https://www.bing.com"
        self.search_url = "https://www.bing.com/search?q={query}"

        self.logger.info("🔍 BingWorker initialized")

    def search_keyword(self, keyword: str, city: str, country: str,
                      max_results: int = 20, max_pages: int = 3,
                      deep_crawl: bool = True) -> List[BusinessContact]:
        """Search Bing for businesses"""

        self.stats['searches_performed'] += 1

        try:
            query = f"{keyword} {city} {country}"
            self.logger.info(f"🔍 Bing searching: '{query}'")

            # Use mobile-first navigation strategy
            base_url = "https://www.bing.com/search"
            if not self.mobile_first_navigation(base_url, query, "search"):
                self.logger.warning("⚠️ Bing navigation failed on all attempts")
                return []

            # Wait for results to load after consent
            time.sleep(random.uniform(2, 4))

            # Extract search results
            businesses = self._extract_bing_results(max_results, deep_crawl)

            self.logger.info(f"✅ Bing found {len(businesses)} businesses for '{query}'")
            return businesses

        except Exception as e:
            self.logger.error(f"❌ Bing search failed for '{keyword}': {e}")
            return []

    def _extract_bing_results(self, max_results: int, deep_crawl: bool) -> List[BusinessContact]:
        """Extract businesses from Bing search results"""

        try:
            # Wait for search results
            WebDriverWait(self.browser, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, '.b_algo, .b_algoheader'))
            )

            # Find result elements
            results = self.browser.find_elements(By.CSS_SELECTOR, '.b_algo')

            if not results:
                self.logger.warning("Bing: No search results found")
                return []

            self.logger.info(f"🔍 Bing processing {len(results)} search results")

            # Extract businesses
            businesses = []
            for i, result in enumerate(results[:max_results]):
                try:
                    business = self.parse_listing_element(result)
                    if business:
                        # Deep crawl if enabled and business has website
                        if deep_crawl and business.website:
                            business = self._deep_crawl_business(business)

                        businesses.append(business)

                except Exception as e:
                    self.logger.debug(f"Bing failed to parse result {i}: {e}")
                    continue

            return businesses

        except Exception as e:
            self.logger.error(f"Bing extraction failed: {e}")
            return []

    def parse_listing_element(self, element) -> Optional[BusinessContact]:
        """Parse a Bing search result element"""

        try:
            # Extract title/business name
            name = None
            try:
                title_elem = element.find_element(By.CSS_SELECTOR, 'h2 a, .b_algoheader a')
                if title_elem and title_elem.text.strip():
                    name = title_elem.text.strip()
            except:
                pass

            if not name:
                return None

            # Extract website URL
            website = None
            try:
                link_elem = element.find_element(By.CSS_SELECTOR, 'h2 a, .b_algoheader a')
                if link_elem:
                    href = link_elem.get_attribute('href')
                    if href and href.startswith('http') and 'bing.com' not in href:
                        website = href
            except:
                pass

            # Extract description
            description = ""
            try:
                desc_elem = element.find_element(By.CSS_SELECTOR, '.b_caption p, .b_algoSlug')
                if desc_elem:
                    description = desc_elem.text.strip()
            except:
                pass

            # Create business
            business = BusinessContact(
                business_name=name,
                website=website,
                source='bing_search'
            )

            # Extract contact info from description
            if description:
                self._extract_contact_from_text(business, description)

            return business

        except Exception as e:
            self.logger.debug(f"Bing parse error: {e}")
            return None

    def _extract_contact_from_text(self, business: BusinessContact, text: str):
        """Extract contact information from text"""

        # Email patterns
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = re.findall(email_pattern, text)
        if emails:
            business.email = emails[0]

        # Phone patterns (Swedish + International)
        phone_patterns = [
            r'\b0\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b',
            r'\b\+46[-.\s]?\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b',
            r'\b07\d[-.\s]?\d{3}[-.\s]?\d{3}\b'
        ]

        for pattern in phone_patterns:
            phones = re.findall(pattern, text)
            if phones:
                business.phone = phones[0]
                break

    def _deep_crawl_business(self, business: BusinessContact) -> BusinessContact:
        """Deep crawl business website"""

        if not business.website:
            return business

        try:
            # Open website in new tab
            self.browser.execute_script(f"window.open('{business.website}', '_blank');")
            self.browser.switch_to.window(self.browser.window_handles[-1])

            # Wait for page load
            time.sleep(random.uniform(2, 4))

            # Extract contact info
            business = self._extract_website_contact_info(business)

            # Close tab
            self.browser.close()
            self.browser.switch_to.window(self.browser.window_handles[0])

        except Exception as e:
            self.logger.debug(f"Bing deep crawl failed for {business.website}: {e}")
            try:
                if len(self.browser.window_handles) > 1:
                    self.browser.close()
                self.browser.switch_to.window(self.browser.window_handles[0])
            except:
                pass

        return business

    def _extract_website_contact_info(self, business: BusinessContact) -> BusinessContact:
        """Extract contact info from website"""

        try:
            page_text = self.browser.page_source

            # Email discovery
            if not business.email:
                email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
                emails = re.findall(email_pattern, page_text)
                if emails:
                    # Prefer business emails
                    for email in emails:
                        if any(prefix in email.lower() for prefix in ['info@', 'contact@', 'hello@']):
                            business.email = email
                            break
                    if not business.email:
                        business.email = emails[0]

            # Phone discovery
            if not business.phone:
                phone_patterns = [
                    r'\b0\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b',
                    r'\b\+46[-.\s]?\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b'
                ]
                for pattern in phone_patterns:
                    phones = re.findall(pattern, page_text)
                    if phones:
                        business.phone = phones[0]
                        break

        except Exception as e:
            self.logger.debug(f"Bing website info extraction failed: {e}")

        return business

