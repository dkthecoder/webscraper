#!/usr/bin/env python3
"""
SMB Web Scraper - Complete Architecture Overhaul

🚀 NEW SCRAPER POOL ARCHITECTURE 🚀

Features:
- Parallel worker execution (Google, Bing, DuckDuckGo, Maps, Deep Crawl)
- Real-time CSV export as businesses are found
- Deep crawl with click-through for complete contact information
- Mobile-first strategies with anti-detection
- Global deduplication across all sources
- Resume/checkpoint system
- Quota-based collection per source

Usage:
    python main.py                    # Run all active searches with scraper pool
    python main.py --search "name"    # Run specific search
    python main.py --workers 6        # Override number of workers
"""

import sys
import os
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any
import argparse

# Add src directory to Python path
sys.path.insert(0, str(Path(__file__).parent))

from utils.config_loader import ConfigLoader
from utils.logger import setup_logging
from core.scraper_pool_manager import ScraperPoolManager
from core.resume_manager import ResumeManager

class SMBScraper:
    """
    🚀 COMPLETE ARCHITECTURE OVERHAUL

    New SMB Scraper with Scraper Pool Architecture
    - Parallel worker execution across multiple search engines
    - Real-time export and deduplication
    - Deep crawl with click-through
    - Mobile-first strategies
    """

    def __init__(self, config_dir: str = "config/", resume_mode: str = "clean", max_workers: int = None):
        """
        Initialize the NEW SMB Scraper with Pool Architecture

        Args:
            config_dir: Directory containing configuration files
            resume_mode: Resume mode ('resume', 'fresh', 'clean')
            max_workers: Override number of parallel workers
        """
        print("🚀 Initializing SMB Scraper Pool...")
        self.resume_mode = resume_mode

        # Load configuration
        self.config_loader = ConfigLoader(config_dir)
        self.config = self.config_loader.load_all_configs()

        # Override worker count if specified
        if max_workers:
            if 'scraper_pool' not in self.config:
                self.config['scraper_pool'] = {}
            self.config['scraper_pool']['max_concurrent_workers'] = max_workers

        # Set up logging
        self.logger = setup_logging(self.config)

        # 🔄 Initialize resume manager
        self.resume_manager = ResumeManager(logger=self.logger)

        # 🚀 Initialize the NEW Scraper Pool Manager
        self.pool_manager = ScraperPoolManager(self.config, self.logger)

        # Session tracking
        self.session_start_time = datetime.now()

        self.logger.info("🚀 NEW SMB Scraper Pool initialized successfully")
        self.logger.info(f"🔄 Resume mode: {self.resume_mode}")

        # Log pool configuration
        pool_config = self.config.get('scraper_pool', {})
        max_workers = pool_config.get('max_concurrent_workers', 4)
        self.logger.info(f"🎯 Scraper Pool: {max_workers} parallel workers")

    def run_auto_mode(self):
        """
        🚀 NEW POOL EXECUTION - runs all active searches using Scraper Pool

        Features:
        - Parallel worker execution
        - Real-time export
        - Global deduplication
        - Deep crawl with click-through
        """
        try:
            print("🚀 Starting NEW SMB Scraper Pool...")
            search_targets = self.config.get('search_targets', [])
            print(f"📋 Loaded {len(search_targets)} search targets")

            # Determine which searches to run based on config
            searches_to_run = self.config_loader.get_active_searches(self.config)

            if not searches_to_run:
                print("❌ No active searches found. Set 'activate: true' in your search_criteria.yaml")
                return

            print(f"🎯 Launching Scraper Pool with {len(searches_to_run)} active searches...")

            # 🚀 RUN THE NEW SCRAPER POOL
            session_results = self.pool_manager.process_search_targets(searches_to_run)

            # Print final results
            self._print_pool_results(session_results)

            print("✅ Scraper Pool execution completed!")

        except Exception as e:
            self.logger.error(f"Error in pool execution: {e}")
            print(f"❌ Error: {e}")
            raise

    def _print_pool_results(self, session_results: Dict[str, Any]):
        """Print comprehensive results from scraper pool execution"""

        print("\n" + "="*60)
        print("🎯 SCRAPER POOL RESULTS")
        print("="*60)

        # Session summary
        summary = session_results.get('session_summary', {})
        print(f"📊 Total businesses found: {summary.get('total_businesses_found', 0)}")
        print(f"🔄 Unique businesses: {summary.get('unique_businesses', 0)}")
        print(f"📋 Keywords processed: {summary.get('keywords_processed', 0)}")
        print(f"❌ Total errors: {summary.get('total_errors', 0)}")

        # Worker performance
        worker_stats = session_results.get('worker_performance', {})
        if worker_stats:
            print(f"\n🔧 WORKER PERFORMANCE:")
            for worker_type, stats in worker_stats.items():
                businesses_found = stats.get('businesses_found', 0)
                keywords_processed = stats.get('keywords_processed', 0)
                quota_achieved = stats.get('quota_achieved', 0)
                print(f"  {worker_type}: {businesses_found} businesses from {keywords_processed} keywords (quota: {quota_achieved})")

        # Export files
        export_files = session_results.get('export_files', [])
        if export_files:
            print(f"\n📁 EXPORT FILES ({len(export_files)} files):")
            for file_path in export_files[-10:]:  # Show last 10 files
                print(f"  📄 {file_path}")

        # Final consolidated export
        final_export = session_results.get('final_export_path')
        if final_export:
            print(f"\n🎯 FINAL CONSOLIDATED EXPORT:")
            print(f"  📁 {final_export}")

        print("="*60)

    def run_custom_search(self, country: str, city: str, keywords: List[str],
                         category: str = "general") -> Dict[str, Any]:
        """
        🚀 NEW: Run a custom search using the Scraper Pool

        Args:
            country: Country name
            city: City name
            keywords: List of keywords to search for
            category: Business category

        Returns:
            Dictionary with search results and statistics
        """
        # Create custom search config
        search_config = {
            'name': f"custom_{city.lower().replace(' ', '_')}_{category}",
            'activate': True,
            'country': country,
            'city': city,
            'keywords': keywords,
            'exclude': [],
            'category': category
        }

        self.logger.info(f"🚀 Running custom search with Scraper Pool: {city}, {country} - {category}")

        # Run through scraper pool
        session_results = self.pool_manager.process_search_targets([search_config])

        return session_results

    def run_search_by_name(self, search_name: str) -> Dict[str, Any]:
        """
        🚀 NEW: Run a specific search by name using the Scraper Pool

        Args:
            search_name: Name of the search from search_criteria.yaml

        Returns:
            Dictionary with search results and statistics
        """
        search_targets = self.config.get('search_targets', [])

        # Find the search configuration
        search_config = None
        for target in search_targets:
            if target.get('name') == search_name:
                search_config = target
                break

        if not search_config:
            raise ValueError(f"Search '{search_name}' not found in configuration")

        self.logger.info(f"🚀 Running specific search with Scraper Pool: {search_name}")

        # Run through scraper pool
        session_results = self.pool_manager.process_search_targets([search_config])

        return session_results

    def stop_scraping(self):
        """Stop the scraper pool gracefully"""
        try:
            self.pool_manager.stop_pool()
            print("🛑 Scraper Pool stopped successfully")
        except Exception as e:
            self.logger.error(f"Error stopping scraper pool: {e}")

    def get_pool_statistics(self) -> Dict[str, Any]:
        """Get scraper pool statistics"""
        return {
            'pool_manager': self.pool_manager.stats.__dict__ if hasattr(self.pool_manager, 'stats') else {},
            'session_start_time': self.session_start_time.isoformat()
        }

