import json
import hashlib
import re
from typing import List, Dict, Any, Set, Tuple, Optional
from pathlib import Path
import logging
from datetime import datetime
from fuzzywuzzy import fuzz
import phonenumbers
from urllib.parse import urlparse

from models.business import BusinessContact

class DuplicateDetector:
    """
    Comprehensive duplicate detection system for business contacts
    Supports fuzzy matching on names, exact matching on phone/website, and cross-search deduplication
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger = None):
        self.config = config.get('global_settings', {}).get('duplicate_detection', {})
        self.logger = logger or logging.getLogger(__name__)
        self.seen_businesses = {}  # Hash -> BusinessContact
        self.phone_index = {}      # Normalized phone -> business_id
        self.website_index = {}    # Normalized website -> business_id
        self.name_index = {}       # Normalized name -> business_id
        self.duplicate_cache_file = Path("data/duplicates/duplicate_cache.json")

        # Load existing duplicate cache if cross-search dedup is enabled
        if self.config.get('cross_search_dedup', True):
            self._load_duplicate_cache()

    def _load_duplicate_cache(self):
        """Load previously seen businesses from cache file"""
        if self.duplicate_cache_file.exists():
            try:
                with open(self.duplicate_cache_file, 'r') as f:
                    cache_data = json.load(f)

                self.seen_businesses = cache_data.get('seen_businesses', {})
                self.phone_index = cache_data.get('phone_index', {})
                self.website_index = cache_data.get('website_index', {})
                self.name_index = cache_data.get('name_index', {})

                self.logger.info(f"Loaded duplicate cache with {len(self.seen_businesses)} businesses")

            except Exception as e:
                self.logger.warning(f"Could not load duplicate cache: {e}")

    def _save_duplicate_cache(self):
        """Save current business index to cache file"""
        try:
            self.duplicate_cache_file.parent.mkdir(parents=True, exist_ok=True)

            cache_data = {
                'seen_businesses': self.seen_businesses,
                'phone_index': self.phone_index,
                'website_index': self.website_index,
                'name_index': self.name_index,
                'last_updated': datetime.now().isoformat()
            }

            with open(self.duplicate_cache_file, 'w') as f:
                json.dump(cache_data, f, indent=2)

            self.logger.debug("Saved duplicate cache")

        except Exception as e:
            self.logger.warning(f"Could not save duplicate cache: {e}")

    def remove_duplicates(self, business_list: List[BusinessContact]) -> List[BusinessContact]:
        """
        Remove duplicates from a list of businesses using configurable similarity matching

        Args:
            business_list: List of BusinessContact objects to deduplicate

        Returns:
            List of unique BusinessContact objects
        """
        if not self.config.get('enabled', True):
            return business_list

        self.logger.info(f"Starting duplicate detection for {len(business_list)} businesses")

        unique_businesses = []
        duplicates_found = 0
        match_fields = self.config.get('match_fields', ['business_name', 'phone', 'website'])

        for business in business_list:
            duplicate_info = self._is_duplicate(business, match_fields)

            if duplicate_info['is_duplicate']:
                duplicates_found += 1
                self.logger.debug(
                    f"Duplicate detected: {business.business_name} "
                    f"(matches: {duplicate_info['match_type']}, "
                    f"confidence: {duplicate_info['confidence']:.2f})"
                )

                # Optionally merge data from duplicate
                if duplicate_info['existing_business']:
                    self._merge_business_data(duplicate_info['existing_business'], business)
            else:
                unique_businesses.append(business)
                self._add_to_seen(business)

        self.logger.info(f"Removed {duplicates_found} duplicates from {len(business_list)} businesses")

        # Save updated cache if cross-search dedup is enabled
        if self.config.get('cross_search_dedup', True):
            self._save_duplicate_cache()

        return unique_businesses

    def _is_duplicate(self, business: BusinessContact, match_fields: List[str]) -> Dict[str, Any]:
        """
        Check if a business is a duplicate of an already seen business

        Args:
            business: BusinessContact to check
            match_fields: Fields to check for duplicates

        Returns:
            Dictionary with duplicate information
        """
        similarity_threshold = self.config.get('similarity_threshold', 0.85)

        # Check exact matches first (phone, website)
        if 'phone' in match_fields and business.phone:
            normalized_phone = self._normalize_phone(business.phone)
            if normalized_phone in self.phone_index:
                existing_id = self.phone_index[normalized_phone]
                existing_business = self.seen_businesses.get(existing_id)
                return {
                    'is_duplicate': True,
                    'match_type': 'phone_exact',
                    'confidence': 1.0,
                    'existing_business': existing_business
                }

        if 'website' in match_fields and business.website:
            normalized_website = self._normalize_website(business.website)
            if normalized_website in self.website_index:
                existing_id = self.website_index[normalized_website]
                existing_business = self.seen_businesses.get(existing_id)
                return {
                    'is_duplicate': True,
                    'match_type': 'website_exact',
                    'confidence': 1.0,
                    'existing_business': existing_business
                }

        # Check fuzzy name matching
        if 'business_name' in match_fields and business.business_name:
            name_match = self._find_similar_name(business.business_name, similarity_threshold)
            if name_match:
                return {
                    'is_duplicate': True,
                    'match_type': 'name_fuzzy',
                    'confidence': name_match['similarity'],
                    'existing_business': name_match['business']
                }

        # Check address similarity if both have addresses
        if 'address' in match_fields and business.address:
            address_match = self._find_similar_address(business, similarity_threshold)
            if address_match:
                return {
                    'is_duplicate': True,
                    'match_type': 'address_fuzzy',
                    'confidence': address_match['similarity'],
                    'existing_business': address_match['business']
                }

        return {
            'is_duplicate': False,
            'match_type': None,
            'confidence': 0.0,
            'existing_business': None
        }

    def _find_similar_name(self, business_name: str, threshold: float) -> Optional[Dict[str, Any]]:
        """
        Find businesses with similar names using fuzzy matching

        Args:
            business_name: Name to search for
            threshold: Similarity threshold (0-1)

        Returns:
            Match information or None
        """
        normalized_name = self._normalize_business_name(business_name)
        best_match = None
        best_similarity = 0.0

        # Check against all known business names
        for known_name, business_id in self.name_index.items():
            similarity = fuzz.ratio(normalized_name, known_name) / 100.0

            if similarity >= threshold and similarity > best_similarity:
                best_similarity = similarity
                best_match = {
                    'similarity': similarity,
                    'business': self.seen_businesses.get(business_id)
                }

        return best_match

    def _find_similar_address(self, business: BusinessContact, threshold: float) -> Optional[Dict[str, Any]]:
        """
        Find businesses with similar addresses

        Args:
            business: BusinessContact to check
            threshold: Similarity threshold

        Returns:
            Match information or None
        """
        if not business.address:
            return None

        normalized_address = self._normalize_address(business.address)
        best_match = None
        best_similarity = 0.0

        # Check against businesses in the same city
        for business_id, cached_business_data in self.seen_businesses.items():
            cached_business = BusinessContact.from_dict(cached_business_data)

            if (cached_business.city and business.city and
                cached_business.city.lower() == business.city.lower() and
                cached_business.address):

                cached_address = self._normalize_address(cached_business.address)
                similarity = fuzz.ratio(normalized_address, cached_address) / 100.0

                if similarity >= threshold and similarity > best_similarity:
                    best_similarity = similarity
                    best_match = {
                        'similarity': similarity,
                        'business': cached_business
                    }

        return best_match

    def _normalize_phone(self, phone: str) -> str:
        """
        Normalize phone number for comparison

        Args:
            phone: Raw phone number

        Returns:
            Normalized phone number
        """
        try:
            # Try to parse with phonenumbers library
            parsed = phonenumbers.parse(phone, "US")  # Default to US
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        except Exception:
            # Fallback to simple normalization
            normalized = re.sub(r'[^\d]', '', phone)
            # Add country code if missing (assume US)
            if len(normalized) == 10:
                normalized = '1' + normalized
            return normalized

    def _normalize_website(self, website: str) -> str:
        """
        Normalize website URL for comparison

        Args:
            website: Raw website URL

        Returns:
            Normalized website URL
        """
        try:
            parsed = urlparse(website.lower())
            domain = parsed.netloc or parsed.path

            # Remove www. prefix
            if domain.startswith('www.'):
                domain = domain[4:]

            # Remove trailing slash and common paths
            domain = domain.rstrip('/')

            return domain
        except Exception:
            return website.lower().strip()

    def _normalize_business_name(self, name: str) -> str:
        """
        Normalize business name for comparison

        Args:
            name: Raw business name

        Returns:
            Normalized business name
        """
        normalized = name.lower().strip()

        # Remove common business suffixes
        suffixes = ['llc', 'inc', 'corp', 'ltd', 'co', 'company', 'corporation', 'limited']
        for suffix in suffixes:
            # Remove suffix with various separators
            patterns = [f' {suffix}', f'.{suffix}', f'-{suffix}', f'_{suffix}']
            for pattern in patterns:
                if normalized.endswith(pattern):
                    normalized = normalized[:-len(pattern)]
                    break

        # Remove extra whitespace and punctuation
        normalized = re.sub(r'[^\w\s]', ' ', normalized)
        normalized = re.sub(r'\s+', ' ', normalized).strip()

        return normalized

    def _normalize_address(self, address: str) -> str:
        """
        Normalize address for comparison

        Args:
            address: Raw address

        Returns:
            Normalized address
        """
        normalized = address.lower().strip()

        # Common address normalizations
        replacements = {
            'street': 'st', 'avenue': 'ave', 'drive': 'dr', 'road': 'rd',
            'boulevard': 'blvd', 'lane': 'ln', 'court': 'ct', 'place': 'pl'
        }

        for full, abbr in replacements.items():
            normalized = normalized.replace(f' {full}', f' {abbr}')
            normalized = normalized.replace(f' {full} ', f' {abbr} ')

        # Remove extra whitespace
        normalized = re.sub(r'\s+', ' ', normalized).strip()

        return normalized

    def _add_to_seen(self, business: BusinessContact):
        """
        Add business to the seen businesses index

        Args:
            business: BusinessContact to add
        """
        business_id = business.id

        # Store business data
        self.seen_businesses[business_id] = business.to_dict()

        # Index by phone
        if business.phone:
            normalized_phone = self._normalize_phone(business.phone)
            self.phone_index[normalized_phone] = business_id

        # Index by website
        if business.website:
            normalized_website = self._normalize_website(business.website)
            self.website_index[normalized_website] = business_id

        # Index by name
        if business.business_name:
            normalized_name = self._normalize_business_name(business.business_name)
            self.name_index[normalized_name] = business_id

    def _merge_business_data(self, existing_business: BusinessContact, new_business: BusinessContact):
        """
        Merge data from a duplicate business into the existing business

        Args:
            existing_business: The business that was already seen
            new_business: The duplicate business with potentially new data
        """
        try:
            # Merge email data
            for email_data in new_business.emails_found:
                existing_business.add_email_found(**email_data)

            # Fill in missing fields
            if not existing_business.phone and new_business.phone:
                existing_business.phone = new_business.phone

            if not existing_business.website and new_business.website:
                existing_business.website = new_business.website

            if not existing_business.address and new_business.address:
                existing_business.address = new_business.address

            # Merge social media
            for platform, url in new_business.social_media.items():
                if platform not in existing_business.social_media:
                    existing_business.social_media[platform] = url

            # Update the cached version
            self.seen_businesses[existing_business.id] = existing_business.to_dict()

            self.logger.debug(f"Merged data for {existing_business.business_name}")

        except Exception as e:
            self.logger.warning(f"Error merging business data: {e}")

    def get_duplicate_stats(self) -> Dict[str, Any]:
        """
        Get statistics about duplicate detection

        Returns:
            Dictionary with duplicate detection statistics
        """
        return {
            'total_businesses_seen': len(self.seen_businesses),
            'phone_index_size': len(self.phone_index),
            'website_index_size': len(self.website_index),
            'name_index_size': len(self.name_index),
            'cross_search_dedup_enabled': self.config.get('cross_search_dedup', True),
            'similarity_threshold': self.config.get('similarity_threshold', 0.85),
            'match_fields': self.config.get('match_fields', ['business_name', 'phone', 'website'])
        }

    def clear_cache(self):
        """Clear the duplicate detection cache"""
        self.seen_businesses.clear()
        self.phone_index.clear()
        self.website_index.clear()
        self.name_index.clear()

        # Remove cache file
        if self.duplicate_cache_file.exists():
            self.duplicate_cache_file.unlink()

        self.logger.info("Cleared duplicate detection cache")