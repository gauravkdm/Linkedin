#!/usr/bin/env python3
"""
LinkedIn Post Scraper
Scrapes details from a LinkedIn post including author, content, and job information.
"""

import sys
import re
import json
import os
import shutil
from typing import Dict, Optional
from urllib.parse import urlparse, parse_qs

try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.chrome.options import Options
    from selenium.common.exceptions import TimeoutException, NoSuchElementException
except ImportError:
    print("Error: selenium is not installed. Install it using: pip install selenium")
    sys.exit(1)

try:
    from bs4 import BeautifulSoup
except ImportError:
    print("Error: beautifulsoup4 is not installed. Install it using: pip install beautifulsoup4")
    sys.exit(1)

try:
    from dotenv import load_dotenv
    # Load environment variables from .env file
    load_dotenv()
except ImportError:
    print("Warning: python-dotenv is not installed. Install it using: pip install python-dotenv")
    print("Continuing without .env file support...")


class LinkedInPostScraper:
    """Scraper for LinkedIn post details."""
    
    def __init__(self, headless: bool = False, email: Optional[str] = None, password: Optional[str] = None, 
                 remote_debugging_port: Optional[int] = None):
        """
        Initialize the scraper.
        
        Args:
            headless: Run browser in headless mode (default: False)
            email: LinkedIn email for login (optional)
            password: LinkedIn password for login (optional)
            remote_debugging_port: Port for remote debugging to connect to existing browser (optional)
        """
        self.headless = headless
        self.driver = None
        self.email = email
        self.password = password
        self.remote_debugging_port = remote_debugging_port
    
    def find_chromium_binary(self):
        """Find Chromium browser executable."""
        possible_paths = [
            '/usr/bin/chromium',
            '/usr/bin/chromium-browser',
            '/usr/bin/google-chrome',  # Some systems have Chromium as google-chrome
            '/snap/bin/chromium',
            '/snap/bin/chromium-browser',
            '/opt/google/chrome/chrome',  # Google Chrome (Chromium-based)
            os.path.expanduser('~/.local/share/chromium/chromium'),
            '/Applications/Chromium.app/Contents/MacOS/Chromium',  # macOS
            'C:\\Program Files\\Chromium\\Application\\chromium.exe',  # Windows
            'C:\\Program Files (x86)\\Chromium\\Application\\chromium.exe',  # Windows
        ]
        
        for path in possible_paths:
            if os.path.exists(path):
                return path
        
        # Try to find using which/where command
        chromium_path = shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome')
        if chromium_path:
            return chromium_path
        
        return None
    
    def find_chromium_profile(self):
        """Find Chromium user profile directory to reuse existing session."""
        home_dir = os.path.expanduser('~')
        
        # Possible profile locations (check snap first as it's common)
        profile_paths = [
            # Snap Chromium (most common on Ubuntu) - check both common and current
            os.path.join(home_dir, 'snap', 'chromium', 'common', 'chromium', 'Default'),
            os.path.join(home_dir, 'snap', 'chromium', 'current', '.config', 'chromium', 'Default'),
            # Also check snap config directory
            os.path.join(home_dir, 'snap', 'chromium', 'common', 'chromium'),
            os.path.join(home_dir, 'snap', 'chromium', 'current', '.config', 'chromium'),
            # Regular Chromium
            os.path.join(home_dir, '.config', 'chromium', 'Default'),
            os.path.join(home_dir, '.config', 'chromium'),
            # Alternative locations
            os.path.join(home_dir, '.local', 'share', 'chromium', 'Default'),
            os.path.join(home_dir, '.local', 'share', 'chromium'),
        ]
        
        for profile_path in profile_paths:
            if os.path.exists(profile_path):
                # Check if it's a directory or if we need to go up one level
                if os.path.isdir(profile_path):
                    # If it's the Default profile, return parent directory and profile name
                    if profile_path.endswith('Default'):
                        return (os.path.dirname(profile_path), 'Default')
                    # If it's the config directory, look for Default inside
                    elif os.path.exists(os.path.join(profile_path, 'Default')):
                        return (profile_path, 'Default')
                    else:
                        # Try to find any profile directory
                        try:
                            profiles = [d for d in os.listdir(profile_path) 
                                      if os.path.isdir(os.path.join(profile_path, d)) and 
                                      (d.startswith('Profile') or d == 'Default')]
                            if profiles:
                                # Prefer Default profile if available
                                if 'Default' in profiles:
                                    return (profile_path, 'Default')
                                return (profile_path, profiles[0])
                        except Exception:
                            pass
        
        return None
        
    def setup_driver(self):
        """Setup Selenium WebDriver with Chromium browser using existing profile."""
        # If remote debugging port is provided, connect to existing browser
        if self.remote_debugging_port:
            try:
                from selenium.webdriver.chrome.service import Service
                chrome_options = Options()
                chrome_options.add_experimental_option("debuggerAddress", f"127.0.0.1:{self.remote_debugging_port}")
                print(f"✓ Connecting to existing Chromium via remote debugging on port {self.remote_debugging_port}")
                self.driver = webdriver.Chrome(options=chrome_options)
                return
            except Exception as e:
                print(f"⚠ Could not connect to existing browser on port {self.remote_debugging_port}: {e}")
                print("  Falling back to new browser instance...")
        
        chrome_options = Options()
        if self.headless:
            chrome_options.add_argument('--headless')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-blink-features=AutomationControlled')
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option('useAutomationExtension', False)
        chrome_options.add_argument('user-agent=Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
        
        # Find and use Chromium browser
        chromium_binary = self.find_chromium_binary()
        if chromium_binary:
            chrome_options.binary_location = chromium_binary
            print(f"✓ Using Chromium browser: {chromium_binary}")
        else:
            print("⚠ Chromium not found in common locations, using system default Chrome/Chromium")
            print("  If you have Chromium installed, make sure it's in your PATH")
        
        # Find and use existing Chromium profile to maintain login session
        profile_info = self.find_chromium_profile()
        if profile_info:
            user_data_dir, profile_dir = profile_info
            chrome_options.add_argument(f'--user-data-dir={user_data_dir}')
            chrome_options.add_argument(f'--profile-directory={profile_dir}')
            print(f"✓ Using existing Chromium profile: {os.path.join(user_data_dir, profile_dir)}")
            print("  This will reuse your logged-in LinkedIn session")
            print("  Note: Close Chromium first if you get a 'profile locked' error")
        else:
            print("⚠ Could not find existing Chromium profile")
            print("  A new browser window will be opened (you may need to login)")
        
        try:
            self.driver = webdriver.Chrome(options=chrome_options)
            self.driver.maximize_window()
        except Exception as e:
            error_msg = str(e).lower()
            if "profile" in error_msg or "locked" in error_msg or "already in use" in error_msg:
                print(f"\n⚠ Error: Chromium profile is locked (Chromium is likely already running)")
                print("\nSolutions:")
                print("1. Close all Chromium windows and try again")
                print("2. Or, start Chromium with remote debugging enabled:")
                print("   chromium --remote-debugging-port=9222 --user-data-dir=/tmp/chromium-debug")
                print("   Then modify the script to connect to it")
                print("\nTrying without profile (new window will open)...")
                # Retry without profile
                chrome_options_no_profile = Options()
                if self.headless:
                    chrome_options_no_profile.add_argument('--headless')
                chrome_options_no_profile.add_argument('--no-sandbox')
                chrome_options_no_profile.add_argument('--disable-dev-shm-usage')
                chrome_options_no_profile.add_argument('--disable-blink-features=AutomationControlled')
                chrome_options_no_profile.add_experimental_option("excludeSwitches", ["enable-automation"])
                chrome_options_no_profile.add_experimental_option('useAutomationExtension', False)
                if chromium_binary:
                    chrome_options_no_profile.binary_location = chromium_binary
                try:
                    self.driver = webdriver.Chrome(options=chrome_options_no_profile)
                    self.driver.maximize_window()
                    print("✓ Opened new Chromium window (you may need to login)")
                except Exception as e2:
                    print(f"\nError setting up Chromium driver: {e2}")
                    print("\nTroubleshooting:")
                    print("1. Make sure ChromeDriver is installed and matches your Chromium version")
                    print("2. Install ChromeDriver using:")
                    print("   pip install webdriver-manager")
                    print("   or")
                    print("   sudo apt-get install chromium-chromedriver  # Ubuntu/Debian")
                    sys.exit(1)
            else:
                print(f"Error setting up Chromium driver: {e}")
                print("\nTroubleshooting:")
                print("1. Make sure ChromeDriver is installed and matches your Chromium version")
                print("2. Close all Chromium windows and try again")
                print("3. Install ChromeDriver using:")
                print("   pip install webdriver-manager")
                print("   or")
                print("   sudo apt-get install chromium-chromedriver  # Ubuntu/Debian")
                sys.exit(1)
    
    def login_linkedin(self) -> bool:
        """
        Login to LinkedIn if credentials are provided.
        
        Returns:
            True if login successful, False otherwise
        """
        if not self.email or not self.password:
            return False
        
        try:
            import time
            print("Attempting to log in to LinkedIn...")
            self.driver.get("https://www.linkedin.com/login")
            time.sleep(3)
            
            # Find and fill email
            try:
                email_field = WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.ID, "username"))
                )
                email_field.clear()
                email_field.send_keys(self.email)
                print("✓ Email entered")
            except TimeoutException:
                print("⚠ Could not find email field")
                return False
            
            # Find and fill password
            try:
                password_field = self.driver.find_element(By.ID, "password")
                password_field.clear()
                password_field.send_keys(self.password)
                print("✓ Password entered")
            except NoSuchElementException:
                print("⚠ Could not find password field")
                return False
            
            # Click login button
            try:
                # Try multiple selectors for login button
                login_selectors = [
                    'button[type="submit"]',
                    'button[data-litms-control-urn="login-submit"]',
                    'button[aria-label*="Sign in"]',
                    'input[type="submit"][value*="Sign in"]',
                    'button:contains("Sign in")',
                ]
                login_button = None
                for selector in login_selectors:
                    try:
                        login_button = self.driver.find_element(By.CSS_SELECTOR, selector)
                        if login_button:
                            break
                    except NoSuchElementException:
                        continue
                
                if not login_button:
                    # Try XPath as fallback
                    try:
                        login_button = self.driver.find_element(By.XPATH, "//button[contains(text(), 'Sign in') or contains(@aria-label, 'Sign in')]")
                    except NoSuchElementException:
                        pass
                
                if login_button:
                    # Use JavaScript click to avoid interception issues
                    self.driver.execute_script("arguments[0].click();", login_button)
                    print("✓ Login button clicked, waiting for authentication...")
                    time.sleep(5)  # Wait for login to complete
                else:
                    print("⚠ Could not find login button")
                    return False
                
                # Check if login was successful
                current_url = self.driver.current_url.lower()
                if "feed" in current_url or "linkedin.com/in/" in current_url or "linkedin.com/feed" in current_url:
                    print("✓ Successfully logged in to LinkedIn")
                    return True
                elif "challenge" in current_url or "checkpoint" in current_url:
                    print("⚠ LinkedIn requires additional verification (captcha/2FA)")
                    print("Please complete verification manually in the browser...")
                    input("Press Enter after completing verification...")
                    return True
                else:
                    print("⚠ Login may have failed. Please check manually.")
                    return False
            except NoSuchElementException:
                print("⚠ Could not find login button")
                return False
                
        except Exception as e:
            print(f"⚠ Error during login: {e}")
            return False
    
    def clean_text(self, text: str) -> str:
        """Clean and normalize text content."""
        if not text:
            return ""
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
    
    def extract_post_id(self, url: str) -> Optional[str]:
        """Extract post ID from LinkedIn URL."""
        # LinkedIn post URLs typically contain activity-{post_id}
        match = re.search(r'activity-(\d+)', url)
        if match:
            return match.group(1)
        return None
    
    def scrape_post(self, post_url: str, wait_time: int = 10) -> Dict:
        """
        Scrape details from a LinkedIn post.
        
        Args:
            post_url: URL of the LinkedIn post
            wait_time: Maximum time to wait for page elements (seconds)
            
        Returns:
            Dictionary containing post details
        """
        if not self.driver:
            self.setup_driver()
        
        # Check if we need to login first
        if self.email and self.password:
            print("Checking login status...")
            self.driver.get("https://www.linkedin.com/feed")
            import time
            time.sleep(3)
            
            # Check if we're logged in
            if "login" in self.driver.current_url.lower() or "challenge" in self.driver.current_url.lower():
                print("Not logged in. Attempting to login...")
                if self.login_linkedin():
                    print("✓ Login successful, proceeding to scrape post...")
                else:
                    print("⚠ Login failed. You may need to login manually.")
                    input("Press Enter after logging in manually (if needed)...")
            else:
                print("✓ Already logged in or session active")
        
        print(f"Navigating to: {post_url}")
        self.driver.get(post_url)
        
        # Wait for page to load
        try:
            WebDriverWait(self.driver, wait_time).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
        except TimeoutException:
            print("Warning: Page took too long to load")
        
        # Check if redirected to login page
        import time
        if "login" in self.driver.current_url.lower():
            print("⚠ Redirected to login page. Attempting to login...")
            if self.email and self.password:
                if self.login_linkedin():
                    # Navigate back to post after login
                    print(f"Navigating back to post: {post_url}")
                    self.driver.get(post_url)
                    time.sleep(3)
                else:
                    print("⚠ Could not login automatically. Please login manually.")
                    input("Press Enter after logging in manually...")
                    self.driver.get(post_url)
                    time.sleep(3)
            else:
                print("⚠ Please login manually in the browser window.")
                input("Press Enter after logging in manually...")
                self.driver.get(post_url)
                time.sleep(3)
        
        # Additional wait for dynamic content and scroll to load
        time.sleep(5)  # Increased wait time
        
        # Scroll to trigger lazy loading
        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight/2);")
        time.sleep(2)
        self.driver.execute_script("window.scrollTo(0, 0);")
        time.sleep(2)
        
        post_data = {
            "url": post_url,
            "post_id": self.extract_post_id(post_url),
            "author": {},
            "content": "",
            "job_details": {},
            "engagement": {},
            "comments": [],
            "hashtags": [],
            "timestamp": "",
            "raw_html": ""
        }
        
        try:
            # Get page source for parsing
            page_source = self.driver.page_source
            soup = BeautifulSoup(page_source, 'html.parser')
            post_data["raw_html"] = page_source[:1000]  # Store first 1000 chars for debugging
            
            # Try to extract author information with multiple strategies
            try:
                author_name = None
                
                # Strategy 1: Try various CSS selectors
                author_selectors = [
                    'span[class*="feed-shared-actor__name"]',
                    'a[class*="feed-shared-actor__name"]',
                    'span[class*="actor-name"]',
                    'div[class*="feed-shared-actor"] span',
                    'a[data-control-name="actor_profile"]',
                    'span[data-control-name="actor_profile"]',
                    'div[class*="update-components-actor"] span',
                    'div[class*="update-components-actor"] a',
                ]
                
                for selector in author_selectors:
                    try:
                        elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                        for elem in elements:
                            text = self.clean_text(elem.text)
                            if text and len(text) > 2 and len(text) < 100:  # Reasonable name length
                                author_name = text
                                break
                        if author_name:
                            break
                    except (NoSuchElementException, Exception):
                        continue
                
                # Strategy 2: Try XPath
                if not author_name:
                    try:
                        xpath_selectors = [
                            "//span[contains(@class, 'actor') and contains(@class, 'name')]",
                            "//a[contains(@class, 'actor') and contains(@class, 'name')]",
                            "//div[contains(@class, 'feed-shared-actor')]//span",
                            "//div[contains(@class, 'update-components-actor')]//span",
                        ]
                        for xpath in xpath_selectors:
                            try:
                                elem = self.driver.find_element(By.XPATH, xpath)
                                text = self.clean_text(elem.text)
                                if text and len(text) > 2 and len(text) < 100:
                                    author_name = text
                                    break
                            except (NoSuchElementException, Exception):
                                continue
                    except Exception:
                        pass
                
                # Strategy 3: Try JavaScript execution
                if not author_name:
                    try:
                        js_code = """
                        var author = null;
                        var selectors = [
                            'span[class*="feed-shared-actor__name"]',
                            'a[class*="feed-shared-actor__name"]',
                            'div[class*="feed-shared-actor"] span',
                            'div[class*="update-components-actor"] span'
                        ];
                        for (var i = 0; i < selectors.length; i++) {
                            var elem = document.querySelector(selectors[i]);
                            if (elem && elem.textContent && elem.textContent.trim().length > 2) {
                                author = elem.textContent.trim();
                                break;
                            }
                        }
                        return author;
                        """
                        author_name = self.driver.execute_script(js_code)
                        if author_name:
                            author_name = self.clean_text(author_name)
                    except Exception:
                        pass
                
                # Strategy 4: Try extracting from URL (LinkedIn post URLs contain author name)
                if not author_name:
                    try:
                        # LinkedIn post URLs often have format: linkedin.com/posts/{author-name}_{...}
                        url_match = re.search(r'linkedin\.com/posts/([^_-]+)', post_url)
                        if url_match:
                            potential_name = url_match.group(1).replace('-', ' ').title()
                            # Validate it looks like a name (not too long, has spaces or is reasonable)
                            if len(potential_name) < 50:
                                author_name = potential_name
                    except Exception:
                        pass
                
                # Strategy 5: Try BeautifulSoup as last resort
                if not author_name:
                    author_elem = soup.select_one('span.feed-shared-actor__name, a.feed-shared-actor__name, div[class*="feed-shared-actor"] span, div[class*="update-components-actor"] span, h3[class*="actor"], h2[class*="actor"]')
                    if author_elem:
                        author_name = self.clean_text(author_elem.get_text())
                
                # Strategy 6: Try to find in page title or meta tags
                if not author_name:
                    try:
                        title = self.driver.title
                        # LinkedIn titles often have format: "{Author Name} | LinkedIn"
                        if "|" in title:
                            potential_name = title.split("|")[0].strip()
                            if len(potential_name) < 50 and len(potential_name) > 2:
                                author_name = potential_name
                    except Exception:
                        pass
                
                post_data["author"]["name"] = author_name or "Unknown"
            except Exception as e:
                print(f"Warning: Could not extract author name: {e}")
                post_data["author"]["name"] = "Unknown"
            
            # Extract post content with multiple strategies
            try:
                post_content = None
                
                # Strategy 1: Try various CSS selectors
                content_selectors = [
                    'div[class*="feed-shared-text"]',
                    'div[class*="feed-shared-update-v2__description"]',
                    'span[class*="feed-shared-text"]',
                    'div[class*="update-components-text"]',
                    'div[class*="feed-shared-update-v2__commentary"]',
                    'div[data-test-id="main-feed-activity-card__commentary"]',
                ]
                
                for selector in content_selectors:
                    try:
                        elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                        for elem in elements:
                            text = self.clean_text(elem.text)
                            if text and len(text) > 20:  # Ensure meaningful content
                                post_content = text
                                break
                        if post_content:
                            break
                    except (NoSuchElementException, Exception):
                        continue
                
                # Strategy 2: Try JavaScript execution to get all text
                if not post_content:
                    try:
                        js_code = """
                        var content = null;
                        var selectors = [
                            'div[class*="feed-shared-text"]',
                            'div[class*="feed-shared-update-v2__description"]',
                            'div[class*="update-components-text"]',
                            'div[class*="feed-shared-update-v2__commentary"]'
                        ];
                        for (var i = 0; i < selectors.length; i++) {
                            var elem = document.querySelector(selectors[i]);
                            if (elem && elem.textContent && elem.textContent.trim().length > 20) {
                                content = elem.textContent.trim();
                                break;
                            }
                        }
                        return content;
                        """
                        post_content = self.driver.execute_script(js_code)
                        if post_content:
                            post_content = self.clean_text(post_content)
                    except Exception:
                        pass
                
                # Strategy 3: Try BeautifulSoup
                if not post_content:
                    content_elem = soup.select_one('div.feed-shared-text, div.feed-shared-update-v2__description, div[class*="update-components-text"], div[class*="feed-shared-update-v2__commentary"]')
                    if content_elem:
                        post_content = self.clean_text(content_elem.get_text())
                
                # Strategy 4: Try to find any div with substantial text content
                if not post_content:
                    try:
                        all_divs = soup.find_all('div', class_=lambda x: x and ('text' in x.lower() or 'content' in x.lower() or 'description' in x.lower()))
                        for div in all_divs:
                            text = self.clean_text(div.get_text())
                            if text and len(text) > 50:  # Substantial content
                                post_content = text
                                break
                    except Exception:
                        pass
                
                post_data["content"] = post_content or ""
                
                # Extract hashtags from content
                hashtags = re.findall(r'#(\w+)', post_content or "")
                post_data["hashtags"] = hashtags
                
            except Exception as e:
                print(f"Warning: Could not extract post content: {e}")
            
            # Extract job details (if it's a job post)
            # Use both visible content and page source for better detection
            job_keywords = {
                "hiring": False,
                "job_title": None,
                "experience_required": None,
                "location": None,
                "remote": False,
                "technologies": [],
                "requirements": [],
                "contact_email": None,
                "responsibilities": [],
                "required_skills": [],
                "preferred_skills": []
            }
            
            # Get content from both visible text and page source
            content_lower = (post_data["content"] or "").lower()
            page_source_lower = page_source.lower()
            combined_content = content_lower + " " + page_source_lower[:5000]  # First 5000 chars of page source
            
            # Check if it's a hiring post (check both visible content and page source)
            hiring_keywords = ["hiring", "we're hiring", "looking for", "job opening", "we are hiring", "seeking"]
            if any(keyword in content_lower for keyword in hiring_keywords) or any(keyword in page_source_lower for keyword in hiring_keywords):
                job_keywords["hiring"] = True
                
                # Extract job title from visible content first, then page source
                title_text = post_data["content"] or page_source[:2000]  # Use visible content or first 2000 chars of source
                title_patterns = [
                    # Pattern for "Hiring: Jr. Programmer (.NET) – Remote" or "Hiring: .NET Developer"
                    r'(?:we\'?re\s+)?hiring:\s*([^.!?]+?)(?:\s*\(|\s*–|\s*-|\s*Remote|$)',
                    # Pattern for "Jr. Programmer (.NET)" or "Jr. .NET Programmer"
                    r'(?:jr\.?|junior|senior|sr\.?)\s+([^.!?]*?(?:programmer|developer|engineer)[^.!?]*)',
                    # Pattern for ".NET Developer (2 Years Experience)" or ".NET Programmer"
                    r'([^.!?]*\.NET[^.!?]*(?:Developer|Programmer|Engineer)[^.!?]*)',
                    # Pattern for "Looking for a .NET Developer" or "Looking for a talented .NET Developer"
                    r'looking\s+for\s+(?:a\s+)?(?:talented\s+)?([^.!?]*(?:Developer|Programmer|Engineer)[^.!?]*)',
                    # Pattern for any Developer/Engineer/Programmer title
                    r'([A-Z][^.!?]{3,60}?\s+(?:Developer|Engineer|Specialist|Programmer|Architect))(?:\s+\(|\s*–|\s*-|$)',
                    # Pattern for generic job titles after hiring keywords (more specific)
                    r'(?:hiring|seeking)\s+(?:a\s+)?(?:talented\s+)?([A-Z][^.!?]{5,60}?)(?:\s+with|\s+\(|\s*–|\s*-|\s*to\s+join|\s*\.|$)',
                ]
                for pattern in title_patterns:
                    match = re.search(pattern, title_text, re.IGNORECASE)
                    if match:
                        potential_title = self.clean_text(match.group(1))
                        # Clean up common prefixes/suffixes
                        potential_title = re.sub(r'^(jr\.?|junior|senior|sr\.?)\s+', '', potential_title, flags=re.IGNORECASE)
                        potential_title = re.sub(r'\s*–\s*remote.*$', '', potential_title, flags=re.IGNORECASE)
                        potential_title = self.clean_text(potential_title)
                        # Validate title - should not be too short or common words
                        if len(potential_title) > 3 and potential_title.lower() not in ['talented', 'experienced', 'skilled', 'looking', 'for', 'a', 'to', 'join', 'our', 'team']:
                            job_keywords["job_title"] = potential_title
                            break
                
                # If still no title, try to extract from first line after "Hiring:"
                if not job_keywords["job_title"]:
                    first_line_match = re.search(r'hiring:\s*([^\n]+)', title_text, re.IGNORECASE)
                    if first_line_match:
                        first_line = self.clean_text(first_line_match.group(1))
                        # Extract up to first dash, parenthesis, or newline
                        title_match = re.search(r'^([^–\(]+)', first_line)
                        if title_match:
                            potential_title = self.clean_text(title_match.group(1))
                            if len(potential_title) > 5 and 'remote' not in potential_title.lower():
                                job_keywords["job_title"] = potential_title
                
                # Extract experience requirement
                exp_match = re.search(r'(\d+)\s*(?:years?|yrs?)\s*(?:experience|exp)', combined_content, re.IGNORECASE)
                if exp_match:
                    job_keywords["experience_required"] = exp_match.group(1)
                elif re.search(r'\bjr\.?\b|\bjunior\b', combined_content, re.IGNORECASE):
                    job_keywords["experience_required"] = "0-2"  # Junior typically means 0-2 years
                elif re.search(r'\bsr\.?\b|\bsenior\b', combined_content, re.IGNORECASE):
                    job_keywords["experience_required"] = "5+"  # Senior typically means 5+ years
                
                # Check for remote
                if "remote" in combined_content:
                    job_keywords["remote"] = True
                
                # Extract technologies (common tech keywords)
                tech_keywords = [
                    "c#", "asp.net", ".net core", "mvc", "web api", "sql server",
                    "javascript", "react", "angular", "python", "java", "node.js",
                    "azure", "aws", "docker", "kubernetes", "git", "entity framework",
                    "dotnet", ".net", "csharp", "typescript", "html", "css", "t-sql", "ssrs", "tfs", "xml", "json"
                ]
                for tech in tech_keywords:
                    if tech in combined_content:
                        # Avoid duplicates and normalize
                        tech_normalized = tech.title().replace(".", "").replace("#", "Sharp")
                        if tech_normalized not in job_keywords["technologies"]:
                            job_keywords["technologies"].append(tech_normalized)
                
                # Extract contact email
                email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
                email_matches = re.findall(email_pattern, post_data["content"] or "")
                if email_matches:
                    # Get the first email that looks like a contact email (not from comments)
                    for email in email_matches:
                        if 'send' in combined_content.lower() or 'resume' in combined_content.lower() or 'interested' in combined_content.lower():
                            job_keywords["contact_email"] = email
                            break
                    if not job_keywords["contact_email"]:
                        job_keywords["contact_email"] = email_matches[0]
                
                # Extract location if mentioned
                location_patterns = [
                    r'(?:location|based in|located in|work from)\s*:?\s*([A-Z][a-zA-Z\s,]+?)(?:\s|$|\.|,|;)',
                    r'(?:remote|onsite|hybrid)',
                ]
                for pattern in location_patterns:
                    match = re.search(pattern, combined_content, re.IGNORECASE)
                    if match:
                        if 'remote' in match.group(0).lower():
                            job_keywords["location"] = "Remote"
                        elif match.groups():
                            job_keywords["location"] = self.clean_text(match.group(1))
                        break
                
                # Extract responsibilities (lines starting with bullet points or numbers)
                content_lines = (post_data["content"] or "").split('\n')
                responsibilities = []
                in_responsibilities = False
                for line in content_lines:
                    line_clean = line.strip()
                    # Look for sections like "Key Responsibilities" or bullet points
                    if 'responsibilit' in line_clean.lower() or 'duties' in line_clean.lower():
                        in_responsibilities = True
                        continue
                    if in_responsibilities and (line_clean.startswith('🔹') or line_clean.startswith('•') or 
                                                line_clean.startswith('-') or line_clean.startswith('*') or
                                                re.match(r'^\d+[\.\)]', line_clean)):
                        resp = re.sub(r'^[🔹•\-\*\d+\.\)]\s*', '', line_clean)
                        if resp and len(resp) > 10:
                            responsibilities.append(self.clean_text(resp))
                    elif in_responsibilities and line_clean and not line_clean.startswith('🔹') and 'skill' not in line_clean.lower():
                        # Stop if we hit another section
                        if 'skill' in line_clean.lower() or 'required' in line_clean.lower() or 'preferred' in line_clean.lower():
                            break
                
                if responsibilities:
                    job_keywords["responsibilities"] = responsibilities[:10]  # Limit to 10
                
                # Extract required and preferred skills sections
                content_text = post_data["content"] or ""
                required_skills_section = re.search(r'(?:required\s+skills?|key\s+skills?)(.*?)(?:(?:preferred|nice\s+to\s+have)|$)', content_text, re.IGNORECASE | re.DOTALL)
                if required_skills_section:
                    skills_text = required_skills_section.group(1)
                    # Extract skills (usually listed with bullet points or commas)
                    skills = re.findall(r'[🔹•\-\*]\s*([^\n]+)', skills_text)
                    if not skills:
                        # Try comma-separated
                        skills = [s.strip() for s in skills_text.split(',') if s.strip()]
                    job_keywords["required_skills"] = [self.clean_text(s) for s in skills[:15] if len(s.strip()) > 2]
                
                preferred_skills_section = re.search(r'(?:preferred\s+skills?|nice\s+to\s+have)(.*?)(?:interested|\n\n|$)', content_text, re.IGNORECASE | re.DOTALL)
                if preferred_skills_section:
                    skills_text = preferred_skills_section.group(1)
                    skills = re.findall(r'[🔹•\-\*]\s*([^\n]+)', skills_text)
                    if not skills:
                        skills = [s.strip() for s in skills_text.split(',') if s.strip()]
                    job_keywords["preferred_skills"] = [self.clean_text(s) for s in skills[:15] if len(s.strip()) > 2]
            
            post_data["job_details"] = job_keywords
            
            # Extract engagement metrics (likes, comments, shares)
            try:
                engagement_data = {"likes": "0", "comments": "0", "shares": "0"}
                
                # Try multiple strategies to find engagement
                engagement_selectors = [
                    'div[class*="social-actions-button"]',
                    'div[class*="feed-shared-social-action-bar"]',
                    'div[class*="social-actions"]',
                    'div[class*="engagement"]',
                    'button[class*="social-action"]',
                ]
                
                engagement_text = ""
                for selector in engagement_selectors:
                    try:
                        elem = self.driver.find_element(By.CSS_SELECTOR, selector)
                        engagement_text = self.clean_text(elem.text)
                        if engagement_text:
                            break
                    except (NoSuchElementException, Exception):
                        continue
                
                # Also try with BeautifulSoup
                if not engagement_text:
                    engagement_elem = soup.select_one('div.social-actions-button, div.feed-shared-social-action-bar, div[class*="social-actions"]')
                    if engagement_elem:
                        engagement_text = self.clean_text(engagement_elem.get_text())
                
                # Try JavaScript to get engagement numbers
                if not engagement_text:
                    try:
                        js_code = """
                        var engagement = {likes: '0', comments: '0', shares: '0'};
                        var buttons = document.querySelectorAll('button[class*="social"], button[aria-label*="like"], button[aria-label*="comment"], button[aria-label*="share"]');
                        buttons.forEach(function(btn) {
                            var text = btn.textContent || btn.innerText || '';
                            var ariaLabel = btn.getAttribute('aria-label') || '';
                            var combined = (text + ' ' + ariaLabel).toLowerCase();
                            
                            if (combined.includes('like') || combined.includes('reaction')) {
                                var match = text.match(/(\\d+)/);
                                if (match) engagement.likes = match[1];
                            }
                            if (combined.includes('comment')) {
                                var match = text.match(/(\\d+)/);
                                if (match) engagement.comments = match[1];
                            }
                            if (combined.includes('share')) {
                                var match = text.match(/(\\d+)/);
                                if (match) engagement.shares = match[1];
                            }
                        });
                        return engagement;
                        """
                        js_result = self.driver.execute_script(js_code)
                        if js_result:
                            engagement_data = js_result
                    except Exception:
                        pass
                
                # Extract numbers from engagement text
                if engagement_text:
                    likes_match = re.search(r'(\d+)\s*(?:like|reaction)', engagement_text, re.IGNORECASE)
                    comments_match = re.search(r'(\d+)\s*comment', engagement_text, re.IGNORECASE)
                    shares_match = re.search(r'(\d+)\s*share', engagement_text, re.IGNORECASE)
                    
                    if likes_match:
                        engagement_data["likes"] = likes_match.group(1)
                    if comments_match:
                        engagement_data["comments"] = comments_match.group(1)
                    if shares_match:
                        engagement_data["shares"] = shares_match.group(1)
                
                post_data["engagement"] = engagement_data
            except Exception as e:
                print(f"Warning: Could not extract engagement metrics: {e}")
                post_data["engagement"] = {"likes": "0", "comments": "0", "shares": "0"}
            
            # Extract timestamp
            try:
                time_elem = soup.select_one('time, span[class*="time"], span[class*="timestamp"]')
                if time_elem:
                    post_data["timestamp"] = self.clean_text(time_elem.get_text())
            except Exception as e:
                print(f"Warning: Could not extract timestamp: {e}")
            
            # Extract comments (limited - LinkedIn loads comments dynamically)
            try:
                # Check if there's a modal overlay blocking interactions
                try:
                    overlay = self.driver.find_element(By.CSS_SELECTOR, 'div[class*="modal__overlay"][aria-hidden="false"]')
                    if overlay and overlay.is_displayed():
                        # Try to close modal by pressing Escape or clicking outside
                        try:
                            from selenium.webdriver.common.keys import Keys
                            self.driver.find_element(By.TAG_NAME, 'body').send_keys(Keys.ESCAPE)
                            time.sleep(1)
                        except Exception:
                            pass
                except NoSuchElementException:
                    pass
                
                # Try to find comment section
                comment_elements = self.driver.find_elements(By.CSS_SELECTOR, 'div[class*="comment"], div[class*="comments"]')
                if comment_elements:
                    # Try to click "Show more comments" if available (with better error handling)
                    try:
                        # Wait a bit for any modals to disappear
                        time.sleep(2)
                        
                        # Try to find and click show more button using JavaScript (avoids click interception)
                        show_more_buttons = self.driver.find_elements(By.CSS_SELECTOR, 'button[class*="show-more"], span[class*="show-more"], button[aria-label*="more"]')
                        for button in show_more_buttons:
                            try:
                                # Use JavaScript click to avoid interception
                                self.driver.execute_script("arguments[0].click();", button)
                                time.sleep(2)
                                break
                            except Exception:
                                continue
                    except (NoSuchElementException, Exception) as e:
                        # Silently continue if we can't click show more
                        pass
                    
                    # Extract comment text (limited to first few)
                    comments = []
                    try:
                        # Try multiple selectors for comments
                        comment_selectors = [
                            'div[class*="comment"] span[class*="text"]',
                            'div[class*="comment"] div[class*="text"]',
                            'div[class*="comments"] span',
                            'div[data-test-id*="comment"] span',
                        ]
                        
                        for selector in comment_selectors:
                            try:
                                comment_elems = self.driver.find_elements(By.CSS_SELECTOR, selector)[:10]
                                for comment_elem in comment_elems:
                                    comment_text = self.clean_text(comment_elem.text)
                                    if comment_text and len(comment_text) > 5:  # Meaningful comment
                                        comments.append(comment_text)
                                if comments:
                                    break
                            except Exception:
                                continue
                    except Exception:
                        pass
                    
                    post_data["comments"] = comments[:5]  # Limit to 5 comments
            except Exception as e:
                # Don't print error for comments as it's often expected
                pass
            
        except Exception as e:
            print(f"Error during scraping: {e}")
            import traceback
            traceback.print_exc()
        
        return post_data
    
    def close(self):
        """Close the browser driver."""
        if self.driver:
            self.driver.quit()
            self.driver = None
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()


