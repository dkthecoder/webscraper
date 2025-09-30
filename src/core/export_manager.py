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

# Import database exporter
import sys
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..', 'data'))
from db_manager import BusinessDatabaseManager
from exporter import BusinessExporter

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

        # Initialize database-backed export system
        self.db_manager = BusinessDatabaseManager(logger=self.logger)
        self.business_exporter = BusinessExporter(self.db_manager, logger=self.logger)

        # Export configuration
        self.csv_config = config.get('csv_output', {})
        self.batch_size = self.csv_config.get('batch_size', 50)  # Trigger export every 50 businesses
        self.default_format = self.csv_config.get('default_format', 'instantly')

        # Thread safety
        self.export_lock = threading.Lock()

        self.logger.info(f"📁 ExportManager initialized - batch size: {self.batch_size}")

    def export_business_immediately(self, business: BusinessContact, search_name: str,
                                   worker_type: str, format_type: Optional[str] = None) -> str:
        """
        Trigger batch export when enough unexported businesses accumulate

        Args:
            business: Business (already stored in database via DataProcessor)
            search_name: Name of the search
            worker_type: Type of worker that found the business
            format_type: Override format type

        Returns:
            Path to exported file (if batch export triggered)
        """

        # Check if we have enough unexported businesses for a batch export
        unexported_count = self.db_manager.count_unexported()

        if unexported_count >= self.batch_size:
            with self.export_lock:
                try:
                    format_type = format_type or self.default_format

                    if format_type == 'instantly':
                        csv_path, count = self.business_exporter.export_to_instantly_csv(
                            mark_exported=True, search_target=search_name
                        )
                    elif format_type == 'apollo':
                        csv_path, count = self.business_exporter.export_to_apollo_csv(
                            mark_exported=True, search_target=search_name
                        )
                    else:
                        # Custom format
                        fields = ['business_name', 'email', 'phone_normalized', 'website_domain', 'city']
                        csv_path, count = self.business_exporter.export_custom_csv(
                            fields, mark_exported=True, search_target=search_name
                        )

                    if csv_path:
                        self.logger.info(f"📊 Batch exported {count} businesses to {csv_path}")
                        return csv_path

                except Exception as e:
                    self.logger.error(f"❌ Batch export failed: {e}")

        return ""

    def force_export_all(self, search_name: str, format_type: Optional[str] = None) -> str:
        """
        Force export of all unexported businesses

        Args:
            search_name: Name of the search
            format_type: Export format

        Returns:
            Path to exported file
        """
        with self.export_lock:
            try:
                format_type = format_type or self.default_format

                if format_type == 'instantly':
                    csv_path, count = self.business_exporter.export_to_instantly_csv(
                        mark_exported=True, search_target=search_name
                    )
                elif format_type == 'apollo':
                    csv_path, count = self.business_exporter.export_to_apollo_csv(
                        mark_exported=True, search_target=search_name
                    )
                else:
                    # Custom format
                    fields = ['business_name', 'email', 'phone_normalized', 'website_domain', 'city']
                    csv_path, count = self.business_exporter.export_custom_csv(
                        fields, mark_exported=True, search_target=search_name
                    )

                if csv_path:
                    self.logger.info(f"📊 Force exported {count} businesses to {csv_path}")
                    return csv_path

            except Exception as e:
                self.logger.error(f"❌ Force export failed: {e}")

        return ""

    def get_export_statistics(self) -> Dict[str, Any]:
        """Get export statistics from database"""
        return self.business_exporter.get_export_stats()
