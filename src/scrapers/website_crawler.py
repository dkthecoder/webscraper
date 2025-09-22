import requests
import re
from typing import List, Dict, Any, Optional, Set
from urllib.parse import urljoin, urlparse, urlencode
import logging
from bs4 import BeautifulSoup
import time
from collections import deque

from .base_scraper import BaseScraper
from models.business import BusinessContact

class WebsiteCrawler(BaseScraper):
    """
    Website crawler for discovering contact information and emails
    Crawls business websites to find email addresses and contact details
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger = None):
        super().__init__(config, logger)
        self.session = requests.Session()
        self.setup_session()
        self.visited_urls = set()
        self.email_patterns = self._compile_email_patterns()

    def setup_session(self):
        """Configure the requests session with headers and settings"""
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }
        self.session.headers.update(headers)

    def _compile_email_patterns(self) -> List[re.Pattern]:
        """Compile regex patterns for email extraction"""
        email_config = self.config.get('email_patterns', {})
        extraction_rules = email_config.get('extraction_rules', {})
        patterns = extraction_rules.get('patterns', [
            r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        ])

        compiled_patterns = []
        for pattern in patterns:
            try:
                compiled_patterns.append(re.compile(pattern, re.IGNORECASE))
            except re.error as e:
                self.logger.warning(f"Invalid email regex pattern '{pattern}': {e}")

        return compiled_patterns

    def get_source_name(self) -> str:
        return "website_crawl"

    def search_businesses(self, search_params: Dict[str, Any]) -> List[BusinessContact]:
        """
        This method is not used for website crawler as it enhances existing business data
        """
        raise NotImplementedError("WebsiteCrawler enhances existing business data, use crawl_business_website instead")

    def crawl_business_website(self, business: BusinessContact, max_pages: int = 5) -> BusinessContact:
        """
        Crawl a business website to find email addresses and contact information

        Args:
            business: BusinessContact object with website URL
            max_pages: Maximum number of pages to crawl

        Returns:
            Enhanced BusinessContact object with discovered emails
        """
        if not business.website:
            self.logger.debug(f"No website provided for {business.business_name}")
            return business

        self.logger.info(f"Crawling website for {business.business_name}: {business.website}")

        try:
            # Reset visited URLs for each business
            self.visited_urls.clear()

            # Find contact pages and extract emails
            emails_found = self._crawl_for_emails(business.website, max_pages)

            # Add discovered emails to business
            for email_data in emails_found:
                business.add_email_found(
                    email=email_data['email'],
                    source=email_data['source'],
                    confidence=email_data['confidence'],
                    page_url=email_data.get('page_url', ''),
                    context=email_data.get('context', '')
                )

            # Update business contact info if we found additional details
            additional_info = self._extract_additional_contact_info(business.website)
            if additional_info:
                if additional_info.get('phone') and not business.phone:
                    business.phone = additional_info['phone']
                if additional_info.get('address') and not business.address:
                    business.address = additional_info['address']
                if additional_info.get('business_hours') and not business.business_hours:
                    business.business_hours = additional_info['business_hours']

            self.success_count += 1
            self.logger.info(f"Website crawl completed for {business.business_name}: found {len(emails_found)} emails")

        except Exception as e:
            if self.handle_error(e, f"website crawl for {business.business_name}"):
                return self.crawl_business_website(business, max_pages)
            self.logger.error(f"Failed to crawl website for {business.business_name}: {e}")

        return business

    def _crawl_for_emails(self, website_url: str, max_pages: int) -> List[Dict[str, Any]]:
        """
        Crawl website pages looking for email addresses

        Args:
            website_url: Base website URL
            max_pages: Maximum pages to crawl

        Returns:
            List of email data dictionaries
        """
        emails_found = []
        pages_crawled = 0

        # Get contact page URLs to prioritize
        contact_urls = self._get_contact_page_urls(website_url)

        # Create queue of URLs to crawl (prioritize contact pages)
        url_queue = deque(contact_urls)

        # Add homepage if not already in contact urls
        if website_url not in url_queue:
            url_queue.appendleft(website_url)

        while url_queue and pages_crawled < max_pages:
            current_url = url_queue.popleft()

            if current_url in self.visited_urls:
                continue

            try:
                self.logger.debug(f"Crawling page: {current_url}")

                # Fetch and parse the page
                response = self.session.get(current_url, timeout=15)
                response.raise_for_status()

                self.visited_urls.add(current_url)
                pages_crawled += 1

                # Extract emails from this page
                page_emails = self._extract_emails_from_page(response.text, current_url)
                emails_found.extend(page_emails)

                # Find additional internal links if we haven't reached max pages
                if pages_crawled < max_pages:
                    internal_links = self._find_internal_links(response.text, website_url)
                    for link in internal_links:
                        if link not in self.visited_urls and link not in url_queue:
                            url_queue.append(link)

                # Rate limiting
                self.wait_with_rate_limit('website_crawl')

            except Exception as e:
                self.logger.debug(f"Error crawling page {current_url}: {e}")
                continue

        return emails_found

    def _get_contact_page_urls(self, website_url: str) -> List[str]:
        """
        Generate likely contact page URLs for a website

        Args:
            website_url: Base website URL

        Returns:
            List of contact page URLs to try
        """
        email_config = self.config.get('email_patterns', {})
        contact_pages = email_config.get('contact_pages', {})
        common_urls = contact_pages.get('common_urls', [
            '/contact', '/contact-us', '/about', '/team'
        ])

        # Clean up the base URL
        parsed_url = urlparse(website_url)
        base_url = f"{parsed_url.scheme}://{parsed_url.netloc}"

        contact_urls = []
        for path in common_urls:
            contact_url = urljoin(base_url, path)
            contact_urls.append(contact_url)

        return contact_urls

    def _extract_emails_from_page(self, html_content: str, page_url: str) -> List[Dict[str, Any]]:
        """
        Extract email addresses from a single page

        Args:
            html_content: HTML content of the page
            page_url: URL of the page being analyzed

        Returns:
            List of email data dictionaries
        """
        emails_found = []

        try:
            soup = BeautifulSoup(html_content, 'html.parser')

            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()

            # Get text content
            text_content = soup.get_text()

            # Extract emails using regex patterns
            for pattern in self.email_patterns:
                matches = pattern.findall(text_content)
                for match in matches:
                    email = match if isinstance(match, str) else match[0]
                    email = email.lower().strip()

                    # Validate email
                    if self._is_valid_email(email):
                        # Determine confidence based on page type and context
                        confidence = self._calculate_email_confidence(email, page_url, text_content)

                        # Get context around the email
                        context = self._get_email_context(email, text_content)

                        email_data = {
                            'email': email,
                            'source': 'website_crawl',
                            'confidence': confidence,
                            'page_url': page_url,
                            'context': context
                        }

                        # Avoid duplicates
                        if not any(e['email'] == email for e in emails_found):
                            emails_found.append(email_data)

            # Also check for mailto links
            mailto_links = soup.find_all('a', href=re.compile(r'^mailto:', re.I))
            for link in mailto_links:
                href = link.get('href', '')
                email_match = re.search(r'mailto:([^?&\s]+)', href, re.I)
                if email_match:
                    email = email_match.group(1).lower().strip()
                    if self._is_valid_email(email):
                        confidence = self._calculate_email_confidence(email, page_url, text_content)

                        email_data = {
                            'email': email,
                            'source': 'mailto_link',
                            'confidence': confidence + 0.1,  # Boost for mailto links
                            'page_url': page_url,
                            'context': link.get_text(strip=True)
                        }

                        if not any(e['email'] == email for e in emails_found):
                            emails_found.append(email_data)

        except Exception as e:
            self.logger.debug(f"Error extracting emails from page {page_url}: {e}")

        return emails_found

    def _is_valid_email(self, email: str) -> bool:
        """
        Validate email address format and exclude invalid domains

        Args:
            email: Email address to validate

        Returns:
            True if email is valid, False otherwise
        """
        # Basic format check
        if not re.match(r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}$', email):
            return False

        # Check against excluded domains
        email_config = self.config.get('email_patterns', {})
        validation = email_config.get('validation', {})
        exclude_domains = validation.get('exclude_domains', ['example.com', 'test.com'])

        domain = email.split('@')[1].lower()
        if domain in exclude_domains:
            return False

        # Additional checks
        if len(email) > 254:  # RFC limit
            return False

        if '..' in email:  # Double dots not allowed
            return False

        return True

    def _calculate_email_confidence(self, email: str, page_url: str, text_content: str) -> float:
        """
        Calculate confidence score for an email based on context

        Args:
            email: Email address
            page_url: URL where email was found
            text_content: Text content of the page

        Returns:
            Confidence score between 0 and 1
        """
        email_config = self.config.get('email_patterns', {})
        validation = email_config.get('validation', {})
        scoring = validation.get('confidence_scoring', {})

        base_confidence = 0.5
        confidence = base_confidence

        # Boost confidence based on page type
        page_url_lower = page_url.lower()
        if any(contact_path in page_url_lower for contact_path in ['contact', 'about', 'team']):
            confidence += scoring.get('found_on_contact_page', 0.3)

        # Check if email follows common patterns
        local_part = email.split('@')[0].lower()
        common_patterns = ['info', 'contact', 'hello', 'mail', 'office', 'sales', 'support']
        if local_part in common_patterns:
            confidence += scoring.get('matches_common_pattern', 0.2)

        # Boost if email appears in business context
        text_lower = text_content.lower()
        business_context_clues = ['email us', 'contact us', 'reach us', 'send email']
        if any(clue in text_lower for clue in business_context_clues):
            confidence += 0.1

        # Ensure confidence doesn't exceed 1.0
        return min(confidence, 1.0)

    def _get_email_context(self, email: str, text_content: str) -> str:
        """
        Get text context around an email address

        Args:
            email: Email address
            text_content: Full text content

        Returns:
            Context string around the email
        """
        try:
            # Find the email in the text and get surrounding context
            email_index = text_content.lower().find(email.lower())
            if email_index != -1:
                start = max(0, email_index - 50)
                end = min(len(text_content), email_index + len(email) + 50)
                context = text_content[start:end].strip()
                # Clean up whitespace
                context = re.sub(r'\s+', ' ', context)
                return context
        except Exception:
            pass

        return ""

    def _find_internal_links(self, html_content: str, base_url: str) -> List[str]:
        """
        Find internal links on a page

        Args:
            html_content: HTML content
            base_url: Base website URL

        Returns:
            List of internal URLs
        """
        internal_links = []

        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            parsed_base = urlparse(base_url)

            for link in soup.find_all('a', href=True):
                href = link['href']

                # Convert relative URLs to absolute
                absolute_url = urljoin(base_url, href)
                parsed_url = urlparse(absolute_url)

                # Only include internal links (same domain)
                if parsed_url.netloc == parsed_base.netloc:
                    # Filter out unwanted link types
                    if not any(excluded in absolute_url.lower() for excluded in [
                        'javascript:', 'mailto:', 'tel:', '#', 'pdf', 'jpg', 'png', 'gif'
                    ]):
                        internal_links.append(absolute_url)

        except Exception as e:
            self.logger.debug(f"Error finding internal links: {e}")

        return internal_links

    def _extract_additional_contact_info(self, website_url: str) -> Dict[str, Any]:
        """
        Extract additional contact information from website

        Args:
            website_url: Website URL to analyze

        Returns:
            Dictionary with additional contact info
        """
        additional_info = {}

        try:
            # Try to get contact page for additional info
            contact_urls = self._get_contact_page_urls(website_url)

            for contact_url in contact_urls:
                if contact_url in self.visited_urls:
                    continue

                try:
                    response = self.session.get(contact_url, timeout=10)
                    response.raise_for_status()

                    soup = BeautifulSoup(response.text, 'html.parser')
                    text_content = soup.get_text()

                    # Extract phone number
                    phone_pattern = re.compile(r'(\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4})')
                    phone_match = phone_pattern.search(text_content)
                    if phone_match and not additional_info.get('phone'):
                        additional_info['phone'] = phone_match.group(1)

                    # Extract address (simple pattern)
                    address_pattern = re.compile(r'\d+\s+[A-Za-z\s]+,\s*[A-Za-z\s]+,\s*[A-Z]{2}\s*\d{5}')
                    address_match = address_pattern.search(text_content)
                    if address_match and not additional_info.get('address'):
                        additional_info['address'] = address_match.group(0)

                    break  # Stop after finding one contact page with info

                except Exception as e:
                    self.logger.debug(f"Error extracting contact info from {contact_url}: {e}")
                    continue

        except Exception as e:
            self.logger.debug(f"Error extracting additional contact info: {e}")

        return additional_info

    def get_business_details(self, business_identifier: str) -> Optional[BusinessContact]:
        """
        This method creates a minimal business object from a website URL

        Args:
            business_identifier: Website URL

        Returns:
            BusinessContact object with basic information
        """
        try:
            response = self.session.get(business_identifier, timeout=15)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'html.parser')

            # Extract business name from title or heading
            business_name = ""
            title_tag = soup.find('title')
            if title_tag:
                business_name = title_tag.get_text(strip=True)

            # Create basic business object
            business = BusinessContact(
                business_name=business_name,
                website=business_identifier,
                source='website_crawl'
            )

            # Crawl for emails and additional info
            business = self.crawl_business_website(business)

            return business

        except Exception as e:
            self.logger.error(f"Error getting business details from {business_identifier}: {e}")
            return None