#!/usr/bin/env python3
"""
Unified Data Processor
Consolidates all data processing logic: validation, enhancement, deduplication
"""

import re
import logging
from typing import List, Dict, Any, Optional
from urllib.parse import urlparse
import phonenumbers
from email_validator import validate_email, EmailNotValidError
from fuzzywuzzy import fuzz

from models.business import BusinessContact

# Import database manager
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..', 'data'))
from db_manager import BusinessDatabaseManager

class DataProcessor:
    """
    Unified data processing pipeline

    Features:
    - Business data validation and standardization
    - Email discovery and validation
    - Phone number formatting
    - Address geocoding
    - Data quality scoring
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger = None):
        self.config = config
        self.logger = logger or logging.getLogger(__name__)

        # Initialize database manager for deduplication and storage
        self.db_manager = BusinessDatabaseManager(logger=self.logger)

        # Email patterns for discovery
        self.email_patterns = [
            r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
            r'\b[A-Za-z0-9._%+-]+\s*@\s*[A-Za-z0-9.-]+\s*\.\s*[A-Z|a-z]{2,}\b',
            r'\b[A-Za-z0-9._%+-]+\[at\][A-Za-z0-9.-]+\[dot\][A-Z|a-z]{2,}\b'
        ]

        # Phone patterns (Swedish + International)
        self.phone_patterns = [
            r'\b0\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b',        # Swedish landline
            r'\b\+46[-.\s]?\d{1,3}[-.\s]?\d{3}[-.\s]?\d{3,4}\b', # International Swedish
            r'\b07\d[-.\s]?\d{3}[-.\s]?\d{3}\b',               # Swedish mobile
            r'\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b',              # US format
            r'\(\d{3}\)\s?\d{3}[-.\s]?\d{4}'                   # US with parentheses
        ]

        self.logger.info("🔧 DataProcessor initialized")

    def process_business(self, business: BusinessContact) -> Optional[BusinessContact]:
        """
        Complete data processing pipeline for a business

        Args:
            business: Raw business contact data

        Returns:
            Enhanced and validated business contact or None if invalid
        """

        try:
            # Step 1: Basic validation
            if not self._validate_basic_data(business):
                return None

            # Step 2: Enhance business name
            business.business_name = self._clean_business_name(business.business_name)

            # Step 3: Discover and validate emails
            business = self._enhance_emails(business)

            # Step 4: Format phone numbers
            business = self._enhance_phone(business)

            # Step 5: Clean and standardize address
            business = self._enhance_address(business)

            # Step 6: Validate and clean website
            business = self._enhance_website(business)

            # Step 7: Extract additional info from text
            business = self._extract_additional_info(business)

            # Step 8: Score data quality
            business.confidence_score = self._calculate_confidence_score(business)

            # Step 9: Database deduplication and storage
            existing_business, match_type = self.db_manager.find_existing_business(business)

            if existing_business:
                # INCREMENTAL UPDATE - merge new data with existing
                merged_business = self.db_manager.merge_and_update(existing_business, business)
                self.logger.info(f"📝 Updated existing business: {business.business_name} (match: {match_type})")

                # Convert database dict back to BusinessContact object
                updated_contact = self._dict_to_business_contact(merged_business)
                return updated_contact
            else:
                # NEW BUSINESS - insert fresh record
                new_business = self.db_manager.insert_new_business(business)
                self.logger.info(f"✨ New business added: {business.business_name}")

                # Convert database dict back to BusinessContact object
                new_contact = self._dict_to_business_contact(new_business)
                return new_contact

        except Exception as e:
            self.logger.error(f"❌ Error processing business {getattr(business, 'business_name', 'unknown')}: {e}")
            return None

    def _validate_basic_data(self, business: BusinessContact) -> bool:
        """Validate basic business data requirements"""

        # Must have business name
        if not business.business_name or len(business.business_name.strip()) < 2:
            return False

        # Filter out obvious non-businesses
        name_lower = business.business_name.lower()
        invalid_names = [
            'sponsored', 'sponsrad', 'advertisement', 'reklam',
            'google', 'facebook', 'linkedin', 'instagram',
            'map', 'karta', 'directions', 'vägbeskrivning'
        ]

        if any(invalid in name_lower for invalid in invalid_names):
            return False

        # Must have at least some contact info or location
        has_contact = any([
            business.phone,
            business.email,
            business.website,
            business.address
        ])

        return has_contact

    def _clean_business_name(self, name: str) -> str:
        """Clean and standardize business name"""
        if not name:
            return ""

        # Remove common prefixes/suffixes
        name = re.sub(r'^(Sponsored|Sponsrad)\s*-?\s*', '', name, flags=re.IGNORECASE)

        # Clean up whitespace
        name = ' '.join(name.split())

        # Remove duplicate words
        words = name.split()
        seen = set()
        cleaned_words = []
        for word in words:
            if word.lower() not in seen:
                seen.add(word.lower())
                cleaned_words.append(word)

        return ' '.join(cleaned_words)

    def _enhance_emails(self, business: BusinessContact) -> BusinessContact:
        """Discover and validate email addresses"""

        emails_found = set()

        # Check existing email
        if business.email:
            emails_found.add(business.email)

        # Search for emails in all text fields
        search_fields = [
            business.business_name,
            business.address,
            getattr(business, 'description', ''),
            getattr(business, 'additional_info', '')
        ]

        for field in search_fields:
            if field:
                for pattern in self.email_patterns:
                    matches = re.findall(pattern, field, re.IGNORECASE)
                    emails_found.update(matches)

        # Validate and score emails
        validated_emails = []
        for email in emails_found:
            if self._validate_email(email):
                confidence = self._score_email_confidence(email, business.business_name)
                validated_emails.append({
                    'email': email.lower(),
                    'confidence': confidence
                })

        # Set best email
        if validated_emails:
            best_email = max(validated_emails, key=lambda x: x['confidence'])
            business.email = best_email['email']
            business.email_confidence_score = best_email['confidence']

            # Store all emails
            business.all_emails = [e['email'] for e in validated_emails]

        return business

    def _validate_email(self, email: str) -> bool:
        """Validate email address format"""
        try:
            validate_email(email)
            return True
        except EmailNotValidError:
            return False

    def _score_email_confidence(self, email: str, business_name: str) -> float:
        """Score email confidence based on relevance to business"""
        confidence = 0.5  # Base confidence

        email_lower = email.lower()
        business_lower = business_name.lower() if business_name else ""

        # Domain quality scoring
        domain = email.split('@')[1] if '@' in email else ""

        # High-quality business domains
        business_domains = ['.com', '.se', '.nu', '.org', '.net']
        if any(domain.endswith(ext) for ext in business_domains):
            confidence += 0.2

        # Professional email patterns
        if any(pattern in email_lower for pattern in ['info@', 'contact@', 'hello@', 'support@']):
            confidence += 0.2

        # Business name similarity
        if business_name:
            # Extract business name parts
            business_parts = re.findall(r'\w+', business_lower)
            for part in business_parts:
                if len(part) > 3 and part in email_lower:
                    confidence += 0.1

        # Avoid common free email providers for business
        free_providers = ['gmail', 'hotmail', 'yahoo', 'outlook']
        if any(provider in domain for provider in free_providers):
            confidence -= 0.1

        return min(1.0, max(0.1, confidence))

    def _enhance_phone(self, business: BusinessContact) -> BusinessContact:
        """Format and validate phone numbers"""

        phones_found = set()

        # Check existing phone
        if business.phone:
            phones_found.add(business.phone)

        # Search for phones in text fields
        search_fields = [
            business.address,
            getattr(business, 'description', ''),
            getattr(business, 'additional_info', '')
        ]

        for field in search_fields:
            if field:
                for pattern in self.phone_patterns:
                    matches = re.findall(pattern, field)
                    phones_found.update(matches)

        # Format and validate phones
        best_phone = None
        best_score = 0

        for phone in phones_found:
            try:
                # Try to parse as Swedish number first
                parsed = phonenumbers.parse(phone, "SE")
                if phonenumbers.is_valid_number(parsed):
                    formatted = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL)

                    # Score based on number type
                    score = 0.8
                    if phonenumbers.number_type(parsed) == phonenumbers.PhoneNumberType.MOBILE:
                        score = 0.9
                    elif phonenumbers.number_type(parsed) == phonenumbers.PhoneNumberType.FIXED_LINE:
                        score = 0.7

                    if score > best_score:
                        best_phone = formatted
                        best_score = score

            except:
                # Fallback: basic formatting
                cleaned_phone = re.sub(r'[^\d+\-\s\(\)]', '', phone)
                if len(cleaned_phone) >= 8:  # Minimum viable phone length
                    if best_score < 0.5:
                        best_phone = cleaned_phone
                        best_score = 0.5

        if best_phone:
            business.phone = best_phone

        return business

    def _enhance_address(self, business: BusinessContact) -> BusinessContact:
        """Clean and standardize address information"""

        if not business.address:
            return business

        address = business.address.strip()

        # Extract city if not set
        if not business.city:
            # Look for Swedish city patterns
            city_patterns = [
                r'(\d{3}\s?\d{2})\s+([A-ZÅÄÖ][a-zåäöé]+)',  # Postal code + city
                r'\b(Stockholm|Göteborg|Malmö|Uppsala|Västerås|Örebro|Linköping|Helsingborg)\b'
            ]

            for pattern in city_patterns:
                match = re.search(pattern, address, re.IGNORECASE)
                if match:
                    if len(match.groups()) > 1:
                        business.city = match.group(2)
                    else:
                        business.city = match.group(1)
                    break

        # Extract postal code
        postal_match = re.search(r'\b(\d{3}\s?\d{2})\b', address)
        if postal_match:
            business.postal_code = postal_match.group(1)

        # Clean address
        # Remove rating info that sometimes gets mixed in
        address = re.sub(r'\d+[,.]?\d*\s*☆.*$', '', address)
        address = re.sub(r'\d+[,.]?\d*\s*\(\d+[,.]?\d*\).*$', '', address)

        business.address = address.strip()

        return business

    def _enhance_website(self, business: BusinessContact) -> BusinessContact:
        """Validate and clean website URLs"""

        if not business.website:
            return business

        url = business.website.strip()

        # Clean Google Maps URLs to extract actual website
        if 'google.com/maps' in url:
            # Keep Maps URL as is - it's valuable for contact info
            pass
        else:
            # Validate and format regular websites
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url

            try:
                parsed = urlparse(url)
                if parsed.netloc:
                    business.website = url
                else:
                    business.website = None
            except:
                business.website = None

        return business

    def _extract_additional_info(self, business: BusinessContact) -> BusinessContact:
        """Extract additional information from available text"""

        # Look for business hours, ratings, categories, etc.
        text_sources = [
            business.address,
            getattr(business, 'description', ''),
            getattr(business, 'additional_info', '')
        ]

        full_text = ' '.join(filter(None, text_sources))

        if full_text:
            # Extract business hours
            hours_patterns = [
                r'(Öppet|Open|Stängt|Closed|Öppnar|Opens|Stänger|Closes).*?(\d{1,2}:?\d{0,2})',
                r'(\d{1,2}:?\d{0,2})\s*[-–]\s*(\d{1,2}:?\d{0,2})'
            ]

            for pattern in hours_patterns:
                match = re.search(pattern, full_text, re.IGNORECASE)
                if match:
                    if not hasattr(business, 'hours'):
                        business.hours = match.group(0)
                    break

            # Extract rating
            rating_match = re.search(r'(\d+[,.]?\d*)\s*[\(☆★]', full_text)
            if rating_match:
                try:
                    rating = float(rating_match.group(1).replace(',', '.'))
                    if 0 <= rating <= 5:
                        business.rating = rating
                except:
                    pass

            # Extract category/industry from Swedish text
            business_types = [
                'restaurang', 'café', 'butik', 'frisör', 'vårdcentral',
                'apotek', 'bank', 'försäkring', 'konsult', 'advokat',
                'tandläkare', 'läkare', 'massage', 'skönhet', 'gym'
            ]

            for btype in business_types:
                if btype in full_text.lower():
                    if not business.industry:
                        business.industry = btype.title()
                    break

        return business

    def _calculate_confidence_score(self, business: BusinessContact) -> float:
        """Calculate overall data quality confidence score"""

        score = 0.0

        # Business name quality (20%)
        if business.business_name:
            name_length = len(business.business_name)
            if name_length >= 3:
                score += 0.2
                if name_length >= 10:
                    score += 0.05  # Bonus for detailed names

        # Contact information (40%)
        if business.email:
            score += 0.2
            if hasattr(business, 'email_confidence_score'):
                score += 0.1 * business.email_confidence_score

        if business.phone:
            score += 0.2

        # Location information (20%)
        if business.address:
            score += 0.1
        if business.city:
            score += 0.05
        if getattr(business, 'postal_code', None):
            score += 0.05

        # Website and additional info (20%)
        if business.website:
            score += 0.1
            if 'google.com/maps' not in business.website:
                score += 0.05  # Bonus for real website

        if business.industry:
            score += 0.05

        if hasattr(business, 'rating') and business.rating:
            score += 0.05

        return min(1.0, score)

    def deduplicate_businesses(self, businesses: List[BusinessContact]) -> List[BusinessContact]:
        """Remove duplicates from a list of businesses"""

        if not businesses:
            return []

        unique_businesses = []
        seen_fingerprints = set()

        for business in businesses:
            fingerprint = self.dedup_manager.create_business_fingerprint(business)

            if fingerprint not in seen_fingerprints:
                unique_businesses.append(business)
                seen_fingerprints.add(fingerprint)

        self.logger.info(f"🔄 Deduplication: {len(businesses)} → {len(unique_businesses)} unique businesses")

        return unique_businesses

    def _dict_to_business_contact(self, business_dict: Dict[str, Any]) -> BusinessContact:
        """Convert database dictionary back to BusinessContact object"""
        contact = BusinessContact(
            business_name=business_dict['business_name'],
            website=f"https://{business_dict['website_domain']}" if business_dict['website_domain'] else None,
            phone=business_dict['phone_normalized'],
            email=business_dict['email'],
            address=business_dict['address'],
            city=business_dict['city']
        )

        # Set additional attributes if available
        if business_dict.get('latitude'):
            contact.latitude = business_dict['latitude']
        if business_dict.get('longitude'):
            contact.longitude = business_dict['longitude']
        if business_dict.get('confidence_score'):
            contact.confidence_score = business_dict['confidence_score']
        if business_dict.get('country'):
            contact.country = business_dict['country']

        # Set database ID for tracking
        contact.database_id = business_dict['id']

        return contact

    def get_database_statistics(self) -> Dict[str, Any]:
        """Get database statistics"""
        return self.db_manager.get_database_stats()