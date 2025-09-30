#!/usr/bin/env python3
"""
Google Search Worker
Specialized worker for Google Search results with deep crawl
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

class GoogleSearchWorker(BaseWorker, UnifiedNavigationMixin):
    """
    Google Search specialized scraper worker

    Features:
    - Mobile-first Google Search access
    - Click-through search results for business info
    - Deep crawl of business websites
    - Contact page discovery
    - Swedish localization
    """

    def __init__(self, config: Dict[str, Any], logger, browser: webdriver.Firefox):
        super().__init__(config, logger, browser)

        # Google Search specific settings
        self.base_urls = {
            'mobile': 'https://www.google.se/webhp?lite=1',
            'lite': 'https://www.google.se/search?lite=1&q={query}',
            'full': 'https://www.google.se/search?q={query}'
        }

        self.logger.info("🔍 GoogleSearchWorker initialized")

    def search_keyword(self, keyword: str, city: str, country: str,
                      max_results: int = 50, max_pages: int = 5,
                      deep_crawl: bool = True) -> List[BusinessContact]:
        """Search Google for businesses"""

        self.stats['searches_performed'] += 1

        try:
            query = f"{keyword} {city} {country}"
            self.logger.info(f"🔍 GoogleSearch searching: '{query}'")

            # Use unified mobile-first navigation for Google Search
            base_url = "https://www.google.se/search"
            if not self.mobile_first_navigation(base_url, query, "search"):
                self.logger.warning("⚠️ GoogleSearch navigation failed on all attempts")
                return []

            # Extract search results
            businesses = self._extract_search_results(max_results, deep_crawl)

            self.logger.info(f"✅ GoogleSearch found {len(businesses)} businesses for '{query}'")
            return businesses

        except Exception as e:
            self.logger.error(f"❌ GoogleSearch failed for '{keyword}': {e}")
            return []

    def _navigate_to_google(self) -> bool:
        """Navigate to Google with mobile-first strategy"""

        urls = [
            'https://www.google.se/webhp?lite=1',
            'https://www.google.se',
            'https://www.google.com'
        ]

        for url in urls:
            try:
                self.browser.get(url)
                time.sleep(2)

                # Handle consent/login
                if self._handle_blocking_pages():
                    return True

            except Exception as e:
                self.logger.warning(f"GoogleSearch navigation failed for {url}: {e}")
                continue

        return False

    def _handle_blocking_pages(self) -> bool:
        """Handle Google consent and login pages"""

        try:
            page_text = self.browser.page_source.lower()

            # Handle consent
            if 'innan du fortsätter' in page_text:
                return self._handle_consent()

            # Handle login
            if 'logga in' in page_text:
                return self._handle_login()

            return True

        except:
            return True

    def _handle_consent(self) -> bool:
        """Handle Google consent page"""
        try:
            button_selectors = [
                'button[jsname="b3VHJd"]',
                'button:contains("Godkänn alla")',
                'button:contains("Accept all")'
            ]

            for selector in button_selectors:
                try:
                    button = WebDriverWait(self.browser, 5).until(
                        EC.element_to_be_clickable((By.CSS_SELECTOR, selector))
                    )
                    button.click()
                    time.sleep(2)
                    return True
                except:
                    continue

            return True

        except:
            return True

    def _handle_login(self) -> bool:
        """Handle Google login page"""
        try:
            # Navigate directly to search
            self.browser.get('https://www.google.se/search?q=test')
            time.sleep(2)
            return 'accounts.google' not in self.browser.current_url
        except:
            return False

    def _perform_search(self, query: str) -> bool:
        """Perform search on Google"""

        try:
            # Find search box
            search_selectors = [
                'input[name="q"]',
                'textarea[name="q"]',
                '#APjFqb',
                '.gLFyf'
            ]

            search_box = None
            for selector in search_selectors:
                try:
                    search_box = self.browser.find_element(By.CSS_SELECTOR, selector)
                    if search_box:
                        break
                except:
                    continue

            if not search_box:
                self.logger.error("GoogleSearch: Could not find search box")
                return False

            # Clear and type query
            search_box.clear()
            search_box.send_keys(query)

            # Submit search
            search_box.submit()

            # Wait for results
            time.sleep(random.uniform(3, 5))

            return True

        except Exception as e:
            self.logger.error(f"GoogleSearch search failed: {e}")
            return False

    def _extract_search_results(self, max_results: int, deep_crawl: bool) -> List[BusinessContact]:
        """Extract businesses from Google search results"""

        try:
            # Wait for search results
            WebDriverWait(self.browser, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, '#search, .g, [data-ved]'))
            )

            # Find result elements
            result_selectors = [
                '.g',
                '[data-ved] > div',
                '.tF2Cxc',
                '.MjjYud'
            ]

            results = []
            for selector in result_selectors:
                found_results = self.browser.find_elements(By.CSS_SELECTOR, selector)
                if found_results:
                    results = found_results
                    break

            if not results:
                self.logger.warning("GoogleSearch: No search results found")
                return []

            self.logger.info(f"🔍 GoogleSearch processing {len(results)} search results")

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
                    self.logger.debug(f"GoogleSearch failed to parse result {i}: {e}")
                    continue

            return businesses

        except Exception as e:
            self.logger.error(f"GoogleSearch extraction failed: {e}")
            return []

    def parse_listing_element(self, element) -> Optional[BusinessContact]:
        """Parse a Google search result element"""

        try:
            # Extract title/business name
            name = None
            title_selectors = [
                'h3',
                '.LC20lb',
                '[role="heading"]',
                'a h3'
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
            try:
                link_elem = element.find_element(By.CSS_SELECTOR, 'a[href]')
                if link_elem:
                    href = link_elem.get_attribute('href')
                    if href and href.startswith('http') and 'google.com' not in href:
                        website = href
            except:
                pass

            # Extract description text
            description = ""
            desc_selectors = [
                '.VwiC3b',
                '.s',
                '.st',
                'span:last-child'
            ]

            for selector in desc_selectors:
                try:
                    desc_elem = element.find_element(By.CSS_SELECTOR, selector)
                    if desc_elem and desc_elem.text.strip():
                        description = desc_elem.text.strip()
                        break
                except:
                    continue

            # Create business
            business = BusinessContact(
                business_name=name,
                website=website,
                source='google_search'
            )

            # Extract contact info from description
            if description:
                self._extract_contact_from_text(business, description)

            return business

        except Exception as e:
            self.logger.debug(f"GoogleSearch parse error: {e}")
            return None

    def _extract_contact_from_text(self, business: BusinessContact, text: str):
        """Extract contact information from text"""

        # Email patterns
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = re.findall(email_pattern, text)
        if emails:
            business.email = emails[0]

        # Phone patterns (Swedish)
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

        # Address patterns
        if any(indicator in text.lower() for indicator in ['gatan', 'vägen', 'stockholm', 'göteborg', 'malmö']):
            # Extract potential address
            lines = text.split('. ')
            for line in lines:
                if any(addr_word in line.lower() for addr_word in ['gatan', 'vägen', 'plats', 'torg']):
                    business.address = line.strip()
                    break

    def _deep_crawl_business(self, business: BusinessContact) -> BusinessContact:
        """Deep crawl business website for additional information"""

        if not business.website:
            return business

        try:
            # Open website in new tab
            self.browser.execute_script(f"window.open('{business.website}', '_blank');")
            self.browser.switch_to.window(self.browser.window_handles[-1])

            # Wait for page load
            time.sleep(random.uniform(2, 4))

            # Extract contact info from homepage
            business = self._extract_website_contact_info(business)

            # Look for contact page
            business = self._find_and_crawl_contact_page(business)

            # Close tab and return to search results
            self.browser.close()
            self.browser.switch_to.window(self.browser.window_handles[0])

        except Exception as e:
            self.logger.debug(f"GoogleSearch deep crawl failed for {business.website}: {e}")
            # Ensure we're back on the main tab
            try:
                if len(self.browser.window_handles) > 1:
                    self.browser.close()
                self.browser.switch_to.window(self.browser.window_handles[0])
            except:
                pass

        return business

    def _extract_website_contact_info(self, business: BusinessContact) -> BusinessContact:
        """Extract contact info from current page"""

        try:
            page_text = self.browser.page_source

            # Email discovery
            if not business.email:
                email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
                emails = re.findall(email_pattern, page_text)
                if emails:
                    # Prefer business emails
                    for email in emails:
                        if any(prefix in email.lower() for prefix in ['info@', 'contact@', 'hello@', 'support@']):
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

            # Address discovery
            if not business.address:
                # Look for Swedish addresses
                address_patterns = [
                    r'\b\d+\s+[A-ZÅÄÖ][a-zåäöé]+gatan?\b',
                    r'\b\d+\s+[A-ZÅÄÖ][a-zåäöé]+vägen?\b',
                    r'\b\d{3}\s?\d{2}\s+[A-ZÅÄÖ][a-zåäöé]+\b'
                ]

                for pattern in address_patterns:
                    addresses = re.findall(pattern, page_text)
                    if addresses:
                        business.address = addresses[0]
                        break

        except Exception as e:
            self.logger.debug(f"GoogleSearch website info extraction failed: {e}")

        return business

    def _find_and_crawl_contact_page(self, business: BusinessContact) -> BusinessContact:
        """Find and crawl contact page for additional info"""

        try:
            # Look for contact page links
            contact_patterns = [
                'kontakt',
                'contact',
                'om oss',
                'about us',
                'about',
                'hitta hit',
                'find us'
            ]

            contact_links = []
            for pattern in contact_patterns:
                try:
                    links = self.browser.find_elements(By.PARTIAL_LINK_TEXT, pattern)
                    contact_links.extend(links)
                except:
                    continue

            # Try to visit contact page
            for link in contact_links[:2]:  # Limit to first 2 contact pages
                try:
                    href = link.get_attribute('href')
                    if href and href != self.browser.current_url:
                        self.browser.get(href)
                        time.sleep(2)

                        # Extract contact info from contact page
                        business = self._extract_website_contact_info(business)

                        # If we found email and phone, we're done
                        if business.email and business.phone:
                            break

                except Exception as e:
                    self.logger.debug(f"GoogleSearch contact page crawl failed: {e}")
                    continue

        except Exception as e:
            self.logger.debug(f"GoogleSearch contact page discovery failed: {e}")

        return business