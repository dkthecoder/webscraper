#!/usr/bin/env python3
"""
Scraper Pool Manager - Complete Architecture Overhaul
Orchestrates multiple specialized workers for comprehensive business data collection
"""

import asyncio
import threading
import time
from typing import List, Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from queue import Queue, Empty
import logging
from dataclasses import dataclass

from workers.google_search_worker import GoogleSearchWorker
from workers.google_maps_worker import GoogleMapsWorker
from workers.bing_worker import BingWorker
from workers.duckduckgo_worker import DuckDuckGoWorker
from workers.website_deep_crawl_worker import WebsiteDeepCrawlWorker
from core.browser_manager import BrowserManager
from core.data_processor import DataProcessor
from core.export_manager import ExportManager
from models.business import BusinessContact

@dataclass
class WorkerConfig:
    """Configuration for a single worker"""
    worker_type: str
    enabled: bool
    quota_per_keyword: int
    max_pages: int
    timeout: int
    deep_crawl: bool = False
    click_through: bool = False

@dataclass
class PoolStats:
    """Statistics for the scraper pool"""
    total_keywords_processed: int = 0
    total_businesses_found: int = 0
    total_unique_businesses: int = 0
    workers_active: int = 0
    current_keyword: str = ""
    quota_achieved: Dict[str, int] = None

    def __post_init__(self):
        if self.quota_achieved is None:
            self.quota_achieved = {}

