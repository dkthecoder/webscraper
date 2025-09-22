import requests
import time
import random
from typing import List, Dict, Any, Optional
from urllib.parse import quote, urlparse, urljoin
import logging
from bs4 import BeautifulSoup
import re

from .base_scraper import BaseScraper
from models.business import BusinessContact

class SocialMediaScraper(BaseScraper):
    """
    Social Media Business Discovery Scraper - Contact Info Goldmine!

    Finds businesses through social media platforms:
    1. Facebook Business Pages - Often have phone/email/website
    2. LinkedIn Company Pages - Professional contact information
    3. Instagram Business Profiles - Contact buttons and bio links
    4. Twitter/X Business Accounts - Bio links to websites

    Social media is often MORE up-to-date than directories!
    Many businesses update social media but forget their website.
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger = None):
        super().__init__(config, logger)
        self.session = requests.Session()
        self.setup_session()

        # Social media platforms configuration
        self.platforms = [
            {
                'name': 'Facebook',
                'enabled': True,
                'search_url': 'https://www.facebook.com/search/pages',
                'search_params': {'q': '{query}'},
                'page_selector': 'a[href*="/pages/"]',
                'delay': 3.0
            },
            {
                'name': 'LinkedIn',
                'enabled': True,
                'search_url': 'https://www.linkedin.com/search/results/companies',
                'search_params': {'keywords': '{query}'},
                'page_selector': 'a[href*="/company/"]',
                'delay': 4.0
            },
            {
                'name': 'Instagram',
                'enabled': False,  # More complex, implement later
                'search_url': 'https://www.instagram.com/explore/tags/{hashtag}',
                'delay': 2.0
            }
        ]

    def setup_session(self):
        """Configure session for social media scraping"""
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
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none'
        }
        self.session.headers.update(headers)

    def get_source_name(self) -> str:
        return "social_media"

    def search_businesses(self, search_params: Dict[str, Any]) -> List[BusinessContact]:
        """
        Search social media platforms for business profiles

        Args:
            search_params: Dict with city, keywords, category, etc.

        Returns:
            List of BusinessContact objects from social media
        """
        businesses = []
        city = search_params.get('city', '')
        country = search_params.get('country', '')
        keywords = search_params.get('keywords', [])
        exclude_terms = search_params.get('exclude', [])
        max_results = self.config.get('global_settings', {}).get('max_results_per_search', 50)

        self.logger.info(f"Starting social media business discovery for {city}, {country}")

        try:
            for keyword in keywords:
                if len(businesses) >= max_results:
                    break

                self.logger.info(f"Searching social media for '{keyword}' businesses in {city}")

                # Search all enabled platforms
                platform_businesses = self._search_all_platforms_for_businesses(keyword, city, country)

                for business in platform_businesses:
                    if len(businesses) >= max_results:
                        break

                    # Check exclusions
                    if business and business.business_name:
                        if not self.filter_excluded_terms(business.business_name, exclude_terms):
                            if not self.check_chain_exclusion(business):
                                business = self.enrich_business_data(business, search_params)
                                businesses.append(business)
                                self.success_count += 1

                                self.logger.debug(f"Added social media business: {business.business_name}")

            self.logger.info(f"Social media discovery completed: {len(businesses)} businesses found")
            return businesses

        except Exception as e:
            if self.handle_error(e, "Social media discovery"):
                return self.search_businesses(search_params)
            return businesses

    def _search_all_platforms_for_businesses(self, keyword: str, city: str, country: str) -> List[BusinessContact]:
        """
        Search all enabled social media platforms

        Args:
            keyword: Business type keyword
            city: City name
            country: Country name

        Returns:
            List of BusinessContact objects from all platforms
        """
        all_businesses = []

        for platform in self.platforms:
            if not platform.get('enabled', True):
                continue

            try:
                self.logger.debug(f"Searching {platform['name']} for {keyword} in {city}")

                if platform['name'] == 'Facebook':
                    businesses = self._search_facebook_business_pages(keyword, city, country)
                elif platform['name'] == 'LinkedIn':
                    businesses = self._search_linkedin_companies(keyword, city, country)
                elif platform['name'] == 'Instagram':
                    businesses = self._search_instagram_business_profiles(keyword, city, country)
                else:
                    businesses = []

                all_businesses.extend(businesses)
                self.logger.debug(f"Found {len(businesses)} businesses from {platform['name']}")

                # Rate limiting between platforms
                time.sleep(platform.get('delay', 3.0))

            except Exception as e:
                self.logger.debug(f"Error searching {platform['name']}: {e}")
                continue

        return all_businesses

    def _search_facebook_business_pages(self, keyword: str, city: str, country: str) -> List[BusinessContact]:
        """
        Search Facebook for business pages

        Facebook business pages often have:
        - Phone numbers
        - Email addresses (in About section)
        - Website links
        - Physical addresses
        """
        businesses = []

        try:
            # Build Facebook search queries
            search_queries = [
                f"{keyword} {city}",
                f"{keyword} {city} business",
                f"{city} {keyword} restaurant" if keyword == "restaurant" else f"{city} {keyword}"
            ]

            for query in search_queries[:2]:  # Limit queries
                # Search Facebook pages (Note: This is simplified - real implementation would need to handle Facebook's complex search)
                page_urls = self._search_facebook_pages(query)

                for page_url in page_urls[:10]:  # Limit pages per query
                    try:
                        business = self._extract_business_from_facebook_page(page_url)
                        if business:
                            businesses.append(business)

                        time.sleep(2)  # Rate limiting

                    except Exception as e:
                        self.logger.debug(f"Error processing Facebook page {page_url}: {e}")
                        continue

                time.sleep(3)  # Rate limiting between queries

        except Exception as e:
            self.logger.debug(f"Error searching Facebook: {e}")

        return businesses

    def _search_facebook_pages(self, query: str) -> List[str]:
        """
        Search Facebook for business page URLs

        Note: This is a simplified implementation.
        In practice, Facebook has complex anti-bot measures.
        """
        page_urls = []

        try:
            # Use Google to find Facebook business pages (often more effective)
            google_query = f'site:facebook.com/pages "{query}" OR site:facebook.com "{query}" business'

            search_url = "https://www.google.com/search"
            params = {'q': google_query, 'num': 20}

            response = self.session.get(search_url, params=params, timeout=15)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'html.parser')

            # Extract Facebook page URLs from Google results
            for link in soup.find_all('a', href=True):
                href = link['href']
                if 'facebook.com' in href and ('pages' in href or '/pg/' in href):
                    # Clean up Google result URL
                    if href.startswith('/url?q='):
                        import urllib.parse
                        parsed = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                        if 'q' in parsed:
                            clean_url = parsed['q'][0]
                            if clean_url.startswith('https://www.facebook.com'):
                                page_urls.append(clean_url)

        except Exception as e:
            self.logger.debug(f"Error searching Facebook pages: {e}")

        return list(set(page_urls))  # Remove duplicates

    def _extract_business_from_facebook_page(self, page_url: str) -> Optional[BusinessContact]:
        """
        Extract business information from Facebook business page

        Args:
            page_url: Facebook page URL

        Returns:
            BusinessContact object or None
        """
        try:
            response = self.session.get(page_url, timeout=15)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'html.parser')

            # Extract business name (from page title or heading)
            business_name = self._extract_facebook_business_name(soup)

            if not business_name:
                return None

            # Create business object
            business = BusinessContact(
                business_name=business_name,
                website=page_url,  # Use Facebook page as initial website
                source='facebook'
            )

            # Extract contact information
            business.phone = self._extract_facebook_phone(soup)
            business.email = self._extract_facebook_email(soup)
            business.address = self._extract_facebook_address(soup)

            # Try to find actual business website
            actual_website = self._extract_facebook_website_link(soup)
            if actual_website and actual_website != page_url:
                business.website = actual_website

            return business

        except Exception as e:
            self.logger.debug(f"Error extracting from Facebook page {page_url}: {e}")
            return None

    def _extract_facebook_business_name(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract business name from Facebook page"""
        try:
            # Try different selectors for business name
            selectors = [
                'title',
                'h1',
                '[data-testid="page_title"]',
                '.profileName'
            ]

            for selector in selectors:
                element = soup.select_one(selector)
                if element:
                    name = element.get_text(strip=True)
                    if name and len(name) > 2 and len(name) < 100:
                        # Clean up Facebook-specific text
                        name = re.sub(r'\s*-\s*Facebook\s*$', '', name, flags=re.IGNORECASE)
                        return name.strip()

        except Exception:
            pass
        return None

    def _extract_facebook_phone(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract phone number from Facebook page"""
        try:
            text_content = soup.get_text()
            phone_patterns = [
                r'\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b',
                r'\(\d{3}\)\s?\d{3}[-.\s]?\d{4}',
                r'\+\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3}[-.\s]?\d{4}'
            ]

            for pattern in phone_patterns:
                matches = re.findall(pattern, text_content)
                if matches:
                    return matches[0].strip()

        except Exception:
            pass
        return None

    def _extract_facebook_email(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract email from Facebook page"""
        try:
            # Check for email in page text
            text_content = soup.get_text()
            email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
            email_matches = re.findall(email_pattern, text_content)

            for email in email_matches:
                email = email.lower()
                if not any(excluded in email for excluded in ['facebook.com', 'example.com']):
                    return email

        except Exception:
            pass
        return None

    def _extract_facebook_address(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract address from Facebook page"""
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

    def _extract_facebook_website_link(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract actual business website link from Facebook page"""
        try:
            # Look for external website links
            for link in soup.find_all('a', href=True):
                href = link['href']

                # Skip Facebook internal links
                if 'facebook.com' in href or 'fb.com' in href:
                    continue

                # Look for business website patterns
                if any(domain in href for domain in ['.com', '.net', '.org', '.biz']):
                    return href

        except Exception:
            pass
        return None

    def _search_linkedin_companies(self, keyword: str, city: str, country: str) -> List[BusinessContact]:
        """
        Search LinkedIn for company pages

        LinkedIn company pages often have:
        - Professional contact information
        - Industry details
        - Employee information
        - Website links
        """
        businesses = []

        try:
            # Use Google to find LinkedIn company pages (more effective than LinkedIn search)
            google_query = f'site:linkedin.com/company "{keyword}" "{city}"'

            search_url = "https://www.google.com/search"
            params = {'q': google_query, 'num': 20}

            response = self.session.get(search_url, params=params, timeout=15)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'html.parser')

            company_urls = []

            # Extract LinkedIn company URLs from Google results
            for link in soup.find_all('a', href=True):
                href = link['href']
                if 'linkedin.com/company' in href:
                    # Clean up Google result URL
                    if href.startswith('/url?q='):
                        import urllib.parse
                        parsed = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                        if 'q' in parsed:
                            clean_url = parsed['q'][0]
                            if clean_url.startswith('https://www.linkedin.com/company'):
                                company_urls.append(clean_url)

            # Process LinkedIn company pages
            for company_url in list(set(company_urls))[:10]:  # Limit and remove duplicates
                try:
                    business = self._extract_business_from_linkedin_company(company_url)
                    if business:
                        businesses.append(business)

                    time.sleep(3)  # Rate limiting

                except Exception as e:
                    self.logger.debug(f"Error processing LinkedIn company {company_url}: {e}")
                    continue

        except Exception as e:
            self.logger.debug(f"Error searching LinkedIn: {e}")

        return businesses

    def _extract_business_from_linkedin_company(self, company_url: str) -> Optional[BusinessContact]:
        """
        Extract business information from LinkedIn company page

        Args:
            company_url: LinkedIn company page URL

        Returns:
            BusinessContact object or None
        """
        try:
            response = self.session.get(company_url, timeout=15)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'html.parser')

            # Extract company name
            business_name = self._extract_linkedin_company_name(soup)

            if not business_name:
                return None

            # Create business object
            business = BusinessContact(
                business_name=business_name,
                website=company_url,  # Use LinkedIn page as initial website
                source='linkedin'
            )

            # Extract website link
            actual_website = self._extract_linkedin_website_link(soup)
            if actual_website and actual_website != company_url:
                business.website = actual_website

            # LinkedIn doesn't usually show direct contact info, but we can try
            business.address = self._extract_linkedin_address(soup)

            return business

        except Exception as e:
            self.logger.debug(f"Error extracting from LinkedIn company {company_url}: {e}")
            return None

    def _extract_linkedin_company_name(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract company name from LinkedIn page"""
        try:
            # Try different selectors for company name
            selectors = [
                'title',
                'h1',
                '.org-top-card-summary__title',
                '.top-card-layout__title'
            ]

            for selector in selectors:
                element = soup.select_one(selector)
                if element:
                    name = element.get_text(strip=True)
                    if name and len(name) > 2 and len(name) < 100:
                        # Clean up LinkedIn-specific text
                        name = re.sub(r'\s*\|\s*LinkedIn\s*$', '', name, flags=re.IGNORECASE)
                        return name.strip()

        except Exception:
            pass
        return None

    def _extract_linkedin_website_link(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract company website from LinkedIn page"""
        try:
            # Look for website links
            for link in soup.find_all('a', href=True):
                href = link['href']

                # Skip LinkedIn internal links
                if 'linkedin.com' in href:
                    continue

                # Look for business website patterns
                if any(domain in href for domain in ['.com', '.net', '.org', '.biz']):
                    return href

        except Exception:
            pass
        return None

    def _extract_linkedin_address(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract address from LinkedIn company page"""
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

    def _search_instagram_business_profiles(self, keyword: str, city: str, country: str) -> List[BusinessContact]:
        """
        Search Instagram for business profiles

        Note: Instagram is more complex and requires careful implementation.
        This is a placeholder for future development.
        """
        self.logger.debug("Instagram business discovery - Coming soon!")
        return []

    def get_business_details(self, business_identifier: str) -> Optional[BusinessContact]:
        """Get detailed information for a specific social media profile"""
        if 'facebook.com' in business_identifier:
            return self._extract_business_from_facebook_page(business_identifier)
        elif 'linkedin.com' in business_identifier:
            return self._extract_business_from_linkedin_company(business_identifier)
        else:
            return None