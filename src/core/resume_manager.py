import json
import os
from typing import Dict, Any, Optional, List
from pathlib import Path
from datetime import datetime
import logging


class ResumeManager:
    """
    Interactive resume/checkpoint system for large scraping sessions

    Features:
    - Session progress tracking
    - Interactive prompts for resume options
    - Keyword-level checkpointing (configurable granularity)
    - User choice between resume/fresh/clean starts
    - Progress visualization
    """

    def __init__(self, data_dir: str = "data/state", logger: logging.Logger = None):
        self.logger = logger or logging.getLogger(__name__)
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # State files
        self.session_file = self.data_dir / "current_session.json"
        self.progress_file = self.data_dir / "search_progress.json"
        self.completed_keywords_file = self.data_dir / "completed_keywords.json"

    def prompt_resume_options(self, auto_resume: bool = False) -> str:
        """
        Interactive prompt for resume options

        Args:
            auto_resume: Skip prompt and auto-resume if True

        Returns:
            Choice: 'resume', 'fresh', or 'clean'
        """
        if auto_resume:
            if self.has_previous_session():
                self.logger.info("🔄 Auto-resuming from previous session")
                return "resume"
            else:
                self.logger.info("🚀 No previous session found, starting fresh")
                return "clean"

        # Check if previous session exists
        if self.has_previous_session():
            session_info = self.get_session_info()

            print("\n" + "="*60)
            print("🔄 PREVIOUS SCRAPING SESSION DETECTED")
            print("="*60)
            print(f"📅 Last run: {session_info.get('last_run', 'Unknown')}")
            print(f"📊 Progress: {session_info.get('completion_percentage', 0):.1f}% complete")
            print(f"🎯 Search: {session_info.get('search_name', 'Unknown')}")
            print(f"📍 City: {session_info.get('city', 'Unknown')}")
            print(f"🏢 Businesses found: {session_info.get('business_count', 0)}")
            print(f"🔤 Keywords completed: {session_info.get('keywords_completed', 0)}/{session_info.get('total_keywords', 0)}")

            if session_info.get('last_error'):
                print(f"⚠️  Last error: {session_info.get('last_error')}")

            print("\n📋 RESUME OPTIONS:")
            print("1. 📤 RESUME - Continue exactly where you left off")
            print("   • Skip already-completed keywords")
            print("   • Avoid re-scraping found businesses")
            print("   • Fastest option for large searches")
            print()
            print("2. 🔄 FRESH - Start over but skip duplicates")
            print("   • Re-run all keywords from beginning")
            print("   • Skip businesses already found globally")
            print("   • Good if you want to catch missed results")
            print()
            print("3. 🧹 CLEAN - Complete restart")
            print("   • Ignore all previous data")
            print("   • May find some duplicates")
            print("   • Use if you want completely fresh results")
            print("\n" + "="*60)

            while True:
                choice = input("Enter choice (1-3) or press Enter for RESUME: ").strip()

                if choice == "" or choice == "1":
                    print("✅ Selected: RESUME - Continuing from checkpoint")
                    return "resume"
                elif choice == "2":
                    print("✅ Selected: FRESH - Starting over with duplicate filtering")
                    return "fresh"
                elif choice == "3":
                    print("✅ Selected: CLEAN - Complete restart")
                    return "clean"
                else:
                    print("❌ Invalid choice. Please enter 1, 2, 3, or press Enter for default.")

        else:
            print("\n🚀 Starting fresh scraping session...")
            return "clean"

    def has_previous_session(self) -> bool:
        """Check if previous session data exists"""
        return (self.session_file.exists() and
                self.progress_file.exists() and
                self.completed_keywords_file.exists())

    def get_session_info(self) -> Dict[str, Any]:
        """Get information about previous session"""
        info = {
            'last_run': 'Unknown',
            'completion_percentage': 0.0,
            'search_name': 'Unknown',
            'city': 'Unknown',
            'business_count': 0,
            'keywords_completed': 0,
            'total_keywords': 0,
            'last_error': None
        }

        try:
            # Load session info
            if self.session_file.exists():
                with open(self.session_file, 'r', encoding='utf-8') as f:
                    session_data = json.load(f)
                    info.update({
                        'last_run': session_data.get('last_updated', 'Unknown'),
                        'search_name': session_data.get('search_name', 'Unknown'),
                        'city': session_data.get('city', 'Unknown'),
                        'business_count': session_data.get('businesses_found', 0),
                        'last_error': session_data.get('last_error')
                    })

            # Load progress info
            if self.progress_file.exists():
                with open(self.progress_file, 'r', encoding='utf-8') as f:
                    progress_data = json.load(f)
                    info.update({
                        'keywords_completed': progress_data.get('keywords_completed', 0),
                        'total_keywords': progress_data.get('total_keywords', 0)
                    })

                    if info['total_keywords'] > 0:
                        info['completion_percentage'] = (info['keywords_completed'] / info['total_keywords']) * 100

        except Exception as e:
            self.logger.warning(f"Error reading session info: {e}")

        return info

    def initialize_session(self, search_name: str, city: str, keywords: List[str], mode: str = "resume"):
        """Initialize or resume a scraping session"""

        if mode == "clean":
            self.clear_session_data()

        # Create or update session file
        session_data = {
            'search_name': search_name,
            'city': city,
            'mode': mode,
            'started': datetime.now().isoformat(),
            'last_updated': datetime.now().isoformat(),
            'businesses_found': 0,
            'status': 'running'
        }

        with open(self.session_file, 'w', encoding='utf-8') as f:
            json.dump(session_data, f, indent=2, ensure_ascii=False)

        # Initialize or update progress
        if mode == "resume" and self.progress_file.exists():
            # Keep existing progress
            self.logger.info("📂 Resuming from existing progress")
        else:
            # Fresh progress tracking
            progress_data = {
                'total_keywords': len(keywords),
                'keywords_completed': 0,
                'current_keyword_index': 0,
                'last_checkpoint': datetime.now().isoformat()
            }

            with open(self.progress_file, 'w', encoding='utf-8') as f:
                json.dump(progress_data, f, indent=2, ensure_ascii=False)

        # Initialize completed keywords
        if mode == "resume" and self.completed_keywords_file.exists():
            self.logger.info("📋 Using existing completed keywords list")
        else:
            # Fresh keywords tracking
            with open(self.completed_keywords_file, 'w', encoding='utf-8') as f:
                json.dump([], f, indent=2, ensure_ascii=False)

        self.logger.info(f"🎯 Session initialized: {search_name} in {city} (mode: {mode})")

    def get_remaining_keywords(self, all_keywords: List[str]) -> List[str]:
        """Get list of keywords that still need to be processed"""
        try:
            if self.completed_keywords_file.exists():
                with open(self.completed_keywords_file, 'r', encoding='utf-8') as f:
                    completed = json.load(f)
                    remaining = [kw for kw in all_keywords if kw not in completed]
                    self.logger.info(f"📋 Resume: {len(remaining)}/{len(all_keywords)} keywords remaining")
                    return remaining
            else:
                return all_keywords
        except Exception as e:
            self.logger.warning(f"Error reading completed keywords: {e}")
            return all_keywords

    def mark_keyword_completed(self, keyword: str, businesses_found: int = 0):
        """Mark a keyword as completed"""
        try:
            # Update completed keywords
            completed_keywords = []
            if self.completed_keywords_file.exists():
                with open(self.completed_keywords_file, 'r', encoding='utf-8') as f:
                    completed_keywords = json.load(f)

            if keyword not in completed_keywords:
                completed_keywords.append(keyword)
                with open(self.completed_keywords_file, 'w', encoding='utf-8') as f:
                    json.dump(completed_keywords, f, indent=2, ensure_ascii=False)

            # Update progress
            if self.progress_file.exists():
                with open(self.progress_file, 'r', encoding='utf-8') as f:
                    progress = json.load(f)

                progress['keywords_completed'] = len(completed_keywords)
                progress['last_checkpoint'] = datetime.now().isoformat()

                with open(self.progress_file, 'w', encoding='utf-8') as f:
                    json.dump(progress, f, indent=2, ensure_ascii=False)

            # Update session
            if self.session_file.exists():
                with open(self.session_file, 'r', encoding='utf-8') as f:
                    session = json.load(f)

                session['last_updated'] = datetime.now().isoformat()
                session['businesses_found'] = session.get('businesses_found', 0) + businesses_found

                with open(self.session_file, 'w', encoding='utf-8') as f:
                    json.dump(session, f, indent=2, ensure_ascii=False)

            self.logger.info(f"✅ Keyword completed: '{keyword}' ({businesses_found} businesses)")

        except Exception as e:
            self.logger.error(f"Error marking keyword completed: {e}")

    def update_session_status(self, status: str, error: str = None):
        """Update session status"""
        try:
            if self.session_file.exists():
                with open(self.session_file, 'r', encoding='utf-8') as f:
                    session = json.load(f)

                session['status'] = status
                session['last_updated'] = datetime.now().isoformat()
                if error:
                    session['last_error'] = error

                with open(self.session_file, 'w', encoding='utf-8') as f:
                    json.dump(session, f, indent=2, ensure_ascii=False)

        except Exception as e:
            self.logger.error(f"Error updating session status: {e}")

    def clear_session_data(self):
        """Clear all session data for fresh start"""
        for file_path in [self.session_file, self.progress_file, self.completed_keywords_file]:
            if file_path.exists():
                file_path.unlink()
        self.logger.info("🧹 Session data cleared")

    def get_progress_percentage(self) -> float:
        """Get current progress percentage"""
        try:
            if self.progress_file.exists():
                with open(self.progress_file, 'r', encoding='utf-8') as f:
                    progress = json.load(f)
                    total = progress.get('total_keywords', 0)
                    completed = progress.get('keywords_completed', 0)
                    return (completed / total * 100) if total > 0 else 0.0
        except:
            return 0.0