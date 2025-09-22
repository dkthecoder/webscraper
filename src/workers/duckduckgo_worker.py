#!/usr/bin/env python3
"""
DuckDuckGo Search Worker
Specialized worker for DuckDuckGo search results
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
from models.business import BusinessContact

class DuckDuckGoWorker(BaseWorker):
    """
    DuckDuckGo Search specialized scraper worker

    Features:
    - Privacy-focused search engine
    - No tracking or personalization
    - Good for avoiding blocks
    - Simple results extraction
    """

    def __init__(self, config: Dict[str, Any], logger, browser: webdriver.Firefox):
        super().__init__(config, logger, browser)

        self.base_url = "https://duckduckgo.com"
        self.search_url = "https://duckduckgo.com/?q={query}"

        self.logger.info("🦆 DuckDuckGoWorker initialized")

    def search_keyword(self, keyword: str, city: str, country: str,
                      max_results: int = 15, max_pages: int = 3,
                      deep_crawl: bool = False) -> List[BusinessContact]:
        """Search DuckDuckGo for businesses"""

        self.stats['searches_performed'] += 1

        try:
            query = f"{keyword} {city} {country}"
            self.logger.info(f"🔍 DuckDuckGo searching: '{query}'")

            # Navigate to DuckDuckGo and search
            search_url = self.search_url.format(query=quote_plus(query))

            if not self.safe_navigate(search_url):
                return []

            # Handle any consent dialogs (DuckDuckGo usually doesn't have them, but just in case)
            self._handle_duckduckgo_consent()

            # Wait for results to load
            time.sleep(random.uniform(2, 4))

            # Extract search results
            businesses = self._extract_duckduckgo_results(max_results, deep_crawl)

            self.logger.info(f"✅ DuckDuckGo found {len(businesses)} businesses for '{query}'")
            return businesses

        except Exception as e:
            self.logger.error(f"❌ DuckDuckGo search failed for '{keyword}': {e}")
            return []

    def _extract_duckduckgo_results(self, max_results: int, deep_crawl: bool) -> List[BusinessContact]:
        """Extract businesses from DuckDuckGo search results"""

        try:
            # Wait for search results
            WebDriverWait(self.browser, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, '[data-result], .result, .web-result'))
            )

            # Find result elements
            result_selectors = [
                '[data-result]',
                '.result',
                '.web-result',
                '.results .result'
            ]

            results = []
            for selector in result_selectors:
                found_results = self.browser.find_elements(By.CSS_SELECTOR, selector)
                if found_results:
                    results = found_results
                    break

            if not results:
                self.logger.warning("DuckDuckGo: No search results found")
                return []

            self.logger.info(f"🔍 DuckDuckGo processing {len(results)} search results")

            # Extract businesses
            businesses = []
            for i, result in enumerate(results[:max_results]):
                try:
                    business = self.parse_listing_element(result)
                    if business:
                        # Light deep crawl if enabled (DuckDuckGo is simpler)
                        if deep_crawl and business.website:
                            business = self._light_crawl_business(business)

                        businesses.append(business)

                except Exception as e:
                    self.logger.debug(f"DuckDuckGo failed to parse result {i}: {e}")
                    continue

            return businesses

        except Exception as e:
            self.logger.error(f"DuckDuckGo extraction failed: {e}")
            return []

    def parse_listing_element(self, element) -> Optional[BusinessContact]:
        """Parse a DuckDuckGo search result element"""

        try:
            # Extract title/business name
            name = None
            title_selectors = [
                'h2 a',
                '.result__title a',
                'a[data-testid="result-title-a"]',
                '.result__a'
            ]

            for selector in title_selectors:
                try:
                    title_elem = element.find_element(By.CSS_SELECTOR, selector)
                    if title_elem and title_elem.text.strip():
                        name = title_elem.text.strip()
                        break
                except:
                    continue

            if not name:
                return None

            # Extract website URL
            website = None
            for selector in title_selectors:
                try:
                    link_elem = element.find_element(By.CSS_SELECTOR, selector)
                    if link_elem:
                        href = link_elem.get_attribute('href')
                        if href and href.startswith('http') and 'duckduckgo.com' not in href:
                            website = href
                            break
                except:
                    continue

            # Extract description
            description = ""
            desc_selectors = [
                '.result__snippet',
                '.result__body',
                'a[data-testid="result-snippet"]'
            ]

            for selector in desc_selectors:
                try:
                    desc_elem = element.find_element(By.CSS_SELECTOR, selector)
                    if desc_elem:
                        description = desc_elem.text.strip()
                        break
                except:
                    continue

            # Create business
            business = BusinessContact(
                business_name=name,
                website=website,
                source='duckduckgo_search'
            )

            # Extract contact info from description
            if description:
                self._extract_contact_from_text(business, description)

            return business

        except Exception as e:
            self.logger.debug(f"DuckDuckGo parse error: {e}")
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

    def _light_crawl_business(self, business: BusinessContact) -> BusinessContact:
        """Light crawl of business website (simpler than Google workers)"""

        if not business.website:
            return business

        try:
            # Open website in new tab
            self.browser.execute_script(f"window.open('{business.website}', '_blank');")
            self.browser.switch_to.window(self.browser.window_handles[-1])

            # Wait for page load (shorter timeout for DuckDuckGo)
            time.sleep(random.uniform(1, 3))

            # Quick contact info extraction
            page_text = self.browser.page_source

            # Email discovery
            if not business.email:
                email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
                emails = re.findall(email_pattern, page_text)
                if emails:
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

            # Close tab
            self.browser.close()
            self.browser.switch_to.window(self.browser.window_handles[0])

        except Exception as e:
            self.logger.debug(f"DuckDuckGo light crawl failed for {business.website}: {e}")
            try:
                if len(self.browser.window_handles) > 1:
                    self.browser.close()
                self.browser.switch_to.window(self.browser.window_handles[0])
            except:
                pass

        return business

    def _handle_duckduckgo_consent(self) -> bool:
        """
        Handle DuckDuckGo cookie consent dialog

        Returns:
            True if consent handled successfully, False otherwise
        """
        try:
            page_source = self.browser.page_source.lower()

            # Check if consent dialog is present
            consent_indicators = [
                'accept cookies',
                'accept all',
                'cookie consent',
                'privacy',
                'we use cookies',
                'i accept',
                'manage cookies'
            ]

            has_consent_dialog = any(indicator in page_source for indicator in consent_indicators)

            if not has_consent_dialog:
                self.logger.debug("🦆 DuckDuckGo: No consent dialog detected")
                return True

            self.logger.info("🍪 DuckDuckGo consent dialog detected - attempting to handle")

            # DuckDuckGo consent button selectors (simpler than Bing)
            consent_selectors = [
                'button[id*="accept"]',
                'button:contains("Accept")',
                'button:contains("I accept")',
                'button:contains("Accept all")',
                '.consent-accept',
                '.cookie-accept',
                '[data-accept-cookies]',
                'input[type="button"][value*="Accept"]',
                'input[type="button"][value*="I accept"]'
            ]

            for selector in consent_selectors:
                try:
                    if ':contains(' in selector:
                        # Handle text-based selectors
                        text = selector.split(':contains("')[1].split('")')[0]
                        buttons = self.browser.find_elements(By.TAG_NAME, 'button')
                        for button in buttons:
                            if text.lower() in button.text.lower():
                                self.click_element_safely(button)
                                time.sleep(2)
                                self.logger.info(f"✅ DuckDuckGo consent accepted with text: {text}")
                                return True
                    else:
                        # Regular CSS selector
                        button = self.wait_for_element(selector, timeout=3)
                        if button and button.is_displayed():
                            if self.click_element_safely(button):
                                time.sleep(2)
                                self.logger.info(f"✅ DuckDuckGo consent accepted with selector: {selector}")
                                return True
                except Exception as e:
                    self.logger.debug(f"DuckDuckGo consent selector failed {selector}: {e}")
                    continue

            # Fallback: Try to find any visible button with accept-like text
            try:
                buttons = self.browser.find_elements(By.TAG_NAME, 'button')
                for button in buttons:
                    if button.is_displayed():
                        button_text = button.text.lower()
                        if any(word in button_text for word in ['accept', 'agree', 'continue', 'proceed']):
                            if self.click_element_safely(button):
                                time.sleep(2)
                                self.logger.info(f"✅ DuckDuckGo consent accepted with fallback button: {button_text}")
                                return True
            except:
                pass

            self.logger.info("🦆 DuckDuckGo: No consent dialog found or handled - continuing (DuckDuckGo rarely has consent dialogs)")
            return True

        except Exception as e:
            self.logger.error(f"❌ DuckDuckGo consent handling error: {e}")
            return True  # Continue anyway since DuckDuckGo rarely blocks