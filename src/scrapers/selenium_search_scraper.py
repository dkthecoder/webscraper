import time
import random
from typing import List, Dict, Any, Optional
import logging
from urllib.parse import quote, urlparse
import re

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.firefox.service import Service as FirefoxService

from .base_scraper import BaseScraper
from models.business import BusinessContact


class SeleniumSearchScraper(BaseScraper):
    """
    🥷 SELENIUM-POWERED SEARCH ENGINE SCRAPER

    Uses real browser automation to:
    - Bypass anti-bot protection
    - Execute JavaScript
    - Handle dynamic content
    - Paginate through results
    - Extract business data from search engines & maps

    Supports: Google, Bing, DuckDuckGo, Google Maps
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger = None):
        super().__init__(config, logger)
        self.driver = None
        self.setup_driver()

    def setup_driver(self):
        """Setup Firefox driver with maximum stealth for Swedish Google access"""
        try:
            # Firefox options
            options = FirefoxOptions()

            # 🔥 ENHANCED ANTI-DETECTION: Run in visible mode with specific window management
            # Running headless can trigger detection - use visible but minimized window
            options.add_argument("--width=1366")  # Common laptop resolution
            options.add_argument("--height=768")

            # 🥷 ULTRA STEALTH MODE: Advanced evasion techniques

            # Randomize realistic user agents (Swedish region)
            user_agents = [
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:131.0) Gecko/20100101 Firefox/131.0',
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:131.0) Gecko/20100101 Firefox/131.0',
                'Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:131.0) Gecko/20100101 Firefox/131.0'
            ]
            selected_ua = random.choice(user_agents)
            options.set_preference("general.useragent.override", selected_ua)

            # 🔥 CRITICAL: Remove ALL automation detection indicators
            options.set_preference("dom.webdriver.enabled", False)
            options.set_preference("useAutomationExtension", False)
            options.set_preference("marionette.enabled", False)  # Disable marionette detection
            options.set_preference("devtools.console.stdout.content", False)

            # Block webdriver detection scripts
            options.set_preference("javascript.enabled", True)  # Keep JS but block detection
            options.set_preference("dom.webdriver.enabled", False)

            # 🇸🇪 MAXIMUM SWEDISH LOCALIZATION
            options.set_preference("intl.accept_languages", "sv-SE,sv;q=0.9,en-US;q=0.8,en;q=0.7")
            options.set_preference("browser.search.countryCode", "SE")
            options.set_preference("browser.search.region", "SE")
            options.set_preference("intl.locale.requested", "sv-SE")
            options.set_preference("browser.search.geoip.url", "")  # Disable geo detection

            # 🛡️ REALISTIC BROWSER FINGERPRINT
            options.set_preference("dom.webnotifications.enabled", False)
            options.set_preference("media.navigator.enabled", False)
            options.set_preference("geo.enabled", False)
            options.set_preference("browser.startup.homepage", "about:blank")
            options.set_preference("network.cookie.cookieBehavior", 0)
            options.set_preference("privacy.trackingprotection.enabled", False)  # Don't appear as privacy-focused

            # 🎭 HUMAN-LIKE BEHAVIOR SIMULATION
            options.set_preference("dom.event.contextmenu.enabled", True)
            options.set_preference("dom.event.clipboardevents.enabled", True)
            options.set_preference("dom.popup_maximum", 0)

            # 🚀 PERFORMANCE: Optimize for speed while maintaining stealth
            options.set_preference("permissions.default.image", 2)  # Still block images for speed
            options.set_preference("network.http.pipelining", True)
            options.set_preference("network.http.proxy.pipelining", True)
            options.set_preference("network.http.pipelining.maxrequests", 6)  # Reduced for stealth

            # 🔥 CANVAS & WEBGL FINGERPRINT EVASION
            options.set_preference("webgl.disabled", True)
            options.set_preference("privacy.resistFingerprinting", True)
            options.set_preference("privacy.trackingprotection.fingerprinting.enabled", True)

            # Try to use Firefox with WebDriver Manager
            try:
                from webdriver_manager.firefox import GeckoDriverManager
                service = FirefoxService(GeckoDriverManager().install())
                self.driver = webdriver.Firefox(service=service, options=options)

            except Exception as gecko_error:
                self.logger.warning(f"GeckoDriverManager failed: {gecko_error}")
                # Try with system Firefox
                self.driver = webdriver.Firefox(options=options)

            self.logger.info("Firefox driver initialized successfully")

        except Exception as e:
            self.logger.error(f"Failed to setup Firefox driver: {e}")
            self.logger.info("Firefox not available. Consider installing Firefox or using a different approach.")
            self.driver = None

    def get_source_name(self) -> str:
        return "selenium_search"

    def search_businesses(self, search_params: Dict[str, Any]) -> List[BusinessContact]:
        """
        Search for businesses using Selenium browser automation

        Args:
            search_params: Dict with city, keywords, category, etc.

        Returns:
            List of BusinessContact objects
        """
        if not self.driver:
            self.logger.error("Selenium driver not initialized")
            return []

        businesses = []
        city = search_params.get('city', '')
        keywords = search_params.get('keywords', [])
        max_results = self.config.get('global_settings', {}).get('max_results_per_search', 100)

        try:
            # Search Google for businesses
            for keyword in keywords:
                if len(businesses) >= max_results:
                    break

                self.logger.info(f"🔍 Searching Google for '{keyword}' in {city}")
                google_results = self._search_google(f"{keyword} {city}", max_results - len(businesses))
                businesses.extend(google_results)

                # Also try Google Maps
                self.logger.info(f"📍 Searching Google Maps for '{keyword}' in {city}")
                maps_results = self._search_google_maps(f"{keyword} {city}", max_results - len(businesses))
                businesses.extend(maps_results)

                # Export progressive results every 10 keywords
                if len(businesses) > 0 and (keywords.index(keyword) + 1) % 10 == 0:
                    self._export_checkpoint(businesses, search_params, keywords.index(keyword) + 1)

                # Random delay between searches
                time.sleep(random.uniform(3, 7))

            # Remove duplicates
            unique_businesses = self._deduplicate_businesses(businesses)

            self.logger.info(f"✅ Selenium search found {len(unique_businesses)} unique businesses")
            return unique_businesses[:max_results]

        except Exception as e:
            self.logger.error(f"Error in Selenium search: {e}")
            return businesses

    def _search_google(self, query: str, max_results: int = 50) -> List[BusinessContact]:
        """
        Search Google and extract business results with anti-detection

        Args:
            query: Search query
            max_results: Maximum results to return

        Returns:
            List of BusinessContact objects
        """
        businesses = []

        try:
            # 🔥 LITE-FIRST STRATEGY: Simplified Google interfaces to avoid detection
            google_urls = [
                'https://www.google.se/webhp?lite=1',          # Lite homepage (less detection)
                'https://www.google.se?hl=sv&gl=se',           # Swedish localized
                'https://www.google.se/ncr',                   # No country redirect
                'https://www.google.se'                        # Full Swedish Google (fallback)
            ]

            success_url = self._try_mobile_first_access(google_urls)
            if not success_url:
                self.logger.error("❌ All Google URL attempts failed")
                return self._search_duckduckgo_fallback(query, max_results)

            # 🛡️ HANDLE GOOGLE SORRY PAGE (Rate limiting detection)
            if 'sorry' in self.driver.current_url or 'captcha' in self.driver.page_source.lower():
                self.logger.warning("🚨 Detected Google rate limiting - switching to DuckDuckGo")
                return self._search_duckduckgo_fallback(query, max_results)

            # 🛡️ DETECT AND HANDLE LOGIN/CONSENT PAGES
            if self._is_google_login_page():
                self.logger.warning("🚨 Detected Google login page - implementing bypass")
                if not self._bypass_google_login():
                    self.logger.error("❌ Failed to bypass Google login - switching to alternative")
                    return self._search_duckduckgo_fallback(query, max_results)

            # 🍪 DETECT AND HANDLE CONSENT PAGES
            if self._is_google_consent_page():
                self.logger.warning("🚨 Detected Google consent page - implementing bypass")
                if not self._bypass_google_consent():
                    self.logger.error("❌ Failed to bypass Google consent - switching to alternative")
                    return self._search_duckduckgo_fallback(query, max_results)

            # 🤖 HUMAN-LIKE SEARCH BEHAVIOR
            search_box = WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located((By.NAME, "q"))
            )

            # Simulate human typing with delays
            search_box.clear()
            time.sleep(random.uniform(0.5, 1.5))

            # Type query character by character with human-like delays
            for char in query:
                search_box.send_keys(char)
                time.sleep(random.uniform(0.05, 0.15))

            time.sleep(random.uniform(1, 2))
            search_box.submit()

            # Wait for results with extended timeout
            time.sleep(random.uniform(4, 7))

            # Extract results from multiple pages
            pages_scraped = 0
            max_pages = 3

            while pages_scraped < max_pages and len(businesses) < max_results:
                # Extract business results from current page
                page_businesses = self._extract_google_results()
                businesses.extend(page_businesses)

                pages_scraped += 1

                # Try to go to next page
                if not self._click_next_page_google():
                    break

                time.sleep(random.uniform(3, 5))

        except Exception as e:
            self.logger.debug(f"Error searching Google: {e}")

        return businesses

    def _extract_google_results(self) -> List[BusinessContact]:
        """Extract business information from Google search results"""
        businesses = []

        try:
            # Updated Google search result selectors (2024/2025)
            # Google frequently changes these, so we try multiple selector patterns
            result_selectors = [
                'div.g',                    # Classic Google result
                '[data-hveid]',            # Data attribute selector
                '.tF2Cxc',                 # Modern result container
                'div[jscontroller]',       # JS controller containers
                '.hlcw0c',                 # Alternative result container
                '.yuRUbf'                  # Link container
            ]

            results = []
            for selector in result_selectors:
                try:
                    found_results = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    if found_results:
                        results = found_results
                        self.logger.info(f"🔍 GOOGLE: Found {len(found_results)} results with selector: {selector}")
                        break
                except:
                    continue

            if not results:
                self.logger.warning("🚨 GOOGLE: No search results found with any selector!")
                return businesses

            for result in results[:20]:  # Limit per page
                try:
                    business = self._parse_google_result(result)
                    if business:
                        businesses.append(business)
                except:
                    continue

        except Exception as e:
            self.logger.debug(f"Error extracting Google results: {e}")

        return businesses

    def _parse_google_result(self, element) -> Optional[BusinessContact]:
        """Parse a single Google search result with updated 2024/2025 selectors"""
        try:
            # Try multiple selectors for business name (Google keeps changing these)
            name_selectors = [
                'h3',                          # Classic h3 title
                '[role="heading"]',            # Semantic heading
                '.LC20lb',                     # Google title class
                '.DKV0Md',                     # Alternative title class
                '.CCgQ5',                      # Another title variant
                'a > span',                    # Link span text
                '.yuRUbf h3',                 # Nested h3 in container
                '[data-attrid="title"]'        # Data attribute title
            ]

            business_name = None
            name_element = None

            for selector in name_selectors:
                try:
                    name_element = element.find_element(By.CSS_SELECTOR, selector)
                    if name_element and name_element.text.strip():
                        business_name = name_element.text.strip()
                        self.logger.debug(f"Found business name with selector: {selector}")
                        break
                except:
                    continue

            if not business_name:
                self.logger.debug("No business name found in result")
                return None

            # 🔍 DEBUG: Log successful business extraction
            self.logger.info(f"✅ GOOGLE: Found business '{business_name}'")

            # Create business object
            business = BusinessContact(
                business_name=business_name,
                source='google_search'
            )

            # Try to find website with multiple selectors
            website_selectors = [
                'a',                           # Any link
                '.yuRUbf a',                  # Main result link
                '[data-ved] a',               # Data attribute link
                'cite',                       # URL display element
                '.tjvcx',                     # URL container
                '.fG8Fp',                     # Green URL text
                '.TbwUpd'                     # Another URL class
            ]

            for selector in website_selectors:
                try:
                    link_element = element.find_element(By.CSS_SELECTOR, selector)
                    href = link_element.get_attribute('href')

                    # Filter out Google internal links
                    if href and not any(x in href.lower() for x in ['google.com', 'googleusercontent.com', '/search', '/url?']):
                        business.website = href
                        self.logger.debug(f"Found website with selector: {selector}")
                        break

                    # Also try getting URL from cite element text
                    if selector == 'cite' and link_element.text:
                        url_text = link_element.text.strip()
                        if url_text and not 'google.com' in url_text:
                            business.website = f"https://{url_text}" if not url_text.startswith('http') else url_text
                            break
                except:
                    continue

            # Look for phone number in text (Swedish + International patterns)
            text = element.text
            phone_patterns = [
                # Swedish phone patterns
                r'\b0\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b',        # Swedish landline: 08-123-4567
                r'\b\+46[-.\s]?\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b', # International: +46-8-123-4567
                r'\b07\d[-.\s]?\d{3}[-.\s]?\d{3}\b',               # Swedish mobile: 070-123-4567
                # US patterns (for international businesses)
                r'\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b',
                r'\(\d{3}\)\s?\d{3}[-.\s]?\d{4}'
            ]

            for pattern in phone_patterns:
                matches = re.findall(pattern, text)
                if matches:
                    business.phone = matches[0]
                    break

            # Look for address
            address_patterns = [
                r'\d+\s+[A-Za-z\s]+(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Boulevard|Blvd|Lane|Ln)'
            ]

            for pattern in address_patterns:
                matches = re.findall(pattern, text)
                if matches:
                    business.address = matches[0]
                    break

            return business

        except Exception as e:
            return None

    def _click_next_page_google(self) -> bool:
        """Click the next page button on Google"""
        try:
            next_button = self.driver.find_element(By.ID, 'pnnext')
            if next_button:
                next_button.click()
                return True
        except:
            pass

        try:
            next_link = self.driver.find_element(By.LINK_TEXT, 'Next')
            if next_link:
                next_link.click()
                return True
        except:
            pass

        return False

    def _search_google_maps(self, query: str, max_results: int = 50) -> List[BusinessContact]:
        """
        Search Google Maps for business listings

        Args:
            query: Search query
            max_results: Maximum results to return

        Returns:
            List of BusinessContact objects
        """
        businesses = []

        try:
            # 🔥 MOBILE-FIRST MAPS ACCESS: Working URLs (fixed redirect issue)
            maps_urls = [
                f"https://www.google.com/maps/search/{quote(query)}?lite=1",     # Lite Maps (works!)
                f"https://www.google.com/maps/search/{quote(query)}?nomo=1",     # No mobile redirect
                f"https://www.google.com/maps/search/{quote(query)}"             # Full Maps (fallback)
            ]

            success_url = self._try_mobile_first_access(maps_urls)
            if not success_url:
                self.logger.error("❌ All Google Maps URL attempts failed")
                return businesses

            # 🍪 HANDLE CONSENT PAGE FOR MAPS
            if self._is_google_consent_page():
                self.logger.warning("🚨 Detected Google Maps consent page - implementing bypass")
                if not self._bypass_google_consent():
                    self.logger.warning("❌ Failed to bypass Google Maps consent")
                    return businesses
                # Wait after successful bypass
                time.sleep(random.uniform(3, 5))

            # Wait for results to load with updated 2024/2025 selectors
            maps_selectors = [
                '[role="article"]',                 # Standard maps article
                '[data-result-index]',             # Indexed results
                '.Nv2PK',                          # Maps result container
                '[jsaction*="pane"]',              # JS action pane
                '.bfdHYd',                         # Business listing container
                '.lI9IFe'                          # Alternative listing
            ]

            results_loaded = False
            for selector in maps_selectors:
                try:
                    WebDriverWait(self.driver, 10).until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, selector))
                    )
                    results_loaded = True
                    self.logger.debug(f"Maps results loaded with selector: {selector}")
                    break
                except:
                    continue

            if not results_loaded:
                self.logger.warning("Could not find Maps results with any selector")
                return businesses

            # Scroll through results to load more
            results_panel = self._find_maps_results_panel()
            if results_panel:
                self._scroll_maps_results(results_panel)

            # Extract business listings with multiple selectors
            # FIXED: Use parent containers that have the actual data, not empty link elements
            listing_selectors = [
                '.Nv2PK',                          # ✅ Container class with business data
                '[role="article"]',                # Article role
                '.bfdHYd',                         # Business container
                '.lI9IFe',                         # Alternative container
                '[data-result-index]',             # Data index
                '[jsaction*="mouseover"]'          # Mouse action elements
            ]

            listings = []
            for selector in listing_selectors:
                try:
                    found_listings = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    if found_listings:
                        # Filter out empty listings
                        valid_listings = [l for l in found_listings if l.text.strip()]
                        if valid_listings:
                            listings = valid_listings
                            self.logger.debug(f"Found {len(valid_listings)} valid Maps listings with selector: {selector}")
                            break
                except:
                    continue

            self.logger.info(f"🔍 Processing {len(listings)} Maps listings")

            for i, listing in enumerate(listings[:max_results], 1):
                try:
                    self.logger.debug(f"Processing listing {i}: {listing.text[:100] if listing.text else '[no text]'}")
                    business = self._parse_maps_listing(listing)
                    if business:
                        businesses.append(business)
                        self.logger.info(f"✅ Successfully parsed business {len(businesses)}: {business.business_name}")
                    else:
                        self.logger.debug(f"❌ Failed to parse listing {i}")
                except Exception as e:
                    self.logger.debug(f"❌ Error parsing listing {i}: {e}")
                    continue

        except Exception as e:
            self.logger.debug(f"Error searching Google Maps: {e}")

        return businesses

    def _find_maps_results_panel(self):
        """Find the scrollable results panel in Google Maps"""
        try:
            # Different selectors for results panel
            selectors = [
                'div[role="feed"]',
                'div[aria-label*="Results"]',
                'div.m6QErb.DxyBCb',
                'div[jsaction*="pane"]'
            ]

            for selector in selectors:
                try:
                    panel = self.driver.find_element(By.CSS_SELECTOR, selector)
                    if panel:
                        return panel
                except:
                    continue

        except:
            pass

        return None

    def _scroll_maps_results(self, panel):
        """Scroll through Google Maps results to load more"""
        try:
            last_height = 0
            scroll_attempts = 0
            max_scrolls = 5

            while scroll_attempts < max_scrolls:
                # Scroll down
                self.driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", panel)
                time.sleep(random.uniform(2, 3))

                # Check if new content loaded
                new_height = self.driver.execute_script("return arguments[0].scrollHeight", panel)
                if new_height == last_height:
                    break

                last_height = new_height
                scroll_attempts += 1

        except:
            pass

    def _parse_maps_listing(self, element) -> Optional[BusinessContact]:
        """Parse a single Google Maps listing with updated 2024/2025 selectors"""
        try:
            # 🔥 FIXED: Extract business name from aria-label of child link (where it actually is!)
            name = None

            # First try: Get business name from aria-label of child link
            try:
                link_elem = element.find_element(By.CSS_SELECTOR, 'a[href*="/maps/place/"]')
                if link_elem:
                    aria_label = link_elem.get_attribute('aria-label')
                    if aria_label and aria_label.strip():
                        name = aria_label.strip()
                        self.logger.debug(f"✅ Found Maps business name from aria-label: {name}")
            except:
                pass

            # Fallback: Try CSS selectors in the container
            if not name:
                name_selectors = [
                    '.qBF1Pd.fontHeadlineSmall',       # Most reliable (from our previous tests)
                    '.qBF1Pd',                         # Primary business name class
                    '.fontHeadlineSmall',              # Small headline
                    '.fontHeadlineLarge',              # Large headline font
                    'h3',                              # Standard h3
                    '.DUwDvf',                         # Title container
                    'span[class*="fontHeadline"]',     # Font headline spans
                    'div[class*="fontHeadline"]'       # Font headline divs
                ]

                for selector in name_selectors:
                    try:
                        name_elem = element.find_element(By.CSS_SELECTOR, selector)
                        if name_elem and name_elem.text.strip():
                            name = name_elem.text.strip()
                            self.logger.debug(f"Found Maps business name with selector: {selector}")
                            break
                    except:
                        continue

            # 🔧 FALLBACK: Extract name from element text if selectors fail
            if not name:
                # Try to extract first line of text as business name
                full_text = element.text.strip()
                self.logger.debug(f"🔍 Trying fallback extraction from text: {full_text[:200]}")
                if full_text:
                    first_line = full_text.split('\n')[0].strip()
                    self.logger.debug(f"🔍 First line: '{first_line}'")
                    if first_line and len(first_line) > 2:
                        # Basic validation - should not be rating or price
                        if not re.match(r'^[\d,.]+(.*kr|$)', first_line):  # Not price
                            if not re.match(r'^[\d,.]+ ?☆', first_line):    # Not rating
                                name = first_line
                                self.logger.debug(f"✅ Extracted name from fallback text: {name}")

            if not name:
                self.logger.debug("❌ No business name found in Maps listing after all attempts")
                return None

            # 🔍 DEBUG: Log successful Maps business extraction
            self.logger.info(f"✅ MAPS: Found business '{name}'")

            business = BusinessContact(
                business_name=name,
                source='google_maps'
            )

            # Get full text for parsing
            text = element.text

            # Extract phone with Swedish patterns
            phone_patterns = [
                # Swedish phone patterns
                r'\b0\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b',        # Swedish landline: 08-123-4567
                r'\b\+46[-.\s]?\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b', # International: +46-8-123-4567
                r'\b07\d[-.\s]?\d{3}[-.\s]?\d{3}\b',               # Swedish mobile: 070-123-4567
                # US patterns (fallback)
                r'\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b',
                r'\(\d{3}\)\s?\d{3}[-.\s]?\d{4}'
            ]

            for pattern in phone_patterns:
                matches = re.findall(pattern, text)
                if matches:
                    business.phone = matches[0]
                    break

            # Extract address with Swedish address patterns
            lines = text.split('\n')
            for line in lines[1:4]:  # Check first few lines after business name
                line = line.strip()
                # Swedish address indicators
                swedish_address_patterns = [
                    r'\b\d+.*gatan?\b',              # Street names ending in 'gata/gatan'
                    r'\b\d+.*vägen?\b',              # Street names ending in 'väg/vägen'
                    r'\b\d+.*torget?\b',             # Square names ending in 'torg/torget'
                    r'\b\d{3}\s?\d{2}\b',            # Swedish postal code pattern: 123 45
                    r'\b\d+.*[A-ZÅÄÖ][a-zåäöé]+\b', # General Swedish street pattern
                ]

                # Also check for international address patterns
                intl_address_patterns = [
                    r'\b\d+.*\b(?:st|ave|rd|drive|blvd|street|avenue|road)\b',  # English
                    r'\b\d+.*\b(?:str|strasse|platz)\b',                       # German
                ]

                all_patterns = swedish_address_patterns + intl_address_patterns

                for pattern in all_patterns:
                    if re.search(pattern, line, re.IGNORECASE):
                        business.address = line
                        break

                if business.address:
                    break

            # 🔗 Extract business website/links with priority order
            try:
                links = element.find_elements(By.TAG_NAME, 'a')
                for link in links:
                    href = link.get_attribute('href')
                    if href and 'http' in href:
                        # Priority 1: Real business websites (not Google)
                        if 'google' not in href and 'facebook' not in href:
                            business.website = href
                            self.logger.debug(f"Found business website: {href}")
                            break
                        # Priority 2: Google Maps place page (valuable for contact info)
                        elif '/maps/place/' in href and not business.website:
                            business.website = href
                            self.logger.debug(f"Found Maps place page: {href}")
                        # Priority 3: Social media (if no other website)
                        elif 'facebook.com' in href and not business.website:
                            business.website = href
                            self.logger.debug(f"Found social media: {href}")
            except:
                pass

            return business

        except Exception as e:
            return None

    def _deduplicate_businesses(self, businesses: List[BusinessContact]) -> List[BusinessContact]:
        """Remove duplicate businesses"""
        unique = []
        seen_names = set()
        seen_phones = set()

        for business in businesses:
            # Check duplicates
            if business.business_name in seen_names:
                continue
            if business.phone and business.phone in seen_phones:
                continue

            unique.append(business)
            seen_names.add(business.business_name)
            if business.phone:
                seen_phones.add(business.phone)

        return unique

    def cleanup(self):
        """Clean up Selenium driver"""
        if self.driver:
            try:
                self.driver.quit()
            except:
                pass

    def get_business_details(self, business_identifier: str) -> Optional[BusinessContact]:
        """
        Get detailed information for a specific business

        Args:
            business_identifier: Website URL or business name

        Returns:
            BusinessContact with detailed information
        """
        # For now, this is a placeholder - could be implemented to search for specific business
        return None

    def _export_checkpoint(self, businesses: List[BusinessContact], search_params: Dict[str, Any], keyword_count: int):
        """
        Export checkpoint results during long searches

        Args:
            businesses: Current businesses found
            search_params: Search parameters for filename
            keyword_count: Number of keywords processed so far
        """
        try:
            # Only export if we have actual businesses
            if not businesses:
                return

            # Import here to avoid circular imports
            from data_processing.csv_exporter import CSVExporter

            # Create CSV exporter with the same config
            csv_exporter = CSVExporter(self.config, self.logger)

            # Create checkpoint search name
            search_name = search_params.get('city', 'unknown')
            checkpoint_name = f"{search_name}_checkpoint_{keyword_count}_keywords"

            # Remove duplicates before export
            unique_businesses = self._deduplicate_businesses(businesses)

            # Export with append mode
            export_files = csv_exporter.export_businesses(
                unique_businesses,
                checkpoint_name,
                append_mode=True
            )

            self.logger.info(f"📁 Checkpoint export: {len(unique_businesses)} businesses saved to {export_files}")

        except Exception as e:
            self.logger.warning(f"Failed to export checkpoint: {e}")

    def _try_mobile_first_access(self, urls: List[str], timeout_per_url: int = 30) -> Optional[str]:
        """
        Try accessing URLs in mobile-first priority with aggressive preference for mobile/lite

        Args:
            urls: List of URLs in priority order (mobile → lite → full)
            timeout_per_url: Time to spend on each URL attempt

        Returns:
            Successfully accessed URL or None if all failed
        """
        for i, url in enumerate(urls):
            url_type = ["📱 MOBILE", "⚡ LITE", "🖥️  FULL"][i] if i < 3 else "🌐 OTHER"

            try:
                self.logger.info(f"{url_type} attempt: {url}")

                # Set mobile user agent for mobile/lite attempts
                if i <= 1:  # Mobile or lite
                    self._set_mobile_user_agent()

                start_time = time.time()
                self.driver.get(url)

                # Give mobile/lite extra time to load properly
                wait_time = random.uniform(4, 7) if i <= 1 else random.uniform(2, 4)
                time.sleep(wait_time)

                # Check if page loaded successfully
                if self._is_page_loaded_successfully():
                    elapsed = time.time() - start_time
                    self.logger.info(f"✅ {url_type} SUCCESS in {elapsed:.1f}s: {url}")
                    return url
                else:
                    self.logger.warning(f"❌ {url_type} failed to load properly")

            except Exception as e:
                elapsed = time.time() - start_time if 'start_time' in locals() else 0
                self.logger.warning(f"❌ {url_type} error after {elapsed:.1f}s: {e}")

                # Only try next URL if we've given this one a fair chance
                if elapsed < timeout_per_url and i <= 1:  # Give mobile/lite more time
                    time.sleep(timeout_per_url - elapsed)

        self.logger.error("❌ All URL attempts failed")
        return None

    def _set_mobile_user_agent(self):
        """Set realistic Swedish user agent for current session"""
        try:
            # More realistic Swedish user agents (less detectable)
            realistic_agents = [
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:131.0) Gecko/20100101 Firefox/131.0',
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:131.0) Gecko/20100101 Firefox/131.0'
            ]
            selected_agent = random.choice(realistic_agents)
            self.driver.execute_cdp_cmd('Network.setUserAgentOverride', {"userAgent": selected_agent})
        except Exception as e:
            self.logger.debug(f"Could not set user agent: {e}")

    def _is_page_loaded_successfully(self) -> bool:
        """Check if page loaded successfully (not error page, not stuck loading, not rate limited)"""
        try:
            # Check for common error indicators
            page_source = self.driver.page_source.lower()
            title = self.driver.title.lower()
            current_url = self.driver.current_url.lower()

            # Check for rate limiting and blocking
            blocked_indicators = [
                'sorry', 'captcha', 'unusual traffic', 'automated requests',
                'blocked', 'access denied', 'rate limit', 'try again later'
            ]

            is_blocked = any(indicator in page_source or indicator in title or indicator in current_url
                           for indicator in blocked_indicators)

            # Page loaded if we have content and not error/blocked states
            has_content = len(page_source) > 1000
            not_error = not any(error in title for error in ['error', 'not found', '404', '500'])
            not_loading = 'loading' not in title and self.driver.current_url != 'about:blank'
            not_blocked = not is_blocked

            success = has_content and not_error and not_loading and not_blocked

            if is_blocked:
                self.logger.warning(f"🚫 Page blocked/rate limited: {current_url}")

            return success

        except Exception:
            return False

    def _is_google_login_page(self) -> bool:
        """
        Detect if Google is showing a login page instead of search results

        Returns:
            True if login page detected
        """
        try:
            page_source = self.driver.page_source.lower()
            title = self.driver.title.lower()

            # Check for Swedish login indicators
            login_indicators = [
                'logga in',        # Swedish for "log in"
                'sign in',         # English login
                'signin',          # Combined
                'accounts.google', # Google accounts URL
                'gsi_logger',      # Google Sign-In logger
                'innan du fortsätter till google', # Swedish: "Before continuing to Google"
                'oauth',           # OAuth flow
                'authentication'   # Auth keywords
            ]

            for indicator in login_indicators:
                if indicator in page_source or indicator in title:
                    self.logger.warning(f"🚨 Google login detected: '{indicator}'")
                    return True

            return False

        except Exception as e:
            self.logger.debug(f"Error checking for login page: {e}")
            return False

    def _bypass_google_login(self) -> bool:
        """
        Attempt to bypass Google login page with multiple strategies

        Returns:
            True if bypass successful
        """
        try:
            self.logger.info("🔄 Attempting Google login bypass...")

            # Strategy 1: Try to navigate directly to search
            try:
                self.driver.get('https://www.google.se/search?q=test')
                time.sleep(random.uniform(3, 5))

                if not self._is_google_login_page():
                    self.logger.info("✅ Bypass successful - direct search navigation")
                    return True
            except:
                pass

            # Strategy 2: Clear cookies and try again
            try:
                self.driver.delete_all_cookies()
                time.sleep(random.uniform(2, 4))
                self.driver.get('https://www.google.se')
                time.sleep(random.uniform(3, 5))

                if not self._is_google_login_page():
                    self.logger.info("✅ Bypass successful - cookie clearing")
                    return True
            except:
                pass

            # Strategy 3: Use different Google domain
            try:
                self.driver.get('https://www.google.com/ncr')  # No country redirect
                time.sleep(random.uniform(3, 5))

                if not self._is_google_login_page():
                    self.logger.info("✅ Bypass successful - NCR domain")
                    return True
            except:
                pass

            # Strategy 4: Try refreshing with longer delays
            try:
                self.driver.refresh()
                time.sleep(random.uniform(5, 8))

                if not self._is_google_login_page():
                    self.logger.info("✅ Bypass successful - page refresh")
                    return True
            except:
                pass

            self.logger.warning("❌ All bypass strategies failed")
            return False

        except Exception as e:
            self.logger.error(f"Error in login bypass: {e}")
            return False

    def _is_google_consent_page(self) -> bool:
        """
        Detect if Google is showing a consent/cookie page

        Returns:
            True if consent page detected
        """
        try:
            page_source = self.driver.page_source.lower()
            title = self.driver.title.lower()
            current_url = self.driver.current_url.lower()

            # Check for consent page indicators
            consent_indicators = [
                'innan du fortsätter',    # Swedish: "Before you continue"
                'before continuing',      # English version
                'consent.google.com',     # Consent domain
                'cookie consent',         # Cookie consent
                'accept all',            # Accept button
                'acceptera alla',        # Swedish accept all
                'godkänn alla',          # Swedish approve all
                'privacy policy',        # Privacy policy
                'integritetspolicy'      # Swedish privacy policy
            ]

            for indicator in consent_indicators:
                if indicator in page_source or indicator in title or indicator in current_url:
                    self.logger.warning(f"🍪 Google consent detected: '{indicator}'")
                    return True

            return False

        except Exception as e:
            self.logger.debug(f"Error checking for consent page: {e}")
            return False

    def _bypass_google_consent(self) -> bool:
        """
        Attempt to bypass Google consent page with multiple strategies

        Returns:
            True if bypass successful
        """
        try:
            self.logger.info("🔄 Attempting Google consent bypass...")

            # Strategy 1: Look for and click "Accept All" or similar buttons
            try:
                accept_buttons_selectors = [
                    'button[jsname="b3VHJd"]',         # Swedish "Godkänn alla" button (found via analysis)
                    'button[jsname="higCR"]',          # Google's standard accept button
                    'button:contains("Godkänn alla")', # Swedish accept all text
                    'button:contains("Accept all")',   # English
                    'button:contains("Acceptera alla")', # Swedish alternative
                    'button[data-ved]',                # Google button with data-ved
                    'form button[type="submit"]',      # Form submit button
                    '.VfPpkd-LgbsSe',                 # Material Design button
                    'div[role="button"]'               # Generic button role
                ]

                for selector in accept_buttons_selectors:
                    try:
                        from selenium.webdriver.support.ui import WebDriverWait
                        from selenium.webdriver.support import expected_conditions as EC

                        button = WebDriverWait(self.driver, 5).until(
                            EC.element_to_be_clickable((By.CSS_SELECTOR, selector))
                        )
                        button.click()
                        time.sleep(random.uniform(2, 4))

                        if not self._is_google_consent_page():
                            self.logger.info(f"✅ Consent bypass successful - clicked: {selector}")
                            return True

                    except:
                        continue

            except:
                pass

            # Strategy 2: Navigate directly past consent
            try:
                # Try to extract the continue URL from the current page
                current_url = self.driver.current_url
                if 'continue=' in current_url:
                    import urllib.parse
                    parsed = urllib.parse.parse_qs(urllib.parse.urlparse(current_url).query)
                    continue_url = parsed.get('continue', [None])[0]

                    if continue_url:
                        self.driver.get(continue_url)
                        time.sleep(random.uniform(3, 5))

                        if not self._is_google_consent_page():
                            self.logger.info("✅ Consent bypass successful - direct continue URL")
                            return True

            except:
                pass

            # Strategy 3: Use different Google domain with no-consent parameter
            try:
                self.driver.get('https://www.google.com/ncr?nfpr=1')  # No country redirect + no first party
                time.sleep(random.uniform(3, 5))

                if not self._is_google_consent_page():
                    self.logger.info("✅ Consent bypass successful - NCR with nfpr")
                    return True

            except:
                pass

            # Strategy 4: Clear all data and start fresh
            try:
                self.driver.delete_all_cookies()
                self.driver.execute_script("window.localStorage.clear();")
                self.driver.execute_script("window.sessionStorage.clear();")
                time.sleep(random.uniform(2, 4))

                self.driver.get('https://www.google.se/?gl=se&hl=sv&nfpr=1')
                time.sleep(random.uniform(3, 5))

                if not self._is_google_consent_page():
                    self.logger.info("✅ Consent bypass successful - data clearing")
                    return True

            except:
                pass

            self.logger.warning("❌ All consent bypass strategies failed")
            return False

        except Exception as e:
            self.logger.error(f"Error in consent bypass: {e}")
            return False

    def _search_duckduckgo_fallback(self, query: str, max_results: int = 50) -> List[BusinessContact]:
        """
        Fallback to DuckDuckGo if Google is blocked

        Args:
            query: Search query
            max_results: Maximum results to return

        Returns:
            List of BusinessContact objects
        """
        businesses = []

        try:
            self.logger.info(f"🦆 Falling back to DuckDuckGo search for: {query}")

            # 🔥 MOBILE-FIRST DUCKDUCKGO: Working alternatives
            ddg_urls = [
                'https://duckduckgo.com/?kae=d',       # Simplified interface
                'https://duckduckgo.com/lite/',        # Lite version (if exists)
                'https://duckduckgo.com/'              # Full DuckDuckGo (fallback)
            ]

            success_url = self._try_mobile_first_access(ddg_urls)
            if not success_url:
                self.logger.error("❌ All DuckDuckGo URL attempts failed")
                return businesses

            # Find search box
            search_box = WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.NAME, "q"))
            )

            # Human-like typing
            search_box.clear()
            for char in query:
                search_box.send_keys(char)
                time.sleep(random.uniform(0.05, 0.1))

            search_box.submit()
            time.sleep(random.uniform(3, 5))

            # Extract DuckDuckGo results
            results = self.driver.find_elements(By.CSS_SELECTOR, '.result__title a')

            for result in results[:max_results]:
                try:
                    name = result.text.strip()
                    url = result.get_attribute('href')

                    if name and url and 'duckduckgo.com' not in url:
                        business = BusinessContact(
                            business_name=name,
                            website=url,
                            source="duckduckgo_fallback"
                        )
                        businesses.append(business)

                except Exception as e:
                    continue

            self.logger.info(f"🦆 DuckDuckGo found {len(businesses)} results")

        except Exception as e:
            self.logger.error(f"DuckDuckGo fallback failed: {e}")

        return businesses

    def __del__(self):
        """Destructor to ensure driver cleanup"""
        self.cleanup()