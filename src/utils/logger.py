import logging
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, Any
import colorama
from colorama import Fore, Back, Style

colorama.init()

class ColoredFormatter(logging.Formatter):
    """Custom formatter with colors for console output"""

    COLORS = {
        'DEBUG': Fore.BLUE,
        'INFO': Fore.GREEN,
        'WARNING': Fore.YELLOW,
        'ERROR': Fore.RED,
        'CRITICAL': Fore.RED + Back.YELLOW,
    }

    def format(self, record):
        log_color = self.COLORS.get(record.levelname, '')
        record.levelname = f"{log_color}{record.levelname}{Style.RESET_ALL}"
        return super().format(record)

def setup_logging(config: Dict[str, Any]) -> logging.Logger:
    """
    Set up comprehensive logging system

    Args:
        config: Logging configuration from YAML

    Returns:
        Configured logger
    """
    log_config = config.get('global_settings', {}).get('logging', {})

    # Create logs directory
    log_file_path = log_config.get('log_file_path', 'data/logs/scraper.log')
    log_file = Path(log_file_path)
    log_file.parent.mkdir(parents=True, exist_ok=True)

    # Get log levels
    console_level = getattr(logging, log_config.get('console_level', 'INFO').upper())
    file_level = getattr(logging, log_config.get('file_level', 'DEBUG').upper())

    # Create main logger
    logger = logging.getLogger('smb_scraper')
    logger.setLevel(logging.DEBUG)

    # Clear existing handlers
    logger.handlers.clear()

    # Console handler with colors
    if log_config.get('show_progress', True):
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(console_level)

        console_format = ColoredFormatter(
            '%(asctime)s | %(levelname)s | %(name)s | %(message)s',
            datefmt='%H:%M:%S'
        )
        console_handler.setFormatter(console_format)
        logger.addHandler(console_handler)

    # File handler
    if log_config.get('log_to_file', True):
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(file_level)

        file_format = logging.Formatter(
            '%(asctime)s | %(levelname)s | %(name)s | %(funcName)s:%(lineno)d | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)

    # Create separate error log
    error_log_path = log_file.parent / 'errors.log'
    error_handler = logging.FileHandler(error_log_path, encoding='utf-8')
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(file_format)
    logger.addHandler(error_handler)

    # Create progress log
    progress_log_path = log_file.parent / 'progress.log'
    progress_handler = logging.FileHandler(progress_log_path, encoding='utf-8')
    progress_handler.setLevel(logging.INFO)

    progress_format = logging.Formatter(
        '%(asctime)s | %(message)s',
        datefmt='%H:%M:%S'
    )
    progress_handler.setFormatter(progress_format)

    # Add progress logger
    progress_logger = logging.getLogger('smb_scraper.progress')
    progress_logger.addHandler(progress_handler)
    progress_logger.propagate = False

    logger.info("Logging system initialized")
    logger.info(f"Console level: {log_config.get('console_level', 'INFO')}")
    logger.info(f"File level: {log_config.get('file_level', 'DEBUG')}")
    logger.info(f"Log file: {log_file}")

    return logger

class ProgressTracker:
    """
    Progress tracking with real-time updates and logging
    """

    def __init__(self, logger: logging.Logger):
        self.logger = logger
        self.progress_logger = logging.getLogger('smb_scraper.progress')
        self.current_search = None
        self.search_progress = {}
        self.start_time = datetime.now()

    def start_search(self, search_name: str, total_expected: int = 0):
        """
        Start tracking a new search

        Args:
            search_name: Name of the search being started
            total_expected: Expected number of results (optional)
        """
        self.current_search = search_name
        self.search_progress[search_name] = {
            'started_at': datetime.now(),
            'businesses_found': 0,
            'emails_found': 0,
            'errors_encountered': 0,
            'total_expected': total_expected,
            'status': 'running'
        }

        self.logger.info(f"🎯 Started search: {search_name}")
        self.progress_logger.info(f"SEARCH_START | {search_name} | Expected: {total_expected}")

    def update_progress(self, search_name: str, businesses_found: int = None,
                       emails_found: int = None, errors: int = None):
        """
        Update progress for a search

        Args:
            search_name: Name of the search
            businesses_found: Number of businesses found
            emails_found: Number of emails found
            errors: Number of errors encountered
        """
        if search_name not in self.search_progress:
            self.start_search(search_name)

        progress = self.search_progress[search_name]

        if businesses_found is not None:
            progress['businesses_found'] = businesses_found
        if emails_found is not None:
            progress['emails_found'] = emails_found
        if errors is not None:
            progress['errors_encountered'] = errors

        # Calculate email success rate
        email_rate = 0
        if progress['businesses_found'] > 0:
            email_rate = (progress['emails_found'] / progress['businesses_found']) * 100

        # Log progress update
        progress_msg = (f"  ↳ {search_name}: {progress['businesses_found']} businesses, "
                       f"{progress['emails_found']} emails ({email_rate:.0f}% email rate)")

        self.logger.info(progress_msg)
        print(f"{Fore.BLUE}{progress_msg}{Style.RESET_ALL}")

        # Log to progress file
        self.progress_logger.info(
            f"PROGRESS | {search_name} | Businesses: {progress['businesses_found']} | "
            f"Emails: {progress['emails_found']} | Rate: {email_rate:.1f}%"
        )

    def complete_search(self, search_name: str, success: bool = True):
        """
        Mark a search as completed

        Args:
            search_name: Name of the search
            success: Whether the search completed successfully
        """
        if search_name not in self.search_progress:
            return

        progress = self.search_progress[search_name]
        progress['completed_at'] = datetime.now()
        progress['status'] = 'completed' if success else 'failed'

        # Calculate duration
        duration = progress['completed_at'] - progress['started_at']
        duration_minutes = duration.total_seconds() / 60

        # Calculate final stats
        email_rate = 0
        if progress['businesses_found'] > 0:
            email_rate = (progress['emails_found'] / progress['businesses_found']) * 100

        # Log completion
        status_emoji = "✅" if success else "❌"
        completion_msg = (f"{status_emoji} Completed: {search_name} | "
                         f"{progress['businesses_found']} businesses | "
                         f"{progress['emails_found']} emails | "
                         f"{duration_minutes:.1f}m")

        self.logger.info(completion_msg)
        print(f"{Fore.GREEN if success else Fore.RED}{completion_msg}{Style.RESET_ALL}")

        # Log to progress file
        self.progress_logger.info(
            f"SEARCH_COMPLETE | {search_name} | Success: {success} | "
            f"Duration: {duration_minutes:.1f}m | Final Rate: {email_rate:.1f}%"
        )

    def log_error(self, search_name: str, error_msg: str, context: str = ""):
        """
        Log an error for a search

        Args:
            search_name: Name of the search
            error_msg: Error message
            context: Additional context
        """
        if search_name in self.search_progress:
            self.search_progress[search_name]['errors_encountered'] += 1

        error_log = f"❌ Error in {search_name}"
        if context:
            error_log += f" ({context})"
        error_log += f": {error_msg}"

        self.logger.error(error_log)

        # Log to progress file
        self.progress_logger.error(f"ERROR | {search_name} | {context} | {error_msg}")

    def print_session_summary(self):
        """Print a summary of all searches in this session"""
        if not self.search_progress:
            return

        total_duration = (datetime.now() - self.start_time).total_seconds() / 60
        total_businesses = sum(p['businesses_found'] for p in self.search_progress.values())
        total_emails = sum(p['emails_found'] for p in self.search_progress.values())
        total_errors = sum(p['errors_encountered'] for p in self.search_progress.values())

        overall_email_rate = (total_emails / total_businesses * 100) if total_businesses > 0 else 0

        print(f"\n{Fore.CYAN}{'='*60}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}📊 SESSION SUMMARY{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}")

        print(f"🕐 Total Duration: {total_duration:.1f} minutes")
        print(f"🎯 Searches Completed: {len(self.search_progress)}")
        print(f"🏢 Total Businesses: {total_businesses}")
        print(f"📧 Total Emails: {total_emails}")
        print(f"📈 Overall Email Rate: {overall_email_rate:.1f}%")
        print(f"⚠️  Total Errors: {total_errors}")

        print(f"\n{Fore.YELLOW}Individual Search Results:{Style.RESET_ALL}")
        for search_name, progress in self.search_progress.items():
            status_emoji = "✅" if progress['status'] == 'completed' else "❌"
            email_rate = (progress['emails_found'] / progress['businesses_found'] * 100) if progress['businesses_found'] > 0 else 0

            print(f"  {status_emoji} {search_name}: "
                  f"{progress['businesses_found']} businesses, "
                  f"{progress['emails_found']} emails "
                  f"({email_rate:.0f}%)")

        print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")

        # Log summary to file
        self.progress_logger.info(
            f"SESSION_SUMMARY | Duration: {total_duration:.1f}m | "
            f"Searches: {len(self.search_progress)} | "
            f"Businesses: {total_businesses} | "
            f"Emails: {total_emails} | "
            f"Rate: {overall_email_rate:.1f}%"
        )

    def get_current_stats(self) -> Dict[str, Any]:
        """
        Get current session statistics

        Returns:
            Dictionary with current stats
        """
        total_businesses = sum(p['businesses_found'] for p in self.search_progress.values())
        total_emails = sum(p['emails_found'] for p in self.search_progress.values())
        total_errors = sum(p['errors_encountered'] for p in self.search_progress.values())

        return {
            'searches_completed': len([p for p in self.search_progress.values() if p['status'] == 'completed']),
            'searches_failed': len([p for p in self.search_progress.values() if p['status'] == 'failed']),
            'searches_running': len([p for p in self.search_progress.values() if p['status'] == 'running']),
            'total_businesses': total_businesses,
            'total_emails': total_emails,
            'total_errors': total_errors,
            'overall_email_rate': (total_emails / total_businesses * 100) if total_businesses > 0 else 0,
            'session_duration_minutes': (datetime.now() - self.start_time).total_seconds() / 60
        }