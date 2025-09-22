#!/usr/bin/env python3
"""
Unified Export Manager
Handles all CSV export operations with real-time and batch capabilities
"""

import csv
import os
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional
import logging
import threading

from models.business import BusinessContact

class ExportManager:
    """
    Unified export management for all scraper workers

    Features:
    - Real-time export as businesses are found
    - Multiple CSV formats (Instantly.ai, Apollo.io, Custom)
    - Batch export capabilities
    - Thread-safe operations
    - Automatic file organization
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger = None):
        self.config = config
        self.logger = logger or logging.getLogger(__name__)

        # Export configuration
        self.csv_config = config.get('csv_output', {})
        self.output_dir = Path(self.csv_config.get('output_directory', 'data/exports/'))
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Real-time export settings
        self.realtime_export = self.csv_config.get('auto_export', True)
        self.default_format = self.csv_config.get('default_format', 'instantly')

        # Thread safety
        self.export_lock = threading.Lock()

        # Track exported files
        self.exported_files = []
        self.business_count = 0

        self.logger.info(f"📁 ExportManager initialized - output: {self.output_dir}")

    def export_business_immediately(self, business: BusinessContact, search_name: str,
                                   worker_type: str, format_type: Optional[str] = None) -> str:
        """
        Export a single business immediately (real-time export)

        Args:
            business: Business to export
            search_name: Name of the search
            worker_type: Type of worker that found the business
            format_type: Override format type

        Returns:
            Path to exported file
        """

        if not self.realtime_export:
            return ""

        format_type = format_type or self.default_format

        with self.export_lock:
            try:
                # Generate filename with worker type
                date_str = datetime.now().strftime('%Y-%m-%d')
                filename = f"{search_name}_{worker_type}_{date_str}_{format_type}.csv"
                file_path = self.output_dir / filename

                # Check if file exists
                file_exists = file_path.exists()

                # Export based on format
                if format_type == 'instantly':
                    self._export_instantly_realtime(business, file_path, file_exists)
                elif format_type == 'apollo':
                    self._export_apollo_realtime(business, file_path, file_exists)
                else:
                    self._export_custom_realtime(business, file_path, file_exists)

                # Track file
                if str(file_path) not in self.exported_files:
                    self.exported_files.append(str(file_path))

                self.business_count += 1

                if self.business_count % 10 == 0:
                    self.logger.info(f"📊 Exported {self.business_count} businesses to {len(self.exported_files)} files")

                return str(file_path)

            except Exception as e:
                self.logger.error(f"❌ Error in real-time export: {e}")
                return ""

    def _export_instantly_realtime(self, business: BusinessContact, file_path: Path, file_exists: bool):
        """Export single business in Instantly.ai format"""

        config = self.csv_config.get('instantly_format', {})
        columns = config.get('columns', [])

        mode = 'a' if file_exists else 'w'

        with open(file_path, mode, newline='', encoding='utf-8') as csvfile:
            fieldnames = [col['field'] for col in columns]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            # Write header only if new file
            if not file_exists:
                writer.writeheader()

            # Write business row
            row = self._build_business_row(business, columns)
            writer.writerow(row)

    def _export_apollo_realtime(self, business: BusinessContact, file_path: Path, file_exists: bool):
        """Export single business in Apollo.io format"""

        config = self.csv_config.get('apollo_format', {})
        columns = config.get('columns', [])

        mode = 'a' if file_exists else 'w'

        with open(file_path, mode, newline='', encoding='utf-8') as csvfile:
            fieldnames = [col['field'] for col in columns]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            # Write header only if new file
            if not file_exists:
                writer.writeheader()

            # Write business row
            row = self._build_business_row(business, columns)
            writer.writerow(row)

    def _export_custom_realtime(self, business: BusinessContact, file_path: Path, file_exists: bool):
        """Export single business in custom format"""

        config = self.csv_config.get('custom_format', {})
        columns = config.get('columns', [])

        mode = 'a' if file_exists else 'w'

        with open(file_path, mode, newline='', encoding='utf-8') as csvfile:
            fieldnames = [col['field'] for col in columns]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            # Write header only if new file
            if not file_exists:
                writer.writeheader()

            # Write business row
            row = self._build_business_row(business, columns)
            writer.writerow(row)

    def export_batch(self, businesses: List[BusinessContact], search_name: str,
                    format_type: Optional[str] = None) -> List[str]:
        """
        Export multiple businesses in batch

        Args:
            businesses: List of businesses to export
            search_name: Name of the search
            format_type: Override format type

        Returns:
            List of created file paths
        """

        if not businesses:
            return []

        format_type = format_type or self.default_format
        created_files = []

        with self.export_lock:
            try:
                date_str = datetime.now().strftime('%Y-%m-%d')
                filename = f"{search_name}_batch_{date_str}_{format_type}.csv"
                file_path = self.output_dir / filename

                if format_type == 'instantly':
                    self._export_instantly_batch(businesses, file_path)
                elif format_type == 'apollo':
                    self._export_apollo_batch(businesses, file_path)
                else:
                    self._export_custom_batch(businesses, file_path)

                created_files.append(str(file_path))

                # Track file
                if str(file_path) not in self.exported_files:
                    self.exported_files.append(str(file_path))

                self.logger.info(f"📁 Batch exported {len(businesses)} businesses to {file_path}")

            except Exception as e:
                self.logger.error(f"❌ Error in batch export: {e}")

        return created_files

    def _export_instantly_batch(self, businesses: List[BusinessContact], file_path: Path):
        """Export businesses in Instantly.ai format"""

        config = self.csv_config.get('instantly_format', {})
        columns = config.get('columns', [])

        with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = [col['field'] for col in columns]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            writer.writeheader()

            for business in businesses:
                row = self._build_business_row(business, columns)
                writer.writerow(row)

    def _export_apollo_batch(self, businesses: List[BusinessContact], file_path: Path):
        """Export businesses in Apollo.io format"""

        config = self.csv_config.get('apollo_format', {})
        columns = config.get('columns', [])

        with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = [col['field'] for col in columns]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            writer.writeheader()

            for business in businesses:
                row = self._build_business_row(business, columns)
                writer.writerow(row)

    def _export_custom_batch(self, businesses: List[BusinessContact], file_path: Path):
        """Export businesses in custom format"""

        config = self.csv_config.get('custom_format', {})
        columns = config.get('columns', [])

        with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = [col['field'] for col in columns]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            writer.writeheader()

            for business in businesses:
                row = self._build_business_row(business, columns)
                writer.writerow(row)

    def export_final_consolidated(self, all_businesses: List[BusinessContact]) -> str:
        """
        Export final consolidated file with all unique businesses

        Args:
            all_businesses: All unique businesses from all workers

        Returns:
            Path to consolidated file
        """

        if not all_businesses:
            return ""

        try:
            date_str = datetime.now().strftime('%Y-%m-%d_%H-%M')
            filename = f"FINAL_consolidated_{date_str}.csv"
            file_path = self.output_dir / filename

            # Export in all formats
            for format_type in ['instantly', 'apollo', 'custom']:
                format_filename = f"FINAL_consolidated_{date_str}_{format_type}.csv"
                format_file_path = self.output_dir / format_filename

                if format_type == 'instantly':
                    self._export_instantly_batch(all_businesses, format_file_path)
                elif format_type == 'apollo':
                    self._export_apollo_batch(all_businesses, format_file_path)
                else:
                    self._export_custom_batch(all_businesses, format_file_path)

                self.exported_files.append(str(format_file_path))

            self.logger.info(f"🎯 Final consolidated export: {len(all_businesses)} unique businesses")
            return str(file_path)

        except Exception as e:
            self.logger.error(f"❌ Error in final export: {e}")
            return ""

    def _build_business_row(self, business: BusinessContact, columns: List[Dict[str, Any]]) -> Dict[str, str]:
        """Build CSV row for a business based on column configuration"""

        row = {}

        for col_config in columns:
            field_name = col_config['field']
            source = col_config['source']
            default = col_config.get('default', '')

            value = self._extract_field_value(business, source, default)
            row[field_name] = str(value) if value is not None else ''

        return row

    def _extract_field_value(self, business: BusinessContact, source: str, default: str = '') -> str:
        """Extract field value from business object based on source specification"""

        if source == 'business_name':
            return business.business_name or default

        elif source == 'email':
            return business.get_best_email() or default

        elif source == 'phone':
            return business.phone or default

        elif source == 'website':
            return business.website or default

        elif source == 'address':
            return business.address or default

        elif source == 'city':
            return business.city or default

        elif source == 'state':
            return business.state or default

        elif source == 'country':
            return business.country or default

        elif source == 'category' or source == 'industry':
            return business.industry or default

        elif source == 'full_address':
            return business.get_full_address() or default

        elif source == 'keywords_matched':
            return ', '.join(business.keywords_matched) if business.keywords_matched else default

        elif source == 'data_source' or source == 'source':
            return business.source or default

        elif source == 'email_confidence_score':
            return str(getattr(business, 'email_confidence_score', '')) or default

        elif source == 'confidence_score':
            return str(business.confidence_score) if business.confidence_score else default

        elif source == 'extracted_from_business_name':
            # Extract first/last name from business name
            return self._extract_name_from_business(business.business_name, 'first') or default

        elif source == 'default':
            return default

        else:
            # Handle dynamic sources
            if hasattr(business, source):
                value = getattr(business, source)
                return str(value) if value is not None else default

        return default

    def _extract_name_from_business(self, business_name: str, name_type: str) -> str:
        """Extract first/last name from business name"""

        if not business_name:
            return ''

        # Remove common business suffixes
        import re
        name = re.sub(r'\b(LLC|Inc|Corp|Ltd|Co|Company|Corporation|Limited|AB|HB)\b', '', business_name, flags=re.IGNORECASE)
        name = name.strip()

        # Look for patterns like "John Smith Consulting"
        words = name.split()

        if len(words) >= 2:
            # Check if first two words look like names
            first_word = words[0]
            second_word = words[1]

            if (first_word[0].isupper() and first_word.isalpha() and
                second_word[0].isupper() and second_word.isalpha()):

                if name_type == 'first':
                    return first_word
                elif name_type == 'last':
                    return second_word

        # Fallback: use first word as first name
        if name_type == 'first' and words:
            return words[0]

        return ''

    def get_exported_files(self) -> List[str]:
        """Get list of all exported files"""
        return self.exported_files.copy()

    def finalize_exports(self):
        """Finalize all exports and cleanup"""
        with self.export_lock:
            self.logger.info(f"📁 Export finalized: {self.business_count} businesses exported to {len(self.exported_files)} files")

            # Log all exported files
            for file_path in self.exported_files:
                if os.path.exists(file_path):
                    file_size = os.path.getsize(file_path)
                    self.logger.info(f"📄 {file_path} ({file_size} bytes)")

    def get_export_statistics(self) -> Dict[str, Any]:
        """Get export statistics"""
        return {
            'total_businesses_exported': self.business_count,
            'total_files_created': len(self.exported_files),
            'export_files': self.exported_files,
            'output_directory': str(self.output_dir)
        }