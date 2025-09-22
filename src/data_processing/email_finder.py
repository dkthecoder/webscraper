import re
import dns.resolver
import time
import whois
from typing import List, Dict, Any, Optional, Set
from urllib.parse import urlparse
import logging
from datetime import datetime
import json
from pathlib import Path

from models.business import BusinessContact
from scrapers.website_crawler import WebsiteCrawler

class EmailFinder:
    """
    Comprehensive email discovery system with multiple methods and pattern learning
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger = None):
        self.config = config
        self.logger = logger or logging.getLogger(__name__)
        self.email_patterns_config = config.get('email_patterns', {})
        self.discovered_patterns = []
        self.pattern_success_rates = {}
        self.website_crawler = WebsiteCrawler(config, logger)

        # Load existing learned patterns
        self._load_learned_patterns()

    def _load_learned_patterns(self):
        """Load previously discovered email patterns from file"""
        patterns_file = Path("data/learned_patterns/email_patterns.json")
        if patterns_file.exists():
            try:
                with open(patterns_file, 'r') as f:
                    learned_data = json.load(f)
                    self.discovered_patterns = learned_data.get('patterns', [])
                    self.pattern_success_rates = learned_data.get('success_rates', {})
                self.logger.info(f"Loaded {len(self.discovered_patterns)} learned email patterns")
            except Exception as e:
                self.logger.warning(f"Could not load learned patterns: {e}")

    def find_emails(self, business: BusinessContact) -> BusinessContact:
        """
        Comprehensive email discovery using multiple methods

        Args:
            business: BusinessContact object to enhance with emails

        Returns:
            BusinessContact object with discovered emails
        """
        self.logger.info(f"Starting email discovery for {business.business_name}")

        original_email_count = len(business.emails_found)

        try:
            # Method 1: Website crawling (contact pages, deep crawl)
            if business.website:
                business = self.website_crawler.crawl_business_website(business, max_pages=5)

            # Method 2: Pattern-based email generation
            pattern_emails = self._generate_pattern_emails(business)
            for email_data in pattern_emails:
                business.add_email_found(**email_data)

            # Method 3: WHOIS data extraction
            whois_emails = self._get_whois_emails(business.website)
            for email_data in whois_emails:
                business.add_email_found(**email_data)

            # Method 4: Social media extraction
            social_emails = self._extract_social_emails(business.social_media)
            for email_data in social_emails:
                business.add_email_found(**email_data)

            # Method 5: Keyword-specific pattern matching
            keyword_emails = self._generate_keyword_specific_emails(business)
            for email_data in keyword_emails:
                business.add_email_found(**email_data)

            # Validate and rank all found emails
            business = self._validate_and_rank_emails(business)

            # Learn from successful discoveries
            self._learn_from_discoveries(business)

            new_emails_found = len(business.emails_found) - original_email_count
            self.logger.info(f"Email discovery completed for {business.business_name}: {new_emails_found} new emails found")

        except Exception as e:
            self.logger.error(f"Error in email discovery for {business.business_name}: {e}")

        return business

    def _generate_pattern_emails(self, business: BusinessContact) -> List[Dict[str, Any]]:
        """
        Generate emails using common patterns

        Args:
            business: BusinessContact object

        Returns:
            List of email data dictionaries
        """
        if not business.website:
            return []

        emails = []
        domain = self._extract_domain(business.website)

        if not domain:
            return []

        # Get pattern configurations
        patterns_config = self.email_patterns_config.get('email_patterns', {})

        # High confidence patterns
        high_confidence_patterns = patterns_config.get('high_confidence', [])
        for pattern in high_confidence_patterns:
            email = pattern.format(domain=domain)
            emails.append({
                'email': email,
                'source': 'pattern_high_confidence',
                'confidence': 0.8,
                'pattern': pattern
            })

        # Medium confidence patterns
        medium_confidence_patterns = patterns_config.get('medium_confidence', [])
        for pattern in medium_confidence_patterns:
            email = pattern.format(domain=domain)
            emails.append({
                'email': email,
                'source': 'pattern_medium_confidence',
                'confidence': 0.6,
                'pattern': pattern
            })

        # Learned patterns from previous discoveries
        for learned_pattern in self.discovered_patterns:
            pattern = learned_pattern['pattern']
            confidence = learned_pattern.get('confidence', 0.5)
            email = pattern.format(domain=domain)
            emails.append({
                'email': email,
                'source': 'pattern_learned',
                'confidence': confidence,
                'pattern': pattern
            })

        return emails

    def _generate_keyword_specific_emails(self, business: BusinessContact) -> List[Dict[str, Any]]:
        """
        Generate emails using keyword-specific patterns

        Args:
            business: BusinessContact object

        Returns:
            List of email data dictionaries
        """
        if not business.website or not business.keywords_matched:
            return []

        emails = []
        domain = self._extract_domain(business.website)

        if not domain:
            return []

        keyword_config = self.email_patterns_config.get('email_patterns', {}).get('keyword_specific', {})

        # Check which keyword categories match
        for category_key, category_keywords in keyword_config.items():
            if category_key.endswith('_keywords'):
                category_name = category_key.replace('_keywords', '')
                pattern_key = f"{category_name}_patterns"

                # Check if any business keywords match this category
                business_keywords_lower = [kw.lower() for kw in business.keywords_matched]
                category_keywords_lower = [kw.lower() for kw in category_keywords]

                if any(bkw in category_keywords_lower for bkw in business_keywords_lower):
                    # Use patterns for this category
                    patterns = keyword_config.get(pattern_key, [])
                    for pattern in patterns:
                        email = pattern.format(domain=domain)
                        emails.append({
                            'email': email,
                            'source': f'pattern_keyword_{category_name}',
                            'confidence': 0.7,
                            'pattern': pattern,
                            'keyword_category': category_name
                        })

        return emails

    def _get_whois_emails(self, website_url: str) -> List[Dict[str, Any]]:
        """
        Extract emails from WHOIS data

        Args:
            website_url: Website URL

        Returns:
            List of email data dictionaries
        """
        if not website_url:
            return []

        emails = []
        domain = self._extract_domain(website_url)

        if not domain:
            return []

        try:
            self.logger.debug(f"Getting WHOIS data for {domain}")

            # Get WHOIS information
            whois_info = whois.whois(domain)

            # Extract emails from WHOIS data
            if whois_info:
                # Check various WHOIS fields for emails
                email_fields = ['emails', 'registrant_email', 'admin_email', 'tech_email']

                for field in email_fields:
                    if hasattr(whois_info, field):
                        field_value = getattr(whois_info, field)

                        if field_value:
                            # Handle both single emails and lists
                            if isinstance(field_value, str):
                                email_candidates = [field_value]
                            elif isinstance(field_value, list):
                                email_candidates = field_value
                            else:
                                continue

                            for email in email_candidates:
                                if self._is_valid_email_format(email):
                                    emails.append({
                                        'email': email.lower(),
                                        'source': f'whois_{field}',
                                        'confidence': 0.7,
                                        'whois_field': field
                                    })

        except Exception as e:
            self.logger.debug(f"Error getting WHOIS data for {domain}: {e}")

        return emails

    def _extract_social_emails(self, social_media: Dict[str, str]) -> List[Dict[str, Any]]:
        """
        Extract emails from social media profiles

        Args:
            social_media: Dictionary of social media platform -> URL

        Returns:
            List of email data dictionaries
        """
        emails = []

        for platform, url in social_media.items():
            try:
                self.logger.debug(f"Checking {platform} profile for emails: {url}")

                # Use website crawler to extract emails from social media pages
                response = self.website_crawler.session.get(url, timeout=10)
                response.raise_for_status()

                # Extract emails using the same methods as website crawling
                page_emails = self.website_crawler._extract_emails_from_page(response.text, url)

                for email_data in page_emails:
                    # Adjust source and confidence for social media
                    email_data['source'] = f'social_{platform}'
                    email_data['confidence'] = min(email_data['confidence'], 0.8)  # Cap at 0.8 for social media
                    emails.append(email_data)

                # Rate limiting
                time.sleep(1)

            except Exception as e:
                self.logger.debug(f"Error extracting emails from {platform} profile: {e}")

        return emails

    def _validate_and_rank_emails(self, business: BusinessContact) -> BusinessContact:
        """
        Validate and rank all discovered emails

        Args:
            business: BusinessContact with discovered emails

        Returns:
            BusinessContact with validated and ranked emails
        """
        validated_emails = []

        for email_data in business.emails_found:
            email = email_data['email']

            # Basic format validation
            if not self._is_valid_email_format(email):
                continue

            # Domain validation
            if not self._is_valid_domain(email):
                continue

            # MX record validation (if enabled)
            if self.email_patterns_config.get('validation', {}).get('check_mx_record', True):
                if not self._check_mx_record(email):
                    email_data['confidence'] *= 0.7  # Reduce confidence but don't exclude

            # Business name matching bonus
            if self._email_matches_business_name(email, business.business_name):
                bonus = self.email_patterns_config.get('validation', {}).get('confidence_scoring', {}).get('matches_business_name', 0.1)
                email_data['confidence'] = min(email_data['confidence'] + bonus, 1.0)

            validated_emails.append(email_data)

        # Remove duplicates and sort by confidence
        unique_emails = {}
        for email_data in validated_emails:
            email = email_data['email']
            if email not in unique_emails or email_data['confidence'] > unique_emails[email]['confidence']:
                unique_emails[email] = email_data

        # Sort by confidence (highest first)
        sorted_emails = sorted(unique_emails.values(), key=lambda x: x['confidence'], reverse=True)

        # Update business object
        business.emails_found = sorted_emails

        # Update primary email if we found better ones
        if sorted_emails:
            best_email = sorted_emails[0]
            if best_email['confidence'] > business.email_confidence_score:
                business.email = best_email['email']
                business.email_source = best_email['source']
                business.email_confidence_score = best_email['confidence']

        return business

    def _is_valid_email_format(self, email: str) -> bool:
        """Validate email format"""
        if not email or '@' not in email:
            return False

        # Basic regex validation
        pattern = r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}$'
        return bool(re.match(pattern, email))

    def _is_valid_domain(self, email: str) -> bool:
        """Check if email domain is valid"""
        try:
            domain = email.split('@')[1].lower()

            # Check against excluded domains
            exclude_domains = self.email_patterns_config.get('validation', {}).get('exclude_domains', [])
            return domain not in exclude_domains

        except (IndexError, AttributeError):
            return False

    def _check_mx_record(self, email: str) -> bool:
        """Check if domain has MX record"""
        try:
            domain = email.split('@')[1]
            dns.resolver.resolve(domain, 'MX')
            return True
        except Exception:
            return False

    def _email_matches_business_name(self, email: str, business_name: str) -> bool:
        """Check if email contains parts of business name"""
        if not business_name:
            return False

        try:
            local_part = email.split('@')[0].lower()
            business_words = re.findall(r'\b\w+\b', business_name.lower())

            # Check if any business name words appear in email
            for word in business_words:
                if len(word) > 3 and word in local_part:
                    return True

        except Exception:
            pass

        return False

    def _extract_domain(self, website_url: str) -> Optional[str]:
        """Extract domain from website URL"""
        try:
            parsed = urlparse(website_url)
            domain = parsed.netloc.lower()

            # Remove www. prefix
            if domain.startswith('www.'):
                domain = domain[4:]

            return domain
        except Exception:
            return None

    def _learn_from_discoveries(self, business: BusinessContact):
        """
        Learn from successful email discoveries to improve future patterns

        Args:
            business: BusinessContact with discovered emails
        """
        if not business.emails_found:
            return

        try:
            domain = self._extract_domain(business.website) if business.website else None
            if not domain:
                return

            # Analyze successful emails to discover new patterns
            for email_data in business.emails_found:
                if email_data['confidence'] > 0.7:  # Only learn from high-confidence emails
                    email = email_data['email']
                    local_part = email.split('@')[0]

                    # Create pattern
                    pattern = f"{local_part}@{{domain}}"

                    # Check if this is a new pattern
                    existing_patterns = [p['pattern'] for p in self.discovered_patterns]
                    if pattern not in existing_patterns:
                        # Calculate pattern confidence based on keyword category
                        pattern_confidence = self._calculate_pattern_confidence(
                            pattern, business.keywords_matched, business.industry
                        )

                        if pattern_confidence > 0.3:  # Only add if reasonably confident
                            new_pattern = {
                                'pattern': pattern,
                                'confidence': pattern_confidence,
                                'discovered_date': datetime.now().isoformat(),
                                'business_category': business.industry,
                                'keywords': business.keywords_matched,
                                'success_count': 1
                            }

                            self.discovered_patterns.append(new_pattern)
                            self._save_learned_patterns()

                            self.logger.info(f"Learned new email pattern: {pattern} (confidence: {pattern_confidence:.2f})")

        except Exception as e:
            self.logger.debug(f"Error learning from discoveries: {e}")

    def _calculate_pattern_confidence(self, pattern: str, keywords: List[str], industry: str) -> float:
        """
        Calculate confidence for a new pattern based on context

        Args:
            pattern: Email pattern
            keywords: Business keywords
            industry: Business industry

        Returns:
            Confidence score
        """
        base_confidence = 0.5

        # Boost confidence for common local parts
        local_part = pattern.split('@')[0]
        common_parts = ['info', 'contact', 'hello', 'mail', 'office']
        if local_part in common_parts:
            base_confidence += 0.2

        # Boost confidence based on industry-specific patterns
        industry_patterns = {
            'food_service': ['reservations', 'bookings', 'orders'],
            'professional_services': ['appointments', 'consultation', 'legal'],
            'home_services': ['estimates', 'quotes', 'scheduling']
        }

        if industry in industry_patterns:
            if local_part in industry_patterns[industry]:
                base_confidence += 0.3

        return min(base_confidence, 1.0)

    def _save_learned_patterns(self):
        """Save learned patterns to file"""
        try:
            patterns_dir = Path("data/learned_patterns")
            patterns_dir.mkdir(parents=True, exist_ok=True)

            patterns_file = patterns_dir / "email_patterns.json"

            learned_data = {
                'patterns': self.discovered_patterns,
                'success_rates': self.pattern_success_rates,
                'last_updated': datetime.now().isoformat()
            }

            with open(patterns_file, 'w') as f:
                json.dump(learned_data, f, indent=2)

            self.logger.debug(f"Saved {len(self.discovered_patterns)} learned patterns")

        except Exception as e:
            self.logger.warning(f"Could not save learned patterns: {e}")

    def get_email_discovery_stats(self) -> Dict[str, Any]:
        """
        Get statistics about email discovery performance

        Returns:
            Dictionary with discovery statistics
        """
        return {
            'total_learned_patterns': len(self.discovered_patterns),
            'pattern_success_rates': self.pattern_success_rates,
            'discovery_methods': [
                'website_crawl', 'pattern_generation', 'whois_extraction',
                'social_media', 'keyword_specific_patterns'
            ]
        }