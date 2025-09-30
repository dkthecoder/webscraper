#!/usr/bin/env python3
"""
Unified Navigation Mixin
Provides mobile-first navigation strategy for all workers
"""

import time
import random
import logging
from typing import List, Optional
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

class UnifiedNavigationMixin:
    """
    Mixin class providing unified mobile-first navigation for all workers
    """

    def mobile_first_navigation(self, base_url: str, query: str, site_type: str = "search") -> bool:
        """
        Unified mobile-first navigation strategy for all search engines

        Args:
            base_url: Base URL for the search engine
            query: Search query to execute
            site_type: Type of site ("search", "maps", "social")

        Returns:
            True if navigation succeeded, False otherwise
        """

        # Generate mobile-first URL variations
        mobile_urls = self._generate_mobile_urls(base_url, query, site_type)

        for i, url in enumerate(mobile_urls):
            try:
                self.logger.debug(f"🌐 Attempt {i+1}: {url[:100]}...")

                # Navigate to URL
                self.browser.get(url)
                time.sleep(random.uniform(1, 3))

                # Handle consent dialogs immediately
                consent_handled = self._handle_consent_dialog()

                # Check if navigation was successful
                if self._is_navigation_successful():
                    self.logger.debug(f"✅ Navigation successful on attempt {i+1}")
                    return True
                else:
                    self.logger.debug(f"❌ Navigation failed on attempt {i+1}")
                    continue

            except Exception as e:
                self.logger.debug(f"❌ Navigation attempt {i+1} failed: {e}")
                continue

        self.logger.warning(f"🚫 All navigation attempts failed for: {base_url}")
        return False

    def _generate_mobile_urls(self, base_url: str, query: str, site_type: str) -> List[str]:
        """Generate mobile-first URL variations"""
        from urllib.parse import quote_plus, urljoin

        encoded_query = quote_plus(query)
        urls = []

        if site_type == "search":
            # Search engine variations
            if "google.com" in base_url:
                urls = [
                    f"{base_url}?q={encoded_query}&lite=1",           # Google lite
                    f"{base_url}?q={encoded_query}&client=mobile",    # Mobile client
                    f"{base_url}?q={encoded_query}",                  # Standard
                ]
            elif "bing.com" in base_url:
                urls = [
                    f"{base_url}?q={encoded_query}&setmkt=sv-SE&lite=1",  # Bing lite Swedish
                    f"{base_url}?q={encoded_query}&setmkt=sv-SE&mobile=1", # Mobile Swedish
                    f"{base_url}?q={encoded_query}&setmkt=sv-SE",         # Standard Swedish
                    f"{base_url}?q={encoded_query}",                      # Fallback
                ]
            elif "duckduckgo.com" in base_url:
                urls = [
                    f"{base_url}?q={encoded_query}&kl=se-sv&t=h_&ia=web", # DuckDuckGo Swedish
                    f"{base_url}?q={encoded_query}&t=h_&ia=web",          # Standard
                    f"{base_url}?q={encoded_query}",                      # Simple
                ]
            else:
                # Generic search engine
                urls = [
                    f"{base_url}?q={encoded_query}&mobile=1",
                    f"{base_url}?q={encoded_query}",
                ]

        elif site_type == "maps":
            # Maps variations (Google Maps specific)
            urls = [
                f"{base_url}/search/{encoded_query}?lite=1",
                f"{base_url}/search/{encoded_query}?mobile=1",
                f"{base_url}/search/{encoded_query}",
            ]

        return urls

    def _handle_consent_dialog(self) -> bool:
        """Handle consent dialogs with site-specific strategies"""
        try:
            page_source = self.browser.page_source.lower()

            # Check if consent dialog is present
            consent_indicators = [
                'accept cookies', 'accept all', 'cookie consent',
                'cookies', 'privacy', 'we use cookies',
                'i accept', 'agree', 'continue'
            ]

            has_consent = any(indicator in page_source for indicator in consent_indicators)

            if not has_consent:
                return True

            self.logger.debug("🍪 Consent dialog detected - attempting to handle")

            # Site-specific consent handling
            current_url = self.browser.current_url

            if "google.com" in current_url:
                return self._handle_google_consent()
            elif "bing.com" in current_url:
                return self._handle_bing_consent()
            elif "duckduckgo.com" in current_url:
                return self._handle_duckduckgo_consent()
            else:
                return self._handle_generic_consent()

        except Exception as e:
            self.logger.debug(f"❌ Consent handling failed: {e}")
            return True  # Continue anyway

    def _handle_google_consent(self) -> bool:
        """Handle Google-specific consent dialogs"""
        consent_selectors = [
            'button[jsname="b3VHJd"]',  # Google consent accept
            '#L2AGLb',                  # Alternative Google consent
            'button[aria-label*="Accept"]',
            'button:contains("Accept all")',
            'button:contains("I agree")',
        ]

        return self._try_consent_selectors(consent_selectors, "Google")

    def _handle_bing_consent(self) -> bool:
        """Handle Bing-specific consent dialogs"""
        consent_selectors = [
            'button[id*="accept"]',
            'button[id*="bnp_btn_accept"]',
            '#bnp_btn_accept',
            'button[class*="accept"]',
            'button:contains("Accept")',
            'button:contains("I accept")',
        ]

        return self._try_consent_selectors(consent_selectors, "Bing")

    def _handle_duckduckgo_consent(self) -> bool:
        """Handle DuckDuckGo-specific consent dialogs"""
        consent_selectors = [
            'button[id*="accept"]',
            '.consent-accept',
            'button:contains("Accept")',
            'button:contains("I accept")',
        ]

        return self._try_consent_selectors(consent_selectors, "DuckDuckGo")

    def _handle_generic_consent(self) -> bool:
        """Handle generic consent dialogs"""
        consent_selectors = [
            'button[id*="accept"]',
            'button[class*="accept"]',
            '.consent-accept',
            '.cookie-accept',
            'button:contains("Accept")',
            'button:contains("Agree")',
            'button:contains("Continue")',
        ]

        return self._try_consent_selectors(consent_selectors, "Generic")

    def _try_consent_selectors(self, selectors: List[str], site_name: str) -> bool:
        """Try multiple consent selectors"""
        for selector in selectors:
            try:
                if ':contains(' in selector:
                    # Handle text-based selectors
                    text = selector.split(':contains("')[1].split('")')[0]
                    buttons = self.browser.find_elements(By.TAG_NAME, 'button')
                    for button in buttons:
                        if text.lower() in button.text.lower() and button.is_displayed():
                            if self.click_element_safely(button):
                                time.sleep(2)
                                self.logger.debug(f"✅ {site_name} consent accepted with text: {text}")
                                return True
                else:
                    # Regular CSS selector
                    try:
                        button = WebDriverWait(self.browser, 3).until(
                            EC.element_to_be_clickable((By.CSS_SELECTOR, selector))
                        )
                        if self.click_element_safely(button):
                            time.sleep(2)
                            self.logger.debug(f"✅ {site_name} consent accepted with selector: {selector}")
                            return True
                    except:
                        continue

            except Exception as e:
                self.logger.debug(f"{site_name} consent selector failed {selector}: {e}")
                continue

        # Fallback: try Enter key
        try:
            from selenium.webdriver.common.keys import Keys
            self.browser.find_element(By.TAG_NAME, 'body').send_keys(Keys.ENTER)
            time.sleep(2)
            self.logger.debug(f"✅ {site_name} consent: tried Enter key fallback")
            return True
        except:
            pass

        self.logger.debug(f"⚠️ {site_name} consent handling failed - continuing anyway")
        return True  # Continue anyway

    def _is_navigation_successful(self) -> bool:
        """Check if navigation was successful"""
        try:
            # Check for common blocking indicators
            page_text = self.browser.page_source.lower()

            blocking_patterns = [
                'captcha', 'access denied', 'rate limit',
                'too many requests', 'blocked', 'forbidden'
            ]

            # If we find blocking patterns, navigation failed
            for pattern in blocking_patterns:
                if pattern in page_text:
                    return False

            # Check if page loaded properly
            try:
                # Wait for body element to be present
                WebDriverWait(self.browser, 5).until(
                    EC.presence_of_element_located((By.TAG_NAME, 'body'))
                )
                return True
            except:
                return False

        except Exception as e:
            self.logger.debug(f"❌ Navigation success check failed: {e}")
            return False

    def safe_navigate(self, url: str) -> bool:
        """
        Safe navigation with consent handling

        Args:
            url: URL to navigate to

        Returns:
            True if navigation successful, False otherwise
        """
        try:
            self.browser.get(url)
            time.sleep(random.uniform(1, 3))

            # Handle consent
            self._handle_consent_dialog()

            # Check success
            return self._is_navigation_successful()

        except Exception as e:
            self.logger.debug(f"❌ Safe navigation failed for {url}: {e}")
            return False