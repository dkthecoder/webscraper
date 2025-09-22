#!/usr/bin/env python3
"""
Unified Browser Manager
Handles browser creation, management, and cleanup for all workers
"""

import time
import random
from typing import Dict, Any, Optional
from selenium import webdriver
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException
import undetected_chromedriver as uc
import logging

class BrowserManager:
    """
    Unified browser management for all scraper workers

    Features:
    - Browser pool with reuse
    - Anti-detection configurations
    - Swedish localization
    - Mobile-first strategies
    - Automatic cleanup
    """

    def __init__(self, config: Dict[str, Any], logger: logging.Logger = None):
        self.config = config
        self.logger = logger or logging.getLogger(__name__)

        # Browser pool
        self.browser_pool = {}
        self.browser_configs = self._load_browser_configs()

        self.logger.info("🌐 BrowserManager initialized")

    def _load_browser_configs(self) -> Dict[str, Any]:
        """Load browser configuration settings"""
        return {
            'user_agents': [
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            ],
            'languages': ['sv-SE', 'sv', 'en-US', 'en'],
            'viewport_sizes': [
                (1920, 1080),
                (1366, 768),
                (1536, 864),
                (1440, 900)
            ],
            'mobile_user_agents': [
                'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',
                'Mozilla/5.0 (Linux; Android 13; SM-G998B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
            ]
        }

    def get_browser(self, worker_type: str, prefer_mobile: bool = False) -> webdriver.Firefox:
        """
        Get a browser instance for a worker

        Args:
            worker_type: Type of worker requesting browser
            prefer_mobile: Whether to use mobile user agent

        Returns:
            Configured webdriver instance
        """

        # Check if we have a browser for this worker
        if worker_type in self.browser_pool:
            browser = self.browser_pool[worker_type]
            if self._is_browser_healthy(browser):
                self.logger.debug(f"♻️ Reusing browser for {worker_type}")
                return browser
            else:
                self.logger.info(f"🔄 Browser unhealthy for {worker_type}, creating new one")
                self._cleanup_browser(worker_type)

        # Create new browser
        browser = self._create_browser(worker_type, prefer_mobile)
        self.browser_pool[worker_type] = browser

        self.logger.info(f"🌐 Created new browser for {worker_type}")
        return browser

    def _create_browser(self, worker_type: str, prefer_mobile: bool = False) -> webdriver.Firefox:
        """Create a new browser instance with anti-detection"""

        try:
            # Firefox options with anti-detection
            options = Options()

            # Basic anti-detection
            options.add_argument('--disable-blink-features=AutomationControlled')
            options.add_argument('--disable-extensions')
            options.add_argument('--no-sandbox')
            options.add_argument('--disable-dev-shm-usage')
            options.add_argument('--disable-gpu')

            # Swedish localization
            options.set_preference('intl.accept_languages', 'sv-SE,sv,en-US,en')
            options.set_preference('geo.enabled', True)
            options.set_preference('geo.prompt.testing', True)
            options.set_preference('geo.prompt.testing.allow', True)

            # Anti-detection preferences
            options.set_preference('dom.webdriver.enabled', False)
            options.set_preference('useAutomationExtension', False)
            options.set_preference('general.platform.override', 'MacIntel')

            # User agent rotation
            if prefer_mobile:
                user_agent = random.choice(self.browser_configs['mobile_user_agents'])
            else:
                user_agent = random.choice(self.browser_configs['user_agents'])

            options.set_preference('general.useragent.override', user_agent)

            # Viewport randomization
            width, height = random.choice(self.browser_configs['viewport_sizes'])
            options.add_argument(f'--width={width}')
            options.add_argument(f'--height={height}')

            # Create driver
            driver = webdriver.Firefox(options=options)

            # Set window size
            driver.set_window_size(width, height)

            # Additional stealth measures
            driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

            self.logger.debug(f"🎭 Browser created with user agent: {user_agent[:50]}...")

            return driver

        except Exception as e:
            self.logger.error(f"❌ Failed to create browser for {worker_type}: {e}")
            raise

    def _is_browser_healthy(self, browser) -> bool:
        """Check if browser is still functional"""
        try:
            # Simple health check
            browser.current_url
            return True
        except:
            return False

    def mobile_first_navigation(self, browser, urls: list, timeout_per_url: int = 30) -> Optional[str]:
        """
        Navigate using mobile-first strategy with fallbacks

        Args:
            browser: WebDriver instance
            urls: List of URLs to try in order [mobile, lite, full]
            timeout_per_url: Timeout for each URL attempt

        Returns:
            Successful URL or None
        """

        for i, url in enumerate(urls):
            url_type = ["📱 MOBILE", "⚡ LITE", "🖥️ FULL"][i] if i < 3 else f"🔗 URL{i+1}"

            try:
                self.logger.info(f"{url_type} attempt: {url}")

                start_time = time.time()
                browser.get(url)

                # Wait for page load
                WebDriverWait(browser, timeout_per_url).until(
                    lambda driver: driver.execute_script("return document.readyState") == "complete"
                )

                # Check for common blocking patterns
                page_text = browser.page_source.lower()

                # Success indicators
                if self._is_page_successful(page_text, url):
                    load_time = time.time() - start_time
                    self.logger.info(f"✅ {url_type} SUCCESS in {load_time:.1f}s: {url}")
                    return url
                else:
                    self.logger.warning(f"❌ {url_type} failed validation: {url}")

            except TimeoutException:
                self.logger.warning(f"⏰ {url_type} timeout: {url}")
                continue
            except Exception as e:
                self.logger.warning(f"❌ {url_type} error: {e}")
                continue

            # Delay between attempts
            time.sleep(random.uniform(1, 3))

        self.logger.error(f"🚫 All URL attempts failed for {urls}")
        return None

    def _is_page_successful(self, page_text: str, url: str) -> bool:
        """Check if page loaded successfully"""

        # Failure indicators
        failure_patterns = [
            'before you continue',
            'innan du fortsätter',
            'captcha',
            'blocked',
            'access denied',
            'logga in',
            'sign in',
            'sorry',
            'error 403',
            'error 404',
            'error 500'
        ]

        for pattern in failure_patterns:
            if pattern in page_text:
                return False

        # Success indicators for different types
        if 'maps' in url:
            success_patterns = ['search-results', 'place', 'business', 'restaurant']
        else:
            success_patterns = ['search', 'results', 'google', 'bing', 'duckduckgo']

        return any(pattern in page_text for pattern in success_patterns)

    def handle_consent_pages(self, browser) -> bool:
        """
        Handle various consent and blocking pages

        Returns:
            True if consent handled, False otherwise
        """

        try:
            page_text = browser.page_source.lower()

            # Google consent (Swedish)
            if 'innan du fortsätter' in page_text:
                self.logger.warning("🍪 Google consent detected: 'innan du fortsätter'")
                return self._handle_google_consent(browser)

            # Google login
            if 'logga in' in page_text:
                self.logger.warning("🚨 Google login detected: 'logga in'")
                return self._handle_google_login(browser)

            # General GDPR consent
            if any(pattern in page_text for pattern in ['accept cookies', 'accept all', 'godkänn alla']):
                return self._handle_generic_consent(browser)

            return True

        except Exception as e:
            self.logger.error(f"❌ Error handling consent: {e}")
            return False

    def _handle_google_consent(self, browser) -> bool:
        """Handle Google consent page"""
        try:
            self.logger.info("🔄 Attempting Google consent bypass...")

            # Try Swedish consent button
            button_selectors = [
                'button[jsname="b3VHJd"]',  # Primary Swedish consent button
                'button:contains("Godkänn alla")',
                'button:contains("Accept all")',
                '[data-ved] button',
                'form button[type="submit"]'
            ]

            for selector in button_selectors:
                try:
                    button = WebDriverWait(browser, 5).until(
                        EC.element_to_be_clickable((By.CSS_SELECTOR, selector))
                    )
                    button.click()
                    time.sleep(2)
                    self.logger.info(f"✅ Consent bypass successful - clicked: {selector}")
                    return True
                except:
                    continue

            return False

        except Exception as e:
            self.logger.error(f"❌ Google consent bypass failed: {e}")
            return False

    def _handle_google_login(self, browser) -> bool:
        """Handle Google login page"""
        try:
            self.logger.info("🔄 Attempting Google login bypass...")

            # Try to navigate directly to search
            current_url = browser.current_url
            if 'accounts.google' in current_url:
                # Go directly to Google search
                browser.get('https://www.google.se/search?q=test')
                time.sleep(3)

                # Check if we bypassed login
                if 'accounts.google' not in browser.current_url:
                    self.logger.info("✅ Bypass successful - direct search navigation")
                    return True

            return False

        except Exception as e:
            self.logger.error(f"❌ Google login bypass failed: {e}")
            return False

    def _handle_generic_consent(self, browser) -> bool:
        """Handle generic GDPR consent"""
        try:
            # Common consent button patterns
            consent_selectors = [
                'button:contains("Accept")',
                'button:contains("Godkänn")',
                'button:contains("OK")',
                '[data-consent="accept"]',
                '.consent-accept',
                '#accept-cookies'
            ]

            for selector in consent_selectors:
                try:
                    button = browser.find_element(By.CSS_SELECTOR, selector)
                    button.click()
                    time.sleep(1)
                    return True
                except:
                    continue

            return True  # Continue anyway

        except:
            return True

    def _cleanup_browser(self, worker_type: str):
        """Clean up browser for specific worker"""
        if worker_type in self.browser_pool:
            try:
                self.browser_pool[worker_type].quit()
            except:
                pass
            del self.browser_pool[worker_type]

    def cleanup_all(self):
        """Clean up all browsers"""
        self.logger.info("🧹 Cleaning up all browsers...")

        for worker_type in list(self.browser_pool.keys()):
            self._cleanup_browser(worker_type)

        self.browser_pool.clear()
        self.logger.info("✅ All browsers cleaned up")