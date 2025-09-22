import csv
import re
from typing import List, Dict, Any, Optional
from pathlib import Path
from datetime import datetime
import logging

from models.business import BusinessContact, SearchSession

class CSVExporter:
    """
    CSV exporter with support for multiple formats (Instantly.ai, Apollo.io, Custom)
    Handles name extraction, data formatting, and file organization
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger = None):
        self.config = config.get('csv_output', {})
        self.logger = logger or logging.getLogger(__name__)
        self.output_dir = Path(self.config.get('output_directory', 'data/exports/'))
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def export_businesses(self, businesses: List[BusinessContact], search_name: str,
                         format_type: Optional[str] = None) -> List[str]:
        """
        Export businesses to CSV files

        Args:
            businesses: List of BusinessContact objects to export
            search_name: Name of the search (for filename)
            format_type: Override format type ('instantly', 'apollo', 'custom')

        Returns:
            List of created file paths
        """
        if not businesses:
            self.logger.warning("No businesses to export")
            return []

        format_type = format_type or self.config.get('default_format', 'instantly')
        created_files = []

        self.logger.info(f"Exporting {len(businesses)} businesses in {format_type} format")

        try:
            if format_type == 'instantly':
                file_path = self._export_instantly_format(businesses, search_name)
                created_files.append(file_path)

            elif format_type == 'apollo':
                file_path = self._export_apollo_format(businesses, search_name)
                created_files.append(file_path)

            elif format_type == 'custom':
                file_path = self._export_custom_format(businesses, search_name)
                created_files.append(file_path)

            else:
                raise ValueError(f"Unsupported format type: {format_type}")

            self.logger.info(f"Successfully exported {len(businesses)} businesses to {len(created_files)} files")

        except Exception as e:
            self.logger.error(f"Error exporting businesses: {e}")
            raise

        return created_files

    def export_search_session(self, session: SearchSession,
                            format_type: Optional[str] = None) -> List[str]:
        """
        Export an entire search session

        Args:
            session: SearchSession object to export
            format_type: Override format type

        Returns:
            List of created file paths
        """
        if not session.results:
            self.logger.warning(f"No results to export for session {session.search_name}")
            return []

        created_files = self.export_businesses(session.results, session.search_name, format_type)

        # Update session with export file paths
        session.export_files.extend(created_files)

        return created_files

    def _export_instantly_format(self, businesses: List[BusinessContact], search_name: str) -> str:
        """
        Export in Instantly.ai compatible format

        Args:
            businesses: List of businesses to export
            search_name: Search name for filename

        Returns:
            Path to created file
        """
        config = self.config.get('instantly_format', {})
        filename_pattern = config.get('filename_pattern', '{search_name}_{date}_instantly.csv')
        columns = config.get('columns', [])

        # Generate filename
        date_str = datetime.now().strftime('%Y-%m-%d')
        filename = filename_pattern.format(search_name=search_name, date=date_str)
        file_path = self.output_dir / filename

        # Check if file exists and append mode is enabled
        file_exists = file_path.exists()
        mode = 'a' if file_exists else 'w'

        # Filter businesses with emails (preferred for Instantly, but export all if none have emails)
        businesses_with_emails = [b for b in businesses if b.get_best_email()]

        # If no businesses have emails, export all businesses anyway
        businesses_to_export = businesses_with_emails if businesses_with_emails else businesses

        if not businesses_with_emails and businesses:
            self.logger.warning(f"No businesses with emails found, exporting all {len(businesses)} businesses anyway")

        self.logger.info(f"Exporting {len(businesses_to_export)} businesses to {filename} (mode: {mode})")

        with open(file_path, mode, newline='', encoding='utf-8') as csvfile:
            # Get field names from configuration
            fieldnames = [col['field'] for col in columns]

            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            for business in businesses_with_emails:
                row = self._build_row(business, columns)
                writer.writerow(row)

        self.logger.info(f"Created Instantly format file: {file_path}")
        return str(file_path)

    def _export_apollo_format(self, businesses: List[BusinessContact], search_name: str) -> str:
        """
        Export in Apollo.io compatible format

        Args:
            businesses: List of businesses to export
            search_name: Search name for filename

        Returns:
            Path to created file
        """
        config = self.config.get('apollo_format', {})
        filename_pattern = config.get('filename_pattern', '{search_name}_{date}_apollo.csv')
        columns = config.get('columns', [])

        # Generate filename
        date_str = datetime.now().strftime('%Y-%m-%d')
        filename = filename_pattern.format(search_name=search_name, date=date_str)
        file_path = self.output_dir / filename

        # Filter businesses with emails (required for Apollo)
        businesses_with_emails = [b for b in businesses if b.get_best_email()]

        self.logger.info(f"Exporting {len(businesses_with_emails)} businesses with emails to {filename}")

        with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
            # Get field names from configuration
            fieldnames = [col['field'] for col in columns]

            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            for business in businesses_with_emails:
                row = self._build_row(business, columns)
                writer.writerow(row)

        self.logger.info(f"Created Apollo format file: {file_path}")
        return str(file_path)

    def _export_custom_format(self, businesses: List[BusinessContact], search_name: str) -> str:
        """
        Export in custom format (includes all data)

        Args:
            businesses: List of businesses to export
            search_name: Search name for filename

        Returns:
            Path to created file
        """
        config = self.config.get('custom_format', {})
        filename_pattern = config.get('filename_pattern', '{search_name}_{date}.csv')
        columns = config.get('columns', [])

        # Generate filename
        date_str = datetime.now().strftime('%Y-%m-%d')
        filename = filename_pattern.format(search_name=search_name, date=date_str)
        file_path = self.output_dir / filename

        self.logger.info(f"Exporting {len(businesses)} businesses to {filename}")

        with open(file_path, 'w', newline='', encoding='utf-8') as csvfile:
            # Get field names from configuration
            fieldnames = [col['field'] for col in columns]

            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()

            for business in businesses:
                row = self._build_row(business, columns)
                writer.writerow(row)

        self.logger.info(f"Created custom format file: {file_path}")
        return str(file_path)

    def _build_row(self, business: BusinessContact, columns: List[Dict[str, Any]]) -> Dict[str, str]:
        """
        Build a CSV row for a business based on column configuration

        Args:
            business: BusinessContact object
            columns: Column configuration from YAML

        Returns:
            Dictionary representing a CSV row
        """
        row = {}

        for col_config in columns:
            field_name = col_config['field']
            source = col_config['source']
            default = col_config.get('default', '')
            required = col_config.get('required', False)

            value = self._extract_field_value(business, source, default)

            # Skip row if required field is missing
            if required and not value:
                continue

            row[field_name] = str(value) if value is not None else ''

        return row

    def _extract_field_value(self, business: BusinessContact, source: str, default: str = '') -> str:
        """
        Extract field value from business object based on source specification

        Args:
            business: BusinessContact object
            source: Source specification from configuration
            default: Default value if source is empty

        Returns:
            Extracted field value
        """
        if source == 'business_name':
            return business.business_name or default

        elif source == 'email':
            return business.get_best_email() or default

        elif source == 'phone':
            return self._format_phone(business.phone) if business.phone else default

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
            return str(business.email_confidence_score) if business.email_confidence_score else default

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
        """
        Extract first/last name from business name

        Args:
            business_name: Business name to parse
            name_type: 'first' or 'last'

        Returns:
            Extracted name part
        """
        if not business_name:
            return ''

        # Simple name extraction logic
        # This could be enhanced with more sophisticated parsing

        # Remove common business suffixes
        name = re.sub(r'\b(LLC|Inc|Corp|Ltd|Co|Company|Corporation|Limited)\b', '', business_name, flags=re.IGNORECASE)
        name = name.strip()

        # Look for patterns like "John Smith Consulting" or "Smith & Associates"
        words = name.split()

        if len(words) >= 2:
            # Check if first two words look like names (start with capital, no numbers)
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

    def _format_phone(self, phone: str) -> str:
        """
        Format phone number for CSV export

        Args:
            phone: Raw phone number

        Returns:
            Formatted phone number
        """
        if not phone:
            return ''

        # Remove all non-digit characters
        digits = re.sub(r'[^\d]', '', phone)

        # Format US phone numbers
        if len(digits) == 10:
            return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
        elif len(digits) == 11 and digits[0] == '1':
            return f"({digits[1:4]}) {digits[4:7]}-{digits[7:]}"

        # Return original if can't format
        return phone

    def export_combined(self, search_sessions: List[SearchSession],
                       format_type: Optional[str] = None) -> str:
        """
        Export combined results from multiple search sessions

        Args:
            search_sessions: List of SearchSession objects
            format_type: Override format type

        Returns:
            Path to created combined file
        """
        if not search_sessions:
            return ''

        # Combine all businesses from all sessions
        all_businesses = []
        for session in search_sessions:
            all_businesses.extend(session.results)

        if not all_businesses:
            self.logger.warning("No businesses found in any session for combined export")
            return ''

        # Use combined filename
        date_str = datetime.now().strftime('%Y-%m-%d')
        combined_name = f"combined_results_{date_str}"

        created_files = self.export_businesses(all_businesses, combined_name, format_type)

        return created_files[0] if created_files else ''

    def get_export_stats(self, file_path: str) -> Dict[str, Any]:
        """
        Get statistics about an exported CSV file

        Args:
            file_path: Path to CSV file

        Returns:
            Dictionary with export statistics
        """
        try:
            file_path = Path(file_path)

            if not file_path.exists():
                return {'error': 'File not found'}

            # Count rows in CSV
            with open(file_path, 'r', encoding='utf-8') as csvfile:
                reader = csv.reader(csvfile)
                header = next(reader, None)
                row_count = sum(1 for row in reader)

            # Get file size
            file_size = file_path.stat().st_size

            return {
                'file_path': str(file_path),
                'file_size_bytes': file_size,
                'row_count': row_count,
                'column_count': len(header) if header else 0,
                'columns': header,
                'created_date': datetime.fromtimestamp(file_path.stat().st_mtime).isoformat()
            }

        except Exception as e:
            self.logger.error(f"Error getting export stats for {file_path}: {e}")
            return {'error': str(e)}