def parse_arguments():
    """Parse command line arguments for NEW Scraper Pool"""
    parser = argparse.ArgumentParser(
        description="🚀 SMB Web Scraper - NEW SCRAPER POOL ARCHITECTURE",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
🚀 NEW SCRAPER POOL FEATURES:
  - Parallel worker execution (Google, Bing, DuckDuckGo, Maps, Deep Crawl)
  - Real-time CSV export as businesses are found
  - Deep crawl with click-through for complete contact information
  - Mobile-first strategies with anti-detection
  - Global deduplication across all sources

Examples:
  python main.py                                    # Run all active searches with pool
  python main.py --search "Stockholm restaurants"   # Run specific search
  python main.py --workers 6                       # Use 6 parallel workers
  python main.py --format apollo                   # Override output format
        """
    )

    parser.add_argument(
        '--config',
        help='Path to configuration directory (default: config/)',
        default='config/'
    )

    parser.add_argument(
        '--format',
        choices=['instantly', 'apollo', 'custom'],
        help='Override CSV output format'
    )

    parser.add_argument(
        '--workers',
        type=int,
        help='Number of parallel scraper workers (default: 4)'
    )

    parser.add_argument(
        '--search',
        help='Run only a specific search by name'
    )

    parser.add_argument(
        '--auto-resume',
        action='store_true',
        help='Automatically resume from last checkpoint without prompting'
    )

    parser.add_argument(
        '--pool-stats',
        action='store_true',
        help='Show detailed scraper pool statistics'
    )

    return parser.parse_args()

def main():
    """
    🚀 NEW SCRAPER POOL MAIN FUNCTION

    Zero-configuration execution with Scraper Pool Architecture
    - Parallel workers across multiple search engines
    - Real-time export and deduplication
    - Deep crawl with click-through
    """
    try:
        args = parse_arguments()

        print("🚀 SMB Web Scraper - NEW SCRAPER POOL ARCHITECTURE")
        print("="*60)

        # 🔄 INTERACTIVE RESUME PROMPT (unless disabled)
        resume_manager = ResumeManager()
        resume_mode = resume_manager.prompt_resume_options(auto_resume=args.auto_resume)

        # Initialize NEW scraper pool with resume mode
        scraper = SMBScraper(
            config_dir=args.config,
            resume_mode=resume_mode,
            max_workers=args.workers
        )

        if args.search:
            # Run specific search with pool
            print(f"🎯 Running specific search: '{args.search}' with Scraper Pool")
            session_results = scraper.run_search_by_name(args.search)
            scraper._print_pool_results(session_results)
            print(f"✅ Search '{args.search}' completed with Scraper Pool!")
        else:
            # Run auto mode (all active searches) with pool
            scraper.run_auto_mode()

        # Show pool statistics if requested
        if args.pool_stats:
            print("\n🔧 SCRAPER POOL STATISTICS:")
            stats = scraper.get_pool_statistics()
            print(stats)

    except KeyboardInterrupt:
        print("\n⏸️  Scraper Pool interrupted by user")
        try:
            # Attempt graceful shutdown
            if 'scraper' in locals():
                scraper.stop_scraping()
        except:
            pass
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Fatal error in Scraper Pool: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()