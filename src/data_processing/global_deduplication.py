import json
import hashlib
import re
from typing import List, Dict, Any, Optional, Set
from pathlib import Path
from datetime import datetime
import logging
from urllib.parse import urlparse

from models.business import BusinessContact


class GlobalDeduplicationManager:
    """
    Global deduplication system for businesses across ALL scraping sessions

    Features:
    - Persistent fingerprint storage across sessions
    - Multi-level business matching (website → phone+name → name+address)
    - Smart domain normalization and phone cleaning
    - Export duplicate prevention
    - Resume functionality support
    """

    def __init__(self, data_dir: str = "data/state", logger: logging.Logger = None):
        self.logger = logger or logging.getLogger(__name__)
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # Global fingerprint database
        self.fingerprint_file = self.data_dir / "global_business_fingerprints.json"
        self.seen_businesses: Dict[str, Dict[str, Any]] = self._load_fingerprints()

    def _load_fingerprints(self) -> Dict[str, Dict[str, Any]]:
        """Load existing global fingerprints from disk"""
        try:
            if self.fingerprint_file.exists():
                with open(self.fingerprint_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.logger.info(f"📂 Loaded {len(data)} existing business fingerprints")
                    return data
            else:
                self.logger.info("🆕 Starting fresh global fingerprint database")
                return {}
        except Exception as e:
            self.logger.error(f"Error loading fingerprints: {e}")
            return {}

    def _save_fingerprints(self):
        """Save fingerprints to disk"""
        try:
            with open(self.fingerprint_file, 'w', encoding='utf-8') as f:
                json.dump(self.seen_businesses, f, indent=2, ensure_ascii=False)
            self.logger.debug(f"💾 Saved {len(self.seen_businesses)} fingerprints to disk")
        except Exception as e:
            self.logger.error(f"Error saving fingerprints: {e}")

    def create_business_fingerprint(self, business: BusinessContact) -> str:
        """
        Create unique fingerprint for business using multi-level approach

        Priority:
        1. Website domain (most reliable)
        2. Phone + cleaned name (high reliability)
        3. Cleaned name + address (medium reliability)
        4. Email domain + name (low reliability)
        """
        # Level 1: Website-based fingerprint (highest priority)
        if business.website:
            domain = self._clean_domain(business.website)
            if domain and domain not in ['facebook.com', 'instagram.com', 'linkedin.com']:
                return f"web_{domain}"

        # Level 2: Phone + Name fingerprint
        if business.phone and business.business_name:
            clean_phone = self._clean_phone(business.phone)
            clean_name = self._clean_business_name(business.business_name)
            if clean_phone and clean_name:
                return f"phone_{clean_phone}_{clean_name}"

        # Level 3: Name + Address fingerprint
        if business.business_name and business.address:
            clean_name = self._clean_business_name(business.business_name)
            clean_address = self._clean_address(business.address)
            if clean_name and clean_address:
                return f"addr_{clean_name}_{clean_address}"

        # Level 4: Email + Name fingerprint (last resort)
        email = business.get_best_email()
        if email and business.business_name:
            email_domain = email.split('@')[-1].lower()
            clean_name = self._clean_business_name(business.business_name)
            if clean_name and email_domain:
                return f"email_{email_domain}_{clean_name}"

        # Fallback: Name-only fingerprint (least reliable)
        if business.business_name:
            clean_name = self._clean_business_name(business.business_name)
            if clean_name:
                return f"name_{clean_name}"

        # No valid fingerprint possible
        return None

    def _clean_domain(self, url: str) -> Optional[str]:
        """Extract and clean domain from URL"""
        try:
            if not url.startswith(('http://', 'https://')):
                url = 'https://' + url

            domain = urlparse(url.lower()).netloc
            # Remove www prefix
            domain = re.sub(r'^www\.', '', domain)
            # Remove common subdomains
            domain = re.sub(r'^(m|mobile|lite)\.', '', domain)

            return domain if '.' in domain else None
        except:
            return None

    def _clean_phone(self, phone: str) -> Optional[str]:
        """Clean and normalize phone number"""
        if not phone:
            return None

        # Remove all non-digits except + at start
        cleaned = re.sub(r'[^\d+]', '', phone.strip())

        # Handle Swedish numbers
        if cleaned.startswith('+46'):
            cleaned = cleaned[3:]  # Remove country code
        elif cleaned.startswith('0046'):
            cleaned = cleaned[4:]  # Remove country code
        elif cleaned.startswith('46') and len(cleaned) > 10:
            cleaned = cleaned[2:]  # Remove country code

        # Remove leading 0 for Swedish mobile numbers
        if cleaned.startswith('0'):
            cleaned = cleaned[1:]

        # Only return if we have a reasonable number length
        return cleaned if 8 <= len(cleaned) <= 12 else None

    def _clean_business_name(self, name: str) -> Optional[str]:
        """Clean and normalize business name for fingerprinting"""
        if not name or len(name.strip()) < 2:
            return None

        cleaned = name.lower().strip()

        # Remove common business suffixes
        suffixes = ['ab', 'aktiebolag', 'ltd', 'limited', 'inc', 'corp', 'corporation',
                   'llc', 'gmbh', 'oy', 'as', 'aps', 'sa', 'srl', 'bv']

        for suffix in suffixes:
            cleaned = re.sub(rf'\b{suffix}\b', '', cleaned).strip()

        # Remove special characters but keep spaces
        cleaned = re.sub(r'[^\w\s]', '', cleaned)

        # Remove extra whitespace
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()

        return cleaned if len(cleaned) >= 2 else None

    def _clean_address(self, address: str) -> Optional[str]:
        """Clean and normalize address for fingerprinting"""
        if not address or len(address.strip()) < 5:
            return None

        cleaned = address.lower().strip()

        # Normalize common Swedish address terms
        replacements = {
            'gatan': 'g', 'vägen': 'v', 'torget': 't', 'plan': 'pl',
            'street': 'st', 'avenue': 'ave', 'road': 'rd'
        }

        for old, new in replacements.items():
            cleaned = re.sub(rf'\b{old}\b', new, cleaned)

        # Remove postal codes and common words
        cleaned = re.sub(r'\b\d{3}\s*\d{2}\b', '', cleaned)  # Swedish postal codes
        cleaned = re.sub(r'\b(sweden|sverige|stockholm|göteborg|malmö)\b', '', cleaned)

        # Remove special characters and normalize whitespace
        cleaned = re.sub(r'[^\w\s]', '', cleaned)
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()

        return cleaned if len(cleaned) >= 3 else None

    def is_duplicate(self, business: BusinessContact) -> bool:
        """Check if business is already known globally"""
        fingerprint = self.create_business_fingerprint(business)

        if fingerprint and fingerprint in self.seen_businesses:
            existing = self.seen_businesses[fingerprint]
            self.logger.debug(f"🔍 DUPLICATE detected: {business.business_name} → {existing['business_name']} (first seen: {existing['first_seen']})")
            return True

        return False

    def add_business(self, business: BusinessContact, source: str = "unknown") -> bool:
        """
        Add business to global database if not duplicate

        Returns:
            True if business was added (new), False if duplicate
        """
        if self.is_duplicate(business):
            return False

        fingerprint = self.create_business_fingerprint(business)
        if not fingerprint:
            self.logger.warning(f"Could not create fingerprint for business: {business.business_name}")
            return True  # Allow businesses without fingerprints to pass through

        # Add to database
        self.seen_businesses[fingerprint] = {
            'business_name': business.business_name,
            'website': business.website,
            'phone': business.phone,
            'first_seen': datetime.now().isoformat(),
            'source': source,
            'export_count': 1
        }

        self.logger.debug(f"✅ NEW business added: {business.business_name} (fingerprint: {fingerprint})")
        return True

    def filter_duplicates(self, businesses: List[BusinessContact], source: str = "unknown") -> List[BusinessContact]:
        """
        Filter list of businesses to remove global duplicates

        Returns:
            List of unique businesses (not seen before globally)
        """
        unique_businesses = []

        for business in businesses:
            if self.add_business(business, source):
                unique_businesses.append(business)

        # Save after processing batch
        self._save_fingerprints()

        filtered_count = len(businesses) - len(unique_businesses)
        if filtered_count > 0:
            self.logger.info(f"🔄 Global deduplication: {filtered_count}/{len(businesses)} businesses were duplicates")

        return unique_businesses

    def get_statistics(self) -> Dict[str, Any]:
        """Get deduplication statistics"""
        if not self.seen_businesses:
            return {'total_businesses': 0, 'sources': {}}

        sources = {}
        for fp_data in self.seen_businesses.values():
            source = fp_data.get('source', 'unknown')
            sources[source] = sources.get(source, 0) + 1

        return {
            'total_businesses': len(self.seen_businesses),
            'sources': sources,
            'database_file': str(self.fingerprint_file)
        }

    def clear_database(self):
        """Clear all fingerprints (for testing or fresh start)"""
        self.seen_businesses.clear()
        if self.fingerprint_file.exists():
            self.fingerprint_file.unlink()
        self.logger.info("🧹 Global fingerprint database cleared")