def main():
    """Main function to run the scraper."""
    # Check for headless flag
    headless = '--headless' in sys.argv
    
    # Prompt for LinkedIn post URL
    print("=" * 60)
    print("LinkedIn Post Scraper")
    print("=" * 60)
    print()
    
    # Get URL from user input
    post_url = input("Please enter the LinkedIn post URL: ").strip()
    
    # Remove quotes if user added them
    post_url = post_url.strip('"').strip("'")
    
    # Validate URL
    if not post_url:
        print("Error: No URL provided. Exiting.")
        sys.exit(1)
    
    if not post_url.startswith('http'):
        print("Error: Please provide a valid LinkedIn post URL starting with http:// or https://")
        sys.exit(1)
    
    print(f"\nScraping post: {post_url}\n")
    
    # Use credentials from environment variables
    email = os.getenv('LINKEDIN_EMAIL')
    password = os.getenv('LINKEDIN_PASSWORD')
    
    if not email or not password:
        print("⚠ Warning: LinkedIn credentials not found in .env file")
        print("   Please set LINKEDIN_EMAIL and LINKEDIN_PASSWORD in .env file")
        print("   Continuing without automatic login...\n")
    else:
        print("Using credentials from .env file for automatic login...")
        print("This will allow access to more post details.\n")
    
    # Check for remote debugging port option
    remote_port = None
    if '--remote-port' in sys.argv:
        try:
            port_idx = sys.argv.index('--remote-port')
            if port_idx + 1 < len(sys.argv):
                remote_port = int(sys.argv[port_idx + 1])
                print(f"Connecting to existing Chromium on port {remote_port}")
        except (ValueError, IndexError):
            print("⚠ Invalid remote port, using profile instead")
    
    print("\nNote: To use your existing Chromium window with LinkedIn logged in:")
    print("  1. Close Chromium completely")
    print("  2. Run this script (it will use your profile and maintain login)")
    print("  OR")
    print("  1. Start Chromium with: chromium --remote-debugging-port=9222")
    print("  2. Run: python3 apply.py --remote-port 9222 <url>")
    print()
    
    scraper = LinkedInPostScraper(headless=headless, email=email, password=password, 
                                   remote_debugging_port=remote_port)
    
    try:
        post_data = scraper.scrape_post(post_url)
        
        # Print results
        print("\n" + "=" * 60)
        print("SCRAPED DATA")
        print("=" * 60)
        print(json.dumps(post_data, indent=2, ensure_ascii=False))
        
        # Save to JSON file
        output_file = "linkedin_post_data.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(post_data, f, indent=2, ensure_ascii=False)
        print(f"\nData saved to: {output_file}")
        
        # Print summary
        print("\n" + "=" * 60)
        print("SUMMARY")
        print("=" * 60)
        print(f"Author: {post_data['author'].get('name', 'Unknown')}")
        print(f"Post ID: {post_data.get('post_id', 'Unknown')}")
        print(f"Content Length: {len(post_data.get('content', ''))} characters")
        print(f"Hashtags: {', '.join(post_data.get('hashtags', []))}")
        
        if post_data['job_details'].get('hiring'):
            print(f"\nJob Post Detected:")
            print(f"  Title: {post_data['job_details'].get('job_title', 'N/A')}")
            exp_req = post_data['job_details'].get('experience_required', 'N/A')
            if exp_req and exp_req != 'N/A':
                print(f"  Experience Required: {exp_req} years")
            location = post_data['job_details'].get('location')
            if location:
                print(f"  Location: {location}")
            print(f"  Remote: {post_data['job_details'].get('remote', False)}")
            contact_email = post_data['job_details'].get('contact_email')
            if contact_email:
                print(f"  Contact Email: {contact_email}")
            technologies = post_data['job_details'].get('technologies', [])
            if technologies:
                print(f"  Technologies: {', '.join(technologies)}")
            required_skills = post_data['job_details'].get('required_skills', [])
            if required_skills:
                print(f"  Required Skills: {', '.join(required_skills[:5])}{'...' if len(required_skills) > 5 else ''}")
            preferred_skills = post_data['job_details'].get('preferred_skills', [])
            if preferred_skills:
                print(f"  Preferred Skills: {', '.join(preferred_skills[:5])}{'...' if len(preferred_skills) > 5 else ''}")
            responsibilities = post_data['job_details'].get('responsibilities', [])
            if responsibilities:
                print(f"  Key Responsibilities: {len(responsibilities)} items extracted")
        
        print(f"\nEngagement:")
        print(f"  Likes: {post_data['engagement'].get('likes', '0')}")
        print(f"  Comments: {post_data['engagement'].get('comments', '0')}")
        print(f"  Shares: {post_data['engagement'].get('shares', '0')}")
        
        # Generate email if it's a job post
        if post_data['job_details'].get('hiring'):
            print("\n" + "=" * 60)
            print("EMAIL GENERATION")
            print("=" * 60)
            
            try:
                from email_generator import EmailGenerator, ResumeParser
                
                # Find resume files
                script_dir = os.path.dirname(os.path.abspath(__file__))
                backend_resume_pdf = os.path.join(script_dir, 'Backend Resume.pdf')
                fullstack_resume_pdf = os.path.join(script_dir, 'FullStack Resume.pdf')
                
                # Check if PDFs exist, otherwise try DOCX
                if not os.path.exists(backend_resume_pdf):
                    backend_resume_pdf = os.path.join(script_dir, 'Backend Resume.docx')
                if not os.path.exists(fullstack_resume_pdf):
                    fullstack_resume_pdf = os.path.join(script_dir, 'FullStack Resume.docx')
                
                if not os.path.exists(backend_resume_pdf) or not os.path.exists(fullstack_resume_pdf):
                    print("⚠ Resume files not found. Please ensure Backend Resume and FullStack Resume files exist.")
                    return
                
                # Initialize email generator (uses hardcoded API key by default)
                generator = EmailGenerator()
                
                # Select appropriate resume
                resume_path, resume_text = generator.select_resume(post_data, backend_resume_pdf, fullstack_resume_pdf)
                print(f"Using resume: {os.path.basename(resume_path)}\n")
                
                # Generate email
                print("Generating personalized email with OpenAI...")
                email = generator.generate_email(post_data, resume_text)
                
                # Print email
                print("\n" + "=" * 60)
                print("GENERATED EMAIL")
                print("=" * 60)
                print(f"\nTo: {email['recipient']}")
                print(f"Subject: {email['subject']}\n")
                print(email['body'])
                
                # Save email to file
                email_file = "generated_email.txt"
                with open(email_file, 'w', encoding='utf-8') as f:
                    f.write(f"To: {email['recipient']}\n")
                    f.write(f"Subject: {email['subject']}\n\n")
                    f.write(email['body'])
                
                print(f"\n✓ Email saved to: {email_file}")
                
                # Also save as JSON for programmatic use
                email_json = {
                    "recipient": email['recipient'],
                    "subject": email['subject'],
                    "body": email['body'],
                    "job_post_url": post_data.get('url'),
                    "job_title": post_data.get('job_details', {}).get('job_title'),
                    "resume_used": os.path.basename(resume_path)
                }
                
                email_json_file = "generated_email.json"
                with open(email_json_file, 'w', encoding='utf-8') as f:
                    json.dump(email_json, f, indent=2, ensure_ascii=False)
                
                print(f"✓ Email data saved to: {email_json_file}")
                
                # Ask if user wants to send the email
                print("\n" + "=" * 60)
                print("SEND EMAIL")
                print("=" * 60)
                send_choice = input("\nWould you like to send this email now? (yes/no): ").strip().lower()
                
                if send_choice in ['yes', 'y']:
                    try:
                        from email_generator import EmailSender
                        
                        # Get Gmail credentials from environment variables
                        sender_email = os.getenv('GMAIL_EMAIL')
                        sender_password = os.getenv('GMAIL_APP_PASSWORD')
                        
                        if not sender_email or not sender_password:
                            print("⚠ Error: Gmail credentials not found in .env file")
                            print("   Please set GMAIL_EMAIL and GMAIL_APP_PASSWORD in .env file")
                        else:
                            print(f"\nSending email to {email['recipient']}...")
                            print(f"From: {sender_email}")
                            
                            # Attach the resume that was used
                            attachments = []
                            if os.path.exists(resume_path):
                                attachments.append(resume_path)
                                print(f"  Attaching resume: {os.path.basename(resume_path)}")
                            
                            # Remove spaces from password (Gmail accepts both formats)
                            sender_password = sender_password.replace(" ", "")
                            
                            email_sender = EmailSender()
                            success = email_sender.send_gmail(
                                sender_email=sender_email,
                                app_password=sender_password,
                                recipient_email=email['recipient'],
                                subject=email['subject'],
                                body=email['body'],
                                sender_name="Gaurav",
                                attachments=attachments if attachments else None
                            )
                            
                            if success:
                                print("✓ Email sent successfully!")
                            else:
                                print("✗ Failed to send email. Please check the error messages above.")
                    except ImportError:
                        print("⚠ Email sender module not found.")
                    except Exception as e:
                        print(f"⚠ Error sending email: {e}")
                else:
                    print("Email not sent. You can send it manually using the saved email file.")
                
            except ImportError:
                print("⚠ Email generator module not found. Make sure email_generator.py is in the same directory.")
            except Exception as e:
                print(f"⚠ Error generating email: {e}")
                import traceback
                traceback.print_exc()
        
    except KeyboardInterrupt:
        print("\n\nScraping interrupted by user")
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
    finally:
        scraper.close()


if __name__ == "__main__":
    main()

