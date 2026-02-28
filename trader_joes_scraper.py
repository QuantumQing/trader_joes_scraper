#!/usr/bin/env python3
"""
Trader Joe's Product Scraper

A robust Selenium-based scraper for Trader Joe's website.
Features:
- Single-tab navigation for performance
- Rate limiting and retry logic
- Handles dynamic content (lazy loading, popups)
- Exports to CSV

Usage:
    python trader_joes_scraper.py [--limit 10] [--headless]
"""

import csv
import re
import sys
import time
import random
import argparse
import logging
from datetime import datetime
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Check/Import Selenium
try:
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from webdriver_manager.chrome import ChromeDriverManager
except ImportError:
    logger.error("Selenium not installed. Run: pip install -r requirements.txt")
    sys.exit(1)

# Constants
BASE_URL = "https://www.traderjoes.com"
START_URL = "https://www.traderjoes.com/home/products/category/food-8"
DEFAULT_OUTPUT_FILE = "trader_joes_products.csv"
HEADERS = ["name", "price", "serving_size_g", "calories", "total_fat_g", "total_carbs_g", "protein_g"]

class TraderJoesScraper:
    def __init__(self, output_file=DEFAULT_OUTPUT_FILE, headless=True, limit=None):
        self.output_file = output_file
        self.headless = headless
        self.limit = limit
        self.driver = None
        self.wait = None
        self.processed_urls = set()
        self.products_data = []

    def setup_driver(self):
        """Initialize Chrome WebDriver with optimized settings."""
        chrome_options = Options()
        if self.headless:
            chrome_options.add_argument("--headless")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--disable-notifications")
        chrome_options.add_argument("--disable-popup-blocking")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        
        # Performance optimizations
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.page_load_strategy = 'eager'

        self.driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=chrome_options
        )
        self.wait = WebDriverWait(self.driver, 15)

    def get_nutrition_value(self, label_text, default="0"):
        """Extract nutrition value from the nutrition facts table."""
        try:
            # Handle variations in label text
            label_variations = [label_text]
            if "Carbohydrate" in label_text:
                label_variations.extend(["Total Carbohydrates", "Total Carbohydrate", "Carbohydrates"])

            for label in label_variations:
                selectors_to_try = [
                    f"//th[@scope='row' and normalize-space(.)='{label}']/following-sibling::td[1]",
                    f"//th[normalize-space(.)='{label}']/following-sibling::td[1]",
                    f"//tr[th[normalize-space(.)='{label}']]/td[1]",
                    f"//tr[.//th[normalize-space()='{label}']]/td[1]",
                    f"//th[contains(normalize-space(.), '{label}')]/following-sibling::td[1]",
                ]
                
                for selector in selectors_to_try:
                    try:
                        element = self.driver.find_element(By.XPATH, selector)
                        value_text = element.text.strip()
                        
                        if not value_text:
                            continue

                        # Extract number
                        match = re.search(r'(\d+\.?\d*)\s*g', value_text, re.IGNORECASE)
                        if match:
                            return match.group(1)
                        
                        match = re.search(r'(\d+\.?\d*)', value_text)
                        if match:
                            return match.group(1)
                    except:
                        continue
            return default
        except:
            return default

    def scrape_product_details(self, product_url, product_num):
        """Scrape details from a single product page."""
        try:
            self.driver.get(product_url)
            time.sleep(random.uniform(1.5, 3.0))

            # Product Name
            try:
                name_element = self.driver.find_element(By.CSS_SELECTOR, "h1[class*='ProductDetails_main__title']")
                name = name_element.text.strip()
            except Exception:
                logger.warning(f"[{product_num}] Could not find product name. Skipping.")
                return None

            logger.info(f"[{product_num}] Scraping: {name[:50]}...")

            # Price
            price = "N/A"
            try:
                price_element = self.driver.find_element(By.XPATH, "//p[contains(@class, 'ProductPrice_productPrice__price')] | //span[contains(@class, 'ProductPrice_productPrice__price')]")
                price = price_element.text.strip()
            except:
                pass

            # Scroll for dynamic content
            self.driver.execute_script("window.scrollTo(0, 500);")
            time.sleep(0.5)

            # Characteristics (Serving Size, Calories)
            serving_size_g = "0"
            calories = "0"
            
            try:
                serving_size_label = self.driver.find_element(By.XPATH, "//div[contains(@class, 'Item_characteristics__title') and contains(normalize-space(.), 'serving size')]")
                serving_size_value = serving_size_label.find_element(By.XPATH, "./following-sibling::div[contains(@class, 'Item_characteristics__text')]")
                match = re.search(r'\((\d*\.?\d+)g\)', serving_size_value.text.strip(), re.IGNORECASE)
                if match:
                    serving_size_g = match.group(1)
            except:
                pass

            try:
                calories_label = self.driver.find_element(By.XPATH, "//div[contains(@class, 'Item_characteristics__title') and contains(normalize-space(.), 'calories per serving')]")
                calories_value = calories_label.find_element(By.XPATH, "./following-sibling::div[contains(@class, 'Item_characteristics__text')]")
                match = re.search(r"(\d+)", calories_value.text.strip())
                if match:
                    calories = match.group(1)
            except:
                pass

            # Nutrition Table
            try:
                nutrition_section = self.driver.find_element(By.XPATH, "//h2[contains(text(), 'Nutrition Facts')] | //table[contains(@class, 'Item_table')]")
                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", nutrition_section)
                time.sleep(1)
            except:
                self.driver.execute_script("window.scrollTo(0, 1500);")
                time.sleep(1)

            total_fat_g = self.get_nutrition_value("Total Fat")
            total_carbs_g = self.get_nutrition_value("Total Carbohydrate")
            protein_g = self.get_nutrition_value("Protein")

            return {
                "name": name,
                "price": price,
                "serving_size_g": serving_size_g,
                "calories": calories,
                "total_fat_g": total_fat_g,
                "total_carbs_g": total_carbs_g,
                "protein_g": protein_g
            }

        except Exception as e:
            logger.error(f"Failed to scrape product {product_url}: {e}")
            return None

    def handle_popups(self):
        """Handle Cookie and Newsletter popups."""
        # Cookie Consent
        try:
            cookie_button = WebDriverWait(self.driver, 5).until(
                EC.element_to_be_clickable((By.XPATH, "//button[contains(., 'Got It')]"))
            )
            cookie_button.click()
            logger.info("Dismissed cookie consent.")
        except:
            pass

        # Newsletter
        try:
            newsletter_selectors = [
                "button[aria-label='close']",
                "button[aria-label='Close Dialog']",
                "button[data-testid='popup-close-button']"
            ]
            for selector in newsletter_selectors:
                try:
                    btn = WebDriverWait(self.driver, 3).until(EC.element_to_be_clickable((By.CSS_SELECTOR, selector)))
                    btn.click()
                    logger.info("Dismissed newsletter popup.")
                    break
                except:
                    pass
        except:
            pass

    def run(self):
        self.setup_driver()
        try:
            logger.info("Starting scraper...")
            logger.info(f"Target URL: {START_URL}")
            
            self.driver.get(START_URL)
            time.sleep(2)
            self.handle_popups()

            # Initialize CSV
            with open(self.output_file, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=HEADERS)
                writer.writeheader()

                current_page = 1
                total_pages = 74 # Approximate known max, could be dynamic
                product_count = 0

                while current_page <= total_pages:
                    if self.limit and product_count >= self.limit:
                        logger.info(f"Limit of {self.limit} products reached.")
                        break

                    logger.info(f"Processing Page {current_page}/{total_pages}")
                    page_url = f"{START_URL}?filters=%7B%22page%22%3A{current_page}%7D"
                    self.driver.get(page_url)
                    
                    try:
                        WebDriverWait(self.driver, 10).until(
                            EC.presence_of_element_located((By.XPATH, "//a[contains(@href, '/home/products/pdp/')]"))
                        )
                    except:
                        logger.warning(f"No products found on page {current_page}. Stopping.")
                        break

                    # Find product links
                    links = self.driver.find_elements(By.XPATH, "//a[contains(@href, '/home/products/pdp/')]")
                    page_urls = []
                    for link in links:
                        href = link.get_attribute("href")
                        if href:
                            full_url = href if href.startswith("http") else BASE_URL + href
                            if "/home/products/pdp/" in full_url:
                                page_urls.append(full_url)
                    
                    # Dedup preserve order
                    page_urls = list(dict.fromkeys(page_urls))
                    
                    if not page_urls:
                        logger.info("No unique products found on page.")
                        current_page += 1
                        continue

                    logger.info(f"Found {len(page_urls)} products on page {current_page}")

                    for url in page_urls:
                        if url in self.processed_urls:
                            continue
                        
                        if self.limit and product_count >= self.limit:
                            break

                        self.processed_urls.add(url)
                        
                        # Retry logic
                        for attempt in range(3):
                            data = self.scrape_product_details(url, product_count + 1)
                            if data:
                                writer.writerow(data)
                                f.flush()
                                self.products_data.append(data)
                                product_count += 1
                                break
                            time.sleep(2)
                        else:
                            logger.error(f"Failed to scrape {url} after 3 attempts")

                        time.sleep(random.uniform(2, 4)) # Rate limiting

                    current_page += 1
                    time.sleep(random.uniform(3, 5)) # Page transition delay

            logger.info(f"Scraping complete. {len(self.products_data)} products saved to {self.output_file}")

        finally:
            if self.driver:
                self.driver.quit()

def main():
    parser = argparse.ArgumentParser(description="Trader Joe's Product Scraper")
    parser.add_argument("--output", default=DEFAULT_OUTPUT_FILE, help="Output CSV file path")
    parser.add_argument("--limit", type=int, help="Maximum number of products to scrape")
    parser.add_argument("--no-headless", action="store_true", help="Run browser in visible mode")
    
    args = parser.parse_args()
    
    scraper = TraderJoesScraper(
        output_file=args.output,
        headless=not args.no_headless,
        limit=args.limit
    )
    scraper.run()

if __name__ == "__main__":
    main()
