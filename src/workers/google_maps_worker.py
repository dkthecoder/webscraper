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
from workers.unified_navigation import UnifiedNavigationMixin
from models.business import BusinessContact

class GoogleMapsWorker(BaseWorker, UnifiedNavigationMixin):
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

            # Use unified mobile-first navigation strategy
            base_url = "https://www.google.com/maps/search"
            if not self.mobile_first_navigation(base_url, query, "maps"):
                self.logger.warning("⚠️ GoogleMaps navigation failed on all attempts")
                return []

            # Wait for results to load
            time.sleep(random.uniform(3, 6))

            # Extract business listings
            businesses = self._extract_maps_businesses(max_results, deep_crawl)

            self.logger.info(f"✅ GoogleMaps found {len(businesses)} businesses for '{query}'")
            return businesses

        except Exception as e:
            self.logger.error(f"❌ GoogleMaps search failed for '{keyword}': {e}")
            return []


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
        LAYERED DEPTH CRAWLING - Go progressively deeper until we get all contact data

        Layer 1: Basic listing data (already extracted)
        Layer 2: Click listing → Get detailed Google profile
        Layer 3: Extract website link → Follow to business site
        Layer 4: Discover contact pages → Find contact/about pages
        Layer 5: Extract deep contact info → Get emails, phones, addresses

        Args:
            business: BusinessContact to enhance
            listing_element: Original listing element

        Returns:
            Enhanced BusinessContact with maximum contact data
        """

        try:
            original_window = self.browser.current_window_handle
            self.logger.debug(f"🎯 Starting layered crawl for: {business.business_name}")

            # LAYER 2: Click listing to get full Google Maps profile
            business = self._layer2_click_for_profile(business, listing_element)

            # Check if we have enough data, if not continue deeper
            if not self._has_sufficient_contact_data(business):

                # LAYER 3: Extract and follow business website
                business = self._layer3_follow_website(business)

                # Check if we have enough data, if not continue deeper
                if not self._has_sufficient_contact_data(business):

                    # LAYER 4: Discover contact pages
                    business = self._layer4_discover_contact_pages(business)

                    # LAYER 5: Deep contact extraction
                    if not self._has_sufficient_contact_data(business):
                        business = self._layer5_deep_contact_extraction(business)

            # Ensure we're back to original window
            try:
                if self.browser.current_window_handle != original_window:
                    self.browser.switch_to.window(original_window)
            except:
                pass

            self.logger.debug(f"✅ Layered crawl completed for: {business.business_name} (Email: {'✓' if business.email else '✗'}, Phone: {'✓' if business.phone else '✗'}, Website: {'✓' if business.website and 'maps' not in business.website else '✗'})")
            return business

        except Exception as e:
            self.logger.debug(f"❌ Layered crawl failed for {business.business_name}: {e}")
            # Ensure we're back to original window
            try:
                if len(self.browser.window_handles) > 1:
                    self.browser.close()
                self.browser.switch_to.window(self.browser.window_handles[0])
            except:
                pass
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

    # ============================================================================
    # LAYERED DEPTH CRAWLING METHODS
    # ============================================================================

    def _has_sufficient_contact_data(self, business: BusinessContact) -> bool:
        """Check if we have sufficient contact data to stop crawling deeper"""
        has_email = bool(business.email and '@' in business.email)
        has_phone = bool(business.phone and len(business.phone.replace(' ', '').replace('-', '')) >= 8)
        has_real_website = bool(business.website and 'google.com/maps' not in business.website)

        # We consider data sufficient if we have at least 2 out of 3: email, phone, real website
        sufficient_count = sum([has_email, has_phone, has_real_website])
        return sufficient_count >= 2

    def _layer2_click_for_profile(self, business: BusinessContact, listing_element) -> BusinessContact:
        """LAYER 2: Click listing to get detailed Google Maps profile"""
        try:
            self.logger.debug(f"🔍 Layer 2: Clicking listing for detailed profile")

            # Click the listing element to open detailed view
            self.click_element_safely(listing_element)
            time.sleep(random.uniform(2, 4))

            # Wait for profile panel to load
            try:
                WebDriverWait(self.browser, 10).until(
                    EC.any_of(
                        EC.presence_of_element_located((By.CSS_SELECTOR, '[data-section-id="overview"]')),
                        EC.presence_of_element_located((By.CSS_SELECTOR, '[role="main"]')),
                        EC.presence_of_element_located((By.CSS_SELECTOR, '.m6QErb'))
                    )
                )
            except:
                pass

            # Extract enhanced data from profile panel
            business = self._extract_from_profile_panel(business)

            self.logger.debug(f"✅ Layer 2 completed: Email: {'✓' if business.email else '✗'}, Website: {'✓' if business.website and 'maps' not in business.website else '✗'}")
            return business

        except Exception as e:
            self.logger.debug(f"❌ Layer 2 failed: {e}")
            return business

    def _extract_from_profile_panel(self, business: BusinessContact) -> BusinessContact:
        """Extract enhanced data from Google Maps profile panel"""
        try:
            # Get main content area
            main_content = None
            content_selectors = ['[role="main"]', '.m6QErb', '[data-section-id="overview"]', '.TIHn2']

            for selector in content_selectors:
                try:
                    main_content = self.browser.find_element(By.CSS_SELECTOR, selector)
                    if main_content:
                        break
                except:
                    continue

            if not main_content:
                return business

            profile_text = main_content.text

            # Enhanced email extraction patterns
            if not business.email:
                email_patterns = [
                    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
                    r'\b[A-Za-z0-9._%+-]+\s*@\s*[A-Za-z0-9.-]+\s*\.\s*[A-Z|a-z]{2,}\b'
                ]

                for pattern in email_patterns:
                    emails = re.findall(pattern, profile_text, re.IGNORECASE)
                    if emails:
                        # Prefer business emails over generic ones
                        business_emails = [e for e in emails if not any(domain in e.lower() for domain in ['gmail', 'hotmail', 'yahoo', 'outlook'])]
                        business.email = business_emails[0] if business_emails else emails[0]
                        break

            # Enhanced phone extraction (Swedish focus)
            if not business.phone:
                phone_patterns = [
                    r'\b\+46[-.\s]?\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b',
                    r'\b0\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b',
                    r'\b07\d[-.\s]?\d{3}[-.\s]?\d{3}\b'
                ]

                for pattern in phone_patterns:
                    phones = re.findall(pattern, profile_text)
                    if phones:
                        business.phone = phones[0]
                        break

            # Look for actual website links (not Google Maps)
            if not business.website or 'google.com/maps' in business.website:
                website_buttons = main_content.find_elements(By.CSS_SELECTOR, 'a[href^="http"]:not([href*="google.com"]):not([href*="maps"])')
                for button in website_buttons:
                    href = button.get_attribute('href')
                    if href and not any(domain in href for domain in ['google.com', 'maps', 'facebook.com/tr', 'doubleclick']):
                        business.website = href
                        self.logger.debug(f"🔗 Found business website: {href}")
                        break

            return business

        except Exception as e:
            self.logger.debug(f"❌ Profile panel extraction failed: {e}")
            return business

    def _layer3_follow_website(self, business: BusinessContact) -> BusinessContact:
        """LAYER 3: Follow business website for contact information"""
        if not business.website or 'google.com/maps' in business.website:
            self.logger.debug("⏭️ Layer 3 skipped: No business website available")
            return business

        try:
            self.logger.debug(f"🔍 Layer 3: Following website {business.website}")

            # Open website in new tab
            self.browser.execute_script(f"window.open('{business.website}', '_blank');")
            self.browser.switch_to.window(self.browser.window_handles[-1])

            # Wait for page to load
            time.sleep(random.uniform(2, 4))

            # Quick extraction from homepage
            try:
                page_text = self.browser.find_element(By.TAG_NAME, 'body').text

                # Extract email if not found
                if not business.email:
                    emails = re.findall(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', page_text, re.IGNORECASE)
                    if emails:
                        # Prefer business emails
                        business_emails = [e for e in emails if not any(domain in e.lower() for domain in ['gmail', 'hotmail', 'yahoo', 'outlook'])]
                        business.email = business_emails[0] if business_emails else emails[0]
                        self.logger.debug(f"📧 Found email on website: {business.email}")

                # Extract phone if not found
                if not business.phone:
                    phones = re.findall(r'\b\+?46[-.\s]?\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b', page_text)
                    if phones:
                        business.phone = phones[0]
                        self.logger.debug(f"📞 Found phone on website: {business.phone}")

            except Exception as e:
                self.logger.debug(f"❌ Website content extraction failed: {e}")

            # Close website tab
            self.browser.close()
            self.browser.switch_to.window(self.browser.window_handles[0])

            self.logger.debug(f"✅ Layer 3 completed: Email: {'✓' if business.email else '✗'}, Phone: {'✓' if business.phone else '✗'}")
            return business

        except Exception as e:
            self.logger.debug(f"❌ Layer 3 failed: {e}")
            # Ensure we're back to original window
            try:
                if len(self.browser.window_handles) > 1:
                    self.browser.close()
                self.browser.switch_to.window(self.browser.window_handles[0])
            except:
                pass
            return business

    def _layer4_discover_contact_pages(self, business: BusinessContact) -> BusinessContact:
        """LAYER 4: Discover and crawl contact pages"""
        if not business.website or 'google.com/maps' in business.website:
            self.logger.debug("⏭️ Layer 4 skipped: No business website")
            return business

        try:
            self.logger.debug(f"🔍 Layer 4: Discovering contact pages")

            # Open website in new tab
            self.browser.execute_script(f"window.open('{business.website}', '_blank');")
            self.browser.switch_to.window(self.browser.window_handles[-1])

            # Discover contact page URLs
            contact_urls = self._discover_contact_page_urls(business.website)

            # Try each contact page
            for contact_url in contact_urls[:3]:  # Limit to 3 contact pages
                try:
                    self.logger.debug(f"🔍 Checking contact page: {contact_url}")
                    self.browser.get(contact_url)
                    time.sleep(random.uniform(1, 2))

                    page_text = self.browser.find_element(By.TAG_NAME, 'body').text

                    # Extract contact info
                    if not business.email:
                        emails = re.findall(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', page_text, re.IGNORECASE)
                        if emails:
                            business_emails = [e for e in emails if not any(domain in e.lower() for domain in ['gmail', 'hotmail', 'yahoo'])]
                            business.email = business_emails[0] if business_emails else emails[0]
                            self.logger.debug(f"📧 Found email on contact page: {business.email}")

                    if not business.phone:
                        phones = re.findall(r'\b\+?46[-.\s]?\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b', page_text)
                        if phones:
                            business.phone = phones[0]
                            self.logger.debug(f"📞 Found phone on contact page: {business.phone}")

                    # If we have sufficient data, stop
                    if self._has_sufficient_contact_data(business):
                        break

                except Exception as e:
                    self.logger.debug(f"❌ Contact page {contact_url} failed: {e}")
                    continue

            # Close website tab
            self.browser.close()
            self.browser.switch_to.window(self.browser.window_handles[0])

            self.logger.debug(f"✅ Layer 4 completed: Email: {'✓' if business.email else '✗'}, Phone: {'✓' if business.phone else '✗'}")
            return business

        except Exception as e:
            self.logger.debug(f"❌ Layer 4 failed: {e}")
            # Ensure cleanup
            try:
                if len(self.browser.window_handles) > 1:
                    self.browser.close()
                self.browser.switch_to.window(self.browser.window_handles[0])
            except:
                pass
            return business

    def _discover_contact_page_urls(self, base_website: str) -> List[str]:
        """Discover potential contact page URLs"""
        from urllib.parse import urljoin

        contact_urls = []

        # Common contact page patterns
        contact_patterns = [
            '/contact', '/kontakt', '/contact-us', '/kontakta-oss',
            '/about', '/om-oss', '/about-us', '/om',
            '/team', '/personal', '/staff',
            '/info', '/information', '/reach-us'
        ]

        # Add common contact page URLs
        for pattern in contact_patterns:
            contact_urls.append(urljoin(base_website, pattern))

        # Also look for contact links on current page
        try:
            links = self.browser.find_elements(By.TAG_NAME, 'a')
            for link in links[:20]:  # Limit to first 20 links
                try:
                    href = link.get_attribute('href')
                    text = link.text.lower()

                    if href and any(word in text for word in ['contact', 'kontakt', 'about', 'om oss', 'team', 'personal']):
                        if href not in contact_urls and base_website in href:
                            contact_urls.append(href)
                except:
                    continue
        except:
            pass

        return contact_urls

    def _layer5_deep_contact_extraction(self, business: BusinessContact) -> BusinessContact:
        """LAYER 5: Deep contact extraction with advanced patterns"""
        self.logger.debug(f"🔍 Layer 5: Deep contact extraction (final layer)")

        # If we still don't have sufficient data, try social media and alternative sources
        if not business.website or 'google.com/maps' in business.website:
            return business

        try:
            # Open website for final deep extraction
            self.browser.execute_script(f"window.open('{business.website}', '_blank');")
            self.browser.switch_to.window(self.browser.window_handles[-1])

            # Advanced extraction techniques
            page_source = self.browser.page_source

            # Extract from metadata, scripts, and hidden elements
            if not business.email:
                # Look in page source for obfuscated emails
                hidden_emails = re.findall(r'mailto:([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})', page_source, re.IGNORECASE)
                if hidden_emails:
                    business.email = hidden_emails[0]
                    self.logger.debug(f"📧 Found hidden email: {business.email}")

            # Look for social media contact info
            social_patterns = [
                r'facebook\.com/([^/\s"\']+)',
                r'instagram\.com/([^/\s"\']+)',
                r'linkedin\.com/company/([^/\s"\']+)'
            ]

            for pattern in social_patterns:
                matches = re.findall(pattern, page_source, re.IGNORECASE)
                if matches:
                    # Could enhance business with social media info
                    pass

            # Close tab
            self.browser.close()
            self.browser.switch_to.window(self.browser.window_handles[0])

            self.logger.debug(f"✅ Layer 5 completed: Final Email: {'✓' if business.email else '✗'}, Phone: {'✓' if business.phone else '✗'}")
            return business

        except Exception as e:
            self.logger.debug(f"❌ Layer 5 failed: {e}")
            try:
                if len(self.browser.window_handles) > 1:
                    self.browser.close()
                self.browser.switch_to.window(self.browser.window_handles[0])
            except:
                pass
            return business