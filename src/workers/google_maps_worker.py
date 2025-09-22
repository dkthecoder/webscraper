#!/usr/bin/env python3
"""
Google Maps Worker
Specialized worker for Google Maps business extraction with deep crawl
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

class GoogleMapsWorker(BaseWorker):
    """
    Google Maps specialized scraper worker

    Features:
    - Mobile-first Maps access
    - Click-through to full business profiles
    - Deep crawl of Google My Business pages
    - Swedish localization and anti-detection
    - Contact information extraction
    """

    def __init__(self, config: Dict[str, Any], logger, browser: webdriver.Firefox):
        super().__init__(config, logger, browser)

        # Google Maps specific settings
        self.base_urls = {
            'mobile': 'https://www.google.com/maps/search/{query}?lite=1',
            'lite': 'https://www.google.se/maps/search/{query}?lite=1',
            'full': 'https://www.google.com/maps/search/{query}'
        }

        # Mobile strategy configuration
        self.mobile_strategy = config.get('mobile_strategy', {})
        self.preferred_order = self.mobile_strategy.get('preferred_order', ['mobile', 'lite', 'full'])
        self.timeout_per_url = self.mobile_strategy.get('timeout_per_url', 30)

        self.logger.info("🗺️ GoogleMapsWorker initialized with mobile-first strategy")

    def search_keyword(self, keyword: str, city: str, country: str,
                      max_results: int = 30, max_pages: int = 3,
                      deep_crawl: bool = True) -> List[BusinessContact]:
        """Search Google Maps for businesses"""

        self.stats['searches_performed'] += 1

        try:
            # Build search query
            query = f"{keyword} {city}"
            self.logger.info(f"🔍 GoogleMaps searching: '{query}'")

            # Try mobile-first navigation
            search_urls = [
                self.base_urls[url_type].format(query=quote_plus(query))
                for url_type in self.preferred_order
            ]

            successful_url = self._navigate_mobile_first(search_urls)
            if not successful_url:
                self.logger.error(f"❌ GoogleMaps failed to access any URL for '{query}'")
                return []

            # Handle consent/blocking pages
            if not self._handle_blocking_pages():
                self.logger.warning(f"⚠️ GoogleMaps consent/blocking not resolved for '{query}'")

            # Wait for results to load
            time.sleep(random.uniform(3, 6))

            # Extract business listings
            businesses = self._extract_maps_businesses(max_results, deep_crawl)

            self.logger.info(f"✅ GoogleMaps found {len(businesses)} businesses for '{query}'")
            return businesses

        except Exception as e:
            self.logger.error(f"❌ GoogleMaps search failed for '{keyword}': {e}")
            return []

    def _navigate_mobile_first(self, urls: List[str]) -> Optional[str]:
        """Navigate using mobile-first strategy"""

        for i, url in enumerate(urls):
            url_type = self.preferred_order[i] if i < len(self.preferred_order) else f"url{i}"

            try:
                self.logger.info(f"🗺️ GoogleMaps {url_type.upper()} attempt: {url}")

                start_time = time.time()
                self.browser.get(url)

                # Wait for page load
                WebDriverWait(self.browser, self.timeout_per_url).until(
                    lambda driver: driver.execute_script("return document.readyState") == "complete"
                )

                # Validate page success
                if self._is_maps_page_successful():
                    load_time = time.time() - start_time
                    self.logger.info(f"✅ GoogleMaps {url_type.upper()} SUCCESS in {load_time:.1f}s")
                    return url

            except Exception as e:
                self.logger.warning(f"❌ GoogleMaps {url_type.upper()} failed: {e}")
                continue

            # Delay between attempts
            time.sleep(random.uniform(1, 3))

        return None

    def _is_maps_page_successful(self) -> bool:
        """Check if Maps page loaded successfully"""

        page_source = self.browser.page_source.lower()

        # Success indicators
        success_patterns = [
            'maps/search',
            'search-results',
            'place',
            'business',
            'maps/place'
        ]

        if any(pattern in page_source for pattern in success_patterns):
            return True

        # Failure indicators
        failure_patterns = [
            'before you continue',
            'innan du fortsätter',
            'captcha',
            'blocked',
            'error 403',
            'error 404'
        ]

        return not any(pattern in page_source for pattern in failure_patterns)

    def _handle_blocking_pages(self) -> bool:
        """Handle Google consent and blocking pages"""

        try:
            page_text = self.browser.page_source.lower()

            # Google consent (Swedish)
            if 'innan du fortsätter' in page_text:
                self.logger.warning("🍪 GoogleMaps consent detected")
                return self._handle_google_consent()

            # Google login
            if 'logga in' in page_text:
                self.logger.warning("🚨 GoogleMaps login detected")
                return self._handle_google_login()

            return True

        except Exception as e:
            self.logger.error(f"❌ GoogleMaps error handling blocking: {e}")
            return False

    def _handle_google_consent(self) -> bool:
        """Handle Google consent page"""
        try:
            self.logger.info("🔄 GoogleMaps attempting consent bypass...")

            # Swedish consent button selectors
            button_selectors = [
                'button[jsname="b3VHJd"]',  # Primary Swedish consent
                'button:contains("Godkänn alla")',
                'button:contains("Accept all")',
                'form button[type="submit"]'
            ]

            for selector in button_selectors:
                try:
                    button = WebDriverWait(self.browser, 5).until(
                        EC.element_to_be_clickable((By.CSS_SELECTOR, selector))
                    )
                    button.click()
                    time.sleep(3)
                    self.logger.info(f"✅ GoogleMaps consent bypass successful: {selector}")
                    return True
                except:
                    continue

            return False

        except Exception as e:
            self.logger.error(f"❌ GoogleMaps consent bypass failed: {e}")
            return False

    def _handle_google_login(self) -> bool:
        """Handle Google login page"""
        try:
            # Try direct navigation to bypass login
            current_url = self.browser.current_url
            if 'accounts.google' in current_url:
                self.browser.get('https://www.google.se/maps')
                time.sleep(3)
                return 'accounts.google' not in self.browser.current_url

            return True

        except:
            return False

    def _extract_maps_businesses(self, max_results: int, deep_crawl: bool) -> List[BusinessContact]:
        """Extract businesses from Google Maps listings"""

        try:
            # Wait for results container
            self._wait_for_maps_results()

            # Find business listing elements
            listing_selectors = [
                '.Nv2PK',                          # Primary container with business data
                '[role="article"]',                # Article role
                '.bfdHYd',                         # Business container
                '.lI9IFe'                          # Alternative container
            ]

            listings = []
            for selector in listing_selectors:
                found_listings = self.browser.find_elements(By.CSS_SELECTOR, selector)
                if found_listings:
                    # Filter out empty listings
                    valid_listings = [l for l in found_listings if l.text.strip()]
                    if valid_listings:
                        listings = valid_listings
                        self.logger.debug(f"GoogleMaps found {len(valid_listings)} listings with {selector}")
                        break

            if not listings:
                self.logger.warning("GoogleMaps no business listings found")
                return []

            self.logger.info(f"🔍 GoogleMaps processing {len(listings)} listings")

            # Extract businesses
            businesses = []
            for i, listing in enumerate(listings[:max_results]):
                try:
                    business = self.parse_listing_element(listing)
                    if business:
                        # Deep crawl if enabled
                        if deep_crawl:
                            business = self._deep_crawl_business(business, listing)

                        businesses.append(business)
                        self.logger.debug(f"✅ GoogleMaps extracted: {business.business_name}")

                except Exception as e:
                    self.logger.debug(f"❌ GoogleMaps failed to parse listing {i}: {e}")
                    continue

            return businesses

        except Exception as e:
            self.logger.error(f"❌ GoogleMaps extraction failed: {e}")
            return []

    def _wait_for_maps_results(self):
        """Wait for Maps results to load"""
        try:
            # Wait for results container
            WebDriverWait(self.browser, 15).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, '.Nv2PK, [role="article"], .bfdHYd'))
            )

            # Additional wait for content to populate
            time.sleep(random.uniform(2, 4))

        except:
            pass

    def parse_listing_element(self, element) -> Optional[BusinessContact]:
        """Parse a Google Maps listing element"""

        try:
            # Extract business name from aria-label of child link
            name = None

            # Primary method: aria-label from Maps link
            try:
                link_elem = element.find_element(By.CSS_SELECTOR, 'a[href*="/maps/place/"]')
                if link_elem:
                    aria_label = link_elem.get_attribute('aria-label')
                    if aria_label and aria_label.strip():
                        name = aria_label.strip()
                        self.logger.debug(f"GoogleMaps extracted name from aria-label: {name}")
            except:
                pass

            # Fallback: extract from element text
            if not name:
                full_text = element.text.strip()
                if full_text:
                    first_line = full_text.split('\n')[0].strip()
                    if first_line and len(first_line) > 2:
                        # Validate it's not a rating or price
                        if not re.match(r'^[\d,.]+(.*kr|$|\(|\☆)', first_line):
                            name = first_line

            if not name:
                return None

            # Create business contact
            business = BusinessContact(
                business_name=name,
                source='google_maps'
            )

            # Extract additional data from element text
            text = element.text
            self._extract_maps_data_from_text(business, text)

            # Extract website link
            self._extract_maps_website(business, element)

            return business

        except Exception as e:
            self.logger.debug(f"GoogleMaps parse error: {e}")
            return None

    def _extract_maps_data_from_text(self, business: BusinessContact, text: str):
        """Extract data from Maps listing text"""

        lines = text.split('\n')

        for line in lines[1:]:  # Skip business name line
            line = line.strip()

            # Phone number patterns (Swedish + international)
            phone_patterns = [
                r'\b0\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b',
                r'\b\+46[-.\s]?\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b',
                r'\b07\d[-.\s]?\d{3}[-.\s]?\d{3}\b'
            ]

            for pattern in phone_patterns:
                match = re.search(pattern, line)
                if match:
                    business.phone = match.group(0)
                    break

            # Address patterns (Swedish)
            address_patterns = [
                r'\b\d+.*gatan?\b',              # Street names ending in 'gata/gatan'
                r'\b\d+.*vägen?\b',              # Street names ending in 'väg/vägen'
                r'\b\d+.*torget?\b',             # Square names ending in 'torg/torget'
                r'\b\d{3}\s?\d{2}\b',            # Swedish postal code
                r'\b\d+.*[A-ZÅÄÖ][a-zåäöé]+\b'  # General Swedish street pattern
            ]

            for pattern in address_patterns:
                if re.search(pattern, line, re.IGNORECASE):
                    business.address = line
                    break

            # Rating extraction
            rating_match = re.search(r'(\d+[,.]?\d*)\s*[\(☆★]', line)
            if rating_match:
                try:
                    rating = float(rating_match.group(1).replace(',', '.'))
                    if 0 <= rating <= 5:
                        business.rating = rating
                except:
                    pass

            # Hours extraction
            if any(indicator in line.lower() for indicator in ['öppet', 'stängt', 'öppnar', 'stänger']):
                business.hours = line

    def _extract_maps_website(self, business: BusinessContact, element):
        """Extract website from Maps listing"""

        try:
            links = element.find_elements(By.TAG_NAME, 'a')
            for link in links:
                href = link.get_attribute('href')
                if href and 'http' in href:
                    # Priority to real business websites
                    if 'google' not in href and 'facebook' not in href:
                        business.website = href
                        self.logger.debug(f"GoogleMaps found business website: {href}")
                        break
                    # Fallback to Maps place page
                    elif '/maps/place/' in href and not business.website:
                        business.website = href
        except:
            pass

    def _deep_crawl_business(self, business: BusinessContact, listing_element) -> BusinessContact:
        """
        Deep crawl business for additional information

        Args:
            business: BusinessContact to enhance
            listing_element: Original listing element

        Returns:
            Enhanced BusinessContact
        """

        try:
            # Step 1: Click listing to get full profile
            business = self._click_through_listing(business, listing_element)

            # Step 2: If business has website, crawl it
            if business.website and 'google.com/maps' not in business.website:
                business = self._crawl_business_website(business)

            return business

        except Exception as e:
            self.logger.debug(f"GoogleMaps deep crawl failed for {business.business_name}: {e}")
            return business

    def _click_through_listing(self, business: BusinessContact, listing_element) -> BusinessContact:
        """Click through listing to get full business profile"""

        try:
            # Find and click the main link
            link = listing_element.find_element(By.CSS_SELECTOR, 'a[href*="/maps/place/"]')
            if link:
                # Open in new tab to preserve search results
                self.browser.execute_script("window.open(arguments[0].href, '_blank');", link)

                # Switch to new tab
                self.browser.switch_to.window(self.browser.window_handles[-1])

                # Wait for profile page to load
                time.sleep(random.uniform(2, 4))

                # Extract additional profile data
                business = self._extract_full_profile_data(business)

                # Close tab and return to search results
                self.browser.close()
                self.browser.switch_to.window(self.browser.window_handles[0])

        except Exception as e:
            self.logger.debug(f"GoogleMaps click-through failed: {e}")

        return business

    def _extract_full_profile_data(self, business: BusinessContact) -> BusinessContact:
        """Extract data from full Google My Business profile"""

        try:
            # Look for additional contact information
            page_text = self.browser.page_source

            # Email patterns
            email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
            emails = re.findall(email_pattern, page_text)
            if emails and not business.email:
                business.email = emails[0]

            # Additional phone numbers
            phone_patterns = [
                r'\b0\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b',
                r'\b\+46[-.\s]?\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b'
            ]

            for pattern in phone_patterns:
                phones = re.findall(pattern, page_text)
                if phones and not business.phone:
                    business.phone = phones[0]

            # Business hours
            try:
                hours_element = self.browser.find_element(By.CSS_SELECTOR, '[data-value="Open hours"]')
                if hours_element:
                    business.hours = hours_element.text
            except:
                pass

            # Website link
            try:
                website_element = self.browser.find_element(By.CSS_SELECTOR, 'a[data-value="Website"]')
                if website_element:
                    href = website_element.get_attribute('href')
                    if href and 'google' not in href:
                        business.website = href
            except:
                pass

        except Exception as e:
            self.logger.debug(f"GoogleMaps profile extraction failed: {e}")

        return business

    def _crawl_business_website(self, business: BusinessContact) -> BusinessContact:
        """Crawl business website for additional contact info"""

        try:
            if not business.website or 'google.com' in business.website:
                return business

            # Open website in new tab
            self.browser.execute_script(f"window.open('{business.website}', '_blank');")
            self.browser.switch_to.window(self.browser.window_handles[-1])

            # Wait for page load
            time.sleep(random.uniform(2, 4))

            # Extract contact info from website
            page_text = self.browser.page_source

            # Email discovery
            if not business.email:
                email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
                emails = re.findall(email_pattern, page_text)
                if emails:
                    # Prefer business-looking emails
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

            # Close website tab
            self.browser.close()
            self.browser.switch_to.window(self.browser.window_handles[0])

        except Exception as e:
            self.logger.debug(f"GoogleMaps website crawl failed for {business.website}: {e}")
            # Ensure we're back on the main tab
            try:
                if len(self.browser.window_handles) > 1:
                    self.browser.close()
                self.browser.switch_to.window(self.browser.window_handles[0])
            except:
                pass

        return business