class ScraperPoolManager:
    """
    🚀 COMPLETE ARCHITECTURE OVERHAUL

    Manages a pool of specialized scraper workers for comprehensive business data collection.
    Each worker focuses on a specific source (Google, Bing, Maps, etc.) and operates in parallel.

    Key Features:
    - Parallel worker execution with CPU throttling
    - Quota-based collection per keyword per source
    - Real-time export and deduplication
    - Deep crawl with click-through for complete data
    - Unified browser and data management
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger = None):
        self.config = config
        self.logger = logger or logging.getLogger(__name__)

        # Core managers
        self.browser_manager = BrowserManager(config, logger)
        self.data_processor = DataProcessor(config, logger)
        self.export_manager = ExportManager(config, logger)

        # Pool configuration
        pool_config = config.get('scraper_pool', {})
        self.max_workers = pool_config.get('max_concurrent_workers', 4)
        self.cpu_throttle = pool_config.get('cpu_throttling', True)
        self.worker_delay = pool_config.get('worker_delay_between_requests', 2.0)

        # Worker configuration
        self.worker_configs = self._load_worker_configs()

        # Runtime state
        self.keyword_queue = Queue()
        self.results_queue = Queue()
        self.stats = PoolStats()
        self.active_workers = {}
        self.stop_event = threading.Event()

        self.logger.info(f"🚀 ScraperPoolManager initialized with {len(self.worker_configs)} worker types")
        self.logger.info(f"🎯 Max concurrent workers: {self.max_workers}")

    def _load_worker_configs(self) -> Dict[str, WorkerConfig]:
        """Load worker configurations from config"""
        pool_config = self.config.get('scraper_pool', {})
        worker_settings = pool_config.get('workers', {})

        configs = {}

        # Default worker configurations
        default_workers = {
            'google_search': {
                'enabled': True,
                'quota_per_keyword': 50,
                'max_pages': 5,
                'timeout': 60,
                'deep_crawl': True
            },
            'google_maps': {
                'enabled': True,
                'quota_per_keyword': 30,
                'max_pages': 3,
                'timeout': 60,
                'deep_crawl': True,
                'click_through': True
            },
            'bing_search': {
                'enabled': True,
                'quota_per_keyword': 20,
                'max_pages': 3,
                'timeout': 45,
                'deep_crawl': True
            },
            'duckduckgo': {
                'enabled': True,
                'quota_per_keyword': 15,
                'max_pages': 3,
                'timeout': 45,
                'deep_crawl': False
            },
            'website_crawler': {
                'enabled': True,
                'quota_per_keyword': 10,
                'max_pages': 1,
                'timeout': 30,
                'deep_crawl': True
            }
        }

        # Merge with user config
        for worker_type, default_config in default_workers.items():
            user_config = worker_settings.get(worker_type, {})
            merged_config = {**default_config, **user_config}

            configs[worker_type] = WorkerConfig(
                worker_type=worker_type,
                enabled=merged_config['enabled'],
                quota_per_keyword=merged_config['quota_per_keyword'],
                max_pages=merged_config['max_pages'],
                timeout=merged_config['timeout'],
                deep_crawl=merged_config.get('deep_crawl', False),
                click_through=merged_config.get('click_through', False)
            )

        enabled_workers = [w for w in configs.values() if w.enabled]
        self.logger.info(f"📋 Loaded {len(enabled_workers)} enabled workers: {[w.worker_type for w in enabled_workers]}")

        return configs

    def process_search_targets(self, search_targets: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Process multiple search targets using the scraper pool

        Args:
            search_targets: List of search configurations from searches.yaml

        Returns:
            Dictionary with comprehensive results and statistics
        """
        self.logger.info(f"🚀 Starting scraper pool with {len(search_targets)} search targets")

        # Set current search name for final export
        self.current_search_name = search_targets[0].get('name', 'session') if search_targets else 'session'

        # Prepare keyword queue
        all_keywords = []
        for target in search_targets:
            if target.get('activate', False):
                keywords = target.get('keywords', [])
                city = target.get('city', 'Stockholm')
                for keyword in keywords:
                    all_keywords.append({
                        'keyword': keyword,
                        'city': city,
                        'country': target.get('country', 'Sweden'),
                        'search_name': target.get('name', 'unknown')
                    })

        self.logger.info(f"📋 Queued {len(all_keywords)} keywords for processing")

        # Populate keyword queue
        for keyword_data in all_keywords:
            self.keyword_queue.put(keyword_data)

        # Process with thread pool
        session_results = self._execute_pool()

        # Final export and statistics
        final_stats = self._generate_final_report(session_results)

        return final_stats

    def _execute_pool(self) -> Dict[str, Any]:
        """Execute the scraper pool with coordinated workers"""
        self.logger.info("🎯 Launching scraper pool execution")

        session_results = {
            'businesses_found': [],
            'keywords_processed': [],
            'worker_stats': {},
            'errors': []
        }

        with ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="ScraperWorker") as executor:

            # Launch workers
            futures = []
            worker_instances = {}

            enabled_workers = [config for config in self.worker_configs.values() if config.enabled]

            for worker_config in enabled_workers:
                worker = self._create_worker(worker_config)
                if worker:
                    worker_instances[worker_config.worker_type] = worker
                    future = executor.submit(self._worker_runner, worker, worker_config)
                    futures.append((future, worker_config.worker_type))
                    self.logger.info(f"🚀 Launched {worker_config.worker_type} worker")

            self.stats.workers_active = len(futures)

            # Monitor workers and collect results
            try:
                for future, worker_type in as_completed(futures, timeout=300):
                    try:
                        worker_results = future.result()
                        session_results['worker_stats'][worker_type] = worker_results

                        # Collect businesses from this worker
                        if 'businesses' in worker_results:
                            session_results['businesses_found'].extend(worker_results['businesses'])

                        self.logger.info(f"✅ {worker_type} worker completed: {worker_results.get('businesses_found', 0)} businesses")

                    except Exception as e:
                        error_msg = f"❌ {worker_type} worker failed: {e}"
                        self.logger.error(error_msg)
                        session_results['errors'].append(error_msg)

                    finally:
                        self.stats.workers_active -= 1

            except TimeoutError:
                self.logger.warning("⏰ Pool execution timeout - some workers may still be running")

            # Cleanup
            for worker in worker_instances.values():
                try:
                    worker.cleanup()
                except:
                    pass

        return session_results

    def _create_worker(self, config: WorkerConfig):
        """Create a worker instance based on configuration"""
        try:
            browser = self.browser_manager.get_browser(config.worker_type)

            if config.worker_type == 'google_search':
                return GoogleSearchWorker(self.config, self.logger, browser)
            elif config.worker_type == 'google_maps':
                return GoogleMapsWorker(self.config, self.logger, browser)
            elif config.worker_type == 'bing_search':
                return BingWorker(self.config, self.logger, browser)
            elif config.worker_type == 'duckduckgo':
                return DuckDuckGoWorker(self.config, self.logger, browser)
            elif config.worker_type == 'website_crawler':
                return WebsiteDeepCrawlWorker(self.config, self.logger, browser)
            else:
                self.logger.warning(f"Unknown worker type: {config.worker_type}")
                return None

        except Exception as e:
            self.logger.error(f"Failed to create {config.worker_type} worker: {e}")
            return None

    def _worker_runner(self, worker, config: WorkerConfig) -> Dict[str, Any]:
        """
        Runner function for individual workers
        Each worker processes keywords until quota met or queue empty
        """
        worker_stats = {
            'worker_type': config.worker_type,
            'keywords_processed': 0,
            'businesses_found': 0,
            'businesses': [],
            'quota_achieved': 0,
            'errors': 0
        }

        self.logger.info(f"🎯 {config.worker_type} worker starting (quota: {config.quota_per_keyword}/keyword)")

        while not self.stop_event.is_set():
            try:
                # Get next keyword (non-blocking with timeout)
                try:
                    keyword_data = self.keyword_queue.get(timeout=5)
                except Empty:
                    self.logger.debug(f"📭 {config.worker_type} worker: no more keywords")
                    break

                self.logger.info(f"🔍 {config.worker_type} processing: {keyword_data['keyword']} in {keyword_data['city']}")

                # Process keyword with this worker
                try:
                    businesses = worker.search_keyword(
                        keyword=keyword_data['keyword'],
                        city=keyword_data['city'],
                        country=keyword_data['country'],
                        max_results=config.quota_per_keyword,
                        max_pages=config.max_pages,
                        deep_crawl=config.deep_crawl
                    )

                    # Process and export businesses
                    processed_businesses = []
                    for business in businesses:
                        # Enhance with data processor
                        enhanced_business = self.data_processor.process_business(business)
                        if enhanced_business:
                            processed_businesses.append(enhanced_business)

                            # Real-time export
                            self.export_manager.export_business_immediately(
                                enhanced_business,
                                keyword_data['search_name'],
                                config.worker_type
                            )

                    # Update stats
                    worker_stats['keywords_processed'] += 1
                    worker_stats['businesses_found'] += len(processed_businesses)
                    worker_stats['businesses'].extend(processed_businesses)
                    worker_stats['quota_achieved'] += len(processed_businesses)

                    self.logger.info(f"✅ {config.worker_type} found {len(processed_businesses)} businesses for '{keyword_data['keyword']}'")

                    # CPU throttling
                    if self.cpu_throttle:
                        time.sleep(self.worker_delay)

                except Exception as e:
                    worker_stats['errors'] += 1
                    self.logger.error(f"❌ {config.worker_type} error processing '{keyword_data['keyword']}': {e}")

                finally:
                    self.keyword_queue.task_done()

            except Exception as e:
                self.logger.error(f"💥 {config.worker_type} worker fatal error: {e}")
                break

        self.logger.info(f"🏁 {config.worker_type} worker finished: {worker_stats['businesses_found']} businesses from {worker_stats['keywords_processed']} keywords")
        return worker_stats

    def _generate_final_report(self, session_results: Dict[str, Any]) -> Dict[str, Any]:
        """Generate comprehensive final report with database statistics"""

        # Get database statistics
        db_stats = self.data_processor.get_database_statistics()
        export_stats = self.export_manager.get_export_statistics()

        # Generate report
        report = {
            'session_summary': {
                'total_businesses_in_db': db_stats['total_businesses'],
                'unexported_businesses': db_stats['unexported_businesses'],
                'keywords_processed': sum(stats.get('keywords_processed', 0) for stats in session_results['worker_stats'].values()),
                'total_errors': len(session_results['errors']),
                'source_breakdown': db_stats['source_breakdown']
            },
            'worker_performance': session_results['worker_stats'],
            'database_stats': db_stats,
            'export_stats': export_stats,
            'errors': session_results['errors'][:10]  # Limit errors in report
        }

        self.logger.info(f"📊 FINAL REPORT: {db_stats['total_businesses']} businesses in database, {db_stats['unexported_businesses']} unexported")

        # Force final export of any remaining unexported businesses
        search_name = getattr(self, 'current_search_name', 'final_session')
        final_export_path = self.export_manager.force_export_all(search_name)
        if final_export_path:
            report['final_export_path'] = final_export_path
            self.logger.info(f"📁 Final export completed: {final_export_path}")
        else:
            self.logger.info("📁 No remaining businesses to export")

        return report

    def stop_pool(self):
        """Gracefully stop the scraper pool"""
        self.logger.info("🛑 Stopping scraper pool...")
        self.stop_event.set()

        # Cleanup managers
        self.browser_manager.cleanup_all()
        self.export_manager.finalize_exports()

        self.logger.info("✅ Scraper pool stopped successfully")