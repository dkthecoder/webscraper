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
from models.business import BusinessContact

class BingWorker(BaseWorker):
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

            # Navigate to Bing and search
            search_url = self.search_url.format(query=quote_plus(query))

            # Navigate first (without blocking check)
            try:
                self.browser.get(search_url)
                time.sleep(random.uniform(1, 3))
            except Exception as e:
                self.logger.error(f"Failed to navigate to Bing: {e}")
                return []

            # Handle Bing cookie consent FIRST
            if not self._handle_bing_consent():
                self.logger.warning("⚠️ Bing consent handling failed, continuing anyway")

            # Now check for blocking after consent is handled
            if not self._check_for_blocking_after_consent():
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

    def _handle_bing_consent(self) -> bool:
        """
        Handle Bing cookie consent dialog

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
                'personalise ads',
                'i accept'
            ]

            has_consent_dialog = any(indicator in page_source for indicator in consent_indicators)

            if not has_consent_dialog:
                self.logger.debug("🍪 Bing: No consent dialog detected")
                return True

            self.logger.info("🍪 Bing consent dialog detected - attempting to handle")

            # Bing consent button selectors (in order of preference)
            consent_selectors = [
                'button[id*="accept"]',
                'button[id*="bnp_btn_accept"]',
                'button:contains("Accept")',
                'button:contains("I accept")',
                'button:contains("Accept all")',
                '#bnp_btn_accept',
                '.bnp_btn_accept',
                'button[data-mscc-ic="false"]',  # Bing specific
                'input[type="button"][value*="Accept"]',
                'input[type="button"][value*="I accept"]',
                '.consent-accept',
                '.cookie-accept',
                '[data-accept-cookies]'
            ]

            for selector in consent_selectors:
                try:
                    if ':contains(' in selector:
                        # Handle text-based selectors differently
                        text = selector.split(':contains("')[1].split('")')[0]
                        buttons = self.browser.find_elements(By.TAG_NAME, 'button')
                        for button in buttons:
                            if text.lower() in button.text.lower():
                                self.click_element_safely(button)
                                time.sleep(2)
                                self.logger.info(f"✅ Bing consent accepted with text: {text}")
                                return True
                    else:
                        # Regular CSS selector
                        button = self.wait_for_element(selector, timeout=3)
                        if button and button.is_displayed():
                            if self.click_element_safely(button):
                                time.sleep(2)
                                self.logger.info(f"✅ Bing consent accepted with selector: {selector}")
                                return True
                except Exception as e:
                    self.logger.debug(f"Bing consent selector failed {selector}: {e}")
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
                                self.logger.info(f"✅ Bing consent accepted with fallback button: {button_text}")
                                return True
            except:
                pass

            # Final fallback: Press Enter key (sometimes works for default buttons)
            try:
                from selenium.webdriver.common.keys import Keys
                self.browser.find_element(By.TAG_NAME, 'body').send_keys(Keys.ENTER)
                time.sleep(2)
                self.logger.info("✅ Bing consent: tried Enter key fallback")
                return True
            except:
                pass

            self.logger.warning("⚠️ Bing consent dialog present but couldn't find accept button")
            return False

        except Exception as e:
            self.logger.error(f"❌ Bing consent handling error: {e}")
            return False

    def _check_for_blocking_after_consent(self) -> bool:
        """
        Check for blocking after consent has been handled

        Returns:
            True if not blocked, False if blocked
        """
        try:
            page_text = self.browser.page_source.lower()

            # Blocking patterns (excluding cookie/consent related text)
            blocking_patterns = [
                'captcha',
                'access denied',
                'rate limit',
                'too many requests',
                'your request has been blocked',
                'request blocked',
                'this request was blocked'
            ]

            for pattern in blocking_patterns:
                if pattern in page_text:
                    self.logger.warning(f"🚫 Bing detected blocking after consent: {pattern}")
                    return False

            # Check if we're still on consent page after handling
            consent_still_present = any(indicator in page_text for indicator in [
                'accept cookies', 'cookie consent', 'personalise ads'
            ])

            if consent_still_present:
                self.logger.warning("⚠️ Bing consent dialog still present after handling")
                return False

            return True

        except Exception as e:
            self.logger.error(f"❌ Bing blocking check failed: {e}")
            return True  # Continue on error