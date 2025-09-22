#!/usr/bin/env python3
"""
Website Deep Crawl Worker
Specialized worker for deep crawling business websites for contact information
"""

import time
import random
import re
from typing import List, Dict, Any, Optional
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from urllib.parse import urljoin, urlparse

from workers.base_worker import BaseWorker
from models.business import BusinessContact

class WebsiteDeepCrawlWorker(BaseWorker):
    """
    Website Deep Crawl specialized worker

    Features:
    - Deep crawl of business websites
    - Contact page discovery and extraction
    - About page crawling
    - Team page crawling
    - Social media link discovery
    - Comprehensive email/phone extraction
    """

    def __init__(self, config: Dict[str, Any], logger, browser: webdriver.Firefox):
        super().__init__(config, logger, browser)

        # Deep crawl settings
        deep_crawl_config = config.get('deep_crawl', {})
        self.contact_page_patterns = deep_crawl_config.get('contact_page_patterns', [
            '/contact', '/about', '/team', '/contact-us', '/reach-us',
            '/kontakt', '/om-oss', '/hitta-hit'  # Swedish patterns
        ])
        self.max_crawl_depth = deep_crawl_config.get('max_crawl_depth', 3)
        self.timeout_per_page = deep_crawl_config.get('timeout_per_page', 30)

        self.logger.info("🕷️ WebsiteDeepCrawlWorker initialized")

    def search_keyword(self, keyword: str, city: str, country: str,
                      max_results: int = 10, max_pages: int = 1,
                      deep_crawl: bool = True) -> List[BusinessContact]:
        """
        This worker doesn't search - it enhances existing businesses
        For now, return empty list. In practice, this worker would be called
        by other workers to enhance their results.
        """
        self.logger.info("🕷️ WebsiteDeepCrawl worker called directly - no action taken")
        return []

    def deep_crawl_business(self, business: BusinessContact) -> BusinessContact:
        """
        Deep crawl a business website for comprehensive contact information

        Args:
            business: Business to enhance

        Returns:
            Enhanced business with additional contact information
        """

        if not business.website or 'google.com' in business.website:
            return business

        try:
            self.logger.info(f"🕷️ Deep crawling: {business.business_name} - {business.website}")

            # Navigate to website
            if not self.safe_navigate(business.website, self.timeout_per_page):
                return business

            # Extract from homepage
            business = self._extract_homepage_info(business)

            # Find and crawl contact pages
            business = self._crawl_contact_pages(business)

            # Find and crawl about pages
            business = self._crawl_about_pages(business)

            # Find social media links
            business = self._extract_social_media_links(business)

            self.logger.info(f"✅ Deep crawl completed for {business.business_name}")

        except Exception as e:
            self.logger.error(f"❌ Deep crawl failed for {business.business_name}: {e}")

        return business

    def parse_listing_element(self, element) -> Optional[BusinessContact]:
        """Not used by this worker"""
        return None

    def _extract_homepage_info(self, business: BusinessContact) -> BusinessContact:
        """Extract contact information from homepage"""

        try:
            page_text = self.browser.page_source
            page_visible_text = self.browser.find_element(By.TAG_NAME, 'body').text

            # Extract emails
            business = self._extract_emails_from_text(business, page_text)

            # Extract phone numbers
            business = self._extract_phones_from_text(business, page_text)

            # Extract addresses
            business = self._extract_addresses_from_text(business, page_visible_text)

            # Extract business description/industry
            business = self._extract_business_info(business, page_visible_text)

            self.logger.debug(f"🏠 Homepage extraction completed for {business.business_name}")

        except Exception as e:
            self.logger.debug(f"Homepage extraction failed: {e}")

        return business

    def _crawl_contact_pages(self, business: BusinessContact) -> BusinessContact:
        """Find and crawl contact pages"""

        try:
            contact_links = self._find_contact_links()

            for link_url in contact_links[:3]:  # Limit to 3 contact pages
                try:
                    if not self.safe_navigate(link_url, 10):
                        continue

                    # Extract contact info from this page
                    page_text = self.browser.page_source
                    page_visible_text = self.browser.find_element(By.TAG_NAME, 'body').text

                    business = self._extract_emails_from_text(business, page_text)
                    business = self._extract_phones_from_text(business, page_text)
                    business = self._extract_addresses_from_text(business, page_visible_text)

                    self.logger.debug(f"📞 Contact page crawled: {link_url}")

                    # If we have good contact info, we can stop
                    if business.email and business.phone:
                        break

                except Exception as e:
                    self.logger.debug(f"Contact page crawl failed for {link_url}: {e}")
                    continue

        except Exception as e:
            self.logger.debug(f"Contact pages crawl failed: {e}")

        return business

    def _crawl_about_pages(self, business: BusinessContact) -> BusinessContact:
        """Find and crawl about pages"""

        try:
            about_links = self._find_about_links()

            for link_url in about_links[:2]:  # Limit to 2 about pages
                try:
                    if not self.safe_navigate(link_url, 10):
                        continue

                    page_visible_text = self.browser.find_element(By.TAG_NAME, 'body').text

                    # Extract business description and industry info
                    business = self._extract_business_info(business, page_visible_text)

                    self.logger.debug(f"ℹ️ About page crawled: {link_url}")

                except Exception as e:
                    self.logger.debug(f"About page crawl failed for {link_url}: {e}")
                    continue

        except Exception as e:
            self.logger.debug(f"About pages crawl failed: {e}")

        return business

    def _find_contact_links(self) -> List[str]:
        """Find contact page links"""

        contact_links = []
        base_url = self.browser.current_url

        try:
            # Text-based contact link patterns
            contact_patterns = [
                'contact', 'kontakt', 'contact us', 'kontakta oss',
                'reach us', 'get in touch', 'hitta hit', 'find us'
            ]

            for pattern in contact_patterns:
                try:
                    links = self.browser.find_elements(By.PARTIAL_LINK_TEXT, pattern)
                    for link in links:
                        href = link.get_attribute('href')
                        if href and href != base_url:
                            full_url = urljoin(base_url, href)
                            if full_url not in contact_links:
                                contact_links.append(full_url)
                except:
                    continue

            # URL-based contact patterns
            url_patterns = self.contact_page_patterns

            for pattern in url_patterns:
                try:
                    links = self.browser.find_elements(By.CSS_SELECTOR, f'a[href*="{pattern}"]')
                    for link in links:
                        href = link.get_attribute('href')
                        if href:
                            full_url = urljoin(base_url, href)
                            if full_url not in contact_links:
                                contact_links.append(full_url)
                except:
                    continue

        except Exception as e:
            self.logger.debug(f"Contact link discovery failed: {e}")

        return contact_links[:5]  # Limit results

    def _find_about_links(self) -> List[str]:
        """Find about page links"""

        about_links = []
        base_url = self.browser.current_url

        try:
            about_patterns = [
                'about', 'om oss', 'about us', 'vårt företag',
                'our company', 'who we are', 'vem vi är'
            ]

            for pattern in about_patterns:
                try:
                    links = self.browser.find_elements(By.PARTIAL_LINK_TEXT, pattern)
                    for link in links:
                        href = link.get_attribute('href')
                        if href and href != base_url:
                            full_url = urljoin(base_url, href)
                            if full_url not in about_links:
                                about_links.append(full_url)
                except:
                    continue

        except Exception as e:
            self.logger.debug(f"About link discovery failed: {e}")

        return about_links[:3]  # Limit results

    def _extract_emails_from_text(self, business: BusinessContact, text: str) -> BusinessContact:
        """Extract emails from text with prioritization"""

        if business.email:
            return business  # Already have email

        try:
            # Multiple email patterns
            email_patterns = [
                r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
                r'\b[A-Za-z0-9._%+-]+\s*@\s*[A-Za-z0-9.-]+\s*\.\s*[A-Z|a-z]{2,}\b',
                r'\b[A-Za-z0-9._%+-]+\[at\][A-Za-z0-9.-]+\[dot\][A-Z|a-z]{2,}\b'
            ]

            all_emails = set()
            for pattern in email_patterns:
                emails = re.findall(pattern, text, re.IGNORECASE)
                all_emails.update([email.lower() for email in emails])

            if all_emails:
                # Prioritize business emails
                business_emails = []
                personal_emails = []

                for email in all_emails:
                    # Business email indicators
                    if any(prefix in email for prefix in ['info@', 'contact@', 'hello@', 'support@', 'sales@']):
                        business_emails.append(email)
                    elif any(domain in email for domain in ['gmail', 'hotmail', 'yahoo', 'outlook']):
                        personal_emails.append(email)
                    else:
                        business_emails.append(email)

                # Choose best email
                if business_emails:
                    business.email = business_emails[0]
                elif personal_emails:
                    business.email = personal_emails[0]

                # Store all emails found
                if hasattr(business, 'all_emails'):
                    business.all_emails.extend(list(all_emails))
                else:
                    business.all_emails = list(all_emails)

        except Exception as e:
            self.logger.debug(f"Email extraction failed: {e}")

        return business

    def _extract_phones_from_text(self, business: BusinessContact, text: str) -> BusinessContact:
        """Extract phone numbers from text"""

        if business.phone:
            return business  # Already have phone

        try:
            # Swedish + International phone patterns
            phone_patterns = [
                r'\b0\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b',        # Swedish landline
                r'\b\+46[-.\s]?\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b', # International Swedish
                r'\b07\d[-.\s]?\d{3}[-.\s]?\d{3}\b',               # Swedish mobile
                r'\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b',              # US format
                r'\(\d{3}\)\s?\d{3}[-.\s]?\d{4}'                   # US with parentheses
            ]

            for pattern in phone_patterns:
                phones = re.findall(pattern, text)
                if phones:
                    # Clean and format phone
                    phone = phones[0].strip()
                    business.phone = phone
                    break

        except Exception as e:
            self.logger.debug(f"Phone extraction failed: {e}")

        return business

    def _extract_addresses_from_text(self, business: BusinessContact, text: str) -> BusinessContact:
        """Extract addresses from text"""

        if business.address:
            return business  # Already have address

        try:
            # Swedish address patterns
            address_patterns = [
                r'\b\d+\s+[A-ZÅÄÖ][a-zåäöé]+gatan?\b[^.]*',
                r'\b\d+\s+[A-ZÅÄÖ][a-zåäöé]+vägen?\b[^.]*',
                r'\b\d{3}\s?\d{2}\s+[A-ZÅÄÖ][a-zåäöé]+\b'
            ]

            for pattern in address_patterns:
                addresses = re.findall(pattern, text)
                if addresses:
                    # Clean address
                    address = addresses[0].strip()
                    if len(address) > 10:  # Reasonable address length
                        business.address = address
                        break

        except Exception as e:
            self.logger.debug(f"Address extraction failed: {e}")

        return business

    def _extract_business_info(self, business: BusinessContact, text: str) -> BusinessContact:
        """Extract business category/industry information"""

        if business.industry:
            return business  # Already have industry

        try:
            # Swedish business categories
            business_categories = {
                'restaurang': 'Restaurang',
                'café': 'Café',
                'frisör': 'Frisör',
                'butik': 'Butik',
                'konsult': 'Konsult',
                'advokat': 'Advokat',
                'läkare': 'Läkare',
                'tandläkare': 'Tandläkare',
                'massage': 'Massage',
                'skönhet': 'Skönhet',
                'bygg': 'Bygg',
                'elektriker': 'Elektriker',
                'rörmokare': 'Rörmokare'
            }

            text_lower = text.lower()
            for keyword, category in business_categories.items():
                if keyword in text_lower:
                    business.industry = category
                    break

        except Exception as e:
            self.logger.debug(f"Business info extraction failed: {e}")

        return business

    def _extract_social_media_links(self, business: BusinessContact) -> BusinessContact:
        """Extract social media links"""

        try:
            social_media_domains = ['facebook.com', 'instagram.com', 'linkedin.com', 'twitter.com']
            social_links = []

            for domain in social_media_domains:
                try:
                    links = self.browser.find_elements(By.CSS_SELECTOR, f'a[href*="{domain}"]')
                    for link in links:
                        href = link.get_attribute('href')
                        if href and href not in social_links:
                            social_links.append(href)
                except:
                    continue

            if social_links:
                business.social_media_links = social_links

        except Exception as e:
            self.logger.debug(f"Social media extraction failed: {e}")

        return business