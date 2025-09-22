import requests
import time
import re
from typing import List, Dict, Any, Optional
from urllib.parse import urljoin, quote, urlparse
import logging
from bs4 import BeautifulSoup
import random

from .base_scraper import BaseScraper
from models.business import BusinessContact

class DirectoryScraper(BaseScraper):
    """
    Business directory scraper - Search Results → Website Crawling approach

    This scraper:
    1. Searches business directories for links to business websites
    2. Visits each website to extract full business information
    3. Uses your email discovery system to find contact details

    Completely FREE and legal - these directories want to be crawled
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger = None):
        super().__init__(config, logger)
        self.session = requests.Session()
        self.setup_session()

        # Business directories that are good for scraping
        self.directories = [
            # 🇺🇸 US DIRECTORIES
            {
                'name': 'Manta',
                'search_url': 'https://www.manta.com/search',
                'search_params': {'search': '{keyword} {city}', 'pg': 1},
                'result_selector': 'a[href*="/company/"]',
                'enabled': True,
                'countries': ['United States', 'US', 'USA']
            },
            {
                'name': 'Chamber of Commerce',
                'search_url': 'https://www.chamberofcommerce.com/search',
                'search_params': {'q': '{keyword} {city}'},
                'result_selector': 'a[href*="/business/"]',
                'enabled': True,
                'countries': ['United States', 'US', 'USA']
            },
            {
                'name': 'Yellow Pages',
                'search_url': 'https://www.yellowpages.com/search',
                'search_params': {'search_terms': '{keyword}', 'geo_location_terms': '{city}'},
                'result_selector': '.info a[href*="http"]',
                'enabled': True,
                'countries': ['United States', 'US', 'USA']
            },
            # 🇸🇪 SWEDISH DIRECTORIES
            {
                'name': 'Eniro Sverige',
                'search_url': 'https://www.eniro.se/s/{keyword}+{city}',
                'search_params': {},
                'result_selector': 'a[href*="http"]:not([href*="eniro.se"])',
                'enabled': True,
                'countries': ['Sweden', 'Sverige']
            },
            {
                'name': 'Hitta.se',
                'search_url': 'https://www.hitta.se/sök',
                'search_params': {'vad': '{keyword}', 'var': '{city}'},
                'result_selector': 'a[href*="http"]:not([href*="hitta.se"])',
                'enabled': True,
                'countries': ['Sweden', 'Sverige']
            },
            {
                'name': 'Allabolag.se',
                'search_url': 'https://www.allabolag.se/sök',
                'search_params': {'q': '{keyword} {city}'},
                'result_selector': 'a[href*="http"]:not([href*="allabolag.se"])',
                'enabled': True,
                'countries': ['Sweden', 'Sverige']
            },
            {
                'name': 'Gulasidorna.se',
                'search_url': 'https://www.gulasidorna.se/s/{keyword}+{city}',
                'search_params': {},
                'result_selector': 'a[href*="http"]:not([href*="gulasidorna.se"])',
                'enabled': True,
                'countries': ['Sweden', 'Sverige']
            },
            {
                'name': 'Merinfo.se',
                'search_url': 'https://www.merinfo.se/sök',
                'search_params': {'q': '{keyword}', 'ort': '{city}'},
                'result_selector': 'a[href*="http"]:not([href*="merinfo.se"])',
                'enabled': True,
                'countries': ['Sweden', 'Sverige']
            }
        ]

    def setup_session(self):
        """Configure the requests session with rotating user agents"""
        user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0'
        ]

        headers = {
            'User-Agent': random.choice(user_agents),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }
        self.session.headers.update(headers)

    def get_source_name(self) -> str:
        return "directory_search"

    def search_businesses(self, search_params: Dict[str, Any]) -> List[BusinessContact]:
        """
        Search business directories for website URLs, then crawl websites

        Args:
            search_params: Dict with city, keywords, category, etc.

        Returns:
            List of BusinessContact objects
        """
        businesses = []
        city = search_params.get('city', '')
        country = search_params.get('country', '')
        keywords = search_params.get('keywords', [])
        exclude_terms = search_params.get('exclude', [])
        max_results = self.config.get('global_settings', {}).get('max_results_per_search', 100)

        self.logger.info(f"Starting directory search for {city}, {country}")

        try:
            for keyword in keywords:
                if len(businesses) >= max_results:
                    break

                self.logger.info(f"Searching directories for '{keyword}' businesses in {city}")

                # Get website URLs from business directories
                website_urls = self._search_directories_for_websites(keyword, city, country)

                self.logger.info(f"Found {len(website_urls)} business websites for '{keyword}'")

                # Visit each website to extract business details
                for url in website_urls[:30]:  # Limit to prevent too many requests
                    if len(businesses) >= max_results:
                        break

                    try:
                        business = self._extract_business_from_website(url, keyword)

                        if business and business.business_name:
                            # Check exclusions
                            if not self.filter_excluded_terms(business.business_name, exclude_terms):
                                if not self.check_chain_exclusion(business):
                                    business = self.enrich_business_data(business, search_params)
                                    businesses.append(business)
                                    self.success_count += 1

                                    self.logger.debug(f"Added business: {business.business_name}")

                                    # 🚀 REAL-TIME CSV EXPORT - Export immediately as we find each business
                                    self._export_business_immediately(business, search_params)

                    except Exception as e:
                        self.logger.debug(f"Error processing website {url}: {e}")
                        continue

                    # Rate limiting between websites
                    self.wait_with_rate_limit('website_crawl')

            self.logger.info(f"Directory search completed: {len(businesses)} businesses found")
            return businesses

        except Exception as e:
            if self.handle_error(e, "Directory search"):
                return self.search_businesses(search_params)
            return businesses

    def _search_directories_for_websites(self, keyword: str, city: str, country: str) -> List[str]:
        """
        Search business directories for business website URLs

        Args:
            keyword: Business type keyword
            city: City name
            country: Country name

        Returns:
            List of business website URLs
        """
        all_websites = []

        for directory in self.directories:
            if not directory.get('enabled', True):
                continue

            # Filter directories by country
            if 'countries' in directory:
                if country not in directory['countries']:
                    self.logger.debug(f"Skipping {directory['name']} - not available for {country}")
                    continue

            try:
                self.logger.debug(f"Searching {directory['name']} for {keyword} in {city}")

                # Build search URL
                search_url = directory['search_url'].format(keyword=quote(keyword), city=quote(city))
                search_params = {}

                for param, template in directory['search_params'].items():
                    search_params[param] = template.format(keyword=keyword, city=city)

                # Make search request
                response = self.session.get(search_url, params=search_params, timeout=15)
                response.raise_for_status()

                # Parse results for business links
                websites = self._extract_business_websites_from_directory(
                    response.text,
                    directory['result_selector'],
                    directory['name']
                )

                all_websites.extend(websites)
                self.logger.debug(f"Found {len(websites)} websites from {directory['name']}")

                # Rate limiting between directories
                time.sleep(random.uniform(2, 4))

            except Exception as e:
                self.logger.debug(f"Error searching {directory['name']}: {e}")
                continue

        # Remove duplicates and filter
        unique_websites = list(set(all_websites))
        filtered_websites = self._filter_business_websites(unique_websites)

        self.logger.info(f"Total unique business websites found: {len(filtered_websites)}")
        return filtered_websites

    def _extract_business_websites_from_directory(self, html_content: str, selector: str, directory_name: str) -> List[str]:
        """
        Extract business website URLs from directory search results

        Args:
            html_content: HTML content from directory search
            selector: CSS selector for business links
            directory_name: Name of the directory for logging

        Returns:
            List of business website URLs
        """
        websites = []

        try:
            soup = BeautifulSoup(html_content, 'html.parser')

            # Find business listing links
            business_links = soup.select(selector)

            for link in business_links:
                href = link.get('href', '')

                if href:
                    # Handle relative URLs
                    if href.startswith('/'):
                        href = urljoin(f"https://{directory_name.lower().replace(' ', '')}.com", href)

                    # Visit directory listing page to get actual business website
                    business_website = self._get_business_website_from_listing(href)

                    if business_website and self._is_business_website(business_website):
                        websites.append(business_website)

        except Exception as e:
            self.logger.debug(f"Error extracting websites from {directory_name}: {e}")

        return websites

    def _get_business_website_from_listing(self, listing_url: str) -> Optional[str]:
        """
        Visit a directory business listing page to extract the actual business website

        Args:
            listing_url: URL of the business listing on the directory

        Returns:
            Business website URL or None
        """
        try:
            response = self.session.get(listing_url, timeout=10)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'html.parser')

            # Look for website links in common patterns
            website_selectors = [
                'a[href*="http"]:contains("Website")',
                'a[href*="http"]:contains("Visit")',
                'a[href*="http"]:contains("www")',
                '.website a[href*="http"]',
                '.url a[href*="http"]',
                '.link a[href*="http"]'
            ]

            for selector in website_selectors:
                links = soup.select(selector)
                for link in links:
                    href = link.get('href', '')
                    if self._is_business_website(href):
                        return href

            # Fallback: look for any external links that look like business websites
            all_links = soup.find_all('a', href=True)
            for link in all_links:
                href = link.get('href', '')
                if (href.startswith('http') and
                    self._is_business_website(href) and
                    self._looks_like_business_domain(href)):
                    return href

        except Exception as e:
            self.logger.debug(f"Error getting website from listing {listing_url}: {e}")

        return None

    def _is_business_website(self, url: str) -> bool:
        """Check if URL is likely a business website"""
        if not url or not url.startswith('http'):
            return False

        # Exclude directory sites and common non-business domains
        excluded_domains = [
            'manta.com', 'chamberofcommerce.com', 'yellowpages.com',
            'yelp.com', 'google.com', 'facebook.com', 'linkedin.com',
            'twitter.com', 'instagram.com', 'youtube.com', 'wikipedia.org'
        ]

        parsed = urlparse(url)
        domain = parsed.netloc.lower()

        return not any(excluded in domain for excluded in excluded_domains)

    def _looks_like_business_domain(self, url: str) -> bool:
        """Check if domain looks like a legitimate business website"""
        try:
            parsed = urlparse(url)
            domain = parsed.netloc.lower()

            # Remove www prefix
            if domain.startswith('www.'):
                domain = domain[4:]

            # Good signs for business websites
            business_indicators = [
                '.com', '.net', '.org', '.biz', '.info',
                'restaurant', 'cafe', 'bistro', 'law', 'legal',
                'dental', 'medical', 'shop', 'store'
            ]

            return any(indicator in domain for indicator in business_indicators)

        except Exception:
            return False

    def _filter_business_websites(self, websites: List[str]) -> List[str]:
        """Filter and prioritize business website URLs"""
        filtered = []

        for url in websites:
            if url in filtered:
                continue

            # Basic validation
            if not self._is_business_website(url):
                continue

            # Prioritize business-looking domains
            if self._looks_like_business_domain(url):
                filtered.append(url)

        return filtered[:50]  # Limit to prevent too many requests

    def _extract_business_from_website(self, website_url: str, keyword: str) -> Optional[BusinessContact]:
        """
        Visit a business website and extract business information
        This is where your email discovery system shines!

        Args:
            website_url: URL of business website
            keyword: Search keyword used to find this business

        Returns:
            BusinessContact object or None
        """
        try:
            self.logger.debug(f"Extracting business info from: {website_url}")

            response = self.session.get(website_url, timeout=15)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'html.parser')

            # Extract business name
            business_name = self._extract_business_name(soup, website_url)

            if not business_name:
                return None

            # Create business object
            business = BusinessContact(
                business_name=business_name,
                website=website_url,
                source='directory_search'
            )

            # Extract contact information from main page
            business.phone = self._extract_phone(soup)
            business.email = self._extract_email(soup)
            business.address = self._extract_address(soup)

            # Try to get more info from contact page
            contact_info = self._get_contact_page_info(website_url)
            if contact_info:
                business.phone = business.phone or contact_info.get('phone')
                business.email = business.email or contact_info.get('email')
                business.address = business.address or contact_info.get('address')

            return business

        except Exception as e:
            self.logger.debug(f"Error extracting business from {website_url}: {e}")
            return None

    def _extract_business_name(self, soup: BeautifulSoup, website_url: str) -> Optional[str]:
        """Extract business name from website"""
        try:
            # 1. Page title (most common)
            title_tag = soup.find('title')
            if title_tag:
                title = title_tag.get_text(strip=True)
                # Clean up title
                name = re.sub(r'\s*[-|]\s*(Home|Welcome|Official Site).*$', '', title, flags=re.IGNORECASE)
                if len(name) > 3 and len(name) < 100:
                    return name.strip()

            # 2. H1 heading
            h1_tag = soup.find('h1')
            if h1_tag:
                h1_text = h1_tag.get_text(strip=True)
                if len(h1_text) > 3 and len(h1_text) < 80:
                    return h1_text

            # 3. Logo alt text
            logo_img = soup.find('img', alt=re.compile(r'logo|brand', re.IGNORECASE))
            if logo_img and logo_img.get('alt'):
                alt_text = logo_img['alt'].strip()
                if len(alt_text) > 3 and len(alt_text) < 50:
                    return alt_text

            # 4. Domain name as fallback
            domain = urlparse(website_url).netloc
            if domain.startswith('www.'):
                domain = domain[4:]
            return domain.replace('.com', '').replace('.', ' ').title()

        except Exception:
            return None

    def _extract_phone(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract phone number from website"""
        try:
            phone_patterns = [
                r'\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b',
                r'\(\d{3}\)\s?\d{3}[-.\s]?\d{4}',
                r'\+\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3}[-.\s]?\d{4}'
            ]

            text_content = soup.get_text()

            for pattern in phone_patterns:
                matches = re.findall(pattern, text_content)
                if matches:
                    return matches[0].strip()

        except Exception:
            pass
        return None

    def _extract_email(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract email address from website"""
        try:
            email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'

            # Check mailto links first
            mailto_links = soup.find_all('a', href=re.compile(r'^mailto:', re.IGNORECASE))
            for link in mailto_links:
                href = link.get('href', '')
                email_match = re.search(r'mailto:([^?&\s]+)', href, re.IGNORECASE)
                if email_match:
                    return email_match.group(1).lower()

            # Check page text
            text_content = soup.get_text()
            email_matches = re.findall(email_pattern, text_content)

            for email in email_matches:
                email = email.lower()
                # Filter out common false positives
                if not any(excluded in email for excluded in ['example.com', 'test.com', 'domain.com']):
                    return email

        except Exception:
            pass
        return None

    def _extract_address(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract business address from website"""
        try:
            text_content = soup.get_text()

            # Address patterns
            address_patterns = [
                r'\d+\s+[A-Za-z\s]+(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Boulevard|Blvd|Lane|Ln)\s*,?\s*[A-Za-z\s]+,?\s*[A-Z]{2}\s*\d{5}',
                r'\d+\s+[A-Za-z\s]+,\s*[A-Za-z\s]+,\s*[A-Z]{2}\s*\d{5}'
            ]

            for pattern in address_patterns:
                matches = re.findall(pattern, text_content)
                if matches:
                    return matches[0].strip()

        except Exception:
            pass
        return None

    def _get_contact_page_info(self, website_url: str) -> Dict[str, Optional[str]]:
        """Visit contact page to get more detailed information"""
        contact_info = {'phone': None, 'email': None, 'address': None}

        contact_paths = ['/contact', '/contact-us', '/contact_us', '/about', '/about-us']

        for path in contact_paths:
            try:
                contact_url = website_url.rstrip('/') + path
                response = self.session.get(contact_url, timeout=10)

                if response.status_code == 200:
                    soup = BeautifulSoup(response.text, 'html.parser')

                    if not contact_info['phone']:
                        contact_info['phone'] = self._extract_phone(soup)
                    if not contact_info['email']:
                        contact_info['email'] = self._extract_email(soup)
                    if not contact_info['address']:
                        contact_info['address'] = self._extract_address(soup)

                    # If we found everything, stop
                    if all(contact_info.values()):
                        break

                time.sleep(1)

            except Exception:
                continue

        return contact_info

    def _export_business_immediately(self, business: BusinessContact, search_params: Dict[str, Any]):
        """
        Export business to CSV immediately as it's found (REAL-TIME EXPORT)

        Args:
            business: BusinessContact to export immediately
            search_params: Search parameters for filename
        """
        try:
            # Import here to avoid circular imports
            from data_processing.csv_exporter import CSVExporter

            # Create CSV exporter with the same config
            csv_exporter = CSVExporter(self.config, self.logger)

            # Create search name for filename
            search_name = search_params.get('city', 'unknown')

            # Export single business with append mode (builds the file progressively)
            export_files = csv_exporter.export_businesses(
                [business],  # Single business
                f"{search_name}_realtime",
                append_mode=True
            )

            self.logger.info(f"📁 REALTIME: Added {business.business_name} to {export_files}")

        except Exception as e:
            self.logger.warning(f"Failed to export business immediately: {e}")

    def get_business_details(self, business_identifier: str) -> Optional[BusinessContact]:
        """Get detailed information for a specific business website"""
        return self._extract_business_from_website(business_identifier, "unknown")